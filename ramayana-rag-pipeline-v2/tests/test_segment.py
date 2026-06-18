"""
Tests for segmentation, preface extraction, and transliteration modules.
"""
from __future__ import annotations

import pytest

from src.segment import SARGA_LINE_RE, ADHYAYAM_LINE_RE, KANDA_LINE_RE
from src.transliterate import normalize_transliteration
from src.preface_extract import TOC_MARKERS


# ── Sarga line detection ──────────────────────────────────────────────────────

@pytest.mark.parametrize("line,should_match", [
    ("1, 2, 3, 4, 5, 6 సర్గలు", True),
    ("7 సర్గలు", True),
    ("  12, 13 సర్గలు  ", True),
    ("1, 2 సర్గలుఏదో", False),   # extra chars after
    ("some text", False),
    ("100, 200, 300 సర్గలు", True),
])
def test_sarga_line_detection(line, should_match):
    assert bool(SARGA_LINE_RE.match(line.strip())) == should_match


# ── Adhyayam line detection ───────────────────────────────────────────────────

@pytest.mark.parametrize("line,should_match", [
    ("మూడవ అధ్యాయము", True),
    ("ఇరువది మూడవ అధ్యాయము", True),
    ("ఒకటవ అధ్యాయం", True),     # అధ్యాయం variant
    ("just some text", False),
    ("అధ్యాయము", False),         # no label before
])
def test_adhyayam_line_detection(line, should_match):
    assert bool(ADHYAYAM_LINE_RE.match(line.strip())) == should_match


# ── Kanda line detection ──────────────────────────────────────────────────────

@pytest.mark.parametrize("line,should_match", [
    ("బాల కాండము", True),
    ("అయోధ్యా కాండము", True),
    ("అరణ్య కాండము", True),
    ("కిష్కింధా కాండము", True),
    ("సుందర కాండము", True),
    ("సుందరా కాండము", True),
    ("యుద్ధ కాండము", True),
    ("యుద్థ కాండము", True),     # OCR variant
    ("1. బాల కాండము", True),    # numbered
    ("random text", False),
])
def test_kanda_line_detection(line, should_match):
    assert bool(KANDA_LINE_RE.match(line.strip())) == should_match


# ── Transliteration normalization ─────────────────────────────────────────────

@pytest.mark.parametrize("input_text,expected_substring", [
    ("Raama went to the forest", "Rama"),
    ("Seeta was abducted", "Sita"),
    ("Bharatha met his brother", "Bharata"),
    ("Hanumaan flew to Lanka", "Hanuman"),
    ("The Yagna was performed", "Yajna"),
    ("Visvamitra led the boys", "Vishvamitra"),
    ("Dasaratha was the king", "Dasharatha"),
    ("Vibheeshana surrendered", "Vibhishana"),
])
def test_transliteration_normalization(input_text, expected_substring):
    result = normalize_transliteration(input_text)
    assert expected_substring in result, f"Expected '{expected_substring}' in '{result}'"


def test_transliteration_does_not_corrupt_canonical():
    """Canonical spellings should not be changed."""
    canonical = "Rama, Sita, Lakshmana, Ravana, Hanuman, Bharata, Ayodhya, Lanka"
    result = normalize_transliteration(canonical)
    assert result == canonical


# ── Preface extraction markers ────────────────────────────────────────────────

def test_toc_markers_present():
    """TOC marker list should be non-empty and contain known Telugu terms."""
    assert len(TOC_MARKERS) > 0
    assert "విషయసూచిక" in TOC_MARKERS or "అనుక్రమణిక" in TOC_MARKERS
