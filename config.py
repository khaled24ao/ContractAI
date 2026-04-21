"""
Configuration module for ContractAI.

Centralized, environment-driven configuration with sensible defaults.
Uses class-based configs for per-environment overrides (dev/prod/test).
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional


def _get_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _get_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        return default


def _get_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        return default


class Config:
    """Base configuration class."""

    # Paths
    BASE_DIR: Path = Path(__file__).parent
    STORAGE_DIR: Path = BASE_DIR / "storage"
    UPLOAD_DIR: Path = Path(os.getenv("UPLOAD_FOLDER", str(STORAGE_DIR / "uploads")))
    LOG_DIR: Path = BASE_DIR / "logs"

    # Flask
    SECRET_KEY: Optional[str] = os.getenv("SECRET_KEY")
    FLASK_ENV: str = os.getenv("FLASK_ENV", "development")
    DEBUG: bool = _get_bool("FLASK_DEBUG", True)
    TESTING: bool = False
    PORT: int = _get_int("FLASK_PORT", 5000)
    HOST: str = os.getenv("FLASK_HOST", "0.0.0.0")

    # Uploads
    MAX_CONTENT_LENGTH: int = _get_int("MAX_CONTENT_LENGTH", 16 * 1024 * 1024)  # 16MB
    ALLOWED_EXTENSIONS: set[str] = {"pdf", "docx", "txt"}
    MAX_TEXT_CHARS: int = _get_int("MAX_TEXT_CHARS", 60_000)  # trim very long docs

    # Groq AI
    GROQ_API_KEY: Optional[str] = os.getenv("GROQ_API_KEY")
    GROQ_MODEL: str = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
    GROQ_FALLBACK_MODEL: str = os.getenv("GROQ_FALLBACK_MODEL", "llama-3.1-8b-instant")
    GROQ_MAX_TOKENS: int = _get_int("GROQ_MAX_TOKENS", 4096)
    GROQ_TEMPERATURE: float = _get_float("GROQ_TEMPERATURE", 0.2)
    GROQ_TIMEOUT: int = _get_int("GROQ_TIMEOUT", 60)
    GROQ_MAX_RETRIES: int = _get_int("GROQ_MAX_RETRIES", 3)

    # Logging
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO").upper()
    LOG_JSON: bool = _get_bool("LOG_JSON", False)

    # CORS
    CORS_ORIGINS: list[str] = []

    # Rate limiting (in-memory, simple)
    RATE_LIMIT_PER_MINUTE: int = _get_int("RATE_LIMIT_PER_MINUTE", 20)

    # ── ML / NLP Feature Flags ─────────────────────────────────────────
    NLP_ENABLED: bool = _get_bool("NLP_ENABLED", True)
    NLP_SPACY_MODEL: str = os.getenv("NLP_SPACY_MODEL", "en_core_web_sm")
    SIMILARITY_ENABLED: bool = _get_bool("SIMILARITY_ENABLED", True)
    SIMILARITY_THRESHOLD: float = _get_float("SIMILARITY_THRESHOLD", 0.65)
    READABILITY_ENABLED: bool = _get_bool("READABILITY_ENABLED", True)
    EMBEDDING_ENABLED: bool = _get_bool("EMBEDDING_ENABLED", False)
    EMBEDDING_MODEL: str = os.getenv(
        "EMBEDDING_MODEL", "all-MiniLM-L6-v2"
    )
    RISK_ENGINE_ENABLED: bool = _get_bool("RISK_ENGINE_ENABLED", True)
    RISK_ENGINE_WEIGHTS: dict = {
        "ai_score": 0.40,
        "nlp_heuristic": 0.20,
        "similarity": 0.15,
        "readability": 0.10,
        "complexity": 0.15,
    }
    TEMPLATE_MATCH_ENABLED: bool = _get_bool("TEMPLATE_MATCH_ENABLED", True)


class DevelopmentConfig(Config):
    DEBUG = True
    TESTING = False
    LOG_LEVEL = os.getenv("LOG_LEVEL", "DEBUG").upper()


class ProductionConfig(Config):
    DEBUG = False
    TESTING = False
    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
    LOG_JSON = _get_bool("LOG_JSON", True)


class TestingConfig(Config):
    DEBUG = True
    TESTING = True
    LOG_LEVEL = "DEBUG"


config_by_name: dict[str, type[Config]] = {
    "development": DevelopmentConfig,
    "production": ProductionConfig,
    "testing": TestingConfig,
    "default": DevelopmentConfig,
}


def get_config(env: Optional[str] = None) -> Config:
    """Return a configuration instance for the given environment name."""
    if env is None:
        env = os.getenv("FLASK_ENV", "development")
    cfg_cls = config_by_name.get(env, DevelopmentConfig)
    return cfg_cls()
