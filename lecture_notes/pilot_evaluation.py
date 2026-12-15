import json
import re
from pathlib import Path

from .evaluation import key_claim_score, normalize


def _flatten_claims(spec):
    if isinstance(spec.get("claims"), list):
        return spec["claims"]
    return [claim for claims in spec.get("tasks", {}).values() for claim in claims]


def _section(markdown, heading):
    match = re.search(rf"^(##+)[ \t]+{re.escape(heading)}(?:[ \t]+.*)?$", markdown,
                      re.IGNORECASE | re.MULTILINE)
    if not match:
        return ""
    following = markdown[match.end():]
    level = len(match.group(1))
    for next_heading in re.finditer(r"^(##+)\s+", following, re.MULTILINE):
        if len(next_heading.group(1)) <= level:
            return following[:next_heading.start()]
    return following


def _bullet_text(text):
    return [match.group(1).strip() for match in re.finditer(r"^\s*[-*]\s+(.+)$", text, re.MULTILINE)]


def _tokens(text):
    return set(normalize(re.sub(r"\[[^\]]+\]", "", text)).split())


def additional_duplicate_ratio(markdown):
    additional = _section(markdown, "Additional Information")
    if not additional:
        return None
    heading = re.search(r"^##+[ \t]+Additional Information(?:[ \t]+.*)?$", markdown,
                        re.IGNORECASE | re.MULTILINE)
    lecture = markdown[:heading.start()] if heading else markdown
    lecture_bullets = [_tokens(item) for item in _bullet_text(lecture)]
    additional_bullets = _bullet_text(additional)
    duplicates = 0
    for item in additional_bullets:
        tokens = _tokens(item)
        if tokens and any(len(tokens & prior) / len(tokens | prior) >= 0.8
                          for prior in lecture_bullets if prior):
            duplicates += 1
    return duplicates / len(additional_bullets) if additional_bullets else 0


def evaluate_pilot(notes, output, key_claims, visual_claims=None,
                   additional_claims=None, human_review=None):
    notes = Path(notes)
    markdown = notes.read_text(encoding="utf-8") if notes.is_file() else ""
    key_spec = json.loads(Path(key_claims).read_text(encoding="utf-8"))
    visual_spec = (json.loads(Path(visual_claims).read_text(encoding="utf-8"))
                   if visual_claims and Path(visual_claims).exists() else {"claims": []})
    additional_spec = (json.loads(Path(additional_claims).read_text(encoding="utf-8"))
                       if additional_claims and Path(additional_claims).exists() else {"claims": []})
    result = {
        "notes": str(notes),
        "delivery": {"returned": bool(markdown.strip()), "characters": len(markdown),
                     "useful_length": len(markdown.strip()) >= 200},
        "structure": {"title": bool(re.search(r"^#\s+", markdown, re.MULTILINE)),
                      "seminar_section": bool(_section(markdown, "Seminar")),
                      "additional_information_section": bool(_section(markdown, "Additional Information"))},
        "citations": {"lecture": len(re.findall(r"\[Lecture \d{2}:\d{2}:\d{2}", markdown)),
                      "visual": len(re.findall(r"\[Video \d{2}:\d{2}:\d{2}", markdown)),
                      "additional": len(re.findall(r"\[S\d+[^\]]*\]", markdown))},
        "key_claims": {"annotation_status": key_spec.get("annotation_status"),
                       **key_claim_score(markdown, _flatten_claims(key_spec))},
        "visual_claims": {"annotation_status": visual_spec.get("annotation_status"),
                          **key_claim_score(markdown, _flatten_claims(visual_spec))},
        "additional_claims": {"annotation_status": additional_spec.get("annotation_status"),
                              **key_claim_score(markdown, _flatten_claims(additional_spec))},
        "additional_duplicate_ratio": additional_duplicate_ratio(markdown),
    }
    if human_review and Path(human_review).exists():
        result["human_review"] = json.loads(Path(human_review).read_text(encoding="utf-8"))
    Path(output).parent.mkdir(parents=True, exist_ok=True)
    Path(output).write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return result
