"""
Rate limiting and request tracking middleware.

Provides in-memory rate limiting, request ID tracking, and API key authentication.
"""

from __future__ import annotations

import hashlib
import time
import uuid
from dataclasses import dataclass, field
from functools import wraps
from typing import Any, Callable, Dict, Optional

from flask import Flask, g, request

from backend.utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class RateLimitConfig:
    requests_per_minute: int = 20
    requests_per_hour: int = 100
    requests_per_day: int = 1000
    burst_limit: int = 5


@dataclass
class RequestMetrics:
    request_id: str
    timestamp: float
    ip_address: str
    endpoint: str
    method: str
    user_agent: str
    response_time: float = 0.0
    status_code: int = 200
    api_key: Optional[str] = None


class RateLimiter:
    def __init__(self, config: Optional[RateLimitConfig] = None) -> None:
        self.config = config or RateLimitConfig()
        self.requests: Dict[str, list] = {}
        self.client_history: Dict[str, list] = {}

    def _get_client_key(self) -> str:
        api_key = request.headers.get("X-API-Key")
        if api_key:
            return f"api:{hashlib.sha256(api_key.encode()).hexdigest()[:16]}"
        return f"ip:{request.remote_addr}"

    def _cleanup_old_requests(self, client_key: str, requests: list, window: int) -> list:
        cutoff = time.time() - window
        return [r for r in requests if r > cutoff]

    def check_rate_limit(self) -> tuple[bool, Dict[str, Any]]:
        client_key = self._get_client_key()
        now = time.time()

        if client_key not in self.requests:
            self.requests[client_key] = []
            self.client_history[client_key] = []

        self.requests[client_key] = self._cleanup_old_requests(
            client_key, self.requests[client_key], 60
        )
        self.client_history[client_key] = self._cleanup_old_requests(
            client_key, self.client_history[client_key], 86400
        )

        if len(self.requests[client_key]) >= self.config.requests_per_minute:
            return False, {
                "error": "Rate limit exceeded",
                "limit": self.config.requests_per_minute,
                "window": "60 seconds",
                "retry_after": int(
                    60 - (now - self.requests[client_key][0])
                    if self.requests[client_key]
                    else 60
                ),
            }

        if len(self.client_history[client_key]) >= self.config.requests_per_day:
            return False, {
                "error": "Daily rate limit exceeded",
                "limit": self.config.requests_per_day,
                "window": "24 hours",
                "retry_after": 86400,
            }

        self.requests[client_key].append(now)
        self.client_history[client_key].append(now)

        remaining_minute = self.config.requests_per_minute - len(
            self.requests[client_key]
        )
        remaining_day = self.config.requests_per_day - len(
            self.client_history[client_key]
        )

        return True, {
            "remaining_minute": remaining_minute,
            "remaining_day": remaining_day,
            "limit_minute": self.config.requests_per_minute,
            "limit_day": self.config.requests_per_day,
        }

    def get_usage_stats(self) -> Dict[str, Any]:
        now = time.time()
        recent_requests = 0
        for client_key, requests in self.requests.items():
            recent_requests += len(
                [r for r in requests if r > now - 60]
            )

        return {
            "active_clients": len(self.requests),
            "requests_last_minute": recent_requests,
            "total_requests_today": sum(
                len(r) for r in self.client_history.values()
            ),
        }

    def clear_cache(self) -> int:
        """Clear all rate-limit tracking data."""
        count = len(self.requests) + len(self.client_history)
        self.requests.clear()
        self.client_history.clear()
        logger.info("Rate limiter cache cleared", extra={"entries_removed": count})
        return count


class RequestTracker:
    def __init__(self) -> None:
        self.requests: Dict[str, RequestMetrics] = {}
        self.max_history = 1000

    def start_request(self) -> None:
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())[:16]
        g.request_id = request_id

        # BUG FIX: request.user_agent is a UserAgent object, convert to str
        ua_string = str(request.user_agent) if request.user_agent else "unknown"

        metrics = RequestMetrics(
            request_id=request_id,
            timestamp=time.time(),
            ip_address=request.remote_addr or "unknown",
            endpoint=request.path,
            method=request.method,
            user_agent=ua_string,
        )
        self.requests[request_id] = metrics

        if len(self.requests) > self.max_history:
            self._cleanup_old_requests()

        logger.debug(
            "Request started",
            extra={
                "request_id": request_id,
                "endpoint": request.path,
                "method": request.method,
            },
        )

    def end_request(
        self, request_id: str, status_code: int, response_time: float
    ) -> None:
        if request_id in self.requests:
            self.requests[request_id].status_code = status_code
            self.requests[request_id].response_time = response_time

            logger.info(
                "Request completed",
                extra={
                    "request_id": request_id,
                    "status_code": status_code,
                    "response_time": f"{response_time:.3f}s",
                },
            )

    def _cleanup_old_requests(self) -> None:
        cutoff = time.time() - 3600
        self.requests = {
            k: v
            for k, v in self.requests.items()
            if v.timestamp > cutoff
        }

    def get_request_history(
        self, limit: int = 100
    ) -> list[Dict[str, Any]]:
        sorted_requests = sorted(
            self.requests.values(),
            key=lambda x: x.timestamp,
            reverse=True,
        )
        return [
            {
                "request_id": r.request_id,
                "timestamp": r.timestamp,
                "ip": r.ip_address,
                "endpoint": r.endpoint,
                "method": r.method,
                "status": r.status_code,
                "time": r.response_time,
            }
            for r in sorted_requests[:limit]
        ]


