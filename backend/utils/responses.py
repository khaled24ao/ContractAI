"""
Response helpers for consistent JSON API output.
"""

from __future__ import annotations

import time
import uuid
from typing import Any, Optional

from flask import g, jsonify, request


def _request_id() -> str:
    rid = getattr(g, "request_id", None)
    if not rid:
        rid = request.headers.get("X-Request-ID") or uuid.uuid4().hex
        g.request_id = rid
    return rid


def success_response(
    data: Any = None,
    *,
    message: Optional[str] = None,
    status_code: int = 200,
    meta: Optional[dict[str, Any]] = None,
    request_id: Optional[str] = None,
):
    payload: dict[str, Any] = {
        "success": True,
        "request_id": request_id or _request_id(),
        "timestamp": int(time.time()),
    }
    if message:
        payload["message"] = message
    if data is not None:
        payload["data"] = data
    if meta:
        payload["meta"] = meta

    response = jsonify(payload)
    response.status_code = status_code
    return response


def error_response(
    message: str,
    *,
    status_code: int = 400,
    error_code: str = "error",
    details: Optional[dict[str, Any]] = None,
):
    payload: dict[str, Any] = {
        "success": False,
        "error": error_code,
        "message": message,
        "request_id": _request_id(),
        "timestamp": int(time.time()),
    }
    if details:
        payload["details"] = details

    response = jsonify(payload)
    response.status_code = status_code
    return response
