"""
Analysis Service module.

Provides contract analysis with webhook support, batch processing,
caching, and comparison features.
"""

from __future__ import annotations

import hashlib
import json
import time
import uuid
from dataclasses import dataclass, field as dataclass_field
from typing import Any, Callable, Dict, List, Optional

from groq import Groq

from backend.utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class AnalysisRequest:
    text: str
    contract_type: str
    analysis_type: str = "full"
    custom_prompt: Optional[str] = None
    webhook_url: Optional[str] = None
    webhook_secret: Optional[str] = None
    _skip: bool = dataclass_field(default=False, repr=False)

    def __post_init__(self):
        pass


@dataclass
class AnalysisResponse:
    success: bool
    data: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    request_id: str = ""
    processing_time: float = 0.0
    tokens_used: int = 0


@dataclass
class BatchResult:
    success: bool
    results: List[AnalysisResponse] = dataclass_field(default_factory=list)
    total_processed: int = 0
    failed: int = 0


ANALYSIS_PROMPT_TEMPLATE: str = """You are an expert legal analyst and contract lawyer with 20+ years of experience.
Analyze this contract carefully and return valid JSON only:

{{
  "contract_type": "{contract_type}",
  "summary": "3 sentences, plain English",
  "risk_level": "low/medium/high/critical",
  "risk_score": 1-10,
  "risk_factors": ["risk factors"],
  "dangerous_clauses": [
    {{"clause": "clause", "reason": "reason", "severity": "low/medium/high"}}
  ],
  "missing_clauses": ["missing clauses"],
  "key_obligations": {{
    "party_a": ["obligations"],
    "party_b": ["obligations"]
  }},
  "important_dates": [
    {{"event": "event", "date": "date"}}
  ],
  "financial_terms": ["financial terms"],
  "termination_conditions": ["termination conditions"],
  "questions_to_ask": ["5 questions"],
  "recommendation": "sign/negotiate/reject",
  "recommendation_reason": "reason"
}}

Contract Type: {contract_type}
Contract Text: {text}"""

MAX_CONTRACT_LENGTH: int = 30000

# Module-level shared Groq client for connection reuse
_groq_client: Optional[Groq] = None
_last_api_key: Optional[str] = None


def _get_groq_client(api_key: str) -> Groq:
    """Return a shared Groq client instance for connection reuse."""
    global _groq_client, _last_api_key
    if _groq_client is None or _last_api_key != api_key:
        _groq_client = Groq(api_key=api_key)
        _last_api_key = api_key
    return _groq_client


class AnalysisError(Exception):
    """Custom exception for analysis errors."""

    pass


