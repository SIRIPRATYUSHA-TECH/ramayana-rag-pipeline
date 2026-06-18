"""
Central configuration for the pipeline. All values loaded from environment
variables (via a local .env file, never committed) so no secrets ever live
in source code.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent
load_dotenv(PROJECT_ROOT / ".env")


def _get_float(name: str, default: float) -> float:
    val = os.getenv(name)
    return float(val) if val else default


def _get_int(name: str, default: int) -> int:
    val = os.getenv(name)
    return int(val) if val else default


@dataclass(frozen=True)
class DeepSeekConfig:
    api_key: str
    base_url: str
    model: str
    temperature: float
    max_tokens: int
    request_delay_seconds: float
    max_retries: int


@dataclass(frozen=True)
class PathsConfig:
    project_root: Path
    data_dir: Path
    raw_dir: Path
    interim_dir: Path
    output_dir: Path

    full_text_json: Path
    segments_json: Path
    cleaned_json: Path
    translated_json: Path
    chunks_jsonl: Path
    chunks_preview_md: Path


def load_deepseek_config() -> DeepSeekConfig:
    api_key = os.getenv("DEEPSEEK_API_KEY", "").strip()
    return DeepSeekConfig(
        api_key=api_key,
        base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip("/"),
        model=os.getenv("DEEPSEEK_MODEL", "deepseek-chat"),
        temperature=_get_float("DEEPSEEK_TEMPERATURE", 0.2),
        max_tokens=_get_int("DEEPSEEK_MAX_TOKENS", 2000),
        request_delay_seconds=_get_float("DEEPSEEK_REQUEST_DELAY_SECONDS", 1.0),
        max_retries=_get_int("DEEPSEEK_MAX_RETRIES", 4),
    )


def load_paths_config() -> PathsConfig:
    data_dir = PROJECT_ROOT / "data"
    raw_dir = data_dir / "raw"
    interim_dir = data_dir / "interim"
    output_dir = data_dir / "output"
    for d in (raw_dir, interim_dir, output_dir):
        d.mkdir(parents=True, exist_ok=True)

    return PathsConfig(
        project_root=PROJECT_ROOT,
        data_dir=data_dir,
        raw_dir=raw_dir,
        interim_dir=interim_dir,
        output_dir=output_dir,
        full_text_json=raw_dir / "full_text.json",
        segments_json=interim_dir / "segments.json",
        cleaned_json=interim_dir / "cleaned.json",
        translated_json=interim_dir / "translated.json",
        chunks_jsonl=output_dir / "chunks.jsonl",
        chunks_preview_md=output_dir / "chunks_preview.md",
    )


DEEPSEEK = load_deepseek_config()
PATHS = load_paths_config()
