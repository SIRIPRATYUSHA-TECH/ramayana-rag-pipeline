"""Tests for retrieval_eval and qa_validator modules."""
from __future__ import annotations

from src.retrieval_eval import (
    _bigrams, _content_word_ratio, _keyword_overlap,
    _kanda_coherence, evaluate_chunks,
)
from src.qa_validator import validate_chapter, EXPECTED_QA_COUNT


# ── retrieval_eval helpers ────────────────────────────────────────────────────

def test_bigrams_basic():
    bg = _bigrams("rama went to forest")
    assert ("rama", "went") in bg
    assert ("went", "to") in bg


def test_content_word_ratio_high():
    text = "Rama defeated Ravana in a mighty battle at Lanka"
    ratio = _content_word_ratio(text)
    assert ratio > 0.5


def test_content_word_ratio_stop_words_only():
    text = "the a and or but in on at to for of with by"
    ratio = _content_word_ratio(text)
    assert ratio < 0.1


def test_keyword_overlap_full():
    summary = "Rama and Sita journey through the Dandaka forest"
    text = "Rama and Sita traveled through the Dandaka forest on their exile"
    score = _keyword_overlap(summary, text)
    assert score > 0.8


def test_keyword_overlap_empty_summary():
    score = _keyword_overlap("", "some text here")
    assert score == 1.0


def test_kanda_coherence_bala():
    chunk = {
        "kanda": "Bala Kanda",
        "text": "Vishvamitra arrived at Ayodhya and requested Dasharatha to send young Rama to kill Tataka.",
    }
    score = _kanda_coherence(chunk)
    assert score > 0.25


def test_kanda_coherence_unknown_kanda():
    chunk = {"kanda": "Unknown Kanda", "text": "some text"}
    assert _kanda_coherence(chunk) == 1.0


def test_evaluate_chunks_good_chunk():
    chunks = [{
        "chunk_id": "kanda01_bala_ch001_sarga001-006",
        "chunk_type": "chapter",
        "kanda": "Bala Kanda",
        "kanda_index": 1,
        "chapter_number": 1,
        "sarga_range": [1, 6],
        "title": "Birth of Rama and Vishvamitra's Request",
        "summary": "Vishvamitra arrives and requests Rama to protect the yajna from Tataka and rakshasas.",
        "text": (
            "Q1. Who was Vishvamitra? Vishvamitra was a great Maharshi who visited Ayodhya.\n"
            "Q2. Why did Vishvamitra come to Ayodhya? To request Rama to protect his yajna.\n"
            "Q3. Who was Tataka? A powerful Rakshasa who terrorized the forest.\n"
            "Q4. What did Dasharatha think about sending Rama? He was initially reluctant.\n"
            "Q5. What was the outcome? Vasishtha persuaded Dasharatha and Rama left with Vishvamitra."
        ),
        "source_pages": [1, 4],
        "word_count": 80,
        "source_document": "ramayana.pdf",
    }]
    results = evaluate_chunks(chunks)
    assert len(results) == 1
    assert results[0].overall_score > 0.3


def test_evaluate_chunks_missing_fields():
    chunks = [{"chunk_id": "x", "text": "short", "kanda": "Bala Kanda"}]
    results = evaluate_chunks(chunks)
    assert len(results[0].missing_fields) > 0


# ── qa_validator ──────────────────────────────────────────────────────────────

def test_qa_validator_passes_good_chapter():
    chapter = {
        "order": 1,
        "kanda_english": "Bala Kanda",
        "title_en": "Rama's Early Years",
        "summary_en": "Covers sargas 1-6 of Bala Kanda.",
        "translation_en": (
            "Q1. What is the name of Rama's father? Rama's father was King Dasharatha.\n"
            "Q2. Where was Rama born? Rama was born in Ayodhya.\n"
            "Q3. Who was Vishvamitra? Vishvamitra was a great sage.\n"
            "Q4. What did Vishvamitra want? He wanted Rama to protect his yajna.\n"
            "Q5. Who accompanied Rama? Lakshmana accompanied Rama."
        ),
    }
    result = validate_chapter(chapter)
    assert result.qa_count_detected >= EXPECTED_QA_COUNT


def test_qa_validator_flags_short():
    chapter = {
        "order": 2,
        "kanda_english": "Bala Kanda",
        "title_en": "X",
        "summary_en": "Y",
        "translation_en": "Very short.",
    }
    result = validate_chapter(chapter)
    assert not result.passed
    assert any("short" in f.lower() for f in result.flags)


def test_qa_validator_flags_hallucination():
    chapter = {
        "order": 3,
        "kanda_english": "Bala Kanda",
        "title_en": "X",
        "summary_en": "Y",
        "translation_en": "As an AI language model, I cannot provide this translation. " * 20,
    }
    result = validate_chapter(chapter)
    assert any("hallucination" in f.lower() or "as an ai" in f.lower() for f in result.flags)
