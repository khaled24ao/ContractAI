"""
Security middleware module.

Provides security headers, input sanitization, and other security utilities.
Rate limiting is handled exclusively by the middleware module to avoid duplication.
"""

from __future__ import annotations

import hashlib
import os
import re
import time
from typing import Any, Callable, Dict, Optional

from flask import Flask, Request, request

from backend.utils.logger import get_logger

logger = get_logger(__name__)


SECURITY_HEADERS: Dict[str, str] = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "X-XSS-Protection": "1; mode=block",
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "geolocation=(), microphone=(), camera=()",
}

DANGEROUS_PATTERNS = [
    r"<script[^>]*>.*?</script>",
    r"javascript:",
    r"on\w+\s*=",
    r"<iframe[^>]*>",
    r"eval\s*\(",
    r"expression\s*\(",
]


class SecurityMiddleware:
    def __init__(self, app: Optional[Flask] = None) -> None:
        self.app = app
        self.dangerous_patterns = [re.compile(p, re.IGNORECASE) for p in DANGEROUS_PATTERNS]

    def init_app(self, app: Flask) -> None:
        self.app = app
        self._register_handlers()

    def _register_handlers(self) -> None:
        if not self.app:
            return

        @self.app.after_request
        def add_security_headers(response):
            for header, value in SECURITY_HEADERS.items():
                response.headers[header] = value

            response.headers["X-API-Version"] = "2.0.0"
            response.headers["X-Content-Security-Policy"] = "frame-ancestors 'none'"

            return response

        # BUG FIX: Removed duplicate rate-limiter that was here.
        # Rate limiting is handled exclusively in middleware.py to prevent
        # double-counting and inconsistent 429 responses (plain-text vs JSON).

        @self.app.before_request
        def sanitize_input():
            if request.is_json:
                self._sanitize_request_data(request.json)
            if request.form:
                self._sanitize_request_data(request.form)

    def _sanitize_request_data(self, data: Any) -> None:
        if not data:
            return

        try:
            if hasattr(data, "to_dict"):
                data_dict = data.to_dict()
            elif isinstance(data, dict):
                data_dict = data
            else:
                return

            self._check_for_dangers(data_dict)
        except Exception:
            pass

    def _check_for_dangers(self, data: Dict[str, Any], path: str = "") -> None:
        for key, value in data.items():
            current_path = f"{path}.{key}" if path else key

            if isinstance(value, str):
                for pattern in self.dangerous_patterns:
                    if pattern.search(value):
                        logger.warning(
                            "Dangerous input detected",
                            extra={
                                "path": current_path,
                                "pattern": pattern.pattern,
                            },
                        )

            elif isinstance(value, dict):
                self._check_for_dangers(value, current_path)

    def encrypt_api_key(self, api_key: str) -> str:
        salt = os.getenv("ENCRYPTION_SALT", "contractai_default_salt")
        return hashlib.pbkdf2_hmac(
            "sha256",
            api_key.encode(),
            salt.encode(),
            100000,
        ).hex()

    def generate_token(self) -> str:
        random_data = f"{time.time()}{os.urandom(32)}"
        return hashlib.sha256(random_data.encode()).hexdigest()

    def verify_token(self, token: str, expected: str) -> bool:
        return (
            token == expected
            or token
            == hashlib.sha256(expected.encode()).hexdigest()
        )


security_middleware = SecurityMiddleware()


def init_security(app: Flask) -> None:
    security_middleware.init_app(app)


def sanitize_input(data: Dict[str, Any]) -> Dict[str, Any]:
    if not data:
        return {}

    cleaned = {}
    for key, value in data.items():
        if isinstance(value, str):
            cleaned[key] = (
                value.replace("<", "&lt;")
                .replace(">", "&gt;")
                .replace('"', "&quot;")
                .replace("'", "&#x27;")
            )
        else:
            cleaned[key] = value

    return cleaned


def validate_csrf_token(token: str, session_token: str) -> bool:
    if not token or not session_token:
        return False

    if len(token) < 32:
        return False

    try:
        return security_middleware.verify_token(token, session_token)
    except Exception:
        return False


def generate_csrf_token() -> str:
    return security_middleware.generate_token()