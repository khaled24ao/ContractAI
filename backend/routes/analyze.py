"""
Analyze route module.

Provides API endpoints for contract analysis operations.
Includes authentication, rate limiting, batch processing,
webhooks, contract comparison, and ML-enhanced analysis features.
"""

import os
import uuid
from pathlib import Path
from typing import Any, Dict, Final, List, Optional, Tuple

from flask import Blueprint, current_app, jsonify, request, g

from backend.services.analysis_service import (
    AnalysisError,
    AnalysisRequest,
    analyze_batch,
    analyze_contract,
    compare_contracts,
)
from backend.services.pdf_service import extract_text
from backend.utils.exceptions import ValidationError
from backend.utils.logger import get_logger
from backend.utils.middleware import api_key_manager, rate_limit_decorator
from backend.utils.responses import error_response, success_response
from backend.utils.validators import (
    validate_contract_type,
    validate_file,
    validate_text,
)

logger = get_logger(__name__)

analyze_bp = Blueprint("analyze", __name__, url_prefix="/api/v1")

MAX_FILE_SIZE: Final[int] = 16 * 1024 * 1024
ALLOWED_EXTENSIONS: Final[set] = {"pdf", "docx", "txt"}
VALID_CONTRACT_TYPES: Final[set] = {
    "employment",
    "rental",
    "service",
    "nda",
    "loan",
    "partnership",
    "sales",
    "license",
    "other",
}
VALID_ANALYSIS_TYPES: Final[set] = {
    "full",
    "quick",
    "risk",
    "legal",
    "financial",
    "compliance",
}


def _validate_file(file: Any) -> Tuple[bool, str]:
    if not file or file.filename == "":
        return False, "No file provided"

    filename = file.filename
    extension = Path(filename).suffix.lstrip(".").lower()

    if extension not in ALLOWED_EXTENSIONS:
        return False, f"Invalid file type. Allowed: {', '.join(ALLOWED_EXTENSIONS)}"

    file.seek(0, os.SEEK_END)
    size = file.tell()
    file.seek(0)

    if size > MAX_FILE_SIZE:
        return False, f"File too large. Max size: {MAX_FILE_SIZE // (1024 * 1024)}MB"

    if size == 0:
        return False, "Empty file"

    return True, ""


def _validate_contract_type(contract_type: str) -> str:
    normalized = contract_type.lower().strip() if contract_type else "other"
    return normalized if normalized in VALID_CONTRACT_TYPES else "other"


def _validate_analysis_type(analysis_type: str) -> str:
    normalized = analysis_type.lower().strip() if analysis_type else "full"
    return normalized if normalized in VALID_ANALYSIS_TYPES else "full"


def _save_file(file: Any) -> Path:
    upload_dir = Path(current_app.config.get("UPLOAD_FOLDER", "storage/uploads"))
    upload_dir.mkdir(parents=True, exist_ok=True)

    unique_filename = f"{uuid.uuid4().hex}_{file.filename}"
    file_path = upload_dir / unique_filename

    file.save(str(file_path))
    logger.info("File saved", extra={"path": str(file_path)})

    return file_path


def _delete_file(file_path: Path) -> None:
    try:
        if file_path.exists():
            file_path.unlink()
            logger.info("File deleted", extra={"path": str(file_path)})
    except Exception as e:
        logger.warning(
            "Failed to delete file",
            extra={"path": str(file_path), "error": str(e)},
        )


