"""
Orchestrates the full 8-stage pipeline:
  1. PDF extraction
  2. Segmentation (chapters + preface)
  3. Cleaning / normalization
  4a. Preface translation (DeepSeek)
  4b. Chapter translation (DeepSeek)
  5. Chunk building (+ transliteration normalization + per-Kanda files)
  6. QA validation (structure / spelling / hallucination checks)
  7. Provenance manifest
  8. Retrieval quality evaluation

Each stage caches its output; re-running after a partial failure only
redoes missing work.
"""
from __future__ import annotations

from pathlib import Path

from config import DeepSeekConfig, PathsConfig
from src import chunk_builder, clean, pdf_extract, segment, translate
from src import translate_preface as translate_preface_mod
from src import qa_validator, provenance, retrieval_eval


def run_pipeline(
    pdf_path: Path,
    paths: PathsConfig,
    deepseek_cfg: DeepSeekConfig,
    skip_translate: bool = False,
    limit: int | None = None,
    force: bool = False,
    skip_preface: bool = False,
) -> None:
    # Stage 1
    pdf_extract.run(pdf_path, paths.full_text_json, force=force)

    # Stage 2
    segment.run(paths.full_text_json, paths.segments_json, force=force)

    # Stage 3
    clean.run(paths.segments_json, paths.cleaned_json, force=force)

    if skip_translate:
        print(
            "[pipeline] --skip-translate set: stopping after cleaning.\n"
            "Inspect data/interim/cleaned.json to verify segmentation."
        )
        return

    # Stage 4a: preface
    if not skip_preface:
        try:
            preface_translated = translate_preface_mod.run(
                paths.segments_json,
                paths.translated_json,
                deepseek_cfg,
                force=force,
            )
            if preface_translated is not None:
                existing = translate.load_translated(paths.translated_json)
                existing[0] = preface_translated
                translate.save_translated(existing, paths.translated_json)
        except Exception as exc:
            print(f"[pipeline] Preface translation failed (non-fatal): {exc}")

    # Stage 4b: chapters
    translate.run(
        paths.cleaned_json,
        paths.translated_json,
        deepseek_cfg,
        limit=limit,
        force=force,
    )

    # Stage 5: chunk building
    chunks = chunk_builder.run(
        paths.translated_json,
        paths.chunks_jsonl,
        paths.chunks_preview_md,
        source_document_name=pdf_path.name,
    )

    # Stage 6: QA validation
    try:
        qa_validator.run_qa(paths.translated_json, paths.output_dir / "qa_report.json")
    except Exception as exc:
        print(f"[pipeline] QA validation failed (non-fatal): {exc}")

    # Stage 7: provenance manifest
    try:
        provenance.run(
            pdf_path=pdf_path,
            chunks_path=paths.chunks_jsonl,
            translated_path=paths.translated_json,
            output_dir=paths.output_dir,
            deepseek_model=deepseek_cfg.model,
        )
    except Exception as exc:
        print(f"[pipeline] Provenance manifest failed (non-fatal): {exc}")

    # Stage 8: retrieval quality evaluation
    try:
        retrieval_eval.run(
            chunks_path=paths.chunks_jsonl,
            report_path=paths.output_dir / "retrieval_eval_report.json",
        )
    except Exception as exc:
        print(f"[pipeline] Retrieval eval failed (non-fatal): {exc}")

    print(f"\n[pipeline] ✓ Complete. {len(chunks)} chunks in {paths.output_dir}/")
    print(f"  chunks.jsonl             ← primary RAG input")
    print(f"  chunks_by_kanda/         ← per-Kanda JSONL files")
    print(f"  chunks_preview.md        ← human-readable preview")
    print(f"  qa_report.json           ← translation QA (pass/fail per chapter)")
    print(f"  retrieval_eval_report.json ← retrieval quality scores")
    print(f"  provenance_manifest.json ← full pipeline lineage")
