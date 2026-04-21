"""
Domain-specific exceptions for ContractAI.

All custom errors inherit from :class:`ContractAIError` so they can be
caught generically and mapped to HTTP responses.
"""

from __future__ import annotations

from typing import Any, Dict, Optional


class ContractAIError(Exception):
    status_code: int = 500
    error_code: str = "internal_error"

    def __init__(
        self,
        message: str,
        status_code: Optional[int] = None,
        error_code: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if status_code is not None:
            self.status_code = status_code
        if error_code is not None:
            self.error_code = error_code
        self.details = details or {}

    def to_dict(self) -> Dict[str, Any]:
        return {
            "success": False,
            "error": self.error_code,
            "message": self.message,
            "details": self.details,
        }

    def __str__(self) -> str:
        return f"{self.error_code}: {self.message}"


class APIError(ContractAIError):
    def __init__(
        self,
        message: str,
        status_code: int = 500,
        error_code: str = "INTERNAL_ERROR",
        extra: Optional[Dict[str, Any]] = None,
    ):
        super().__init__(
            message,
            status_code=status_code,
            error_code=error_code,
            details=extra,
        )


class ValidationError(ContractAIError):
    status_code = 400
    error_code = "validation_error"

    def __init__(
        self,
        message: str,
        field: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
    ):
        self.field = field
        extra = details or {}
        if field:
            extra["field"] = field

        super().__init__(
            message,
            status_code=400,
            error_code="validation_error",
            details=extra,
        )


class UnsupportedFileError(ContractAIError):
    status_code = 415
    error_code = "unsupported_file"


class FileTooLargeError(ContractAIError):
    status_code = 413
    error_code = "file_too_large"


class DocumentParseError(ContractAIError):
    status_code = 422
    error_code = "document_parse_error"


class EmptyDocumentError(ContractAIError):
    status_code = 422
    error_code = "empty_document"


class AIServiceError(ContractAIError):
    status_code = 502
    error_code = "ai_service_error"


class AIResponseError(ContractAIError):
    status_code = 502
    error_code = "ai_response_error"


class RateLimitError(ContractAIError):
    status_code = 429
    error_code = "rate_limited"

    def __init__(
        self,
        message: str = "Rate limit exceeded",
        retry_after: Optional[int] = None,
        details: Optional[Dict[str, Any]] = None,
    ):
        self.retry_after = retry_after
        extra = details or {}
        if retry_after:
            extra["retry_after"] = retry_after

        super().__init__(
            message,
            status_code=429,
            error_code="rate_limited",
            details=extra,
        )


class AuthenticationError(ContractAIError):
    status_code = 401
    error_code = "authentication_failed"

    def __init__(
        self,
        message: str = "Authentication failed",
        details: Optional[Dict[str, Any]] = None,
    ):
        super().__init__(
            message,
            status_code=401,
            error_code="authentication_failed",
            details=details,
        )


class AuthorizationError(ContractAIError):
    status_code = 403
    error_code = "authorization_failed"

    def __init__(
        self,
        message: str = "Insufficient permissions",
        details: Optional[Dict[str, Any]] = None,
    ):
        super().__init__(
            message,
            status_code=403,
            error_code="authorization_failed",
            details=details,
        )