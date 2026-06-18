"""
Stage 2 - Segmentation.

Splits the full extracted text into one record per chapter (adhyayam) by
detecting the document's own recurring chapter-header pattern:

    <Kanda name> కాండము          (may be on its own line, only printed
                                   again at the start of a new Kanda)
    <n1>, <n2>, ... సర్గలు        (comma-separated sarga numbers covered)
    <ordinal word> అధ్యాయము        (e.g. "మూడవ అధ్యాయము" = "Chapter Three")
    1. ప్రశ్న : ...                (chapter body: 5 Q&A pairs)
    ...

Also extracts the preface/front-matter (order=0) before the first chapter.

Each chapter's body runs from right after its "<ordinal> అధ్యాయము" header
line up to (but not including) the next chapter's sarga-list line - this
naturally includes the chapter's closing footer and multiple-choice answer
key, which belong to that chapter.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, asdict
from pathlib import Path

from src.pdf_extract import ExtractedDocument, load_extracted_document
from src.preface_extract import extract_preface, PrefaceSegment

FORM_FEED = "\f"

SARGA_LINE_RE = re.compile(r"^\s*([\d,\s]+)\s*సర్గలు\s*$")

ADHYAYAM_LINE_RE = re.compile(r"^\s*(\S.*?)\s*అధ్యాయ[ముం]+\s*$")

KANDA_LINE_RE = re.compile(
    r"^\s*(?:\d+\.\s*)?(బాల|అయోధ్యా|అరణ్య|కిష్కింధా|సుందరా?|యుద్[ధథ])\s*కాండము\s*$"
)

KANDA_ENGLISH_NAMES = {
    "బాల": "Bala Kanda",
    "అయోధ్యా": "Ayodhya Kanda",
    "అరణ్య": "Aranya Kanda",
    "కిష్కింధా": "Kishkindha Kanda",
    "సుందరా": "Sundara Kanda",
    "సుందర": "Sundara Kanda",
    "యుద్ధ": "Yuddha Kanda",
    "యుద్థ": "Yuddha Kanda",
}


@dataclass
class ChapterSegment:
    order: int
    kanda_telugu: str
    kanda_english: str
    sarga_start: int
    sarga_end: int
    adhyayam_label_telugu: str
    raw_text: str
    start_page: int
    end_page: int
    # Preface-specific optional fields (None for chapters)
    title_telugu: str = ""
    author_info: str = ""
    has_toc: bool = False

    def to_json_dict(self) -> dict:
        return asdict(self)

    @staticmethod
    def from_json_dict(d: dict) -> "ChapterSegment":
        return ChapterSegment(**{k: d.get(k, "") if isinstance(ChapterSegment.__dataclass_fields__[k].default, str)
                                 else d.get(k, ChapterSegment.__dataclass_fields__[k].default)
                                 for k in ChapterSegment.__dataclass_fields__})


def _find_kanda_above(lines: list[str], sarga_line_index: int, lookback: int = 6) -> str | None:
    for back in range(1, lookback + 1):
        idx = sarga_line_index - back
        if idx < 0:
            break
        candidate = lines[idx].replace(FORM_FEED, "").strip()
        m = KANDA_LINE_RE.match(candidate)
        if m:
            return m.group(1)
    return None


def _find_adhyayam_below(lines: list[str], sarga_line_index: int, lookahead: int = 3):
    for fwd in range(1, lookahead + 1):
        idx = sarga_line_index + fwd
        if idx >= len(lines):
            break
        candidate = lines[idx].replace(FORM_FEED, "").strip()
        m = ADHYAYAM_LINE_RE.match(candidate)
        if m:
            return m.group(1), idx
    return None, None


def segment_document(doc: ExtractedDocument) -> list[ChapterSegment]:
    lines = doc.full_text.split("\n")

    sarga_line_indices = [
        i for i, line in enumerate(lines)
        if SARGA_LINE_RE.match(line.replace(FORM_FEED, ""))
    ]

    if not sarga_line_indices:
        raise RuntimeError(
            "No chapter-start markers (lines ending in 'సర్గలు') were found. "
            "Check data/raw/full_text.json manually."
        )

    # Extract preface (everything before first sarga line), add as order=0
    segments: list[ChapterSegment] = []
    preface = extract_preface(doc)
    if preface:
        segments.append(ChapterSegment(
            order=0,
            kanda_telugu=preface.kanda_telugu,
            kanda_english=preface.kanda_english,
            sarga_start=0,
            sarga_end=0,
            adhyayam_label_telugu=preface.adhyayam_label_telugu,
            raw_text=preface.raw_text,
            start_page=preface.start_page,
            end_page=preface.end_page,
            title_telugu=preface.title_telugu,
            author_info=preface.author_info,
            has_toc=preface.has_toc,
        ))
        print(f"[segment] Preface extracted: {len(preface.raw_text.split())} words, "
              f"pages 1-{preface.end_page}, has_toc={preface.has_toc}")

    last_kanda: str | None = None

    for order, sarga_idx in enumerate(sarga_line_indices, start=1):
        sarga_text = lines[sarga_idx].replace(FORM_FEED, "").strip()
        sarga_nums = [int(x) for x in re.findall(r"\d+", sarga_text)]
        if not sarga_nums:
            raise RuntimeError(f"Could not parse sarga numbers from: {sarga_text!r}")

        kanda_telugu = _find_kanda_above(lines, sarga_idx) or last_kanda
        if kanda_telugu is None:
            raise RuntimeError(
                f"Chapter #{order} (line {sarga_idx}) has no Kanda name above it "
                "and no prior Kanda to carry forward."
            )
        last_kanda = kanda_telugu

        adhyayam_label, adhyayam_idx = _find_adhyayam_below(lines, sarga_idx)
        if adhyayam_label is None:
            raise RuntimeError(
                f"Chapter #{order} (line {sarga_idx}) has no chapter-ordinal "
                "header below its sarga line."
            )

        body_start = adhyayam_idx + 1
        body_end = (
            sarga_line_indices[order]
            if order < len(sarga_line_indices)
            else len(lines)
        )

        raw_text = "\n".join(lines[body_start:body_end])

        start_page = doc.line_page_map[sarga_idx]
        end_page = doc.line_page_map[min(body_end, len(lines) - 1)]

        segments.append(
            ChapterSegment(
                order=order,
                kanda_telugu=kanda_telugu,
                kanda_english=KANDA_ENGLISH_NAMES.get(kanda_telugu, kanda_telugu),
                sarga_start=min(sarga_nums),
                sarga_end=max(sarga_nums),
                adhyayam_label_telugu=adhyayam_label,
                raw_text=raw_text,
                start_page=start_page,
                end_page=end_page,
            )
        )

    return segments


def save_segments(chapters: list[ChapterSegment], out_path: Path) -> None:
    out_path.write_text(
        json.dumps([c.to_json_dict() for c in chapters], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def load_segments(in_path: Path) -> list[ChapterSegment]:
    data = json.loads(in_path.read_text(encoding="utf-8"))
    return [ChapterSegment.from_json_dict(d) for d in data]


def run(full_text_path: Path, out_path: Path, force: bool = False) -> list[ChapterSegment]:
    if out_path.exists() and not force:
        print(f"[segment] Using cached segments at {out_path}")
        return load_segments(out_path)

    doc = load_extracted_document(full_text_path)
    print("[segment] Segmenting into chapters (including preface) ...")
    chapters = segment_document(doc)
    save_segments(chapters, out_path)
    chapter_count = sum(1 for c in chapters if c.order > 0)
    print(f"[segment] Found {chapter_count} chapters + preface = {len(chapters)} total -> {out_path}")
    return chapters
