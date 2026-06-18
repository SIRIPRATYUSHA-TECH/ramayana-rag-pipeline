"""
Stage 5 - Chunk building.

Turns each translated chapter into one RAG-ready chunk: a self-contained
passage (the chapter's translated Q&A block) plus rich metadata that is
useful for retrieval, filtering, citation, and downstream evaluation.

Chunking strategy: one chunk per adhyayam (chapter).
  - Each chapter is already self-contained (fixed sarga range + 5 Q&A pairs).
  - Chapters run ~300-700 English words — well within embedding context limits.
  - The preface (order=0) becomes a special "preface" chunk for completeness.
  - Transliteration normalization is applied as a final post-processing pass
    to ensure consistent English spellings across all chunks.

Output:
  - data/output/chunks.jsonl         — one JSON object per line (primary output)
  - data/output/chunks_preview.md    — human-readable Markdown preview
  - data/output/chunks_by_kanda/     — per-Kanda JSONL files for easy subsetting
"""
from __future__ import annotations

import json
from pathlib import Path

from src.transliterate import normalize_chunk

KANDA_ORDER = {
    "Preface": 0,
    "Bala Kanda": 1,
    "Ayodhya Kanda": 2,
    "Aranya Kanda": 3,
    "Kishkindha Kanda": 4,
    "Sundara Kanda": 5,
    "Yuddha Kanda": 6,
}


def _slugify_kanda(kanda_english: str) -> str:
    return kanda_english.split()[0].lower()


def build_chunk(chapter: dict, source_document_name: str) -> dict:
    is_preface = chapter.get("order", 0) == 0
    kanda_idx = KANDA_ORDER.get(chapter["kanda_english"], 0)

    if is_preface:
        chunk_id = "kanda00_preface_front_matter"
    else:
        chunk_id = (
            f"kanda{kanda_idx:02d}_{_slugify_kanda(chapter['kanda_english'])}"
            f"_ch{chapter['order']:03d}"
            f"_sarga{chapter['sarga_start']:03d}-{chapter['sarga_end']:03d}"
        )

    translation = chapter.get("translation_en", "")
    title = chapter.get("title_en", chapter.get("kanda_english", ""))
    summary = chapter.get("summary_en", "")

    if is_preface:
        text = f"{title}\n\n{translation}" if translation else chapter.get("raw_text", "")
    else:
        text = (
            f"{title}\n\n"
            f"({chapter['kanda_english']}, Sargas {chapter['sarga_start']}-{chapter['sarga_end']})\n\n"
            f"{translation}"
        )

    chunk = {
        "chunk_id": chunk_id,
        "chunk_type": "preface" if is_preface else "chapter",
        "kanda": chapter["kanda_english"],
        "kanda_telugu": chapter["kanda_telugu"],
        "kanda_index": kanda_idx,
        "chapter_number": chapter["order"],
        "chapter_label_telugu": (
            f"{chapter['adhyayam_label_telugu']} అధ్యాయము"
            if not is_preface else chapter.get("adhyayam_label_telugu", "ముందుమాట")
        ),
        "sarga_range": (
            [chapter["sarga_start"], chapter["sarga_end"]]
            if not is_preface else None
        ),
        "title": title,
        "summary": summary,
        "source_pages": [chapter.get("start_page", 1), chapter.get("end_page", 1)],
        "language": "en",
        "text": text,
        "word_count": len(text.split()),
        "source_document": source_document_name,
        # Provenance fields
        "author_info": chapter.get("author_info", ""),
        "has_toc": chapter.get("has_toc", False) if is_preface else None,
    }

    # Remove None-valued fields to keep JSONL clean
    chunk = {k: v for k, v in chunk.items() if v is not None}

    # Apply transliteration normalization
    chunk = normalize_chunk(chunk)
    return chunk


