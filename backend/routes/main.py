"""
Main route module.

Provides the home page and static file serving.
"""

from typing import Tuple

from flask import Blueprint, render_template, url_for

main_bp = Blueprint("main", __name__)


@main_bp.route("/")
def home() -> Tuple:
    return render_template("index.html")


@main_bp.route("/about")
def about() -> str:
    return """<!DOCTYPE html>
<html>
<head><title>About ContractAI</title></head>
<body>
    <h1>ContractAI v2.0</h1>
    <p>AI-Powered Contract Analysis Platform</p>
    <p>Version: 2.0.0</p>
    <p>Features:</p>
    <ul>
        <li>Smart Document Parsing (PDF, DOCX, TXT)</li>
        <li>AI-Powered Analysis</li>
        <li>Risk Assessment</li>
        <li>Multiple Analysis Types</li>
    </ul>
</body>
</html>"""


@main_bp.route("/docs")
def docs() -> str:
    return """<!DOCTYPE html>
<html>
<head><title>API Documentation</title></head>
<body>
    <h1>ContractAI API Documentation</h1>
    <h2>Endpoints</h2>
    <ul>
        <li>POST /api/v1/analyze - Analyze contract file</li>
        <li>POST /api/v1/analyze/text - Analyze text</li>
        <li>POST /api/v1/compare - Compare contracts</li>
        <li>POST /api/v1/batch - Batch analyze</li>
        <li>GET /api/v1/health - Health check</li>
        <li>GET /api/v1/stats - Statistics</li>
    </ul>
</body>
</html>"""