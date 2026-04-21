"""
AI Service module using Groq API.

Provides contract analysis using Groq's Llama model with advanced prompts,
multiple analysis types, caching, streaming support, confidence calibration,
and automated negotiation suggestions.
"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, Generator, Optional

import groq
from groq import Groq

from backend.utils.logger import get_logger

logger = get_logger(__name__)


class AnalysisType(str, Enum):
    FULL = "full"
    QUICK = "quick"
    RISK = "risk"
    LEGAL = "legal"
    FINANCIAL = "financial"
    COMPLIANCE = "compliance"
    COMPARISON = "comparison"
    SUMMARY = "summary"


class RiskLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class Recommendation(str, Enum):
    SIGN = "sign"
    NEGOTIATE = "negotiate"
    REJECT = "reject"
    REVIEW = "review"


@dataclass
class AnalysisPrompt:
    name: str
    system_prompt: str
    user_template: str
    max_tokens: int = 8192
    temperature: float = 0.2


@dataclass
class AnalysisResult:
    success: bool
    analysis: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    model: str = ""
    processing_time: float = 0.0
    tokens_used: int = 0
    cache_hit: bool = False
    request_id: str = ""


@dataclass
class CacheEntry:
    data: Dict[str, Any]
    timestamp: float
    ttl: int = 3600

    def is_expired(self) -> bool:
        return time.time() - self.timestamp > self.ttl


class Prompts:
    FULL_ANALYSIS = AnalysisPrompt(
        name="full",
        system_prompt="""You are an expert legal analyst and contract lawyer with 20+ years of experience.
Your role is to analyze contracts with the highest level of professionalism and attention to detail.
Provide comprehensive, accurate, and actionable insights for each contract you analyze.
Always return valid JSON only, never use markdown formatting unless explicitly requested.""",
        user_template="""Analyze the following {contract_type} contract thoroughly and return JSON only with this structure:
{{
  "contract_type": "{contract_type}",
  "summary": "A clear 3-sentence summary in plain English that anyone can understand",
  "risk_level": "low/medium/high/critical",
  "risk_score": 1-10,
  "risk_factors": ["list of specific risk factors with explanations"],
  "dangerous_clauses": [
    {{
      "clause": "exact clause text or description",
      "location": "page/section if known",
      "reason": "why this is concerning",
      "severity": "low/medium/high/critical",
      "suggestion": "how to address this clause",
      "negotiation_alternative": "specific reworded clause that balances both parties"
    }}
  ],
  "missing_clauses": ["list of important clauses that should be included"],
  "key_obligations": {{
    "party_a": ["obligations of first party"],
    "party_b": ["obligations of second party"]
  }},
  "important_dates": [
    {{
      "event": "description of event",
      "date": "date or time period",
      "impact": "consequence of this date"
    }}
  ],
  "financial_terms": [
    {{
      "term": "description",
      "amount": "amount if applicable",
      "frequency": "one-time/recurring"
    }}
  ],
  "termination_conditions": ["conditions under which contract can be terminated"],
  "renewal_terms": "renewal conditions if applicable",
  "governing_law": "applicable jurisdiction",
  "dispute_resolution": "how disputes are handled",
  "negotiation_priorities": [
    {{
      "priority": 1,
      "issue": "what to negotiate",
      "current_term": "what the contract says now",
      "suggested_change": "what to propose instead",
      "justification": "why this change matters"
    }}
  ],
  "confidence_notes": "self-assessment of analysis confidence and any areas of uncertainty",
  "questions_to_ask": ["5 important questions to ask before signing"],
  "recommendation": "sign/negotiate/reject/review",
  "recommendation_reason": "detailed reasoning for recommendation"
}}

Contract Type: {contract_type}
Contract Text: {text}""",
        max_tokens=8192,
        temperature=0.1,
    )

    QUICK_ANALYSIS = AnalysisPrompt(
        name="quick",
        system_prompt="""You are a legal contract analyst. Provide quick, accurate contract summaries.
Return valid JSON only.""",
        user_template="""Provide a brief summary of this {contract_type} contract in JSON format:
{{
  "contract_type": "{contract_type}",
  "summary": "2-3 sentence summary",
  "risk_level": "low/medium/high",
  "risk_score": 1-10,
  "key_points": ["3-5 key takeaways"],
  "recommendation": "sign/negotiate/reject"
}}

Contract: {text}""",
        max_tokens=2048,
        temperature=0.3,
    )

    RISK_ANALYSIS = AnalysisPrompt(
        name="risk",
        system_prompt="""You are a risk management expert specializing in contract analysis.
