"""
Readability Analysis Service.

Computes readability metrics for contract text:
- Flesch-Kincaid Grade Level & Reading Ease
- Gunning Fog Index
- Coleman-Liau Index
- Average sentence length & syllable density
- Legal jargon density
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Dict

from backend.utils.logger import get_logger

logger = get_logger(__name__)

# ── Try textstat for convenience, fallback to manual calculation ───
_HAS_TEXTSTAT = False
try:
    import textstat

    _HAS_TEXTSTAT = True
except ImportError:
    logger.info("textstat not installed — using built-in readability formulas")

# Legal jargon list for density calculation
LEGAL_JARGON = {
    "herein", "hereinafter", "hereby", "thereof", "therein", "thereto",
    "whereas", "notwithstanding", "aforementioned", "hereunder", "forthwith",
    "heretofore", "indemnify", "indemnification", "arbitration", "jurisdiction",
    "covenant", "waiver", "severability", "liquidated", "fiduciary",
    "encumbrance", "subordination", "subrogation", "lien", "escrow",
    "irrevocable", "perpetuity", "enjoin", "injunctive", "prima facie",
    "pro rata", "bona fide", "mutatis mutandis", "inter alia", "pari passu",
    "vis-a-vis", "ab initio", "ipso facto",
}


@dataclass
class ReadabilityResult:
    flesch_reading_ease: float = 0.0
    flesch_kincaid_grade: float = 0.0
    gunning_fog_index: float = 0.0
    coleman_liau_index: float = 0.0
    avg_sentence_length: float = 0.0
    avg_word_length: float = 0.0
    avg_syllables_per_word: float = 0.0
    sentence_count: int = 0
    word_count: int = 0
    complex_word_count: int = 0
    complex_word_percentage: float = 0.0
    legal_jargon_count: int = 0
    legal_jargon_density: float = 0.0
    grade_label: str = ""
    recommendation: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "flesch_reading_ease": round(self.flesch_reading_ease, 1),
            "flesch_kincaid_grade": round(self.flesch_kincaid_grade, 1),
            "gunning_fog_index": round(self.gunning_fog_index, 1),
            "coleman_liau_index": round(self.coleman_liau_index, 1),
            "avg_sentence_length": round(self.avg_sentence_length, 1),
            "avg_word_length": round(self.avg_word_length, 1),
            "avg_syllables_per_word": round(self.avg_syllables_per_word, 2),
            "sentence_count": self.sentence_count,
            "word_count": self.word_count,
            "complex_word_count": self.complex_word_count,
            "complex_word_percentage": round(self.complex_word_percentage, 1),
            "legal_jargon_count": self.legal_jargon_count,
            "legal_jargon_density": round(self.legal_jargon_density, 4),
            "grade_label": self.grade_label,
            "recommendation": self.recommendation,
        }


def analyze_readability(text: str) -> ReadabilityResult:
    """Compute readability metrics for the given text."""
    result = ReadabilityResult()

    if not text or not text.strip():
        return result

    if _HAS_TEXTSTAT:
        return _textstat_analysis(text)

    return _manual_analysis(text)


def _textstat_analysis(text: str) -> ReadabilityResult:
    """Use textstat library for readability computation."""
    result = ReadabilityResult()

    try:
        result.flesch_reading_ease = textstat.flesch_reading_ease(text)
        result.flesch_kincaid_grade = textstat.flesch_kincaid_grade(text)
        result.gunning_fog_index = textstat.gunning_fog(text)
        result.coleman_liau_index = textstat.coleman_liau_index(text)
        result.sentence_count = textstat.sentence_count(text)
        result.avg_sentence_length = textstat.avg_sentence_length(text)
        result.avg_syllables_per_word = textstat.avg_syllables_per_word(text)

        words = text.split()
        result.word_count = len(words)
        result.avg_word_length = sum(len(w) for w in words) / len(words) if words else 0

        # Complex words (3+ syllables)
        result.complex_word_count = sum(
            1 for w in words if _count_syllables(w) >= 3
        )
        result.complex_word_percentage = (
            result.complex_word_count / result.word_count * 100
            if result.word_count > 0 else 0
        )

    except Exception as e:
        logger.warning(f"textstat error, falling back: {e}")
        return _manual_analysis(text)

    # Legal jargon
    result.legal_jargon_count, result.legal_jargon_density = _compute_jargon(text)

    # Grade label + recommendation
    result.grade_label = _grade_label(result.flesch_kincaid_grade)
    result.recommendation = _readability_recommendation(result)

    logger.info(
        "Readability analysis complete (textstat)",
        extra={
            "fk_grade": result.flesch_kincaid_grade,
            "fog": result.gunning_fog_index,
            "jargon": result.legal_jargon_density,
        },
    )

    return result


def _manual_analysis(text: str) -> ReadabilityResult:
    """Manual readability computation without external libraries."""
    result = ReadabilityResult()

    sentences = re.split(r"[.!?]+", text)
    sentences = [s.strip() for s in sentences if s.strip()]
    result.sentence_count = len(sentences)

    words = re.findall(r"\b\w+\b", text)
    result.word_count = len(words)

    if result.word_count == 0 or result.sentence_count == 0:
        return result

    result.avg_sentence_length = result.word_count / result.sentence_count
    result.avg_word_length = sum(len(w) for w in words) / result.word_count

    syllable_counts = [_count_syllables(w) for w in words]
    total_syllables = sum(syllable_counts)
    result.avg_syllables_per_word = total_syllables / result.word_count if result.word_count else 0

    result.complex_word_count = sum(1 for s in syllable_counts if s >= 3)
    result.complex_word_percentage = (
        result.complex_word_count / result.word_count * 100
    )

    # Flesch Reading Ease
    result.flesch_reading_ease = (
        206.835
        - 1.015 * result.avg_sentence_length
        - 84.6 * result.avg_syllables_per_word
    )

    # Flesch-Kincaid Grade Level
    result.flesch_kincaid_grade = (
        0.39 * result.avg_sentence_length
        + 11.8 * result.avg_syllables_per_word
        - 15.59
    )

    # Gunning Fog Index
    result.gunning_fog_index = 0.4 * (
        result.avg_sentence_length + result.complex_word_percentage
    )

    # Coleman-Liau Index
    chars_per_100_words = (sum(len(w) for w in words) / result.word_count) * 100
    sents_per_100_words = (result.sentence_count / result.word_count) * 100
    result.coleman_liau_index = (
        0.0588 * chars_per_100_words - 0.296 * sents_per_100_words - 15.8
    )

    # Legal jargon
    result.legal_jargon_count, result.legal_jargon_density = _compute_jargon(text)

    # Grade label + recommendation
    result.grade_label = _grade_label(result.flesch_kincaid_grade)
    result.recommendation = _readability_recommendation(result)

    logger.info(
        "Readability analysis complete (manual)",
        extra={
            "fk_grade": round(result.flesch_kincaid_grade, 1),
            "fog": round(result.gunning_fog_index, 1),
            "jargon": round(result.legal_jargon_density, 4),
        },
    )

    return result


# ── Helpers ────────────────────────────────────────────────────────

def _count_syllables(word: str) -> int:
    """Approximate syllable count using vowel-group heuristic."""
    word = word.lower().strip(".,;:!?\"'()-")
    if not word:
        return 0
    if len(word) <= 3:
        return 1

    vowels = "aeiouy"
    count = 0
    prev_vowel = False
    for char in word:
        is_vowel = char in vowels
        if is_vowel and not prev_vowel:
            count += 1
        prev_vowel = is_vowel

    # Adjust for silent-e
    if word.endswith("e"):
        count -= 1
    if word.endswith("le") and len(word) > 2 and word[-3] not in vowels:
        count += 1

    return max(1, count)


def _compute_jargon(text: str) -> tuple[int, float]:
    """Count legal jargon terms and compute density."""
    words = re.findall(r"\b\w+\b", text.lower())
    if not words:
        return 0, 0.0

    jargon_count = sum(1 for w in words if w in LEGAL_JARGON)

    # Also check multi-word jargon
    text_lower = text.lower()
    for term in LEGAL_JARGON:
        if " " in term and term in text_lower:
            jargon_count += text_lower.count(term)

    density = jargon_count / len(words)
    return jargon_count, density


def _grade_label(grade: float) -> str:
    """Convert grade level to a human-readable label."""
    if grade <= 6:
        return "Elementary (Easy)"
    elif grade <= 8:
        return "Middle School"
    elif grade <= 12:
        return "High School"
    elif grade <= 16:
        return "College Level"
    elif grade <= 20:
        return "Graduate Level"
    return "Expert / Very Complex"


def _readability_recommendation(result: ReadabilityResult) -> str:
    """Generate a readability-based recommendation."""
    if result.flesch_reading_ease >= 60:
        return "Contract is reasonably readable for general audience."
    elif result.flesch_reading_ease >= 30:
        return "Contract uses complex language; legal review recommended before signing."
    else:
        return "Contract is extremely difficult to read; professional legal counsel strongly advised."
