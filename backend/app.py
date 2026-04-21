"""
Backend application factory.

Creates and configures the Flask application instance using the factory pattern.
Registers all blueprints, extensions, middleware, and error handlers.
"""

import os
from pathlib import Path
from typing import Any, Optional

from flask import Flask, jsonify, request
from flask_cors import CORS

from backend.routes.analyze import analyze_bp
from backend.routes.admin import admin_bp
from backend.routes.main import main_bp
from backend.utils.exceptions import APIError, ValidationError
from backend.utils.logger import get_logger
from backend.utils.middleware import init_middleware, rate_limiter
from backend.utils.security import init_security

logger = get_logger(__name__)


def create_app(config: Optional[Any] = None) -> Flask:
    app = Flask(
        __name__,
        template_folder="../templates",
        static_folder="../static",
    )

    if config is None:
        from config import DevelopmentConfig

        config = DevelopmentConfig()

    _configure_app(app, config)
    _register_extensions(app)
    _register_blueprints(app)
    _register_middleware(app)
    _register_error_handlers(app)
    _register_commands(app)

    logger.info(
        "ContractAI application initialized",
        extra={
            "environment": config.FLASK_ENV,
            "debug": config.DEBUG,
            "version": "2.0.0",
        },
    )

    return app


def _configure_app(app: Flask, config: Any) -> None:
    app.config["SECRET_KEY"] = config.SECRET_KEY or os.urandom(24).hex()
    app.config["DEBUG"] = config.DEBUG
    app.config["TESTING"] = config.TESTING
    app.config["MAX_CONTENT_LENGTH"] = config.MAX_CONTENT_LENGTH

    upload_dir = Path(config.UPLOAD_DIR)
    upload_dir.mkdir(parents=True, exist_ok=True)
    app.config["UPLOAD_FOLDER"] = str(upload_dir)
    app.config["ALLOWED_EXTENSIONS"] = config.ALLOWED_EXTENSIONS

    app.config["GROQ_API_KEY"] = config.GROQ_API_KEY
    app.config["GROQ_MODEL"] = config.GROQ_MODEL
    app.config["GROQ_MAX_TOKENS"] = config.GROQ_MAX_TOKENS
    app.config["GROQ_TEMPERATURE"] = config.GROQ_TEMPERATURE
    app.config["GROQ_TIMEOUT"] = config.GROQ_TIMEOUT
    app.config["GROQ_MAX_RETRIES"] = config.GROQ_MAX_RETRIES

    logger.debug("Application configuration complete")


def _register_extensions(app: Flask) -> None:
    CORS(
        app,
        resources={
            r"/api/*": {
                "origins": "*",
                "methods": ["GET", "POST", "PUT", "DELETE", "OPTIONS"],
                "allow_headers": [
                    "Content-Type",
                    "X-API-Key",
                    "X-Request-ID",
                    "Authorization",
                ],
            }
        },
    )

    logger.debug("Extensions registered")


def _register_blueprints(app: Flask) -> None:
    app.register_blueprint(analyze_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(main_bp)

    logger.debug("Blueprints registered")


def _register_middleware(app: Flask) -> None:
    init_middleware(app)
    init_security(app)

    @app.before_request
    def before_request():
        from flask import g
        import time

        g.start_time = time.time()

    @app.after_request
    def after_request(response):
        from flask import g

        if hasattr(g, "start_time"):
            import time

            elapsed = time.time() - g.start_time
            response.headers["X-Response-Time"] = f"{elapsed:.3f}s"

        response.headers["X-API-Version"] = "2.0.0"
        response.headers["X-Content-Type-Options"] = "nosniff"

        return response

    logger.debug("Middleware registered")


def _register_error_handlers(app: Flask) -> None:
    @app.errorhandler(APIError)
    def handle_api_error(error: APIError):
        logger.warning(
            "API error",
            extra={
                "error": str(error),
                "error_code": error.error_code,
            },
        )
        return jsonify(error.to_dict()), error.status_code

    @app.errorhandler(ValidationError)
    def handle_validation_error(error: ValidationError):
        logger.warning(
            "Validation error",
            extra={"error": str(error)},
        )
        return jsonify(error.to_dict()), 400

    @app.errorhandler(400)
    def bad_request(error: Any):
        logger.warning("Bad request", extra={"error": str(error)})
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Bad request",
                    "message": str(error),
                    "error_code": "BAD_REQUEST",
                }
            ),
            400,
        )

    @app.errorhandler(404)
    def not_found(error: Any):
        logger.warning("Resource not found", extra={"error": str(error)})
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Not found",
                    "message": str(error),
                    "error_code": "NOT_FOUND",
                }
            ),
            404,
        )

    @app.errorhandler(405)
    def method_not_allowed(error: Any):
        logger.warning("Method not allowed", extra={"error": str(error)})
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Method not allowed",
                    "message": str(error),
                    "error_code": "METHOD_NOT_ALLOWED",
                }
            ),
            405,
        )

    @app.errorhandler(413)
    def request_entity_too_large(error: Any):
        logger.warning("File too large", extra={"error": str(error)})
        return (
            jsonify(
                {
                    "success": False,
                    "error": "File too large",
                    "message": "The uploaded file exceeds the maximum allowed size",
                    "error_code": "FILE_TOO_LARGE",
                }
            ),
            413,
        )

    @app.errorhandler(429)
    def rate_limit_exceeded(error: Any):
        logger.warning("Rate limit exceeded", extra={"error": str(error)})
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Rate limit exceeded",
                    "message": "Too many requests. Please try again later.",
                    "error_code": "RATE_LIMIT_EXCEEDED",
                }
            ),
            429,
        )

    @app.errorhandler(500)
    def internal_error(error: Any):
        logger.error("Internal server error", extra={"error": str(error)})
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Internal server error",
                    "message": "An unexpected error occurred",
                    "error_code": "INTERNAL_ERROR",
                }
            ),
            500,
        )

    @app.errorhandler(503)
    def service_unavailable(error: Any):
        logger.error("Service unavailable", extra={"error": str(error)})
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Service unavailable",
                    "message": "The service is temporarily unavailable",
                    "error_code": "SERVICE_UNAVAILABLE",
                }
            ),
            503,
        )

    logger.debug("Error handlers registered")


def _register_commands(app: Flask) -> None:
    @app.cli.command("init-db")
    def init_db():
        logger.info("Database initialization requested (no-op for this project)")

    @app.cli.command("clear-cache")
    def clear_cache():
        count = rate_limiter.clear_cache()
        logger.info("Cache cleared", extra={"entries_removed": count})

    logger.debug("CLI commands registered")