"""
TF-IDF Clause Similarity Engine.

Compares extracted clauses against a curated corpus of known dangerous
clause templates using TF-IDF vectorization and cosine similarity.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from backend.utils.logger import get_logger

logger = get_logger(__name__)

# ── Try sklearn, fallback to pure-Python TF-IDF ───────────────────
_vectorizer = None
_HAS_SKLEARN = False

try:
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity as sklearn_cosine

    _HAS_SKLEARN = True
except ImportError:
    logger.info("scikit-learn not installed — using built-in TF-IDF")


# ── Dangerous Clause Corpus ───────────────────────────────────────
# Curated set of known problematic clause patterns across contract types

DANGEROUS_CLAUSE_CORPUS: Dict[str, List[str]] = {
    "unlimited_liability": [
        "party shall be liable for all damages including consequential incidental and special damages without limitation",
        "liability shall not be limited in any way regardless of the cause of action",
        "responsible for all losses costs damages and expenses arising directly or indirectly",
    ],
    "unilateral_termination": [
        "company may terminate this agreement at any time without notice and without cause",
        "employer reserves the right to terminate employment immediately at its sole discretion",
        "either party may terminate without providing any reason upon written notice",
    ],
    "non_compete_excessive": [
        "employee shall not engage in any competing business within a radius of one hundred miles for a period of five years",
        "shall not directly or indirectly compete with the company in any market worldwide for three years after termination",
        "prohibited from working in any capacity for any competitor for a period of two years",
    ],
    "ip_assignment_broad": [
        "all intellectual property created during the term of employment shall be the sole property of the company regardless of whether created during working hours",
        "contractor hereby assigns all rights title and interest in any work product inventions or creations to the company in perpetuity",
        "any invention discovery or creation related in any way to the business shall belong exclusively to employer",
    ],
    "waiver_of_rights": [
        "employee hereby waives any and all rights to bring claims against the company including but not limited to claims under employment law",
        "party waives all rights to jury trial arbitration or any other form of dispute resolution",
        "hereby irrevocably waives all claims present and future against the company",
    ],
    "automatic_renewal": [
        "this agreement shall automatically renew for successive periods unless terminated by written notice at least ninety days prior",
        "contract will automatically extend for additional one year terms unless either party provides notice of cancellation",
        "unless written notice of termination is received at least sixty days before expiration the agreement renews automatically",
    ],
    "indemnification_one_sided": [
        "contractor shall indemnify defend and hold harmless the company from and against all claims damages losses and expenses",
        "you agree to indemnify us against any and all liability including attorneys fees regardless of fault",
        "party shall bear all costs of defense and indemnification without right of contribution from the other party",
    ],
    "data_privacy_weak": [
        "company may collect use and share personal information with third parties at its discretion without prior consent",
        "party consents to the collection and unlimited use of all personal data provided under this agreement",
        "information shared may be transferred to any jurisdiction without restriction",
    ],
    "payment_unfair": [
        "payment shall be made within ninety days of receipt of invoice and company reserves the right to withhold payment for any reason",
        "all fees are non-refundable regardless of performance or delivery of services",
        "company may offset any amounts owed against any claims it may have against contractor",
    ],
    "governing_law_unfavorable": [
        "this agreement shall be governed exclusively by the laws of a foreign jurisdiction and all disputes shall be resolved in courts of that jurisdiction",
        "any disputes arising under this agreement shall be subject to mandatory arbitration in a location chosen by the company",
    ],
}

# Flatten corpus for vectorization
_FLAT_CORPUS: List[str] = []
_CORPUS_LABELS: List[str] = []
for label, templates in DANGEROUS_CLAUSE_CORPUS.items():
    for template in templates:
        _FLAT_CORPUS.append(template)
        _CORPUS_LABELS.append(label)


@dataclass
class SimilarityMatch:
    clause_text: str
    matched_category: str
    similarity_score: float
    template_text: str


@dataclass
class SimilarityAnalysis:
    matches: List[Dict[str, Any]] = field(default_factory=list)
    overall_danger_score: float = 0.0
    categories_found: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "matches": self.matches,
            "overall_danger_score": round(self.overall_danger_score, 3),
            "categories_found": self.categories_found,
            "total_matches": len(self.matches),
        }


# ── Pure-Python TF-IDF (fallback) ─────────────────────────────────

def _tokenize(text: str) -> List[str]:
    return re.findall(r"\b[a-z]+\b", text.lower())


def _compute_tf(tokens: List[str]) -> Dict[str, float]:
    counts = Counter(tokens)
    total = len(tokens)
    return {word: count / total for word, count in counts.items()} if total else {}


def _compute_idf(documents: List[List[str]]) -> Dict[str, float]:
    n_docs = len(documents)
    df: Counter = Counter()
    for doc in documents:
        unique_words = set(doc)
        for word in unique_words:
            df[word] += 1
    return {word: math.log(n_docs / (1 + count)) for word, count in df.items()}


def _cosine_sim(vec_a: Dict[str, float], vec_b: Dict[str, float]) -> float:
    common_keys = set(vec_a.keys()) & set(vec_b.keys())
    if not common_keys:
        return 0.0

    dot = sum(vec_a[k] * vec_b[k] for k in common_keys)
    mag_a = math.sqrt(sum(v ** 2 for v in vec_a.values()))
    mag_b = math.sqrt(sum(v ** 2 for v in vec_b.values()))

    if mag_a == 0 or mag_b == 0:
        return 0.0

    return dot / (mag_a * mag_b)


def _tfidf_vector(tokens: List[str], idf: Dict[str, float]) -> Dict[str, float]:
    tf = _compute_tf(tokens)
    return {word: tf_val * idf.get(word, 0) for word, tf_val in tf.items()}


# ── Public API ─────────────────────────────────────────────────────

def analyze_similarity(
    contract_clauses: List[str],
    threshold: float = 0.35,
) -> SimilarityAnalysis:
    """Compare extracted clauses against the dangerous clause corpus.

    Args:
        contract_clauses: List of clause strings from the contract.
        threshold: Minimum cosine similarity to flag a match (0–1).

    Returns:
        SimilarityAnalysis with matches and danger score.
    """
    result = SimilarityAnalysis()

    if not contract_clauses:
        return result

    # Clean clauses
    clean_clauses = [c.strip() for c in contract_clauses if c.strip() and len(c.strip()) > 20]
    if not clean_clauses:
        return result

    if _HAS_SKLEARN:
        matches = _sklearn_similarity(clean_clauses, threshold)
    else:
        matches = _fallback_similarity(clean_clauses, threshold)

    result.matches = matches
    result.categories_found = list(set(m["category"] for m in matches))

    if matches:
        result.overall_danger_score = sum(m["score"] for m in matches) / len(clean_clauses)

    logger.info(
        "Similarity analysis complete",
        extra={
            "clauses_analyzed": len(clean_clauses),
            "matches_found": len(matches),
            "danger_score": result.overall_danger_score,
        },
    )

    return result


def _sklearn_similarity(clauses: List[str], threshold: float) -> List[Dict[str, Any]]:
    """Use sklearn TF-IDF + cosine similarity."""
    all_texts = _FLAT_CORPUS + clauses
    vectorizer = TfidfVectorizer(stop_words="english", max_features=5000)
    tfidf_matrix = vectorizer.fit_transform(all_texts)

    corpus_matrix = tfidf_matrix[: len(_FLAT_CORPUS)]
    clause_matrix = tfidf_matrix[len(_FLAT_CORPUS):]

    sim_matrix = sklearn_cosine(clause_matrix, corpus_matrix)

    matches = []
    for i, clause in enumerate(clauses):
        for j in range(len(_FLAT_CORPUS)):
            score = float(sim_matrix[i, j])
            if score >= threshold:
                matches.append({
                    "clause_preview": clause[:200],
                    "category": _CORPUS_LABELS[j],
                    "score": round(score, 3),
                    "matched_template": _FLAT_CORPUS[j][:150],
                })

    # De-duplicate: keep best match per clause per category
    best: Dict[Tuple[int, str], Dict] = {}
    for m in matches:
        key = (m["clause_preview"], m["category"])
        if key not in best or m["score"] > best[key]["score"]:
            best[key] = m

    return sorted(best.values(), key=lambda x: x["score"], reverse=True)[:20]


def _fallback_similarity(clauses: List[str], threshold: float) -> List[Dict[str, Any]]:
    """Pure-Python TF-IDF similarity."""
    corpus_tokens = [_tokenize(t) for t in _FLAT_CORPUS]
    clause_tokens = [_tokenize(c) for c in clauses]

    all_tokens = corpus_tokens + clause_tokens
    idf = _compute_idf(all_tokens)

    corpus_vectors = [_tfidf_vector(tokens, idf) for tokens in corpus_tokens]
    clause_vectors = [_tfidf_vector(tokens, idf) for tokens in clause_tokens]

    matches = []
    for i, (clause, cv) in enumerate(zip(clauses, clause_vectors)):
        for j, corpus_v in enumerate(corpus_vectors):
            score = _cosine_sim(cv, corpus_v)
            if score >= threshold:
                matches.append({
                    "clause_preview": clause[:200],
                    "category": _CORPUS_LABELS[j],
                    "score": round(score, 3),
                    "matched_template": _FLAT_CORPUS[j][:150],
                })

    return sorted(matches, key=lambda x: x["score"], reverse=True)[:20]