def _run_ml_pipeline(text: str, contract_type: str) -> Dict[str, Any]:
    """Run the full ML/NLP analysis pipeline on extracted text.

    Gracefully degrades: each service is tried independently so one
    failure doesn't block the others.
    """
    ml_results: Dict[str, Any] = {}

    # NLP Analysis
    try:
        from backend.services.nlp_service import analyze_text

        nlp_result = analyze_text(text)
        ml_results["nlp_analysis"] = nlp_result.to_dict()
    except Exception as e:
        logger.warning(f"NLP analysis failed: {e}")
        ml_results["nlp_analysis"] = None

    # Readability Analysis
    try:
        from backend.services.readability_service import analyze_readability

        read_result = analyze_readability(text)
        ml_results["readability"] = read_result.to_dict()
    except Exception as e:
        logger.warning(f"Readability analysis failed: {e}")
        ml_results["readability"] = None

    # Similarity Analysis
    try:
        from backend.services.similarity_service import analyze_similarity
        import re

        clauses = re.split(r"\n\s*\n|\n\s*\d+[\.\)]\s", text)
        clauses = [c.strip() for c in clauses if c.strip() and len(c.strip()) > 30]
        sim_result = analyze_similarity(clauses)
        ml_results["similarity"] = sim_result.to_dict()
    except Exception as e:
        logger.warning(f"Similarity analysis failed: {e}")
        ml_results["similarity"] = None

    # Template Compliance
    try:
        from backend.services.template_service import analyze_template_compliance

        template_result = analyze_template_compliance(text, contract_type)
        ml_results["template_compliance"] = template_result.to_dict()
    except Exception as e:
        logger.warning(f"Template analysis failed: {e}")
        ml_results["template_compliance"] = None

    # Embedding (optional)
    try:
        from backend.services.embedding_service import compute_embeddings, is_available

        if is_available():
            emb_result = compute_embeddings(text)
            ml_results["embeddings"] = emb_result.to_dict()
        else:
            import hashlib
            ml_results["embeddings"] = {
                "embedding_available": False,
                "contract_fingerprint": hashlib.sha256(text.encode()).hexdigest()[:16],
            }
    except Exception as e:
        logger.warning(f"Embedding analysis failed: {e}")
        ml_results["embeddings"] = None

    return ml_results


