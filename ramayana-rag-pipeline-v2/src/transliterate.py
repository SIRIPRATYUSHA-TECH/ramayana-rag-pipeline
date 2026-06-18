"""
Transliteration normalization for Telugu romanization.

Ensures consistent English transliteration of Telugu mythological,
Vedic, and geographical names. Applied as a post-translation pass.
Rules follow IAST-simplified conventions used in Ramayana scholarship.
"""
from __future__ import annotations

import re

# Variant -> canonical form. Longer/more-specific patterns first.
TRANSLIT_FIXES: list[tuple[str, str]] = [
    # Core character name variants
    ("Raama", "Rama"),
    ("Raam", "Rama"),
    ("Seeta", "Sita"),
    ("Seetha", "Sita"),
    ("Lakshman", "Lakshmana"),
    ("Lakshmanan", "Lakshmana"),
    ("Ravanan", "Ravana"),
    ("Hanumaan", "Hanuman"),
    ("Hanumantha", "Hanuman"),
    ("Hanumath", "Hanuman"),
    ("Bharatha", "Bharata"),
    ("Kaikayi", "Kaikeyi"),
    ("Kekaya", "Kaikeyi"),
    ("Kaikeyki", "Kaikeyi"),
    ("Shathrugna", "Shatrughna"),
    ("Shatrugna", "Shatrughna"),
    ("Satrughna", "Shatrughna"),
    ("Dasaratha", "Dasharatha"),
    ("Dhasharatha", "Dasharatha"),
    ("Vibishana", "Vibhishana"),
    ("Vibheeshana", "Vibhishana"),
    ("Vibhiishana", "Vibhishana"),
    ("Kumbakarna", "Kumbhakarna"),
    ("Kumbakarnan", "Kumbhakarna"),
    ("Sampathi", "Sampati"),
    ("Surpanakha", "Shurpanakha"),
    ("Soorpanakha", "Shurpanakha"),
    ("Jambavaan", "Jambavan"),
    ("Angadan", "Angada"),
    ("Thaara", "Tara"),
    # Sage/deity name variants
    ("Viswamitra", "Vishvamitra"),
    ("Visvamitra", "Vishvamitra"),
    ("Vishwamitra", "Vishvamitra"),
    ("Vashishtha", "Vasishtha"),
    ("Vasistha", "Vasishtha"),
    ("Agasthya", "Agastya"),
    ("Agasthyar", "Agastya"),
    ("Bharadwaja", "Bharadvaja"),
    ("Indhra", "Indra"),
    # Kanda name variants
    ("Balakaanda", "Bala Kanda"),
    ("Bala Kaanda", "Bala Kanda"),
    ("Ayodhyakaanda", "Ayodhya Kanda"),
    ("Ayodhya Kaanda", "Ayodhya Kanda"),
    ("Aranyakaanda", "Aranya Kanda"),
    ("Aranya Kaanda", "Aranya Kanda"),
    ("Kishkindhakaanda", "Kishkindha Kanda"),
    ("Kishkindha Kaanda", "Kishkindha Kanda"),
    ("Sundarakaanda", "Sundara Kanda"),
    ("Sundara Kaanda", "Sundara Kanda"),
    ("Yuddhakanda", "Yuddha Kanda"),
    ("Yuddha Kaanda", "Yuddha Kanda"),
    ("Yudhakaanda", "Yuddha Kanda"),
    # Term variants
    ("sargam", "sarga"),
    ("Sargam", "Sarga"),
    ("yagna", "yajna"),
    ("Yagna", "Yajna"),
    ("yagya", "yajna"),
    ("Yagya", "Yajna"),
    ("Ashvamedha", "Ashwamedha"),
    ("Aswamedha", "Ashwamedha"),
    ("rishi", "Rishi"),
    ("maharishi", "Maharshi"),
    ("Maharishi", "Maharshi"),
    ("vanaras", "Vanaras"),
    ("rakshasas", "Rakshasas"),
    # Place name variants
    ("Ayodhyaa", "Ayodhya"),
    ("Mithilaa", "Mithila"),
    ("Kishkindaa", "Kishkindha"),
    ("Panchavathi", "Panchavati"),
]

_COMPILED: list[tuple[re.Pattern, str]] = [
    (re.compile(r"\b" + re.escape(old) + r"\b"), new)
    for old, new in TRANSLIT_FIXES
]


def normalize_transliteration(text: str) -> str:
    for pattern, replacement in _COMPILED:
        text = pattern.sub(replacement, text)
    return text


def normalize_chunk(chunk: dict) -> dict:
    for field in ("text", "title", "summary"):
        if field in chunk and isinstance(chunk[field], str):
            chunk[field] = normalize_transliteration(chunk[field])
    return chunk