def analyze_contract(
    text: str,
    contract_type: str,
    analysis_type: str = "full",
    custom_prompt: Optional[str] = None,
    api_key: Optional[str] = None,
) -> Dict[str, Any]:
    if not text or not text.strip():
        logger.error("Empty contract text provided")
        raise AnalysisError("Contract text cannot be empty")

    if not contract_type or not contract_type.strip():
        logger.error("Empty contract type provided")
        raise AnalysisError("Contract type cannot be empty")

    truncated_text = text[:MAX_CONTRACT_LENGTH]
    request_id = hashlib.sha256(f"{time.time()}{text[:100]}".encode()).hexdigest()[:16]

    logger.info(
        "Starting contract analysis",
        extra={
            "request_id": request_id,
            "contract_type": contract_type,
            "text_length": len(text),
            "truncated_length": len(truncated_text),
            "analysis_type": analysis_type,
        },
    )

    if not api_key:
        api_key = _get_api_key()

    if not api_key:
        logger.error("GROQ_API_KEY not configured")
        raise AnalysisError("GROQ_API_KEY not configured")

    if custom_prompt:
        prompt = custom_prompt.format(contract_type=contract_type, text=truncated_text)
    else:
        prompt = ANALYSIS_PROMPT_TEMPLATE.format(
            contract_type=contract_type,
            text=truncated_text,
        )

    logger.debug("Sending request to Groq API", extra={"request_id": request_id})
    client = _get_groq_client(api_key)

    model = "llama-3.3-70b-versatile"
    if analysis_type == "quick":
        model = "llama-3.1-8b-instant"

    try:
        response = client.chat.completions.create(
            model=model,
            messages=[
                {
                    "role": "system",
                    "content": "You are a legal contract analyst. Return valid JSON only, no markdown formatting.",
                },
                {"role": "user", "content": prompt},
            ],
            temperature=0.2,
            max_tokens=4096 if analysis_type == "quick" else 8192,
        )

        logger.debug(
            "Received response from Groq API",
            extra={"request_id": request_id},
        )

    except Exception as e:
        logger.error(
            "Groq API request failed",
            extra={"request_id": request_id, "error": str(e)},
        )
        raise AnalysisError(f"Groq API request failed: {str(e)}") from e

    content = response.choices[0].message.content
    if not content:
        logger.error("Empty response from Groq API", extra={"request_id": request_id})
        raise AnalysisError("Empty response from Groq API")

    tokens_used = response.usage.total_tokens if response.usage else 0

    logger.info(
        "Parsing JSON response",
        extra={
            "request_id": request_id,
            "content_length": len(content),
            "tokens_used": tokens_used,
        },
    )

    parsed = _parse_json_response(content)
    parsed["request_id"] = request_id
    parsed["model_used"] = model
    parsed["tokens_used"] = tokens_used
    parsed["analysis_type"] = analysis_type

    logger.info(
        "Contract analysis complete",
        extra={
            "request_id": request_id,
            "risk_level": parsed.get("risk_level"),
            "risk_score": parsed.get("risk_score"),
            "recommendation": parsed.get("recommendation"),
            "tokens_used": tokens_used,
        },
    )

    return parsed


def compare_contracts(
    original_text: str,
    new_text: str,
    contract_type: str = "other",
    api_key: Optional[str] = None,
) -> Dict[str, Any]:
    if not original_text or not original_text.strip():
        raise AnalysisError("Original contract text cannot be empty")

    if not new_text or not new_text.strip():
        raise AnalysisError("New contract text cannot be empty")

    request_id = hashlib.sha256(f"{time.time()}compare".encode()).hexdigest()[:16]

    logger.info(
        "Starting contract comparison",
        extra={
            "request_id": request_id,
            "contract_type": contract_type,
            "original_length": len(original_text),
            "new_length": len(new_text),
        },
    )

    if not api_key:
        api_key = _get_api_key()

    if not api_key:
        raise AnalysisError("GROQ_API_KEY not configured")

    original_preview = original_text[:3000]
    new_preview = new_text[:3000]

    comparison_prompt = f"""Compare these two contract versions and identify key differences:

ORIGINAL CONTRACT:
{original_preview}

NEW CONTRACT:
{new_preview}

Return valid JSON:
{{
  "contract_type": "{contract_type}",
  "summary_of_changes": "overall summary",
  "key_differences": [
    {{"aspect": "aspect", "original": "original", "new": "new", "impact": "impact", "severity": "low/medium/high"}}
  ],
  "new_risks": ["new risks"],
  "removed_protections": ["protections removed"],
  "recommendation": "accept/negotiate/reject"
}}"""

    client = _get_groq_client(api_key)

    try:
        response = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[
                {
                    "role": "system",
                    "content": "You are an expert at comparing contracts. Return valid JSON only.",
                },
                {"role": "user", "content": comparison_prompt},
            ],
            temperature=0.2,
            max_tokens=8192,
        )

        content = response.choices[0].message.content
        if not content:
            raise AnalysisError("Empty response from Groq API")

        parsed = _parse_json_response(content)
        parsed["request_id"] = request_id

        logger.info(
            "Contract comparison complete",
            extra={"request_id": request_id},
        )

        return parsed

    except Exception as e:
        logger.error(
            "Comparison failed",
            extra={"request_id": request_id, "error": str(e)},
        )
        raise AnalysisError(f"Comparison failed: {str(e)}") from e


