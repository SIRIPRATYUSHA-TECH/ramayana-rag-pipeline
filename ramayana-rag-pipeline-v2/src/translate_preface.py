"""
Translates the preface/front-matter segment using DeepSeek.

Kept separate from translate.py because the preface has a different
structure (prose/TOC rather than Q&A) and benefits from a different prompt.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from config import DeepSeekConfig
from src.deepseek_client import DeepSeekClient, DeepSeekAPIError

PREFACE_SYSTEM_PROMPT = """You are an expert Telugu-to-English translator specializing in
Hindu epics and classical religious literature, specifically the Valmiki Ramayana.

You will be given the front-matter / preface of a Telugu Q&A workbook on the Ramayana.
This section may include a title page, author's note, table of contents, or introductory
remarks. Translate the entire passage faithfully into clear, grammatically correct English.

Rules:
1. Preserve all structural elements: titles, section headings, numbered lists, TOC entries.
2. Maintain the formal, devotional register. Do not modernize or paraphrase.
3. Use standard English transliteration for Telugu names (e.g., Rama, Sita, Ravana).
4. Do not add commentary or content not in the source.
5. If a TOC entry references a chapter title, translate it; keep the page number as-is.

Return ONLY a JSON object (no markdown fences) with these fields:
{
  "title": "<the main document title in English>",
  "summary": "<1-2 sentence summary of what the front matter contains>",
  "translation": "<full faithful English translation of the front-matter text>"
}
"""


def translate_preface(client: DeepSeekClient, preface: dict) -> dict:
    raw_text = preface.get("raw_text", "").strip()
    if not raw_text:
        return preface

    user_prompt = f"Telugu front-matter text:\n\"\"\"\n{raw_text}\n\"\"\""
    raw_response = client.chat(PREFACE_SYSTEM_PROMPT, user_prompt)

    # Strip markdown fences if present
    text = raw_response.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)

    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if match:
            parsed = json.loads(match.group(0))
        else:
            raise DeepSeekAPIError(f"Could not parse preface translation JSON: {text[:500]}")

    result = dict(preface)
    result["title_en"] = parsed.get("title", "Preface").strip()
    result["summary_en"] = parsed.get("summary", "").strip()
    result["translation_en"] = parsed.get("translation", "").strip()
    return result


def run(
    segments_path: Path,
    out_path: Path,
    deepseek_cfg: DeepSeekConfig,
    force: bool = False,
) -> dict | None:
    data = json.loads(segments_path.read_text(encoding="utf-8"))

    # Find the preface segment (order=0)
    preface_seg = next((s for s in data if s.get("order") == 0), None)
    if preface_seg is None:
        print("[translate_preface] No preface segment found — skipping.")
        return None

    cache_path = out_path.parent / "preface_translated.json"

    if cache_path.exists() and not force:
        print(f"[translate_preface] Using cached preface translation at {cache_path}")
        return json.loads(cache_path.read_text(encoding="utf-8"))

    print("[translate_preface] Translating preface via DeepSeek ...")
    client = DeepSeekClient(deepseek_cfg)
    translated = translate_preface(client, preface_seg)
    cache_path.write_text(json.dumps(translated, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[translate_preface] Preface translated -> {cache_path}")
    return translated