class APIKeyManager:
    def __init__(self) -> None:
        self.api_keys: Dict[str, Dict[str, Any]] = {}
        self.key_metadata: Dict[str, Dict[str, Any]] = {}

    def create_api_key(
        self,
        name: str,
        expires_in: int = 86400 * 30,
        rate_limit: Optional[int] = None,
    ) -> tuple[str, str]:
        key_id = hashlib.sha256(uuid.uuid4().bytes).hexdigest()[:32]
        secret = hashlib.sha256(uuid.uuid4().bytes).hexdigest()

        full_key = f"ca_{key_id}_{secret}"
        display_key = f"ca_{key_id[:8]}..."

        now = time.time()
        self.api_keys[display_key] = {
            "name": name,
            "created_at": now,
            "expires_at": now + expires_in,
            "rate_limit": rate_limit,
            "is_active": True,
            "requests_made": 0,
        }

        self.key_metadata[key_id] = {
            "name": name,
            "created_at": now,
        }

        logger.info(
            "API key created",
            extra={"key_name": name, "key_id": key_id[:8]},
        )

        return display_key, full_key

    def validate_api_key(self, api_key: str) -> tuple[bool, Optional[str]]:
        if not api_key:
            return False, "No API key provided"

        try:
            if api_key.startswith("ca_"):
                key_id = api_key[3:].split("_")[0]
                lookup_key = f"ca_{key_id[:8]}..."
            else:
                lookup_key = api_key

            if lookup_key not in self.api_keys:
                return False, "Invalid API key"

            key_data = self.api_keys[lookup_key]

            if not key_data.get("is_active", False):
                return False, "API key is disabled"

            if key_data.get("expires_at", 0) < time.time():
                return False, "API key has expired"

            key_data["requests_made"] = key_data.get("requests_made", 0) + 1

            return True, key_data.get("name")

        except Exception as e:
            logger.error(
                "API key validation error",
                extra={"error": str(e)},
            )
            return False, "Invalid API key format"

    def revoke_api_key(self, api_key: str) -> bool:
        if api_key in self.api_keys:
            self.api_keys[api_key]["is_active"] = False
            logger.info("API key revoked", extra={"key": api_key[:16]})
            return True
        return False

    def get_api_keys(self) -> list[Dict[str, Any]]:
        return [
            {
                "key": k,
                "name": v["name"],
                "created_at": v["created_at"],
                "expires_at": v.get("expires_at"),
                "is_active": v.get("is_active", False),
                "requests_made": v.get("requests_made", 0),
            }
            for k, v in self.api_keys.items()
        ]

    def get_stats(self) -> Dict[str, Any]:
        total_keys = len(self.api_keys)
        active_keys = sum(
            1 for v in self.api_keys.values() if v.get("is_active", False)
        )
        total_requests = sum(
            v.get("requests_made", 0) for v in self.api_keys.values()
        )

        return {
            "total_keys": total_keys,
            "active_keys": active_keys,
            "total_requests": total_requests,
        }


rate_limiter = RateLimiter()
request_tracker = RequestTracker()
api_key_manager = APIKeyManager()


def rate_limit_decorator(f: Callable) -> Callable:
    @wraps(f)
    def decorated(*args: Any, **kwargs: Any):
        allowed, info = rate_limiter.check_rate_limit()
        if not allowed:
            logger.warning(
                "Rate limit exceeded",
                extra={"client": request.remote_addr, "endpoint": request.path},
            )
            from backend.utils.responses import error_response

            return error_response(
                info["error"],
                status_code=429,
                error_code="RATE_LIMIT_EXCEEDED",
                details={
                    "retry_after": info.get("retry_after"),
                    "limit": info.get("limit"),
                },
            )

        response = f(*args, **kwargs)

        if hasattr(response, "headers"):
            response.headers["X-RateLimit-Remaining"] = str(
                info.get("remaining_minute", 0)
            )
            response.headers["X-RateLimit-Limit"] = str(
                info.get("limit_minute", 0)
            )

        return response

    return decorated


def init_middleware(app: Flask) -> None:
    app.before_request(request_tracker.start_request)

    @app.after_request
    def add_headers(response: Flask):
        request_id = getattr(g, "request_id", None)
        if request_id:
            response.headers["X-Request-ID"] = request_id

        return response


def create_rate_limiter(config: Optional[RateLimitConfig] = None) -> RateLimiter:
    return RateLimiter(config)