Identify all potential risks, liabilities, and dangerous clauses.
Return valid JSON only.""",
        user_template="""Focus on identifying risks and liabilities in this {contract_type} contract:
{{
  "contract_type": "{contract_type}",
  "overall_risk_score": 1-10,
  "risk_factors": [
    {{
      "category": "legal/financial/operational/compliance",
      "description": "risk description",
      "severity": "low/medium/high/critical",
      "likelihood": "rare/possible/likely",
      "mitigation": "how to mitigate"
    }}
  ],
  "dangerous_clauses": [
    {{
      "clause": "clause text",
      "risk": "specific risk",
      "severity": "low/medium/high/critical",
      "recommendation": "how to address"
    }}
  ],
  "liability_exposure": "description of potential liability",
  "recommendation": "sign/negotiate/reject/review"
}}

Contract: {text}""",
        max_tokens=4096,
        temperature=0.2,
    )

    LEGAL_ANALYSIS = AnalysisPrompt(
        name="legal",
        system_prompt="""You are a senior contract lawyer with expertise in contract law.
Analyze legal implications, enforceability, and legal risks.
Return valid JSON only.""",
        user_template="""Perform a legal analysis of this {contract_type} contract:
{{
  "contract_type": "{contract_type}",
  "enforceability": "assessment of enforceability",
  "legal_issues": ["identified legal issues"],
  "violations": ["potential violations of law"],
  "missing_legal_provisions": ["legally required provisions that are missing"],
  "jurisdiction_compliance": "compliance with applicable laws",
  "legal_recommendations": ["legal advice"],
  "recommendation": "sign/negotiate/reject/review"
}}

Contract: {text}""",
        max_tokens=4096,
        temperature=0.1,
    )

    FINANCIAL_ANALYSIS = AnalysisPrompt(
        name="financial",
        system_prompt="""You are a financial analyst specializing in contract financial analysis.
Analyze all financial implications, costs, and obligations.
Return valid JSON only.""",
        user_template="""Analyze financial aspects of this {contract_type} contract:
{{
  "contract_type": "{contract_type}",
  "total_cost": "estimated total cost if applicable",
  "payment_terms": ["payment terms and conditions"],
  "financial_obligations": [
    {{
      "party": "party name",
      "obligation": "description",
      "amount": "amount",
      "due": "due date"
    }}
  ],
  "hidden_costs": ["potential hidden costs"],
  "financial_risks": ["financial risks identified"],
  "roi_assessment": "return on investment assessment if applicable",
  "budget_impact": "impact on budget",
  "recommendation": "sign/negotiate/reject/review"
}}

Contract: {text}""",
        max_tokens=4096,
        temperature=0.2,
    )

    COMPLIANCE_ANALYSIS = AnalysisPrompt(
        name="compliance",
        system_prompt="""You are a compliance expert. Analyze regulatory and compliance aspects.
Return valid JSON only.""",
        user_template="""Analyze compliance aspects of this {contract_type} contract:
{{
  "contract_type": "{contract_type}",
  "regulations_applicable": ["applicable regulations"],
  "compliance_status": "compliant/non-compliant",
  "violations": ["violations if any"],
  "required_changes": ["changes needed for compliance"],
  "certifications_needed": ["certifications needed"],
  "compliance_recommendations": ["recommendations"],
  "recommendation": "sign/negotiate/reject/review"
}}

Contract: {text}""",
        max_tokens=4096,
        temperature=0.1,
    )

    COMPARISON_ANALYSIS = AnalysisPrompt(
        name="comparison",
        system_prompt="""You are an expert at comparing contracts and identifying differences.
Highlight key differences, changes, and their implications.
Return valid JSON only.""",
        user_template="""Compare these two contract versions and identify key differences:
{{
  "contract_type": "{contract_type}",
  "summary_of_changes": "overall summary of changes",
  "key_differences": [
    {{
      "aspect": "aspect being compared",
      "original": "original version",
      "new": "new version",
      "impact": "impact of change",
      "severity": "low/medium/high"
    }}
  ],
  "new_risks": ["new risks introduced"],
  "removed_protections": ["protections removed"],
  "recommendation": "accept/reject/negotiate"
}}

ORIGINAL CONTRACT:
{original_text}

