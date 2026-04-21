"""
NLP Service — spaCy-powered text analysis pipeline.

Provides:
- Named Entity Recognition (parties, dates, monetary amounts)
- Sentence segmentation and clause boundary detection
- Legal term frequency analysis
- Language detection with confidence scoring
- Clause anomaly detection (statistical outliers)
"""

from __future__ import annotations

import math
import re
import statistics
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from backend.utils.logger import get_logger

logger = get_logger(__name__)

# ── Lazy-loaded spaCy model ────────────────────────────────────────
_nlp = None


def _get_nlp():
    """Lazy-load the spaCy model to avoid startup cost when NLP is disabled."""
    global _nlp
    if _nlp is None:
        try:
            import spacy

            model_name = "en_core_web_sm"
            try:
                _nlp = spacy.load(model_name)
            except OSError:
                logger.warning(
                    f"spaCy model '{model_name}' not found, downloading..."
                )
                from spacy.cli import download

                download(model_name)
                _nlp = spacy.load(model_name)
            logger.info(f"spaCy model loaded: {model_name}")
        except ImportError:
            logger.warning("spaCy not installed — NLP features will use fallback")
            _nlp = False  # sentinel to avoid re-trying
    return _nlp if _nlp is not False else None


# ── Legal Terminology Corpus ───────────────────────────────────────
LEGAL_TERMS: set[str] = {
    "indemnify", "indemnification", "liability", "negligence",
    "breach", "termination", "arbitration", "mediation",
    "jurisdiction", "governing law", "force majeure", "warranty",
    "representations", "covenant", "confidential", "proprietary",
    "non-compete", "non-solicitation", "severability", "waiver",
    "assignment", "amendment", "default", "remedy", "damages",
    "liquidated damages", "consequential", "injunctive", "equitable",
    "intellectual property", "royalty", "escrow", "fiduciary",
    "subcontractor", "compliance", "regulatory", "dispute",
    "statute of limitations", "lien", "encumbrance", "subordination",
    "obligation", "covenant", "exclusivity", "counterpart",
}

HIGH_RISK_PHRASES: list[str] = [
    "sole discretion",
    "without limitation",
    "irrevocably",
    "unconditionally",
    "waive any right",
    "entire agreement",
    "no liability",
    "under no circumstances",
    "perpetual",
    "non-refundable",
    "automatic renewal",
    "liquidated damages",
    "hold harmless",
    "indemnify and defend",
    "all costs and expenses",
    "right to terminate immediately",
    "without notice",
    "no warranty",
    "as is",
    "without recourse",
]


@dataclass
class Entity:
    text: str
    label: str
    start: int
    end: int
    confidence: float = 1.0


@dataclass
class ClauseInfo:
    text: str
    index: int
    word_count: int
    legal_term_count: int
    high_risk_phrase_count: int
    is_anomalous: bool = False
    anomaly_reason: str = ""


@dataclass
class NLPAnalysis:
    """Complete NLP analysis result."""

    entities: List[Dict[str, Any]] = field(default_factory=list)
    parties: List[str] = field(default_factory=list)
    dates: List[str] = field(default_factory=list)
    monetary_amounts: List[str] = field(default_factory=list)
    clauses: List[Dict[str, Any]] = field(default_factory=list)
    legal_term_density: float = 0.0
    high_risk_phrases_found: List[str] = field(default_factory=list)
    anomalous_clauses: List[Dict[str, Any]] = field(default_factory=list)
    language: str = "en"
    language_confidence: float = 1.0
    sentence_count: int = 0
    word_count: int = 0
    unique_word_count: int = 0
    vocabulary_richness: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "entities": self.entities,
            "parties": self.parties,
            "dates": self.dates,
            "monetary_amounts": self.monetary_amounts,
            "clause_count": len(self.clauses),
            "legal_term_density": round(self.legal_term_density, 4),
            "high_risk_phrases_found": self.high_risk_phrases_found,
            "anomalous_clauses": self.anomalous_clauses,
            "language": self.language,
            "language_confidence": round(self.language_confidence, 2),
            "sentence_count": self.sentence_count,
            "word_count": self.word_count,
            "unique_word_count": self.unique_word_count,
            "vocabulary_richness": round(self.vocabulary_richness, 4),
        }


