#!/usr/bin/env python3
"""
CLI entry point for the Ramayana RAG pipeline.

Examples:
    # Full pipeline (extraction + translation + chunking + QA + provenance):
    python run_pipeline.py --pdf ramayana.pdf

    # Dry-run: extraction + segmentation + cleaning only (no API calls):
    python run_pipeline.py --pdf ramayana.pdf --skip-translate

    # Smoke test: translate only the first 3 chapters:
    python run_pipeline.py --pdf ramayana.pdf --limit 3

    # Re-run after interruption (already-done chapters are skipped):
    python run_pipeline.py --pdf ramayana.pdf

    # Force redo everything from scratch:
    python run_pipeline.py --pdf ramayana.pdf --force

    # Skip preface translation (chapters only):
    python run_pipeline.py --pdf ramayana.pdf --skip-preface
"""
from __future__ import annotations

import argparse
from pathlib import Path

from config import DEEPSEEK, PATHS
from src.pipeline import run_pipeline


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Ramayana Telugu PDF → English RAG chunks pipeline",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--pdf",
        type=Path,
        default=Path("ramayana.pdf"),
        help="Path to the source PDF (default: ramayana.pdf in project root)",
    )
    parser.add_argument(
        "--skip-translate",
        action="store_true",
        help="Run extraction/segmentation/cleaning only (no API calls). "
             "Use to verify chapter segmentation before spending API budget.",
    )
    parser.add_argument(
        "--skip-preface",
        action="store_true",
        help="Skip translating the preface/front-matter (chapters only).",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Translate only the first N chapters (quick smoke test).",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Ignore all cached intermediate files and redo every stage from scratch.",
    )
    args = parser.parse_args()

    run_pipeline(
        pdf_path=args.pdf,
        paths=PATHS,
        deepseek_cfg=DEEPSEEK,
        skip_translate=args.skip_translate,
        limit=args.limit,
        force=args.force,
        skip_preface=args.skip_preface,
    )


if __name__ == "__main__":
    main()
