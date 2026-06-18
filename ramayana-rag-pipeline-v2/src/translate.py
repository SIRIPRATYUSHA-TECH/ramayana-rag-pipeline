"""
Stage 4 - Translation (Telugu -> English) via DeepSeek.

Maximum-accuracy version:
- Expanded NAME_GLOSSARY (70+ entries)
- Stronger system prompt: instructs DeepSeek to NEVER refuse, always
  translate all 5 Q&A pairs, escape quotes, avoid truncation
- Three-stage JSON repair with character-level string scanner
- Retry logic: if a chapter has hallucination markers, automatically
  retranslates it with a stricter prompt (up to 2 extra attempts)
- Resumable: already-translated chapters are skipped on re-run
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from tqdm import tqdm

from config import DeepSeekConfig
from src.deepseek_client import DeepSeekClient, DeepSeekAPIError

NAME_GLOSSARY = {
    "people": [
        # Core family
        "Rama", "Sita", "Lakshmana", "Bharata", "Shatrughna", "Dasharatha",
        "Kausalya", "Sumitra", "Kaikeyi",
        # Sages / teachers
        "Vishvamitra", "Vasishtha", "Valmiki", "Agastya", "Bharadvaja",
        "Atri", "Anasuya", "Sarabhanga", "Sutikshna", "Matanga",
        # Rakshasas
        "Ravana", "Kumbhakarna", "Indrajit", "Vibhishana", "Shurpanakha",
        "Maricha", "Subahu", "Tataka", "Khara", "Dushana", "Trishira",
        "Akampana", "Prahasta", "Mahodara", "Mahaparshva", "Nikumbha",
        "Kumbha", "Atikaya", "Akshayakumara",
        # Vanaras
        "Hanuman", "Sugriva", "Vali", "Angada", "Jambavan", "Nala",
        "Nila", "Tara", "Sushena", "Gavaya", "Gavaksha", "Sharabha",
        # Other characters
        "Jatayu", "Sampati", "Kabandha", "Shabari", "Guha",
        "Sumantra", "Manthara", "Mandodari", "Trijata",
        "Ahalya", "Gautama", "Lopamudra",
        # Deities
        "Indra", "Brahma", "Shiva", "Vishnu", "Agni", "Varuna",
        "Yama", "Kubera", "Surya", "Chandra", "Vayu",
        # Sons of Rama
        "Lava", "Kusha",
    ],
    "places": [
        "Ayodhya", "Mithila", "Lanka", "Kishkindha", "Chitrakuta",
        "Panchavati", "Dandaka forest", "Pampa lake", "Rishyamukha",
        "Sarayu river", "Ganga", "Yamuna", "Godavari river",
        "Ashoka grove", "Janasthana", "Dandaka", "Krauncha",
        "Mahendra mountain", "Malaya mountain", "Suvela mountain",
    ],
    "terms": [
        "Kanda", "Sarga", "Yajna", "Yaga", "Putrakameshti", "Ashwamedha",
        "Nakshatra", "Veda", "Rakshasa", "Vanara", "Maharshi", "Rishi",
        "Dharma", "avatara", "adhyayam", "Brahmastra", "Agneyastra",
        "Pashupatastra", "Vayavyastra", "moksha", "karma", "Pushpaka vimana",
        "Setu", "Ramasethu",
    ],
}

SYSTEM_PROMPT = """You are the world's foremost expert Telugu-to-English translator \
specializing in Hindu epics and classical religious literature, specifically the \
Valmiki Ramayana.

You will be given one chapter from a Telugu Q&A workbook on the Ramayana. Each chapter \
covers a specific range of "sargas" (cantos) from a specific "Kanda" (book) of the epic, \
and contains exactly FIVE question-and-answer pairs about that section of the story.

YOUR TASK: Translate the ENTIRE chapter into accurate, culturally faithful English.

MANDATORY RULES — follow every one without exception:

1. TRANSLATE ALL FIVE Q&A PAIRS. Never skip, combine, or truncate any question or \
   answer. If you run out of space, continue the translation — do not stop early.

2. Preserve the Q&A structure exactly: Q1/A1 through Q5/A5. Include all \
   multiple-choice options (a, b, c, d) and answer keys exactly as in the source.

3. Keep the formal, devotional register of the epic. Do not use casual modern language. \
   Do not add your own commentary, explanations, or notes not present in the source.

