"""
ContractAI — Application entry point.

Loads environment variables, builds the Flask app via the factory,
and starts the server (development) or exposes ``app`` for WSGI.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

# Load .env before importing anything that reads env vars.
load_dotenv(Path(__file__).parent / ".env")

from backend.app import create_app  # noqa: E402
from config import get_config  # noqa: E402

config = get_config(os.getenv("FLASK_ENV", "development"))
app = create_app(config)


if __name__ == "__main__":
    app.run(host=config.HOST, port=config.PORT, debug=config.DEBUG)