NEW CONTRACT:
{new_text}""",
        max_tokens=8192,
        temperature=0.2,
    )


class AIService:
    """Groq-backed AI analysis service with caching and retry logic."""

    def __init__(
        self,
        api_key: str,
        model: str = "llama-3.3-70b-versatile",
        fallback_model: str = "llama-3.1-8b-instant",
        max_retries: int = 3,
        timeout: int = 60,
        cache_ttl: int = 3600,
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.fallback_model = fallback_model
        self.max_retries = max_retries
        self.timeout = timeout
        self.cache: Dict[str, CacheEntry] = {}
        self.cache_ttl = cache_ttl

        self.client = Groq(api_key=api_key)

        self.prompts = Prompts()
        logger.info(
            "AIService initialized",
            extra={"model": model, "fallback": fallback_model},
        )

    def _generate_cache_key(self, text: str, analysis_type: str, contract_type: str) -> str:
        content = f"{analysis_type}:{contract_type}:{text[:500]}"
        return hashlib.sha256(content.encode()).hexdigest()

    def _get_cached_result(self, cache_key: str) -> Optional[Dict[str, Any]]:
        entry = self.cache.get(cache_key)
        if entry and not entry.is_expired():
            logger.debug("Cache hit", extra={"cache_key": cache_key[:16]})
            return entry.data
        if entry:
            del self.cache[cache_key]
        return None

    def _set_cached_result(self, cache_key: str, data: Dict[str, Any]) -> None:
        self.cache[cache_key] = CacheEntry(
            data=data,
            timestamp=time.time(),
            ttl=self.cache_ttl,
        )

    def _get_prompt(self, analysis_type: AnalysisType) -> AnalysisPrompt:
        prompts_map = {
            AnalysisType.FULL: self.prompts.FULL_ANALYSIS,
            AnalysisType.QUICK: self.prompts.QUICK_ANALYSIS,
            AnalysisType.RISK: self.prompts.RISK_ANALYSIS,
            AnalysisType.LEGAL: self.prompts.LEGAL_ANALYSIS,
            AnalysisType.FINANCIAL: self.prompts.FINANCIAL_ANALYSIS,
            AnalysisType.COMPLIANCE: self.prompts.COMPLIANCE_ANALYSIS,
            AnalysisType.COMPARISON: self.prompts.COMPARISON_ANALYSIS,
        }
        return prompts_map.get(analysis_type, self.prompts.FULL_ANALYSIS)

    def analyze_contract(
        self,
        contract_text: str,
        contract_type: str = "other",
        analysis_type: AnalysisType = AnalysisType.FULL,
        custom_prompt: Optional[str] = None,
        use_cache: bool = True,
    ) -> AnalysisResult:
        start_time = time.time()
        request_id = hashlib.sha256(f"{time.time()}".encode()).hexdigest()[:16]

        cache_key = self._generate_cache_key(contract_text, analysis_type.value, contract_type)

        if use_cache:
            cached = self._get_cached_result(cache_key)
            if cached:
                return AnalysisResult(
                    success=True,
                    analysis=cached,
                    model=self.model,
                    processing_time=time.time() - start_time,
                    cache_hit=True,
                    request_id=request_id,
                )

        prompt = self._get_prompt(analysis_type)

        if custom_prompt:
            user_content = custom_prompt.format(contract_type=contract_type, text=contract_text)
        else:
            user_content = prompt.user_template.format(
                contract_type=contract_type,
                text=contract_text,
            )

        logger.info(
            "Starting contract analysis",
            extra={
                "request_id": request_id,
                "analysis_type": analysis_type.value,
                "contract_type": contract_type,
                "text_length": len(contract_text),
                "model": self.model,
            },
        )

        attempt = 0
        last_error = None
        # BUG FIX: use local variable so we don't permanently mutate self.model
        current_model = self.model

        while attempt < self.max_retries:
            try:
                response = self.client.chat.completions.create(
                    model=current_model,
                    messages=[
                        {"role": "system", "content": prompt.system_prompt},
                        {"role": "user", "content": user_content},
                    ],
                    temperature=prompt.temperature,
                    max_tokens=prompt.max_tokens,
                    timeout=self.timeout,
                )

                content = response.choices[0].message.content
                if not content:
                    raise ValueError("Empty response from AI")

                tokens_used = response.usage.total_tokens if response.usage else 0

                analysis = self._parse_json_response(content)
                analysis["request_id"] = request_id
                analysis["model_used"] = current_model
                analysis["tokens_used"] = tokens_used
                analysis["analysis_type"] = analysis_type.value

                if use_cache:
                    self._set_cached_result(cache_key, analysis)

                processing_time = time.time() - start_time
                logger.info(
                    "Contract analysis completed",
                    extra={
                        "request_id": request_id,
                        "processing_time": f"{processing_time:.2f}s",
                        "tokens_used": tokens_used,
                        "risk_level": analysis.get("risk_level"),
                        "risk_score": analysis.get("risk_score"),
                    },
                )

                return AnalysisResult(
                    success=True,
                    analysis=analysis,
                    model=current_model,
                    processing_time=processing_time,
                    tokens_used=tokens_used,
                    request_id=request_id,
                )

            except groq.RateLimitError as e:
                logger.warning(
                    "Rate limit hit, trying fallback model",
                    extra={"attempt": attempt + 1, "error": str(e)},
                )
                # BUG FIX: switch local variable, not self.model
                if attempt == 0 and self.fallback_model != current_model:
                    current_model = self.fallback_model
                last_error = str(e)
                attempt += 1

            except Exception as e:
                last_error = str(e)
                logger.error(
                    "Analysis error",
                    extra={
                        "request_id": request_id,
                        "attempt": attempt + 1,
                        "error": str(e),
                    },
                )
                if attempt >= self.max_retries - 1:
                    break
                attempt += 1
                time.sleep(1 * attempt)

        return AnalysisResult(
            success=False,
            error=f"Analysis failed after {self.max_retries} attempts: {last_error}",
            model=current_model,
            processing_time=time.time() - start_time,
            request_id=request_id,
        )

    def analyze_streaming(
        self,
        contract_text: str,
        contract_type: str = "other",
        analysis_type: AnalysisType = AnalysisType.FULL,
        on_chunk: Optional[Callable[[str], None]] = None,
    ) -> Generator[str, None, None]:
        prompt = self._get_prompt(analysis_type)
        user_content = prompt.user_template.format(
            contract_type=contract_type,
            text=contract_text,
        )

        try:
            stream = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": prompt.system_prompt},
                    {"role": "user", "content": user_content},
                ],
                temperature=prompt.temperature,
                max_tokens=prompt.max_tokens,
                stream=True,
            )

            for chunk in stream:
                if chunk.choices and chunk.choices[0].delta.content:
                    content = chunk.choices[0].delta.content
                    if on_chunk:
                        on_chunk(content)
                    yield content

        except Exception as e:
            logger.error("Streaming analysis error", extra={"error": str(e)})
            yield f"Error: {str(e)}"

    def compare_contracts(
        self,
        original_text: str,
        new_text: str,
        contract_type: str = "other",
    ) -> AnalysisResult:
        original_preview = original_text[:3000]
        new_preview = new_text[:3000]

        user_content = self.prompts.COMPARISON_ANALYSIS.user_template.format(
            contract_type=contract_type,
            original_text=original_preview,
            new_text=new_preview,
        )

        start_time = time.time()
        request_id = hashlib.sha256(f"{time.time()}".encode()).hexdigest()[:16]

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {
                        "role": "system",
                        "content": self.prompts.COMPARISON_ANALYSIS.system_prompt,
                    },
                    {"role": "user", "content": user_content},
                ],
                temperature=0.2,
                max_tokens=8192,
            )

            content = response.choices[0].message.content
            analysis = self._parse_json_response(content)
            analysis["request_id"] = request_id

            logger.info(
                "Contract comparison completed",
                extra={"request_id": request_id},
            )

            return AnalysisResult(
                success=True,
                analysis=analysis,
                model=self.model,
                processing_time=time.time() - start_time,
                request_id=request_id,
            )

        except Exception as e:
            logger.error("Comparison error", extra={"error": str(e)})
            return AnalysisResult(
                success=False,
                error=str(e),
                request_id=request_id,
            )

    def _parse_json_response(self, content: str) -> Dict[str, Any]:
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
            logger.warning(
                "JSON parse attempt 2",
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
                "raw_response": cleaned,
                "parse_error": str(e),
                "summary": cleaned[:500],
                "risk_score": 5,
                "risk_level": "medium",
                "recommendation": "review",
            }

    def get_available_models(self) -> list[Dict[str, str]]:
        try:
            models = self.client.models.list()
            return [
                {"id": m.id, "owner": m.owned_by}
                for m in models.data
                if m.id.startswith("llama")
            ]
        except Exception as e:
            logger.error("Failed to list models", extra={"error": str(e)})
            return []

    def clear_cache(self) -> int:
        count = len(self.cache)
        self.cache.clear()
        logger.info("Cache cleared", extra={"entries_removed": count})
        return count


def create_ai_service(api_key: str) -> AIService:
    return AIService(api_key=api_key)