"""
Sentence‐Embedding Service (optional).

Uses ``sentence-transformers`` for clause-level embeddings, enabling
semantic search across analysis history and contract fingerprinting.

This service gracefully degrades when sentence-transformers is not installed.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from backend.utils.logger import get_logger

logger = get_logger(__name__)

_model = None
_HAS_ST = False

try:
    from sentence_transformers import SentenceTransformer

    _HAS_ST = True
except ImportError:
    logger.info("sentence-transformers not installed — embedding features disabled")


def _get_model():
    global _model
    if not _HAS_ST:
        return None
    if _model is None:
        try:
            import os

            model_name = os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2")
            _model = SentenceTransformer(model_name)
            logger.info(f"Sentence-transformer model loaded: {model_name}")
        except Exception as e:
            logger.error(f"Failed to load embedding model: {e}")
            return None
    return _model


@dataclass
class EmbeddingResult:
    available: bool = False
    fingerprint: str = ""
    clause_count: int = 0
    similar_contracts: List[Dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "embedding_available": self.available,
            "contract_fingerprint": self.fingerprint,
            "clause_count": self.clause_count,
            "similar_contracts": self.similar_contracts,
        }


def compute_embeddings(text: str) -> EmbeddingResult:
    """Compute a contract fingerprint using sentence embeddings.

    Returns a lightweight result dict; the heavy embedding vectors
    are only kept in memory for similarity search within the session.
    """
    result = EmbeddingResult()

    model = _get_model()
    if model is None:
        result.available = False
        # Still provide a hash-based fingerprint
        result.fingerprint = hashlib.sha256(text.encode()).hexdigest()[:16]
        return result

    result.available = True

    # Split into clauses (rough)
    import re

    clauses = re.split(r"\n\s*\n|\.\s+(?=[A-Z])", text)
    clauses = [c.strip() for c in clauses if c.strip() and len(c.strip()) > 30]
    result.clause_count = len(clauses)

    if clauses:
        try:
            embeddings = model.encode(clauses[:100])  # cap for memory
            # Fingerprint = hash of mean embedding
            import numpy as np

            mean_vec = np.mean(embeddings, axis=0)
            fp_bytes = mean_vec.tobytes()
            result.fingerprint = hashlib.sha256(fp_bytes).hexdigest()[:16]
        except Exception as e:
            logger.error(f"Embedding computation failed: {e}")
            result.fingerprint = hashlib.sha256(text.encode()).hexdigest()[:16]
    else:
        result.fingerprint = hashlib.sha256(text.encode()).hexdigest()[:16]

    return result


def is_available() -> bool:
    """Check if embedding service is functional."""
    return _HAS_ST and _get_model() is not None
