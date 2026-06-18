"""
Stage 3 - Cleaning & normalization.

Removes typesetting noise left over from PDF extraction and normalizes a
handful of spelling/typo variants found in the source document, so that
(a) the translation step gets consistent input and (b) standardized
spellings make it through to the final English chunks.

This does NOT attempt to "re-flow" line-wrapped sentences into single
paragraphs. The source is `-layout`-extracted, so mid-sentence line breaks
are just print-width wraps, not paragraph breaks. The translation prompt
in src/translate.py is told this explicitly, so the LLM treats them as
continuous prose - this is safer than a regex-based reflow, which risks
silently merging text across an actual structural boundary (a new
question or answer marker).
"""
from __future__ import annotations

import json
import re
from dataclasses import asdict
from pathlib import Path

from src.segment import ChapterSegment, load_segments

FORM_FEED = "\f"

# Recurring running header printed at the top of nearly every page.
# Source uses both a plain hyphen and an en-dash variant.
RUNNING_HEADER_RE = re.compile(r"^\s*శ్రీరామాయణము\s*[-–]\s*ప్రశ్నావళి\s*$")

# A line that is only a page number (with possible surrounding whitespace).
PAGE_NUMBER_LINE_RE = re.compile(r"^\s*\d{1,4}\s*$")

# Known spelling/typo variants -> normalized form. Applied as plain string
# substitutions (order matters: more specific patterns first).
SPELLING_FIXES: list[tuple[str, str]] = [
    ("యుద్థ కాండము", "యుద్ధ కాండము"),  # typo: థ -> ధ
    ("అధ్యాయం", "అధ్యాయము"),  # colloquial short form -> standard form
    ("అరణ్యకాండము", "అరణ్య కాండము"),  # missing space
    ("అయోధ్యాకాండము", "అయోధ్యా కాండము"),  # missing space
]


def _strip_noise_lines(text: str) -> str:
    cleaned_lines = []
    for line in text.split("\n"):
        line = line.replace(FORM_FEED, "")
        if RUNNING_HEADER_RE.match(line):
            continue
        if PAGE_NUMBER_LINE_RE.match(line):
            continue
        cleaned_lines.append(line)
    return "\n".join(cleaned_lines)


def _apply_spelling_fixes(text: str) -> str:
    for old, new in SPELLING_FIXES:
        text = text.replace(old, new)
    return text


def _collapse_whitespace(text: str) -> str:
    # Collapse runs of horizontal whitespace within a line to a single space,
    # but keep newlines intact.
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n")]
    text = "\n".join(lines)
    # Collapse 3+ consecutive blank lines down to a single blank line.
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def clean_text(raw_text: str) -> str:
    text = _strip_noise_lines(raw_text)
    text = _apply_spelling_fixes(text)
    text = _collapse_whitespace(text)
    return text


def clean_chapter(chapter: ChapterSegment) -> dict:
    d = asdict(chapter)
    d["kanda_telugu"] = _apply_spelling_fixes(d["kanda_telugu"])
    d["cleaned_text"] = clean_text(chapter.raw_text)
    return d


def save_cleaned(cleaned_chapters: list[dict], out_path: Path) -> None:
    out_path.write_text(
        json.dumps(cleaned_chapters, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def load_cleaned(in_path: Path) -> list[dict]:
    return json.loads(in_path.read_text(encoding="utf-8"))


def run(segments_path: Path, out_path: Path, force: bool = False) -> list[dict]:
    if out_path.exists() and not force:
        print(f"[clean] Using cached cleaned text at {out_path}")
        return load_cleaned(out_path)

    chapters = load_segments(segments_path)
    print(f"[clean] Cleaning {len(chapters)} chapters ...")
    cleaned = [clean_chapter(c) for c in chapters]
    save_cleaned(cleaned, out_path)
    print(f"[clean] Wrote cleaned chapters -> {out_path}")
    return cleaned
