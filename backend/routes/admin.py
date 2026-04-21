"""
Admin route module.

Provides admin dashboard endpoints for viewing analytics,
managing history, and system configuration.
"""

from typing import Any, Dict, Optional, Tuple

from flask import Blueprint, jsonify, request

from backend.services.history_service import (
    clear_history,
    get_history,
    get_history_stats,
    search_history,
)
from backend.services.report_service import generate_pdf_report
from backend.utils.exceptions import APIError
from backend.utils.logger import get_logger
from backend.utils.middleware import api_key_manager, rate_limiter
from backend.utils.responses import error_response, success_response

logger = get_logger(__name__)

admin_bp = Blueprint("admin", __name__, url_prefix="/api/v1/admin")


def _require_admin_key() -> bool:
    admin_key = request.headers.get("X-Admin-Key")
    import os
    expected = os.getenv("ADMIN_KEY", "admin")

    if not admin_key or admin_key != expected:
        return False
    return True


@admin_bp.route("/dashboard", methods=["GET"])
def get_dashboard() -> Tuple:
    history_stats = get_history_stats()
    rate_stats = rate_limiter.get_usage_stats()
    api_stats = api_key_manager.get_stats()

    return success_response(
        data={
            "history": history_stats,
            "rate_limiting": rate_stats,
            "api_keys": api_stats,
            "system": {
                "version": "2.0.0",
                "environment": "production" if request.is_secure else "development",
            },
        },
        message="Dashboard data retrieved",
    )


@admin_bp.route("/history", methods=["GET"])
def get_analysis_history() -> Tuple:
    limit = request.args.get("limit", 10, type=int)
    contract_type = request.args.get("contract_type")

    if limit > 100:
        limit = 100

    records = get_history(limit, contract_type)

    return success_response(
        data={
            "records": records,
            "count": len(records),
        },
        message="History retrieved",
    )


@admin_bp.route("/history/<request_id>", methods=["GET"])
def get_history_record(request_id: str) -> Tuple:
    from backend.services.history_service import history_store

    record = history_store.get_record(request_id)

    if not record:
        return error_response(
            "Record not found",
            status_code=404,
            error_code="NOT_FOUND",
        )

    return success_response(
        data=record.to_dict(),
        message="Record retrieved",
    )


@admin_bp.route("/history/search", methods=["GET"])
def search_analysis() -> Tuple:
    query = request.args.get("q", "")
    limit = request.args.get("limit", 10, type=int)

    if not query:
        return error_response(
            "Query required",
            status_code=400,
            error_code="MISSING_QUERY",
        )

    if limit > 50:
        limit = 50

    results = search_history(query, limit)

    return success_response(
        data={
            "results": results,
            "count": len(results),
            "query": query,
        },
        message="Search completed",
    )


@admin_bp.route("/history/clear", methods=["POST"])
def clear_analysis_history() -> Tuple:
    count = clear_history()

    return success_response(
        data={"deleted": count},
        message=f"Cleared {count} records",
    )


@admin_bp.route("/report/<request_id>", methods=["GET"])
def get_analysis_report(request_id: str) -> Tuple:
    from backend.services.history_service import history_store

    record = history_store.get_record(request_id)

    if not record:
        return error_response(
            "Record not found",
            status_code=404,
            error_code="NOT_FOUND",
        )

    try:
        pdf_content = generate_pdf_report(
            record.data,
            contract_name=f"{record.contract_type} ({request_id})",
        )

        from flask import make_response

        response = make_response(pdf_content)
        response.headers["Content-Type"] = "application/pdf"
        response.headers["Content-Disposition"] = (
            f"attachment; filename=analysis_{request_id}.pdf"
        )

        return response

    except Exception as e:
        logger.error(
            "PDF generation failed",
            extra={"request_id": request_id, "error": str(e)},
        )
        return error_response(
            f"Failed to generate PDF: {str(e)}",
            status_code=500,
            error_code="GENERATION_ERROR",
        )