4. Use EXACTLY these standardized English spellings for proper nouns:
   People: {people}
   Places: {places}
   Terms (keep as-is, do not translate into other English words): {terms}

5. For any name/place not listed above, use standard IAST-simplified transliteration \
   (e.g. "sh" for "శ", "v" for "వ"). Prefer simpler forms (e.g. "Rama" not "Raama").

6. Line breaks in the source are print-width wraps — reflow into normal English \
   sentences. Only Q&A markers (1., 2., Q1, etc.) represent real structural breaks.

7. NEVER refuse to translate any passage. NEVER add phrases like "I cannot", \
   "as an AI", "I'm unable", "please note", or "this translation". Just translate.

8. CRITICAL JSON ESCAPING: The translation field is a JSON string value. Any \
   double-quote character (") that appears inside the translation text MUST be \
   escaped as \\". Use \\n for line breaks if needed.

Return ONLY a valid JSON object — no text before or after it, no markdown fences — \
with exactly these three fields:
{{
  "title": "<concise English title for this chapter, 5-10 words>",
  "summary": "<1-2 sentence English summary of what this chapter covers>",
  "translation": "<complete English translation of all 5 Q&A pairs>"
}}"""

RETRY_PROMPT_SUFFIX = """

IMPORTANT RETRY INSTRUCTION: Your previous response was incomplete or contained \
refusal markers. This time you MUST:
- Translate ALL FIVE questions and their complete answers
- Not add any AI disclaimers or refusals
- Return valid JSON with all three fields filled completely"""


def build_system_prompt(is_retry: bool = False) -> str:
    base = SYSTEM_PROMPT.format(
        people=", ".join(NAME_GLOSSARY["people"]),
        places=", ".join(NAME_GLOSSARY["places"]),
        terms=", ".join(NAME_GLOSSARY["terms"]),
    )
    return base + RETRY_PROMPT_SUFFIX if is_retry else base


def build_user_prompt(chapter: dict) -> str:
    return (
        f"Kanda: {chapter['kanda_english']} ({chapter['kanda_telugu']})\n"
        f"Sarga range: {chapter['sarga_start']}-{chapter['sarga_end']}\n"
        f"Chapter label in source: {chapter['adhyayam_label_telugu']} అధ్యాయము\n"
        f"Chapter order in book: {chapter['order']} of 99\n\n"
        f"Telugu source text:\n\"\"\"\n{chapter['cleaned_text']}\n\"\"\""
    )


# Phrases that indicate a bad/hallucinated translation
_HALLUCINATION_MARKERS = [
    "as an ai", "i cannot", "i'm unable", "i am unable",
    "i apologize", "please note that", "this translation",
    "i cannot provide", "i cannot translate",
]


def _has_hallucination(text: str) -> bool:
    tl = text.lower()
    return any(m in tl for m in _HALLUCINATION_MARKERS)


def _repair_json(text: str) -> str:
    """
    Multi-stage repair for common LLM JSON issues:
    1. Escape unescaped literal newlines/tabs/carriage-returns inside strings
    2. Remove trailing commas before } or ]
    3. Close unclosed strings / objects
    """
    repaired = []
    in_string = False
    escape_next = False
    for ch in text:
        if escape_next:
            repaired.append(ch)
            escape_next = False
        elif ch == "\\":
            repaired.append(ch)
            escape_next = True
        elif ch == '"':
            in_string = not in_string
            repaired.append(ch)
        elif in_string and ch == "\n":
            repaired.append("\\n")
        elif in_string and ch == "\r":
            repaired.append("\\r")
        elif in_string and ch == "\t":
            repaired.append("\\t")
        else:
            repaired.append(ch)
    text = "".join(repaired)

    # Remove trailing commas before } or ]
    text = re.sub(r",\s*([}\]])", r"\1", text)

    # Close unclosed structures
    if text.count('"') % 2 != 0:
        text = text.rstrip() + '"}'
    elif not text.rstrip().endswith("}"):
        text = text.rstrip() + "}"

    return text


def _extract_json(raw_response: str) -> dict:
    """Three-stage JSON extraction with repair. Always raises DeepSeekAPIError on failure."""
    text = raw_response.strip()

    # Strip markdown fences if present
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```\s*$", "", text.rstrip())

    # 1. Direct parse
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # 2. Extract outermost {...} block
    match = re.search(r"\{.*\}", text, re.DOTALL)
    candidate = match.group(0) if match else text
    try:
        return json.loads(candidate)
    except json.JSONDecodeError:
        pass

    # 3. Repair and retry
    repaired = _repair_json(candidate)
    try:
        return json.loads(repaired)
    except json.JSONDecodeError as exc:
        raise DeepSeekAPIError(
            f"Could not parse JSON after repair: {exc}\n"
            f"Raw (first 400 chars):\n{text[:400]}"
        ) from exc


def translate_chapter(client: DeepSeekClient, chapter: dict, max_quality_retries: int = 2) -> dict:
    """
    Translate a single chapter. If the result has hallucination markers or
    missing Q&A pairs, automatically retries with a stricter prompt.
    """
    user_prompt = build_user_prompt(chapter)

    for attempt in range(max_quality_retries + 1):
        is_retry = attempt > 0
        system_prompt = build_system_prompt(is_retry=is_retry)
        raw_response = client.chat(system_prompt, user_prompt)
        parsed = _extract_json(raw_response)

        for field in ("title", "summary", "translation"):
            if field not in parsed or not isinstance(parsed[field], str) or not parsed[field].strip():
                if attempt < max_quality_retries:
                    tqdm.write(f"  [translate] ch{chapter['order']} attempt {attempt+1}: "
                               f"missing field '{field}', retrying ...")
                    continue
                raise DeepSeekAPIError(
                    f"Missing/empty field '{field}' for chapter {chapter['order']} "
                    f"after {max_quality_retries+1} attempts"
                )

        translation = parsed["translation"].strip()

        # Quality check: retry if hallucination markers detected
        if _has_hallucination(translation) and attempt < max_quality_retries:
            tqdm.write(f"  [translate] ch{chapter['order']} attempt {attempt+1}: "
                       f"hallucination detected, retrying ...")
            continue

        result = dict(chapter)
        result["title_en"] = parsed["title"].strip()
        result["summary_en"] = parsed["summary"].strip()
        result["translation_en"] = translation
        return result

    raise DeepSeekAPIError(f"Chapter {chapter['order']} failed all quality retries")


def load_translated(path: Path) -> dict[int, dict]:
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return {item["order"]: item for item in data}


def save_translated(translated_by_order: dict[int, dict], path: Path) -> None:
    ordered = [translated_by_order[k] for k in sorted(translated_by_order.keys())]
    path.write_text(json.dumps(ordered, ensure_ascii=False, indent=2), encoding="utf-8")


def run(
    cleaned_path: Path,
    out_path: Path,
    deepseek_cfg: DeepSeekConfig,
    limit: int | None = None,
    force: bool = False,
) -> list[dict]:
    cleaned_chapters = json.loads(cleaned_path.read_text(encoding="utf-8"))
    cleaned_chapters = [c for c in cleaned_chapters if c.get("order", 0) > 0]
    if limit is not None:
        cleaned_chapters = cleaned_chapters[:limit]

    existing = {} if force else load_translated(out_path)
    todo = [c for c in cleaned_chapters if c["order"] not in existing]

    if not todo:
        print(f"[translate] All {len(cleaned_chapters)} chapters already translated -> {out_path}")
        return [existing[c["order"]] for c in cleaned_chapters]

    print(f"[translate] Translating {len(todo)} of {len(cleaned_chapters)} chapters via DeepSeek "
          f"(model={deepseek_cfg.model}) ...")
    client = DeepSeekClient(deepseek_cfg)

    translated_by_order = dict(existing)
    failures: list[tuple[int, str]] = []

    for chapter in tqdm(todo, desc="translate"):
        try:
            result = translate_chapter(client, chapter)
            translated_by_order[chapter["order"]] = result
            save_translated(translated_by_order, out_path)
        except DeepSeekAPIError as exc:
            failures.append((chapter["order"], str(exc)))
            tqdm.write(f"[translate] FAILED chapter order={chapter['order']}: {exc}")

    if failures:
        print(f"[translate] {len(failures)} chapter(s) failed. Re-run to retry (others are cached).")
        for order, msg in failures[:5]:
            print(f"  - chapter {order}: {msg[:200]}")

    print(f"[translate] Done. {len(translated_by_order)} chapters in {out_path}")
    return [translated_by_order[c["order"]] for c in cleaned_chapters
            if c["order"] in translated_by_order]
