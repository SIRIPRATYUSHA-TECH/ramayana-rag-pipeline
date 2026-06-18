"""
Stage 1b - Preface / front-matter extraction.

The assignment requires capturing metadata from the preface/index if available.
This module scans the full extracted text for the front-matter section that
appears before the first chapter sarga-line marker and stores it as a
dedicated preface chunk plus a document-level metadata record.

Output is merged into data/interim/segments.json as a special record with
order=0 and kanda_english="Preface".
"""
from __future__ import annotations

import re
from dataclasses import dataclass, asdict

from src.pdf_extract import ExtractedDocument

FORM_FEED = "\f"

# Patterns that signal "real chapter content has started"
SARGA_LINE_RE = re.compile(r"^\s*[\d,\s]+\s*సర్గలు\s*$")

# Telugu table-of-contents / index markers
TOC_MARKERS = [
    "విషయసూచిక",  # "table of contents"
    "విషయ సూచిక",
    "అనుక్రమణిక",   # "index"
    "ముందుమాట",     # "preface / foreword"
    "ప్రస్తావన",    # "introduction"
]

TITLE_LINE_RE = re.compile(r"శ్రీరామాయణము")


@dataclass
class PrefaceSegment:
    order: int = 0
    kanda_telugu: str = "ముందుమాట"
    kanda_english: str = "Preface"
    sarga_start: int = 0
    sarga_end: int = 0
    adhyayam_label_telugu: str = "ముందుమాట"
    raw_text: str = ""
    start_page: int = 1
    end_page: int = 1
    title_telugu: str = ""
    author_info: str = ""
    has_toc: bool = False

    def to_json_dict(self) -> dict:
        return asdict(self)


def extract_preface(doc: ExtractedDocument) -> PrefaceSegment | None:
    """
    Returns everything before the first sarga-marker line as a PrefaceSegment.
    Returns None if the very first non-blank line is already a sarga marker
    (i.e., no front-matter exists).
    """
    lines = doc.full_text.split("\n")
    preface_end_idx = 0
    for i, line in enumerate(lines):
        clean = line.replace(FORM_FEED, "").strip()
        if SARGA_LINE_RE.match(clean):
            preface_end_idx = i
            break

    if preface_end_idx == 0:
        return None  # no front matter

    preface_lines = lines[:preface_end_idx]
    preface_text = "\n".join(preface_lines).strip()

    if not preface_text:
        return None

    # Detect title line and author info from the first few non-blank lines
    title_line = ""
    author_info_lines = []
    for line in preface_lines[:30]:
        c = line.replace(FORM_FEED, "").strip()
        if not c:
            continue
        if TITLE_LINE_RE.search(c) and not title_line:
            title_line = c
        elif title_line and len(author_info_lines) < 3:
            author_info_lines.append(c)

    has_toc = any(m in preface_text for m in TOC_MARKERS)

    end_page = doc.line_page_map[min(preface_end_idx, len(doc.line_page_map) - 1)]

    return PrefaceSegment(
        order=0,
        raw_text=preface_text,
        title_telugu=title_line,
        author_info=" | ".join(author_info_lines),
        has_toc=has_toc,
        start_page=1,
        end_page=end_page,
    )
