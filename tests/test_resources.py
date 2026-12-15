from docx import Document
from pptx import Presentation

from lecture_notes.resources import extract_path


def test_extract_text_docx_and_pptx(tmp_path):
    text = tmp_path / "reading.md"
    text.write_text("# Topic\nA useful supplementary fact.", encoding="utf-8")
    extracted = extract_path(text, "S1")
    assert extracted["id"] == "S1"
    assert "supplementary fact" in extracted["passages"][0]["text"]

    document_path = tmp_path / "reading.docx"
    document = Document()
    document.add_heading("Bayesian update")
    document.add_paragraph("The document adds a practical application.")
    document.save(document_path)
    extracted = extract_path(document_path)
    assert "practical application" in extracted["passages"][0]["text"]

    slides_path = tmp_path / "slides.pptx"
    presentation = Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[1])
    slide.shapes.title.text = "Posterior predictive checks"
    slide.placeholders[1].text = "Compare simulated and observed data."
    presentation.save(slides_path)
    extracted = extract_path(slides_path)
    assert extracted["passages"][0]["locator"] == "slide 1"
    assert "observed data" in extracted["passages"][0]["text"]
