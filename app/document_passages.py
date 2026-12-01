"""Bounded passage extraction with page, sheet and paragraph provenance."""
from .intake import MAX_TEXT

PASSAGE_LENGTH = 720
PASSAGE_OVERLAP = 120


def passages(analysis):
    sources = analysis.get("sources") or [{"text": analysis.get("extracted_text") or analysis.get("text_excerpt", "")}]
    remaining = MAX_TEXT
    for source in sources:
        text = (source.get("text") or "").replace("\x00", "").strip()[:remaining]
        if not text:
            continue
        remaining -= len(text)
        location = {key: source[key] for key in ("page", "sheet", "cell", "paragraph", "table", "row", "method")
                    if key in source}
        for start in range(0, len(text), PASSAGE_LENGTH - PASSAGE_OVERLAP):
            content = text[start:start + PASSAGE_LENGTH].strip()
            if content:
                yield content, location
            if start + PASSAGE_LENGTH >= len(text):
                break
        if remaining <= 0:
            break


def describe_location(location):
    if location.get("page"):
        return f"p. {location['page']}"
    if location.get("sheet"):
        return " · ".join(filter(None, (location["sheet"], location.get("cell"))))
    if location.get("paragraph"):
        return f"paragraphe {location['paragraph']}"
    if location.get("table"):
        return f"tableau {location['table']}, ligne {location['row']}"
    return None