def build_chunks(translated_chapters: list[dict], source_document_name: str) -> list[dict]:
    chapters_sorted = sorted(translated_chapters, key=lambda c: c["order"])
    return [build_chunk(c, source_document_name) for c in chapters_sorted]


def save_chunks_jsonl(chunks: list[dict], out_path: Path) -> None:
    with out_path.open("w", encoding="utf-8") as f:
        for chunk in chunks:
            f.write(json.dumps(chunk, ensure_ascii=False) + "\n")


def save_chunks_by_kanda(chunks: list[dict], output_dir: Path) -> None:
    """Write per-Kanda JSONL files for easy subsetting."""
    kanda_dir = output_dir / "chunks_by_kanda"
    kanda_dir.mkdir(parents=True, exist_ok=True)
    kanda_chunks: dict[str, list[dict]] = {}
    for chunk in chunks:
        kanda = chunk.get("kanda", "unknown")
        kanda_chunks.setdefault(kanda, []).append(chunk)
    for kanda, kchunks in kanda_chunks.items():
        slug = kanda.replace(" ", "_").lower()
        path = kanda_dir / f"{slug}.jsonl"
        with path.open("w", encoding="utf-8") as f:
            for chunk in kchunks:
                f.write(json.dumps(chunk, ensure_ascii=False) + "\n")
    print(f"[chunk] Per-Kanda files written -> {kanda_dir}/")


def save_chunks_preview_md(chunks: list[dict], out_path: Path) -> None:
    lines = [
        "# Ramayana RAG Chunks — Preview\n",
        f"**Total chunks:** {len(chunks)}  \n",
        f"**Coverage:** Preface + all 6 Kandas (Bala, Ayodhya, Aranya, Kishkindha, Sundara, Yuddha)  \n",
        f"**Source:** Valmiki Ramayana Q&A workbook (Telugu)  \n\n",
    ]
    current_kanda = None
    for chunk in chunks:
        if chunk["kanda"] != current_kanda:
            current_kanda = chunk["kanda"]
            kanda_count = sum(1 for c in chunks if c["kanda"] == current_kanda)
            lines.append(f"\n## {current_kanda} ({kanda_count} chunk{'s' if kanda_count != 1 else ''})\n")
        lines.append(f"### `{chunk['chunk_id']}`")
        lines.append(f"**{chunk['title']}**  ")
        sarga_range = chunk.get("sarga_range")
        if sarga_range:
            lines.append(
                f"Sargas {sarga_range[0]}-{sarga_range[1]} | "
                f"Pages {chunk['source_pages'][0]}-{chunk['source_pages'][1]} | "
                f"{chunk['word_count']} words  \n"
            )
        else:
            lines.append(f"Pages {chunk['source_pages'][0]}-{chunk['source_pages'][1]} | {chunk['word_count']} words  \n")
        if chunk.get("summary"):
            lines.append(f"_{chunk['summary']}_\n")
        lines.append("<details><summary>View text</summary>\n\n```")
        lines.append(chunk["text"][:600] + ("..." if len(chunk["text"]) > 600 else ""))
        lines.append("```\n</details>\n")
    out_path.write_text("\n".join(lines), encoding="utf-8")


def run(
    translated_path: Path,
    chunks_jsonl_path: Path,
    chunks_preview_path: Path,
    source_document_name: str = "ramayana.pdf",
) -> list[dict]:
    translated_chapters = json.loads(translated_path.read_text(encoding="utf-8"))
    print(f"[chunk] Building chunks for {len(translated_chapters)} segments ...")
    chunks = build_chunks(translated_chapters, source_document_name)
    save_chunks_jsonl(chunks, chunks_jsonl_path)
    save_chunks_preview_md(chunks, chunks_preview_path)
    save_chunks_by_kanda(chunks, chunks_jsonl_path.parent)
    print(f"[chunk] Wrote {len(chunks)} chunks -> {chunks_jsonl_path}")
    print(f"[chunk] Wrote human-readable preview -> {chunks_preview_path}")
    return chunks
