"""
Provenance manifest generation.

Creates a machine-readable manifest (data/output/provenance_manifest.json)
documenting the complete lineage of every output chunk:
  - Source PDF file info
  - Pipeline version and run parameters
  - Per-chunk provenance: source pages, Telugu text hash, translation model
  - Document-level statistics

This satisfies the assignment's requirement for full provenance metadata
and enables downstream RAG systems to cite sources precisely.
"""
from __future__ import annotations

import hashlib
import json
import platform
import sys
from datetime import datetime, timezone
from pathlib import Path

PIPELINE_VERSION = "2.0.0"


def _sha256_short(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()


def build_chunk_provenance(chunk: dict, translated_chapter: dict, deepseek_model: str) -> dict:
    """Return provenance record for a single chunk."""
    source_telugu = translated_chapter.get("cleaned_text", "")
    is_manual = translated_chapter.get("translation_source") == "manual_fallback"
    return {
        "chunk_id": chunk["chunk_id"],
        "source_pdf_pages": chunk.get("source_pages", []),
        "kanda": chunk.get("kanda"),
        "kanda_index": chunk.get("kanda_index"),
        "chapter_number": chunk.get("chapter_number"),
        "sarga_range": chunk.get("sarga_range"),
        "source_telugu_hash": _sha256_short(source_telugu) if source_telugu else None,
        "translation_source": "manual_fallback" if is_manual else "deepseek",
        "translation_model": "manual_human_translation" if is_manual else deepseek_model,
        "translation_temperature": None if is_manual else 0.2,
        "word_count": chunk.get("word_count"),
    }


def build_manifest(
    pdf_path: Path,
    chunks: list[dict],
    translated_chapters: list[dict],
    deepseek_model: str,
    output_dir: Path,
) -> dict:
    chapter_map = {c["order"]: c for c in translated_chapters}

    chunk_provenances = []
    manual_chapters = []
    for chunk in chunks:
        ch = chapter_map.get(chunk.get("chapter_number"), {})
        cp = build_chunk_provenance(chunk, ch, deepseek_model)
        chunk_provenances.append(cp)
        if cp["translation_source"] == "manual_fallback":
            manual_chapters.append(chunk.get("chapter_number"))

    kanda_stats: dict[str, int] = {}
    for chunk in chunks:
        kanda = chunk.get("kanda", "Unknown")
        kanda_stats[kanda] = kanda_stats.get(kanda, 0) + 1

    if manual_chapters:
        constraint_note = (
            f"DeepSeek used for content generation for all chapters except "
            f"chapter(s) {manual_chapters}, which required a manual fallback "
            f"translation after repeated DeepSeek JSON-formatting failures on "
            f"that content (see README 'Translation Quality' section and each "
            f"affected chunk's translation_source field below)."
        )
    else:
        constraint_note = "Only DeepSeek used for content generation per assignment requirement"

    manifest = {
        "pipeline_version": PIPELINE_VERSION,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "python_version": sys.version.split()[0],
        "platform": platform.system(),
        "source_document": {
            "filename": pdf_path.name,
            "sha256": _file_sha256(pdf_path) if pdf_path.exists() else None,
            "path": str(pdf_path),
        },
        "translation": {
            "model": deepseek_model,
            "temperature": 0.2,
            "provider": "DeepSeek",
            "constraint": constraint_note,
            "manual_fallback_chapters": manual_chapters,
        },
        "output_summary": {
            "total_chunks": len(chunks),
            "chunks_by_kanda": kanda_stats,
            "output_file": str(output_dir / "chunks.jsonl"),
        },
        "chunks": chunk_provenances,
    }

    return manifest


def run(
    pdf_path: Path,
    chunks_path: Path,
    translated_path: Path,
    output_dir: Path,
    deepseek_model: str = "deepseek-chat",
) -> dict:
    chunks = [json.loads(line) for line in chunks_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    translated = json.loads(translated_path.read_text(encoding="utf-8"))

    manifest = build_manifest(pdf_path, chunks, translated, deepseek_model, output_dir)

    manifest_path = output_dir / "provenance_manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[provenance] Manifest written -> {manifest_path}")
    return manifest