# ── Public API ─────────────────────────────────────────────────────

def analyze_text(text: str) -> NLPAnalysis:
    """Run the full NLP analysis pipeline on contract text."""
    result = NLPAnalysis()

    if not text or not text.strip():
        return result

    # Language detection
    result.language, result.language_confidence = detect_language(text)

    # Basic stats
    words = text.split()
    result.word_count = len(words)
    result.unique_word_count = len(set(w.lower() for w in words))
    result.vocabulary_richness = (
        result.unique_word_count / result.word_count
        if result.word_count > 0
        else 0.0
    )

    # spaCy pipeline (if available)
    nlp = _get_nlp()
    if nlp:
        doc = nlp(text[:100_000])  # limit for memory safety

        # Entity extraction
        result.entities = _extract_entities(doc)
        result.parties = _extract_parties(doc)
        result.dates = _extract_dates(doc)
        result.monetary_amounts = _extract_money(doc)
        result.sentence_count = len(list(doc.sents))

        # Clause segmentation
        clauses = _segment_clauses(doc)
    else:
        # Fallback: regex-based segmentation
        result.sentence_count = len(re.split(r"[.!?]+", text))
        clauses = _segment_clauses_fallback(text)

    # Legal term analysis
    result.legal_term_density = _compute_legal_density(text)
    result.high_risk_phrases_found = _find_high_risk_phrases(text)

    # Clause anomaly detection
    clause_infos = _analyze_clauses(clauses, text)
    result.clauses = [
        {"index": c.index, "word_count": c.word_count, "legal_terms": c.legal_term_count}
        for c in clause_infos
    ]
    result.anomalous_clauses = [
        {
            "index": c.index,
            "text_preview": c.text[:200],
            "reason": c.anomaly_reason,
            "word_count": c.word_count,
        }
        for c in clause_infos
        if c.is_anomalous
    ]

    logger.info(
        "NLP analysis complete",
        extra={
            "word_count": result.word_count,
            "entities": len(result.entities),
            "clauses": len(result.clauses),
            "anomalies": len(result.anomalous_clauses),
            "language": result.language,
        },
    )

    return result


# ── Entity Extraction ──────────────────────────────────────────────

def _extract_entities(doc) -> List[Dict[str, Any]]:
    entities = []
    seen = set()
    for ent in doc.ents:
        key = (ent.text.strip(), ent.label_)
        if key not in seen and len(ent.text.strip()) > 1:
            seen.add(key)
            entities.append({
                "text": ent.text.strip(),
                "label": ent.label_,
                "start": ent.start_char,
                "end": ent.end_char,
            })
    return entities[:50]  # cap for sanity


def _extract_parties(doc) -> List[str]:
    parties = set()
    for ent in doc.ents:
        if ent.label_ in ("PERSON", "ORG") and len(ent.text.strip()) > 1:
            parties.add(ent.text.strip())
    return sorted(parties)[:20]


def _extract_dates(doc) -> List[str]:
    dates = set()
    for ent in doc.ents:
        if ent.label_ == "DATE" and len(ent.text.strip()) > 1:
            dates.add(ent.text.strip())
    return sorted(dates)[:20]


def _extract_money(doc) -> List[str]:
    amounts = set()
    for ent in doc.ents:
        if ent.label_ == "MONEY" and len(ent.text.strip()) > 0:
            amounts.add(ent.text.strip())
    return sorted(amounts)[:20]


# ── Clause Segmentation ───────────────────────────────────────────

def _segment_clauses(doc) -> List[str]:
    """Split document into clause-like segments using sentence boundaries."""
    clauses = []
    current_clause: list[str] = []

    for sent in doc.sents:
        text = sent.text.strip()
        if not text:
            continue

        current_clause.append(text)

        # Heuristic: clause boundary at section headers or numbered items
        if (
            re.match(r"^\d+[\.\)]\s", text)
            or re.match(r"^[A-Z]{2,}", text)
            or re.match(r"^(Section|Article|Clause)\s+\d+", text, re.IGNORECASE)
            or len(current_clause) >= 5
        ):
            clauses.append(" ".join(current_clause))
            current_clause = []

    if current_clause:
        clauses.append(" ".join(current_clause))

    return clauses


