"""
Input validation helpers.

Provides comprehensive validation functions for files, text, contract types,
and other input data with proper error messages.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, Iterable, Optional, Tuple

from werkzeug.datastructures import FileStorage

from backend.utils.exceptions import (
    FileTooLargeError,
    UnsupportedFileError,
    ValidationError,
)

_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
_URL_PATTERN = re.compile(
    r"^https?://"
    r"(?:(?:[A-Z0-9](?:[A-Z0-9-]{0,61}[A-Z0-9])?\.)+[A-Z]{2,6}\.?|"
    r"localhost|"
    r"\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})"
    r"(?::\d+)?"
    r"(?:/?|[/?]\S+)$",
    re.IGNORECASE,
)
_EMAIL_PATTERN = re.compile(r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$")

ALLOWED_CONTRACT_TYPES: set[str] = {
    "employment",
    "rental",
    "service",
    "nda",
    "sales",
    "partnership",
    "freelance",
    "loan",
    "license",
    "consulting",
    "other",
}

ALLOWED_ANALYSIS_TYPES: set[str] = {
    "full",
    "quick",
    "risk",
    "legal",
    "financial",
    "compliance",
    "summary",
}

ALLOWED_LANGUAGES: set[str] = {"auto", "en", "ar", "fr", "es", "de"}


def sanitize_filename(name: str) -> str:
    stem = Path(name).name
    stem = _SAFE_NAME_RE.sub("_", stem).strip("._-")
    return stem or "uploaded_file"


def get_file_extension(filename: str) -> str:
    return Path(filename).suffix.lower().lstrip(".")


def validate_file(
    file: Optional[FileStorage],
    allowed_extensions: Optional[Iterable[str]] = None,
    max_size: Optional[int] = None,
) -> Tuple[str, str, int]:
    if allowed_extensions is None:
        allowed_extensions = {"pdf", "docx", "txt"}
    if max_size is None:
        max_size = 16 * 1024 * 1024

    if file is None or not file.filename:
        raise ValidationError("No file uploaded. Please attach a contract file.")

    filename = sanitize_filename(file.filename)
    ext = get_file_extension(filename)
    allowed = {e.lower().lstrip(".") for e in allowed_extensions}

    if ext not in allowed:
        raise UnsupportedFileError(
            f"Unsupported file type '.{ext}'. Allowed: {', '.join(sorted(allowed))}.",
            details={"extension": ext, "allowed": sorted(allowed)},
        )

    stream = file.stream
    pos = stream.tell()
    stream.seek(0, 2)
    size = stream.tell()
    stream.seek(pos)

    if size <= 0:
        raise ValidationError("Uploaded file is empty.")

    if size > max_size:
        raise FileTooLargeError(
            f"File is too large ({size} bytes). Maximum allowed: {max_size} bytes.",
            details={"size": size, "max_size": max_size},
        )

    return filename, ext, size


def validate_contract_type(raw: Optional[str]) -> str:
    value = (raw or "other").strip().lower()
    if value not in ALLOWED_CONTRACT_TYPES:
        raise ValidationError(
            f"Invalid contract_type '{raw}'.",
            details={"allowed": sorted(ALLOWED_CONTRACT_TYPES)},
        )
    return value


def validate_analysis_type(raw: Optional[str]) -> str:
    value = (raw or "full").strip().lower()
    if value not in ALLOWED_ANALYSIS_TYPES:
        raise ValidationError(
            f"Invalid analysis_type '{raw}'.",
            details={"allowed": sorted(ALLOWED_ANALYSIS_TYPES)},
        )
    return value


def validate_language(raw: Optional[str]) -> str:
    value = (raw or "auto").strip().lower()
    if value not in ALLOWED_LANGUAGES:
        raise ValidationError(
            f"Invalid language '{raw}'.",
            details={"allowed": sorted(ALLOWED_LANGUAGES)},
        )
    return value


def validate_text(
    text: Optional[str],
    min_length: int = 10,
    max_length: int = 50000,
) -> str:
    if not text or not text.strip():
        raise ValidationError(
            "Text content cannot be empty.",
            details={"min_length": min_length, "max_length": max_length},
        )

    cleaned = text.strip()

    if len(cleaned) < min_length:
        raise ValidationError(
            f"Text is too short. Minimum {min_length} characters required.",
            details={"length": len(cleaned), "min_length": min_length},
        )

    if len(cleaned) > max_length:
        raise ValidationError(
            f"Text is too long. Maximum {max_length} characters allowed.",
            details={"length": len(cleaned), "max_length": max_length},
        )

    return cleaned


def validate_url(url: Optional[str]) -> str:
    if not url or not url.strip():
        raise ValidationError("URL is required.")

    cleaned = url.strip()

    if not _URL_PATTERN.match(cleaned):
        raise ValidationError(
            "Invalid URL format.",
            details={"url": cleaned},
        )

    return cleaned


def validate_email(email: Optional[str]) -> str:
    if not email or not email.strip():
        raise ValidationError("Email is required.")

    cleaned = email.strip().lower()

    if not _EMAIL_PATTERN.match(cleaned):
        raise ValidationError(
            "Invalid email format.",
            details={"email": cleaned},
        )

    return cleaned


def validate_json_object(data: Any, required_fields: Optional[list[str]] = None) -> Dict[str, Any]:
    if not isinstance(data, dict):
        raise ValidationError(
            "Request body must be a JSON object.",
            details={"type": type(data).__name__},
        )

    if required_fields:
        missing = [f for f in required_fields if f not in data]
        if missing:
            raise ValidationError(
                f"Missing required fields: {', '.join(missing)}.",
                details={"missing": missing},
            )

    return data


def validate_api_key(api_key: Optional[str]) -> str:
    if not api_key or not api_key.strip():
        raise ValidationError("API key is required.")

    cleaned = api_key.strip()

    if len(cleaned) < 16:
        raise ValidationError(
            "Invalid API key format.",
            details={"length": len(cleaned)},
        )

    return cleaned


def validate_contract_batch(
    contracts: list,
    max_batch_size: int = 10,
) -> list[Dict[str, Any]]:
    if not isinstance(contracts, list):
        raise ValidationError(
            "Contracts must be an array.",
            details={"type": type(contracts).__name__},
        )

    if len(contracts) > max_batch_size:
        raise ValidationError(
            f"Maximum {max_batch_size} contracts per batch.",
            details={"count": len(contracts), "max": max_batch_size},
        )

    if not contracts:
        raise ValidationError(
            "At least one contract is required.",
            details={"count": 0},
        )

    validated = []
    for i, contract in enumerate(contracts):
        if not isinstance(contract, dict):
            raise ValidationError(
                f"Contract at index {i} must be an object.",
                details={"index": i, "type": type(contract).__name__},
            )

        if "text" not in contract:
            raise ValidationError(
                f"'text' field required for contract at index {i}.",
                details={"index": i, "field": "text"},
            )

        validated.append(contract)

    return validated