def _run_risk_engine(ai_risk_score: float, ml_results: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Run the ensemble risk engine on collected ML signals."""
    try:
        from backend.services.risk_engine import compute_ensemble_risk

        assessment = compute_ensemble_risk(
            ai_risk_score=ai_risk_score,
            nlp_analysis=ml_results.get("nlp_analysis"),
            similarity_analysis=ml_results.get("similarity"),
            readability_analysis=ml_results.get("readability"),
        )
        return assessment.to_dict()
    except Exception as e:
        logger.warning(f"Risk engine failed: {e}")
        return None


@analyze_bp.route("/analyze", methods=["POST"])
@rate_limit_decorator
def analyze_contract_endpoint() -> Tuple:
    file = request.files.get("file")

    is_valid, error_msg = _validate_file(file)
    if not is_valid:
        logger.warning("File validation failed", extra={"error": error_msg})
        return error_response(error_msg, status_code=400, error_code="INVALID_FILE")

    contract_type = _validate_contract_type(request.form.get("contract_type", "other"))
    analysis_type = _validate_analysis_type(request.form.get("analysis_type", "full"))
    webhook_url = request.form.get("webhook_url")
    custom_prompt = request.form.get("custom_prompt")

    file_path = None
    try:
        file_path = _save_file(file)
        logger.info(
            "Processing file",
            extra={
                "upload_filename": file.filename,
                "contract_type": contract_type,
                "analysis_type": analysis_type,
                "size": file_path.stat().st_size,
            },
        )

        text = extract_text(str(file_path))
        logger.info("Text extracted", extra={"text_length": len(text)})

        result = analyze_contract(text, contract_type, analysis_type, custom_prompt)

        # Run ML pipeline
        ml_results = _run_ml_pipeline(text, contract_type)
        result["ml_analysis"] = ml_results

        # Run ensemble risk engine
        ai_risk = result.get("risk_score", 5)
        ensemble = _run_risk_engine(float(ai_risk), ml_results)
        if ensemble:
            result["ensemble_risk"] = ensemble

        logger.info(
            "Analysis complete",
            extra={
                "request_id": result.get("request_id"),
                "contract_type": result.get("contract_type"),
                "risk_level": result.get("risk_level"),
                "risk_score": result.get("risk_score"),
                "recommendation": result.get("recommendation"),
            },
        )

        return success_response(
            data=result,
            message="Analysis completed successfully",
            request_id=result.get("request_id"),
        )

    except ValidationError as e:
        logger.error("Validation error", extra={"error": str(e)})
        return error_response(
            str(e),
            status_code=400,
            error_code="VALIDATION_ERROR",
        )

    except ValueError as e:
        logger.error("Text extraction failed", extra={"error": str(e)})
        return error_response(
            f"Failed to extract text: {str(e)}",
            status_code=400,
            error_code="EXTRACTION_ERROR",
        )

    except AnalysisError as e:
        logger.error("Analysis failed", exc_info=True, extra={"error": str(e)})
        return error_response(
            f"Analysis failed: {str(e)}",
            status_code=500,
            error_code="ANALYSIS_ERROR",
        )

    except Exception as e:
        logger.error("Unexpected error", exc_info=True, extra={"error": str(e)})
        return error_response(
            f"An unexpected error occurred: {str(e)}",
            status_code=500,
            error_code="INTERNAL_ERROR",
        )

    finally:
        if file_path:
            _delete_file(file_path)


@analyze_bp.route("/analyze/text", methods=["POST"])
@rate_limit_decorator
def analyze_text_endpoint() -> Tuple:
    data = request.get_json()
    if not data:
        return error_response(
            "Request body required",
            status_code=400,
            error_code="INVALID_REQUEST",
        )

    text = data.get("text", "").strip()
    if not text:
        return error_response(
            "Text content required",
            status_code=400,
            error_code="MISSING_TEXT",
        )

    if len(text) > 50000:
        return error_response(
            "Text too long. Maximum 50000 characters",
            status_code=400,
            error_code="TEXT_TOO_LONG",
        )

    contract_type = _validate_contract_type(data.get("contract_type", "other"))
    analysis_type = _validate_analysis_type(data.get("analysis_type", "full"))
    webhook_url = data.get("webhook_url")
    custom_prompt = data.get("custom_prompt")

    try:
        result = analyze_contract(
            text,
            contract_type,
            analysis_type,
            custom_prompt,
        )

        # Run ML pipeline
        ml_results = _run_ml_pipeline(text, contract_type)
        result["ml_analysis"] = ml_results

        # Run ensemble risk engine
        ai_risk = result.get("risk_score", 5)
        ensemble = _run_risk_engine(float(ai_risk), ml_results)
        if ensemble:
            result["ensemble_risk"] = ensemble

        logger.info(
            "Text analysis complete",
            extra={
                "request_id": result.get("request_id"),
                "text_length": len(text),
            },
        )

        if webhook_url:
            from backend.services.analysis_service import _send_webhook

            webhook_secret = data.get("webhook_secret")
            _send_webhook(webhook_url, result, webhook_secret)

        return success_response(
            data=result,
            message="Analysis completed successfully",
            request_id=result.get("request_id"),
        )

    except AnalysisError as e:
        logger.error("Analysis failed", exc_info=True, extra={"error": str(e)})
        return error_response(
            f"Analysis failed: {str(e)}",
            status_code=500,
            error_code="ANALYSIS_ERROR",
        )

    except Exception as e:
        logger.error("Unexpected error", exc_info=True, extra={"error": str(e)})
        return error_response(
            f"An unexpected error occurred: {str(e)}",
            status_code=500,
            error_code="INTERNAL_ERROR",
        )


@analyze_bp.route("/compare", methods=["POST"])
@rate_limit_decorator
def compare_contracts_endpoint() -> Tuple:
    data = request.get_json()
    if not data:
        return error_response(
            "Request body required",
            status_code=400,
            error_code="INVALID_REQUEST",
        )

    original_text = data.get("original_text", "").strip()
    new_text = data.get("new_text", "").strip()

    if not original_text:
        return error_response(
            "Original text required",
            status_code=400,
            error_code="MISSING_ORIGINAL_TEXT",
        )

    if not new_text:
        return error_response(
            "New text required",
            status_code=400,
            error_code="MISSING_NEW_TEXT",
        )

    contract_type = _validate_contract_type(data.get("contract_type", "other"))

    try:
        result = compare_contracts(original_text, new_text, contract_type)

        logger.info(
            "Contract comparison complete",
            extra={
                "request_id": result.get("request_id"),
                "contract_type": contract_type,
            },
        )

        return success_response(
            data=result,
            message="Comparison completed successfully",
            request_id=result.get("request_id"),
        )

    except AnalysisError as e:
        logger.error("Comparison failed", exc_info=True, extra={"error": str(e)})
        return error_response(
            f"Comparison failed: {str(e)}",
            status_code=500,
            error_code="COMPARISON_ERROR",
        )

    except Exception as e:
        logger.error("Unexpected error", exc_info=True, extra={"error": str(e)})
        return error_response(
            f"An unexpected error occurred: {str(e)}",
            status_code=500,
            error_code="INTERNAL_ERROR",
        )


@analyze_bp.route("/batch", methods=["POST"])
@rate_limit_decorator
def batch_analyze_endpoint() -> Tuple:
    data = request.get_json()
    if not data:
        return error_response(
            "Request body required",
            status_code=400,
            error_code="INVALID_REQUEST",
        )

    contracts = data.get("contracts", [])
    if not contracts or not isinstance(contracts, list):
        return error_response(
            "Contracts array required",
            status_code=400,
            error_code="MISSING_CONTRACTS",
        )

    if len(contracts) > 10:
        return error_response(
            "Maximum 10 contracts per batch",
            status_code=400,
            error_code="BATCH_TOO_LARGE",
        )

    requests_list = []
    for i, contract in enumerate(contracts):
        if not isinstance(contract, dict):
            return error_response(
                f"Invalid contract at index {i}",
                status_code=400,
                error_code="INVALID_CONTRACT",
            )

        text = contract.get("text", "").strip()
        if not text:
            return error_response(
                f"Text required for contract at index {i}",
                status_code=400,
                error_code="MISSING_TEXT",
            )

        requests_list.append(
            AnalysisRequest(
                text=text,
                contract_type=_validate_contract_type(
                    contract.get("contract_type", "other")
                ),
                analysis_type=_validate_analysis_type(
                    contract.get("analysis_type", "full")
                ),
                custom_prompt=contract.get("custom_prompt"),
                webhook_url=contract.get("webhook_url"),
                webhook_secret=contract.get("webhook_secret"),
            )
        )

    try:
        batch_result = analyze_batch(requests_list)

        return success_response(
            data={
                "results": [
                    {
                        "success": r.success,
                        "data": r.data,
                        "error": r.error,
                        "request_id": r.request_id,
                    }
                    for r in batch_result.results
                ],
                "total_processed": batch_result.total_processed,
                "failed": batch_result.failed,
                "succeeded": batch_result.total_processed - batch_result.failed,
            },
            message=f"Batch processing complete: {batch_result.total_processed - batch_result.failed}/{batch_result.total_processed} succeeded",
        )

    except Exception as e:
        logger.error("Batch processing failed", extra={"error": str(e)})
        return error_response(
            f"Batch processing failed: {str(e)}",
            status_code=500,
            error_code="BATCH_ERROR",
        )


@analyze_bp.route("/health", methods=["GET"])
def health_check() -> Tuple:
    groq_available = False
    api_key = os.getenv("GROQ_API_KEY") or current_app.config.get("GROQ_API_KEY")

    if api_key:
        try:
            from groq import Groq

            client = Groq(api_key=api_key)
            client.models.list()
            groq_available = True
        except Exception as e:
            logger.warning("Groq health check failed", extra={"error": str(e)})

    # Check ML services availability
    ml_status = {}
    try:
        from backend.services.nlp_service import _get_nlp
        ml_status["nlp"] = _get_nlp() is not None
    except Exception:
        ml_status["nlp"] = False

    try:
        from backend.services.embedding_service import is_available
        ml_status["embeddings"] = is_available()
    except Exception:
        ml_status["embeddings"] = False

    ml_status["readability"] = True
    ml_status["similarity"] = True
    ml_status["risk_engine"] = True
    ml_status["template_matching"] = True

    return success_response(
        data={
            "status": "ok" if groq_available else "degraded",
            "groq": groq_available,
            "ml_services": ml_status,
            "version": "2.0.0",
        },
        message="Service is running",
    )


@analyze_bp.route("/stats", methods=["GET"])
def get_stats() -> Tuple:
    from backend.utils.middleware import rate_limiter

    return success_response(
        data={
            "rate_limit": rate_limiter.get_usage_stats(),
            "api_keys": api_key_manager.get_stats(),
        },
        message="Service stats",
    )


@analyze_bp.route("/api-keys", methods=["POST"])
def create_api_key() -> Tuple:
    data = request.get_json() or {}
    name = data.get("name", "default")
    expires_in = data.get("expires_in", 86400 * 30)
    rate_limit = data.get("rate_limit")

    display_key, full_key = api_key_manager.create_api_key(
        name=name,
        expires_in=expires_in,
        rate_limit=rate_limit,
    )

    return success_response(
        data={
            "api_key": full_key,
            "display_key": display_key,
            "name": name,
            "expires_in": expires_in,
            "note": "Save this key - it cannot be retrieved again",
        },
        message="API key created successfully",
        status_code=201,
    )


@analyze_bp.route("/api-keys", methods=["GET"])
def list_api_keys() -> Tuple:
    return success_response(
        data={"api_keys": api_key_manager.get_api_keys()},
        message="API keys retrieved",
    )


@analyze_bp.route("/api-keys/<key>", methods=["DELETE"])
def revoke_api_key(key: str) -> Tuple:
    success = api_key_manager.revoke_api_key(key)
    if success:
        return success_response(
            message="API key revoked successfully",
        )
    return error_response(
        "API key not found",
        status_code=404,
        error_code="KEY_NOT_FOUND",
    )


@analyze_bp.route("/models", methods=["GET"])
def list_models() -> Tuple:
    api_key = os.getenv("GROQ_API_KEY") or current_app.config.get("GROQ_API_KEY")

    if not api_key:
        return error_response(
            "GROQ_API_KEY not configured",
            status_code=500,
            error_code="CONFIG_ERROR",
        )

    try:
        from groq import Groq

        client = Groq(api_key=api_key)
        models = client.models.list()

        return success_response(
            data={
                "models": [
                    {
                        "id": m.id,
                        "created": m.created,
                        "owned_by": m.owned_by,
                    }
                    for m in models.data
                    if m.id.startswith("llama")
                ]
            },
            message="Models retrieved",
        )

    except Exception as e:
        logger.error("Failed to list models", extra={"error": str(e)})
        return error_response(
            f"Failed to list models: {str(e)}",
            status_code=500,
            error_code="MODEL_LIST_ERROR",
        )


@analyze_bp.route("/", methods=["GET"])
def api_info() -> Tuple:
    return success_response(
        data={
            "name": "ContractAI API",
            "version": "2.0.0",
            "description": "AI-powered contract analysis service with ML/NLP pipeline",
            "ml_features": [
                "NLP entity extraction (spaCy)",
                "TF-IDF clause similarity",
                "Ensemble risk scoring",
                "Readability analysis",
                "Template compliance",
                "Clause anomaly detection",
                "Language detection",
            ],
            "endpoints": {
                "POST /api/v1/analyze": "Analyze contract from file",
                "POST /api/v1/analyze/text": "Analyze contract from text",
                "POST /api/v1/compare": "Compare two contracts",
                "POST /api/v1/batch": "Batch analyze multiple contracts",
                "GET /api/v1/health": "Health check",
                "GET /api/v1/stats": "Service statistics",
                "POST /api/v1/api-keys": "Create API key",
                "GET /api/v1/models": "List available models",
            },
            "contract_types": sorted(VALID_CONTRACT_TYPES),
            "analysis_types": sorted(VALID_ANALYSIS_TYPES),
        },
        message="ContractAI API v2.0.0",
    )