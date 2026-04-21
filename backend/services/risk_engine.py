"""
Ensemble Risk Scoring Engine.

Combines multiple risk signals — AI score, NLP heuristics, clause similarity,
readability, and complexity metrics — into a calibrated final risk score
with confidence intervals and risk decomposition.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from backend.utils.logger import get_logger

logger = get_logger(__name__)

DEFAULT_WEIGHTS = {
    "ai_score": 0.40,
    "nlp_heuristic": 0.20,
    "similarity": 0.15,
    "readability": 0.10,
    "complexity": 0.15,
}


@dataclass
class RiskSignal:
    """A single risk signal with its raw value and normalized score."""
    name: str
    raw_value: float
    normalized_score: float  # 0–10 scale
    weight: float
    weighted_score: float = 0.0
    details: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "raw_value": round(self.raw_value, 3),
            "normalized_score": round(self.normalized_score, 2),
            "weight": round(self.weight, 2),
            "weighted_score": round(self.weighted_score, 3),
            "details": self.details,
        }


@dataclass
class RiskAssessment:
    """Final ensemble risk assessment."""
    final_score: float = 0.0
    final_level: str = "low"
    confidence: float = 0.0
    confidence_interval: tuple = (0.0, 10.0)
    signals: List[RiskSignal] = field(default_factory=list)
    risk_decomposition: Dict[str, float] = field(default_factory=dict)
    top_risk_factors: List[str] = field(default_factory=list)
    recommendation: str = "review"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "ensemble_risk_score": round(self.final_score, 2),
            "ensemble_risk_level": self.final_level,
            "confidence": round(self.confidence, 2),
            "confidence_interval": {
                "low": round(self.confidence_interval[0], 2),
                "high": round(self.confidence_interval[1], 2),
            },
            "signals": [s.to_dict() for s in self.signals],
            "risk_decomposition": {
                k: round(v, 3) for k, v in self.risk_decomposition.items()
            },
            "top_risk_factors": self.top_risk_factors,
            "recommendation": self.recommendation,
        }


def compute_ensemble_risk(
    ai_risk_score: float = 5.0,
    nlp_analysis: Optional[Dict[str, Any]] = None,
    similarity_analysis: Optional[Dict[str, Any]] = None,
    readability_analysis: Optional[Dict[str, Any]] = None,
    weights: Optional[Dict[str, float]] = None,
) -> RiskAssessment:
    """Compute an ensemble risk score from multiple signal sources.

    Each signal is normalized to 0–10, weighted, and combined.  A Bayesian-inspired
    confidence estimate captures agreement (or disagreement) among signals.

    Args:
        ai_risk_score: Risk score from the LLM (1–10).
        nlp_analysis: NLP analysis dict from nlp_service.
        similarity_analysis: Similarity analysis dict from similarity_service.
        readability_analysis: Readability analysis dict from readability_service.
        weights: Override default signal weights.

    Returns:
        RiskAssessment with final score, confidence, and decomposition.
    """
    w = weights or DEFAULT_WEIGHTS
    nlp = nlp_analysis or {}
    sim = similarity_analysis or {}
    read = readability_analysis or {}
    signals: list[RiskSignal] = []

    # ── Signal 1: AI Risk Score (direct from LLM) ──────────────────
    ai_normalized = max(0.0, min(10.0, float(ai_risk_score)))
    signals.append(RiskSignal(
        name="ai_score",
        raw_value=ai_risk_score,
        normalized_score=ai_normalized,
        weight=w.get("ai_score", 0.4),
        details="Risk score from AI model analysis",
    ))

    # ── Signal 2: NLP Heuristic Score ──────────────────────────────
    nlp_score = _compute_nlp_heuristic_score(nlp)
    signals.append(RiskSignal(
        name="nlp_heuristic",
        raw_value=nlp_score,
        normalized_score=nlp_score,
        weight=w.get("nlp_heuristic", 0.2),
        details=f"Based on {len(nlp.get('high_risk_phrases_found', []))} high-risk phrases, "
                f"{len(nlp.get('anomalous_clauses', []))} anomalous clauses",
    ))

    # ── Signal 3: Similarity Danger Score ──────────────────────────
    sim_score = _compute_similarity_score(sim)
    signals.append(RiskSignal(
        name="similarity",
        raw_value=sim.get("overall_danger_score", 0),
        normalized_score=sim_score,
        weight=w.get("similarity", 0.15),
        details=f"Matched {sim.get('total_matches', 0)} dangerous clause patterns "
                f"across {len(sim.get('categories_found', []))} categories",
    ))

    # ── Signal 4: Readability Risk Score ───────────────────────────
    read_score = _compute_readability_risk(read)
    signals.append(RiskSignal(
        name="readability",
        raw_value=read.get("flesch_kincaid_grade", 12),
        normalized_score=read_score,
        weight=w.get("readability", 0.1),
        details=f"Readability grade: {read.get('flesch_kincaid_grade', 'N/A')}, "
                f"Legal jargon: {read.get('legal_jargon_density', 0):.1%}",
    ))

    # ── Signal 5: Complexity Score ─────────────────────────────────
    complexity_score = _compute_complexity_score(nlp, read)
    signals.append(RiskSignal(
        name="complexity",
        raw_value=complexity_score,
        normalized_score=complexity_score,
        weight=w.get("complexity", 0.15),
        details=f"Based on vocabulary richness, sentence length, and term density",
    ))

    # ── Weighted Ensemble ──────────────────────────────────────────
    total_weight = sum(s.weight for s in signals)
    for s in signals:
        s.weighted_score = (s.normalized_score * s.weight) / total_weight if total_weight > 0 else 0

    final_score = sum(s.weighted_score for s in signals)
    final_score = max(0.0, min(10.0, final_score))

    # ── Confidence Estimation ──────────────────────────────────────
    # Higher confidence when signals agree; lower when they diverge
    scores = [s.normalized_score for s in signals]
    mean_score = sum(scores) / len(scores) if scores else 5.0
    variance = sum((s - mean_score) ** 2 for s in scores) / len(scores) if len(scores) > 1 else 0
    std_dev = math.sqrt(variance)

    # Confidence = 1 - normalized std_dev (max std_dev ≈ 5 on 0-10 scale)
    confidence = max(0.0, min(1.0, 1.0 - (std_dev / 5.0)))

    # Confidence interval
    margin = (1 - confidence) * 3.0  # wider margin when confidence is low
    ci_low = max(0.0, final_score - margin)
    ci_high = min(10.0, final_score + margin)

    # ── Risk Decomposition ─────────────────────────────────────────
    risk_decomposition = {}
    for s in signals:
        contribution = (s.weighted_score / final_score * 100) if final_score > 0 else 0
        risk_decomposition[s.name] = contribution

    # ── Top Risk Factors ───────────────────────────────────────────
    top_factors = []
    if nlp.get("high_risk_phrases_found"):
        top_factors.extend([f"High-risk phrase: '{p}'" for p in nlp["high_risk_phrases_found"][:3]])
    if sim.get("categories_found"):
        top_factors.extend([f"Dangerous pattern: {c.replace('_', ' ')}" for c in sim["categories_found"][:3]])
    if nlp.get("anomalous_clauses"):
        top_factors.extend([f"Anomalous clause #{a['index']}" for a in nlp["anomalous_clauses"][:2]])

    # ── Final Level & Recommendation ───────────────────────────────
    final_level = _score_to_level(final_score)
    recommendation = _score_to_recommendation(final_score, confidence)

    assessment = RiskAssessment(
        final_score=final_score,
        final_level=final_level,
        confidence=confidence,
        confidence_interval=(ci_low, ci_high),
        signals=signals,
        risk_decomposition=risk_decomposition,
        top_risk_factors=top_factors[:5],
        recommendation=recommendation,
    )

    logger.info(
        "Ensemble risk computed",
        extra={
            "score": round(final_score, 2),
            "level": final_level,
            "confidence": round(confidence, 2),
            "signals": len(signals),
        },
    )

    return assessment


# ── Signal Normalizers ─────────────────────────────────────────────

def _compute_nlp_heuristic_score(nlp: Dict[str, Any]) -> float:
    """Convert NLP findings into a 0–10 risk score."""
    score = 2.0  # base

    risk_phrases = nlp.get("high_risk_phrases_found", [])
    score += min(len(risk_phrases) * 0.8, 4.0)

    anomalies = nlp.get("anomalous_clauses", [])
    score += min(len(anomalies) * 1.0, 3.0)

    density = nlp.get("legal_term_density", 0)
    if density > 0.15:
        score += 1.0  # extremely dense legalese

    return min(10.0, score)


def _compute_similarity_score(sim: Dict[str, Any]) -> float:
    """Convert similarity findings into a 0–10 risk score."""
    danger = sim.get("overall_danger_score", 0.0)
    categories = len(sim.get("categories_found", []))
    matches = sim.get("total_matches", 0)

    # Scale: danger_score is typically 0–1
    score = danger * 8.0
    score += min(categories * 0.5, 2.0)
    score += min(matches * 0.2, 2.0)

    return min(10.0, max(0.0, score))


def _compute_readability_risk(read: Dict[str, Any]) -> float:
    """Higher readability grade = harder to understand = higher risk."""
    grade = read.get("flesch_kincaid_grade", 12)
    jargon = read.get("legal_jargon_density", 0)

    # Grade 12 = high school, 16 = college, 20+ = very complex
    score = min(10.0, max(0.0, (grade - 8) * 0.8))

    # Boost if jargon is extremely high
    if jargon > 0.1:
        score += 1.5

    return min(10.0, score)


def _compute_complexity_score(nlp: Dict[str, Any], read: Dict[str, Any]) -> float:
    """Combined complexity score from vocabulary + readability."""
    richness = nlp.get("vocabulary_richness", 0.5)
    density = nlp.get("legal_term_density", 0)
    fog = read.get("gunning_fog_index", 12)

    # Lower vocabulary richness = more repetitive = potentially less transparent
    score = 3.0
    score += (1 - richness) * 3.0  # repetitive text
    score += min(density * 20, 2.0)  # legal density
    score += min((fog - 10) * 0.3, 2.0)  # fog index

    return min(10.0, max(0.0, score))


def _score_to_level(score: float) -> str:
    if score <= 3.0:
        return "low"
    elif score <= 5.5:
        return "medium"
    elif score <= 7.5:
        return "high"
    return "critical"


def _score_to_recommendation(score: float, confidence: float) -> str:
    if confidence < 0.4:
        return "review"  # not confident enough to make a strong call

    if score <= 2.5:
        return "sign"
    elif score <= 5.0:
        return "negotiate"
    elif score <= 7.5:
        return "negotiate"
    return "reject"