@admin_bp.route("/history/export", methods=["GET"])
def export_history_csv() -> Tuple:
    from backend.services.history_service import history_store

    csv_content = history_store.export_csv()

    from flask import make_response

    response = make_response(csv_content)
    response.headers["Content-Type"] = "text/csv"
    response.headers["Content-Disposition"] = (
        "attachment; filename=analysis_history.csv"
    )

    return response


@admin_bp.route("/stats/analytics", methods=["GET"])
def get_analytics() -> Tuple:
    from datetime import datetime, timedelta

    period = request.args.get("period", "7d")
    contract_type = request.args.get("contract_type")

    days_map = {
        "24h": 1,
        "7d": 7,
        "30d": 30,
        "90d": 90,
    }

    days = days_map.get(period, 7)
    start_date = datetime.now() - timedelta(days=days)

    from backend.services.history_service import history_store

    records = history_store.get_by_date_range(
        start_date,
        datetime.now(),
    )

    if contract_type:
        records = [r for r in records if r.contract_type == contract_type]

    analyses_per_day = {}
    risk_distribution = {"low": 0, "medium": 0, "high": 0, "critical": 0}
    type_distribution = {}
    rec_distribution = {"sign": 0, "negotiate": 0, "reject": 0, "review": 0}

    for record in records:
        dt = datetime.fromtimestamp(record.timestamp)
        day_key = dt.strftime("%Y-%m-%d")

        analyses_per_day[day_key] = analyses_per_day.get(day_key, 0) + 1

        risk = record.risk_level.lower()
        if risk in risk_distribution:
            risk_distribution[risk] += 1

        ctype = record.contract_type
        type_distribution[ctype] = type_distribution.get(ctype, 0) + 1

        rec = record.recommendation.lower()
        if rec in rec_distribution:
            rec_distribution[rec] += 1

    return success_response(
        data={
            "period": period,
            "total_analyses": len(records),
            "analyses_per_day": analyses_per_day,
            "risk_distribution": risk_distribution,
            "type_distribution": type_distribution,
            "recommendation_distribution": rec_distribution,
        },
        message="Analytics retrieved",
    )


@admin_bp.route("/config", methods=["GET"])
def get_config() -> Tuple:
    import os

    from config import get_config

    config = get_config()

    config_data = {
        "flask_env": config.FLASK_ENV,
        "debug": config.DEBUG,
        "max_content_length": config.MAX_CONTENT_LENGTH,
        "allowed_extensions": list(config.ALLOWED_EXTENSIONS),
        "rate_limit_per_minute": config.RATE_LIMIT_PER_MINUTE,
        "groq_model": config.GROQ_MODEL,
    }

    safe_config = {
        "flask_env": config.FLASK_ENV,
        "debug": config.DEBUG,
    }

    if os.getenv("FLASK_ENV") == "development":
        safe_config = config_data

    return success_response(
        data=safe_config,
        message="Configuration retrieved",
    )


@admin_bp.route("/health/deep", methods=["GET"])
def deep_health_check() -> Tuple:
    import os

    groq_available = False
    try:
        from groq import Groq

        api_key = os.getenv("GROQ_API_KEY")
        if api_key:
            client = Groq(api_key=api_key)
            client.models.list()
            groq_available = True
    except Exception:
        pass

    storage_ok = True
    try:
        from pathlib import Path

        storage = Path("storage/uploads")
        storage.mkdir(parents=True, exist_ok=True)
        storage_ok = storage.exists()
    except Exception:
        storage_ok = False

    status = (
        "healthy"
        if groq_available and storage_ok
        else "degraded"
    )

    return success_response(
        data={
            "status": status,
            "groq": groq_available,
            "storage": storage_ok,
            "checks": {
                "groq_api": groq_available,
                "storage_writable": storage_ok,
            },
        },
        message=f"System is {status}",
    )


@admin_bp.route("/refresh", methods=["POST"])
def refresh_services() -> Tuple:
    from backend.utils.middleware import rate_limiter

    cleaned = rate_limiter.clear_cache()

    from backend.services.history_service import history_store

    deleted = history_store.delete_old_records()

    return success_response(
        data={
            "rate_limit_cache_cleared": cleaned,
            "old_records_deleted": deleted,
        },
        message="Services refreshed",
    )