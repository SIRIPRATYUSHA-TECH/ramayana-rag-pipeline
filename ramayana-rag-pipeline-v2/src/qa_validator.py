"""
Stage 6 - Translation Quality Assurance.

Validates each translated chapter for:
  1. Q&A structure completeness (all 5 pairs present)
  2. Hallucination markers (AI refusal phrases)
  3. Glossary spelling consistency
  4. Length sanity checks
  5. JSON field completeness
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, asdict, field
from pathlib import Path

from src.transliterate import TRANSLIT_FIXES

EXPECTED_QA_COUNT = 5

# Only the most clearly wrong AI-generated refusal phrases
HALLUCINATION_MARKERS = [
    "as an AI",
    "I'm unable to",
    "I am unable to",
    "I apologize",
    "I cannot translate",
    "I cannot provide",
]

# Broad Q pattern covering all common numbering styles
QA_QUESTION_RE = re.compile(
    r"(?:^|\n)\s*"
    r"(?:"
    r"Q\.?\s*\d+"
    r"|Question\s+\d+"
    r"|\d+\s*[.)]\s+"
    r")",
    re.IGNORECASE,
)

WRONG_FORMS = [old for old, _ in TRANSLIT_FIXES if old != _]


@dataclass
class ChapterQAResult:
    order: int
    kanda: str
    title: str
    qa_count_detected: int
    expected_qa_count: int
    length_words: int
    flags: list[str] = field(default_factory=list)
    passed: bool = True

    def to_dict(self) -> dict:
        return asdict(self)


def validate_chapter(chapter: dict) -> ChapterQAResult:
    translation = chapter.get("translation_en", "") or chapter.get("text", "")
    flags: list[str] = []

    # 1. Q&A count
    qa_count = len(QA_QUESTION_RE.findall(translation))
    if qa_count < EXPECTED_QA_COUNT:
        flags.append(f"Only {qa_count}/{EXPECTED_QA_COUNT} Q&A pairs detected")

    # 2. Hallucination markers
    for marker in HALLUCINATION_MARKERS:
        if marker.lower() in translation.lower():
            flags.append(f"Hallucination marker: '{marker}'")

    # 3. Wrong transliterations
    for wrong in WRONG_FORMS[:20]:
        if re.search(r"\b" + re.escape(wrong) + r"\b", translation):
            flags.append(f"Non-canonical: '{wrong}'")

    # 4. Length sanity
    word_count = len(translation.split())
    if word_count < 80:
        flags.append(f"Very short ({word_count} words) — may be truncated")
    if word_count > 3500:
        flags.append(f"Unusually long ({word_count} words)")

    # 5. Required fields
    for required in ("title_en", "summary_en", "translation_en"):
        if not chapter.get(required, "").strip():
            flags.append(f"Missing field: {required}")

    return ChapterQAResult(
        order=chapter.get("order", 0),
        kanda=chapter.get("kanda_english", ""),
        title=chapter.get("title_en", ""),
        qa_count_detected=qa_count,
        expected_qa_count=EXPECTED_QA_COUNT,
        length_words=word_count,
        flags=flags,
        passed=len(flags) == 0,
    )


def run_qa(translated_path: Path, report_path: Path) -> dict:
    chapters = json.loads(translated_path.read_text(encoding="utf-8"))
    chapters = [c for c in chapters if c.get("order", 0) > 0]

    results = [validate_chapter(c) for c in chapters]
    passed = [r for r in results if r.passed]
    failed = [r for r in results if not r.passed]

    report = {
        "total_chapters": len(results),
        "passed": len(passed),
        "failed": len(failed),
        "pass_rate_pct": round(100 * len(passed) / max(len(results), 1), 1),
        "chapters_needing_review": [r.to_dict() for r in failed],
        "all_results": [r.to_dict() for r in results],
    }
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"[qa] QA report: {len(passed)}/{len(results)} chapters passed "
          f"({report['pass_rate_pct']}%) -> {report_path}")
    if failed:
        print(f"[qa] {len(failed)} chapter(s) flagged for review:")
        for r in failed[:5]:
            print(f"     ch{r.order:03d} {r.kanda}: {'; '.join(r.flags[:2])}")
        if len(failed) > 5:
            print(f"     ... and {len(failed) - 5} more (see {report_path})")

    return report
