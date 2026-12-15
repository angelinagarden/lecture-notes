import re
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

DOCUMENT_SUFFIXES = {".pdf", ".docx", ".pptx", ".txt", ".md", ".html", ".htm"}
MAX_DOWNLOAD_BYTES = 25 * 1024 * 1024


class _ReadableHTML(HTMLParser):
    def __init__(self):
        super().__init__()
        self.hidden = 0
        self.title = ""
        self.in_title = False
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "svg", "noscript"}:
            self.hidden += 1
        if tag == "title":
            self.in_title = True
        if tag in {"p", "li", "h1", "h2", "h3", "h4", "tr", "br"}:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in {"script", "style", "svg", "noscript"} and self.hidden:
            self.hidden -= 1
        if tag == "title":
            self.in_title = False
        if tag in {"p", "li", "h1", "h2", "h3", "h4", "tr"}:
            self.parts.append("\n")

    def handle_data(self, data):
        if self.hidden:
            return
        if self.in_title:
            self.title += data
        self.parts.append(data)

    def result(self):
        text = " ".join("".join(self.parts).split())
        text = re.sub(r"\s*\n\s*", "\n", text)
        return self.title.strip(), text.strip()


def is_url(value):
    return urllib.parse.urlparse(str(value)).scheme in {"http", "https"}


def _split_text(text, locator, limit=5000):
    text = " ".join(text.split())
    if not text:
        return []
    chunks = []
    while text:
        if len(text) <= limit:
            cut = len(text)
        else:
            cut = max(text.rfind(". ", 0, limit), text.rfind("\n", 0, limit))
            if cut < limit // 2:
                cut = limit
            else:
                cut += 1
        part = text[:cut].strip()
        text = text[cut:].strip()
        chunks.append({"locator": locator if not chunks else f"{locator}, part {len(chunks) + 1}",
                       "text": part})
    return chunks


def extract_path(path, source_id=None):
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(path)
    suffix = path.suffix.casefold()
    if suffix not in DOCUMENT_SUFFIXES:
        raise ValueError(f"Unsupported document type {suffix or '(none)'}." )
    if suffix == ".pdf":
        title, passages = _extract_pdf(path)
    elif suffix == ".docx":
        title, passages = _extract_docx(path)
    elif suffix == ".pptx":
        title, passages = _extract_pptx(path)
    elif suffix in {".html", ".htm"}:
        title, passages = _extract_html(path.read_text(encoding="utf-8", errors="replace"))
    else:
        title, passages = path.stem, _split_text(
            path.read_text(encoding="utf-8", errors="replace"), "document")
    return {"id": source_id, "title": title or path.stem, "source": str(path.resolve()),
            "kind": suffix.lstrip("."), "passages": passages}


def extract_url(url, source_id=None, timeout=30):
    request = urllib.request.Request(url, headers={"User-Agent": "lecture-notes/0.2"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        content_type = response.headers.get_content_type()
        raw = response.read(MAX_DOWNLOAD_BYTES + 1)
        final_url = response.geturl()
    if len(raw) > MAX_DOWNLOAD_BYTES:
        raise ValueError(f"Resource exceeds {MAX_DOWNLOAD_BYTES // 1024 // 1024} MB: {url}")
    if content_type == "application/pdf" or final_url.casefold().endswith(".pdf"):
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".pdf") as stream:
            stream.write(raw)
            stream.flush()
            title, passages = _extract_pdf(Path(stream.name))
        kind = "pdf"
    else:
        charset = "utf-8"
        try:
            charset = response.headers.get_content_charset() or charset
        except UnboundLocalError:
            pass
        title, passages = _extract_html(raw.decode(charset, errors="replace"))
        kind = "webpage"
    return {"id": source_id, "title": title or final_url, "source": final_url,
            "kind": kind, "passages": passages}


def _extract_html(html):
    parser = _ReadableHTML()
    parser.feed(html)
    title, text = parser.result()
    return title, _split_text(text, "webpage")


def _extract_pdf(path):
    from pypdf import PdfReader
    reader = PdfReader(str(path))
    title = ""
    if reader.metadata:
        title = (reader.metadata.title or "").strip()
    passages = []
    for index, page in enumerate(reader.pages, 1):
        passages.extend(_split_text(page.extract_text() or "", f"p. {index}"))
    return title, passages


def _extract_docx(path):
    from docx import Document
    document = Document(str(path))
    blocks = [paragraph.text.strip() for paragraph in document.paragraphs if paragraph.text.strip()]
    for table in document.tables:
        for row in table.rows:
            text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
            if text:
                blocks.append(text)
    title = document.core_properties.title or path.stem
    return title, _split_text("\n".join(blocks), "document")


def _extract_pptx(path):
    from pptx import Presentation
    presentation = Presentation(str(path))
    passages = []
    for index, slide in enumerate(presentation.slides, 1):
        blocks = []
        for shape in slide.shapes:
            if getattr(shape, "has_text_frame", False) and shape.text.strip():
                blocks.append(shape.text.strip())
            if getattr(shape, "has_table", False):
                for row in shape.table.rows:
                    text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                    if text:
                        blocks.append(text)
        try:
            notes = slide.notes_slide.notes_text_frame.text.strip()
            if notes:
                blocks.append("Speaker notes: " + notes)
        except (AttributeError, KeyError):
            pass
        passages.extend(_split_text("\n".join(blocks), f"slide {index}"))
    title = presentation.core_properties.title or path.stem
    return title, passages


def research_web(queries, max_results_per_query=2):
    from ddgs import DDGS
    resources = []
    seen = set()
    with DDGS() as search:
        for query in queries:
            for result in search.text(query, max_results=max_results_per_query):
                url = result.get("href") or result.get("url")
                if not url or url in seen:
                    continue
                seen.add(url)
                try:
                    resource = extract_url(url)
                except (OSError, ValueError, UnicodeError):
                    resource = {"id": None, "title": result.get("title") or url,
                                "source": url, "kind": "search_result",
                                "passages": _split_text(result.get("body") or "", "search snippet")}
                resource["query"] = query
                resources.append(resource)
    return resources