def _segment_clauses_fallback(text: str) -> List[str]:
    """Regex-based clause segmentation when spaCy is not available."""
    # Split on numbered sections, bullet points, or double newlines
    parts = re.split(r"\n\s*\n|\n\s*\d+[\.\)]\s", text)
    return [p.strip() for p in parts if p.strip() and len(p.strip()) > 20]


# ── Legal Analysis ─────────────────────────────────────────────────

def _compute_legal_density(text: str) -> float:
    """Fraction of words that are legal terms."""
    words = text.lower().split()
    if not words:
        return 0.0

    legal_count = sum(1 for w in words if w.strip(".,;:()") in LEGAL_TERMS)

    # Also check multi-word phrases
    text_lower = text.lower()
    for phrase in LEGAL_TERMS:
        if " " in phrase and phrase in text_lower:
            legal_count += text_lower.count(phrase)

    return legal_count / len(words)


def _find_high_risk_phrases(text: str) -> List[str]:
    """Find high-risk legal phrases in the text."""
    text_lower = text.lower()
    found = []
    for phrase in HIGH_RISK_PHRASES:
        if phrase in text_lower:
            found.append(phrase)
    return found


# ── Clause Anomaly Detection ──────────────────────────────────────

def _analyze_clauses(clauses: List[str], full_text: str) -> List[ClauseInfo]:
    """Analyze each clause and detect statistical anomalies."""
    if not clauses:
        return []

    infos: list[ClauseInfo] = []
    for i, clause in enumerate(clauses):
        words = clause.split()
        wc = len(words)

        legal_count = sum(
            1 for w in words if w.lower().strip(".,;:()") in LEGAL_TERMS
        )

        risk_count = sum(
            1 for phrase in HIGH_RISK_PHRASES
            if phrase in clause.lower()
        )

        infos.append(ClauseInfo(
            text=clause,
            index=i,
            word_count=wc,
            legal_term_count=legal_count,
            high_risk_phrase_count=risk_count,
        ))

    # Statistical anomaly detection (Z-score on word count)
    if len(infos) >= 3:
        word_counts = [c.word_count for c in infos]
        mean_wc = statistics.mean(word_counts)
        stdev_wc = statistics.stdev(word_counts) if len(word_counts) > 1 else 1.0

        for info in infos:
            z_score = (info.word_count - mean_wc) / stdev_wc if stdev_wc > 0 else 0

            if abs(z_score) > 2.0:
                info.is_anomalous = True
                direction = "unusually long" if z_score > 0 else "unusually short"
                info.anomaly_reason = (
                    f"Clause is {direction} (z-score: {z_score:.1f}, "
                    f"{info.word_count} words vs avg {mean_wc:.0f})"
                )

            if info.high_risk_phrase_count >= 3:
                info.is_anomalous = True
                info.anomaly_reason += (
                    f" Contains {info.high_risk_phrase_count} high-risk phrases."
                )

    return infos


# ── Language Detection ─────────────────────────────────────────────

def detect_language(text: str) -> Tuple[str, float]:
    """Detect the language of the text.

    Returns (language_code, confidence) using character n-gram heuristics.
    Falls back to 'en' with low confidence if detection fails.
    """
    try:
        from langdetect import detect_langs

        results = detect_langs(text[:5000])
        if results:
            best = results[0]
            return str(best.lang), float(best.prob)
    except ImportError:
        logger.debug("langdetect not available, using heuristic")
    except Exception as e:
        logger.debug(f"Language detection error: {e}")

    # Heuristic fallback: check for Arabic characters
    arabic_chars = len(re.findall(r"[\u0600-\u06FF]", text))
    total_chars = len(text.strip())
    if total_chars > 0 and arabic_chars / total_chars > 0.3:
        return "ar", 0.8

    return "en", 0.5
