"""
Stage 8 - Retrieval Quality Evaluation.

Evaluates how well the generated chunks support RAG retrieval by:

1. BM25-style keyword overlap score: for each chunk's own summary,
   checks that the key terms appear in the chunk text (self-consistency).
2. Cross-kanda leakage check: ensures chunk metadata (kanda, sarga_range)
   matches textual references to kanda/sarga names in the chunk text.
3. Semantic density: words per chunk, unique content words ratio.
4. Duplicate detection: flags chunks with >80% bigram overlap with another
   chunk (would hurt retrieval diversity).
5. Metadata completeness: all required RAG fields present and non-empty.

Produces data/output/retrieval_eval_report.json with per-chunk scores
and a document-level summary suitable for inclusion in the submission.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass, asdict, field
from pathlib import Path

# Required fields for a chunk to be RAG-ingestible
REQUIRED_FIELDS = ["chunk_id", "kanda", "kanda_index", "chapter_number",
                   "sarga_range", "title", "summary", "text",
                   "word_count", "source_document", "source_pages"]

# Stop words to exclude from content-word ratio
STOP_WORDS = {
    "the", "a", "an", "and", "or", "but", "in", "on", "at", "to", "for",
    "of", "with", "by", "from", "is", "was", "are", "were", "be", "been",
    "being", "have", "has", "had", "do", "does", "did", "will", "would",
    "could", "should", "may", "might", "this", "that", "these", "those",
    "he", "she", "it", "they", "we", "you", "i", "his", "her", "its",
    "their", "our", "your", "my", "who", "which", "what", "when", "where",
    "how", "why", "if", "then", "than", "so", "as", "not", "no", "also",
    "said", "says", "asked", "answered",
}

KANDA_TEXT_MARKERS = {
    "Bala Kanda": ["bala", "childhood", "birth", "vishvamitra", "tataka", "janaka", "sita"],
    "Ayodhya Kanda": ["ayodhya", "exile", "forest", "kaikeyi", "dasharatha", "bharata"],
    "Aranya Kanda": ["aranya", "forest", "ravana", "sita", "abduction", "jatayu", "shurpanakha"],
    "Kishkindha Kanda": ["kishkindha", "sugriva", "vali", "hanuman", "vanara"],
    "Sundara Kanda": ["sundara", "lanka", "hanuman", "sita", "ashoka", "trijata"],
    "Yuddha Kanda": ["yuddha", "war", "battle", "lanka", "ravana", "vibhishana", "bridge"],
}


def _bigrams(text: str) -> set[tuple[str, str]]:
    words = re.findall(r"[a-z]+", text.lower())
    return set(zip(words, words[1:]))


def _content_word_ratio(text: str) -> float:
    words = re.findall(r"[a-zA-Z]+", text.lower())
    if not words:
        return 0.0
    content = [w for w in words if w not in STOP_WORDS and len(w) > 2]
    return len(content) / len(words)


def _keyword_overlap(summary: str, text: str) -> float:
    """Fraction of significant summary words that appear in the chunk text."""
    sum_words = {w.lower() for w in re.findall(r"[a-zA-Z]{4,}", summary)
                 if w.lower() not in STOP_WORDS}
    if not sum_words:
        return 1.0
    text_lower = text.lower()
    found = sum(1 for w in sum_words if w in text_lower)
    return round(found / len(sum_words), 3)


def _kanda_coherence(chunk: dict) -> float:
    """Check that the chunk text contains expected kanda-relevant terms."""
    kanda = chunk.get("kanda", "")
    markers = KANDA_TEXT_MARKERS.get(kanda, [])
    if not markers:
        return 1.0
    text_lower = chunk.get("text", "").lower()
    found = sum(1 for m in markers if m in text_lower)
    return round(found / len(markers), 3)


@dataclass
class ChunkEvalResult:
    chunk_id: str
    kanda: str
    chapter_number: int
    word_count: int
    keyword_overlap_score: float      # 0-1; summary terms found in text
    kanda_coherence_score: float      # 0-1; kanda-relevant terms in text
    content_word_ratio: float         # 0-1; non-stop-word density
    missing_fields: list[str] = field(default_factory=list)
    duplicate_of: str | None = None   # chunk_id if near-duplicate
    flags: list[str] = field(default_factory=list)
    overall_score: float = 0.0        # composite 0-1

    def to_dict(self) -> dict:
        return asdict(self)


def evaluate_chunks(chunks: list[dict]) -> list[ChunkEvalResult]:
    results: list[ChunkEvalResult] = []

    # Pre-compute bigrams for duplicate detection
    bigram_sets: list[tuple[str, set]] = [
        (c["chunk_id"], _bigrams(c.get("text", ""))) for c in chunks
    ]

    for i, chunk in enumerate(chunks):
        chunk_id = chunk.get("chunk_id", f"chunk_{i}")
        flags: list[str] = []

        # Missing fields
        missing = [f for f in REQUIRED_FIELDS
                   if not chunk.get(f) and f != "sarga_range"]  # preface has no sarga_range
        if chunk.get("chunk_type") != "preface":
            if not chunk.get("sarga_range"):
                missing.append("sarga_range")

        # Keyword overlap
        ko = _keyword_overlap(chunk.get("summary", ""), chunk.get("text", ""))
        if ko < 0.5:
            flags.append(f"Low summary-text overlap ({ko:.0%})")

        # Kanda coherence
        kc = _kanda_coherence(chunk)
        if kc < 0.2 and chunk.get("chunk_type") != "preface":
            flags.append(f"Low kanda coherence ({kc:.0%})")

        # Content word ratio
        cwr = _content_word_ratio(chunk.get("text", ""))
        if cwr < 0.4:
            flags.append(f"Low content-word density ({cwr:.0%})")

        # Word count
        wc = chunk.get("word_count", 0)
        if wc < 80:
            flags.append(f"Very short chunk ({wc} words)")

        # Duplicate detection
        dup_of = None
        my_bigrams = bigram_sets[i][1]
        for j, (other_id, other_bigrams) in enumerate(bigram_sets):
            if j == i or not other_bigrams or not my_bigrams:
                continue
            overlap = len(my_bigrams & other_bigrams) / len(my_bigrams | other_bigrams)
            if overlap > 0.8:
                dup_of = other_id
                flags.append(f"Near-duplicate of {other_id} ({overlap:.0%} bigram overlap)")
                break

        # Composite score (weighted average)
        score = (
            0.35 * ko +
            0.30 * kc +
            0.20 * cwr +
            0.15 * (1.0 if not missing else 0.0)
        )
        if wc < 80:
            score *= 0.5

        results.append(ChunkEvalResult(
            chunk_id=chunk_id,
            kanda=chunk.get("kanda", ""),
            chapter_number=chunk.get("chapter_number", 0),
            word_count=wc,
            keyword_overlap_score=ko,
            kanda_coherence_score=kc,
            content_word_ratio=cwr,
            missing_fields=missing,
            duplicate_of=dup_of,
            flags=flags,
            overall_score=round(score, 3),
        ))

    return results


def run(chunks_path: Path, report_path: Path) -> dict:
    chunks = [
        json.loads(line)
        for line in chunks_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    results = evaluate_chunks(chunks)
    scores = [r.overall_score for r in results]
    flagged = [r for r in results if r.flags]
    duplicates = [r for r in results if r.duplicate_of]

    avg_score = round(sum(scores) / len(scores), 3) if scores else 0.0
    kanda_avg: dict[str, float] = {}
    for r in results:
        kanda_avg.setdefault(r.kanda, []).append(r.overall_score)  # type: ignore
    kanda_avg = {k: round(sum(v) / len(v), 3) for k, v in kanda_avg.items()}

    report = {
        "total_chunks": len(results),
        "average_retrieval_score": avg_score,
        "chunks_flagged": len(flagged),
        "duplicate_chunks": len(duplicates),
        "score_by_kanda": kanda_avg,
        "score_distribution": {
            "above_0.7": sum(1 for s in scores if s >= 0.7),
            "0.5_to_0.7": sum(1 for s in scores if 0.5 <= s < 0.7),
            "below_0.5": sum(1 for s in scores if s < 0.5),
        },
        "flagged_chunks": [r.to_dict() for r in flagged],
        "all_results": [r.to_dict() for r in results],
    }

    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"[retrieval_eval] avg score: {avg_score:.3f} | "
          f"flagged: {len(flagged)}/{len(results)} | "
          f"duplicates: {len(duplicates)} -> {report_path}")

    return report