def analyze_batch(
    requests: List[AnalysisRequest],
    on_progress: Optional[Callable[[int, int], None]] = None,
    api_key: Optional[str] = None,
) -> BatchResult:
    results: List[AnalysisResponse] = []
    total = len(requests)
    failed = 0

    logger.info(
        "Starting batch analysis",
        extra={"total_contracts": total},
    )

    for i, req in enumerate(requests):
        try:
            result = analyze_contract(
                text=req.text,
                contract_type=req.contract_type,
                analysis_type=req.analysis_type,
                custom_prompt=req.custom_prompt,
                api_key=api_key,
            )

            results.append(
                AnalysisResponse(
                    success=True,
                    data=result,
                    request_id=result.get("request_id", ""),
                    processing_time=0.0,
                    tokens_used=result.get("tokens_used", 0),
                )
            )

            if req.webhook_url:
                _send_webhook(req.webhook_url, result, req.webhook_secret)

        except Exception as e:
            logger.error(
                "Batch item failed",
                extra={"index": i, "error": str(e)},
            )
            failed += 1
            results.append(
                AnalysisResponse(
                    success=False,
                    error=str(e),
                    processing_time=0.0,
                )
            )

        if on_progress:
            on_progress(i + 1, total)

    logger.info(
        "Batch analysis complete",
        extra={
            "total": total,
            "succeeded": total - failed,
            "failed": failed,
        },
    )

    return BatchResult(
        success=failed == 0,
        results=results,
        total_processed=total,
        failed=failed,
    )


def _send_webhook(
    url: str,
    data: Dict[str, Any],
    secret: Optional[str] = None,
) -> bool:
    import hmac
    import urllib.request
    import json

    try:
        payload = json.dumps(data).encode("utf-8")

        headers = {
            "Content-Type": "application/json",
            "X-Webhook-Event": "analysis.complete",
        }

        if secret:
            signature = hmac.HMAC(
                secret.encode("utf-8"),
                payload,
                hashlib.sha256,
            ).hexdigest()
            headers["X-Webhook-Signature"] = f"sha256={signature}"

        req = urllib.request.Request(
            url,
            data=payload,
            headers=headers,
            method="POST",
        )

        with urllib.request.urlopen(req, timeout=30) as response:
            logger.info(
                "Webhook sent successfully",
                extra={"url": url, "status": response.status},
            )
            return True

    except Exception as e:
        logger.error(
            "Webhook failed",
            extra={"url": url, "error": str(e)},
        )
        return False


def _get_api_key() -> str:
    from flask import current_app

    try:
        api_key = current_app.config.get("GROQ_API_KEY")
        if api_key:
            return api_key
    except Exception:
        pass

    import os

    key = os.getenv("GROQ_API_KEY")
    if key:
        return key

    logger.error("GROQ_API_KEY not found")
    raise AnalysisError("GROQ_API_KEY not configured")


def _parse_json_response(content: str) -> Dict[str, Any]:
    cleaned = content.strip()

    if cleaned.startswith("```"):
        lines = cleaned.split("\n")
        if lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines)

    if cleaned.startswith("json"):
        cleaned = cleaned[4:].strip()

    try:
        return json.loads(cleaned)
    except json.JSONDecodeError as e:
        logger.error(
            "JSON parsing failed",
            extra={"error": str(e), "content_preview": cleaned[:200]},
        )

        import re

        json_match = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if json_match:
            try:
                return json.loads(json_match.group())
            except json.JSONDecodeError:
                pass

        return {
            "raw_response": cleaned[:1000],
            "parse_error": str(e),
            "summary": cleaned[:300],
            "risk_score": 5,
            "risk_level": "medium",
            "recommendation": "review",
            "recommendation_reason": "Unable to parse full response",
        }