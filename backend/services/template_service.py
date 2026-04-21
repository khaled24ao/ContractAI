"""
Contract Template Matching Service.

Pre-built clause templates for each contract type, coverage analysis,
and template compliance scoring.  Tells the user which standard clauses
are present, missing, or unusually worded.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from backend.utils.logger import get_logger

logger = get_logger(__name__)


# ── Standard Clause Templates per Contract Type ───────────────────

CONTRACT_TEMPLATES: Dict[str, Dict[str, List[str]]] = {
    "employment": {
        "required": [
            "Job Title and Description",
            "Compensation and Benefits",
            "Working Hours",
            "Termination Clause",
            "Confidentiality Agreement",
            "Non-Compete / Non-Solicitation",
            "Intellectual Property Assignment",
            "Dispute Resolution",
            "Governing Law",
        ],
        "recommended": [
            "Probation Period",
            "Performance Review Schedule",
            "Severance Terms",
            "Remote Work Policy",
            "Data Protection / Privacy",
            "Anti-Discrimination",
            "Whistleblower Protection",
            "Amendment Process",
        ],
    },
    "rental": {
        "required": [
            "Property Description",
            "Rent Amount and Payment Terms",
            "Lease Duration",
            "Security Deposit",
            "Maintenance Responsibilities",
            "Termination and Renewal",
            "Governing Law",
        ],
        "recommended": [
            "Subletting Policy",
            "Pet Policy",
            "Insurance Requirements",
            "Utilities and Services",
            "Entry and Inspection Rights",
            "Damage and Liability",
            "Late Payment Penalties",
            "Dispute Resolution",
        ],
    },
    "service": {
        "required": [
            "Scope of Services",
            "Payment Terms",
            "Timeline and Deliverables",
            "Termination Clause",
            "Liability Limitation",
            "Confidentiality",
            "Governing Law",
        ],
        "recommended": [
            "Service Level Agreement (SLA)",
            "Change Order Process",
            "Insurance Requirements",
            "Indemnification",
            "Intellectual Property",
            "Force Majeure",
            "Warranty",
            "Dispute Resolution",
        ],
    },
    "nda": {
        "required": [
            "Definition of Confidential Information",
            "Obligations of Receiving Party",
            "Exclusions from Confidentiality",
            "Term and Duration",
            "Return of Information",
            "Governing Law",
        ],
        "recommended": [
            "Permitted Disclosures",
            "Remedies for Breach",
            "Non-Solicitation",
            "Residual Knowledge",
            "Dispute Resolution",
            "Injunctive Relief",
        ],
    },
    "loan": {
        "required": [
            "Principal Amount",
            "Interest Rate",
            "Repayment Schedule",
            "Default Conditions",
            "Collateral (if secured)",
            "Governing Law",
        ],
        "recommended": [
            "Prepayment Terms",
            "Late Payment Penalties",
            "Acceleration Clause",
            "Guarantor Terms",
            "Insurance Requirements",
            "Dispute Resolution",
            "Force Majeure",
        ],
    },
    "partnership": {
        "required": [
            "Partnership Purpose",
            "Capital Contributions",
            "Profit and Loss Sharing",
            "Management and Voting",
            "Withdrawal and Dissolution",
            "Governing Law",
        ],
        "recommended": [
            "Non-Compete Clause",
            "Dispute Resolution",
            "Buy-Sell Agreement",
            "New Partner Admission",
            "Accounting and Records",
            "Insurance",
            "Confidentiality",
        ],
    },
    "sales": {
        "required": [
            "Product Description",
            "Price and Payment Terms",
            "Delivery Terms",
            "Warranty",
            "Returns and Refunds",
            "Governing Law",
        ],
        "recommended": [
            "Inspection and Acceptance",
            "Limitation of Liability",
            "Force Majeure",
            "Intellectual Property",
            "Compliance with Laws",
            "Dispute Resolution",
            "Insurance",
        ],
    },
    "license": {
        "required": [
            "License Grant",
            "Scope and Restrictions",
            "License Fee / Royalties",
            "Term and Termination",
            "Intellectual Property Ownership",
            "Governing Law",
        ],
        "recommended": [
            "Sub-licensing Rights",
            "Exclusivity",
            "Audit Rights",
            "Warranty and Indemnification",
            "Limitation of Liability",
            "Dispute Resolution",
            "Assignment",
        ],
    },
    "other": {
        "required": [
            "Parties Identification",
            "Purpose and Scope",
            "Terms and Conditions",
            "Payment Terms",
            "Termination Clause",
            "Governing Law",
        ],
        "recommended": [
            "Confidentiality",
            "Dispute Resolution",
            "Force Majeure",
            "Indemnification",
            "Limitation of Liability",
            "Amendment Process",
        ],
    },
}

# Keywords used to detect whether a clause topic is present in text
CLAUSE_KEYWORDS: Dict[str, List[str]] = {
    "Job Title and Description": ["job title", "position", "role", "duties", "responsibilities"],
    "Compensation and Benefits": ["salary", "compensation", "wages", "benefits", "bonus", "pay"],
    "Working Hours": ["working hours", "work schedule", "hours of work", "overtime"],
    "Termination Clause": ["termination", "terminate", "end of agreement", "cancellation"],
    "Confidentiality Agreement": ["confidential", "non-disclosure", "proprietary information"],
    "Non-Compete / Non-Solicitation": ["non-compete", "non-solicitation", "compete", "solicit"],
    "Intellectual Property Assignment": ["intellectual property", "ip assignment", "invention", "copyright"],
    "Dispute Resolution": ["dispute", "arbitration", "mediation", "resolution"],
    "Governing Law": ["governing law", "jurisdiction", "applicable law", "governed by"],
    "Probation Period": ["probation", "trial period", "probationary"],
    "Performance Review Schedule": ["performance review", "evaluation", "appraisal"],
    "Severance Terms": ["severance", "severance pay", "separation"],
    "Remote Work Policy": ["remote work", "work from home", "telecommuting"],
    "Data Protection / Privacy": ["data protection", "privacy", "gdpr", "personal data"],
    "Anti-Discrimination": ["discrimination", "equal opportunity", "harassment"],
    "Whistleblower Protection": ["whistleblower", "reporting", "retaliation"],
    "Amendment Process": ["amendment", "modification", "change to agreement"],
    "Property Description": ["property", "premises", "address", "location"],
    "Rent Amount and Payment Terms": ["rent", "monthly payment", "lease payment"],
    "Lease Duration": ["lease term", "duration", "period of lease", "tenancy period"],
    "Security Deposit": ["security deposit", "deposit", "refundable deposit"],
    "Maintenance Responsibilities": ["maintenance", "repair", "upkeep"],
    "Termination and Renewal": ["renewal", "auto-renew", "extension", "termination"],
    "Subletting Policy": ["sublet", "sublease", "assign"],
    "Pet Policy": ["pet", "animal"],
    "Insurance Requirements": ["insurance", "coverage", "policy"],
    "Utilities and Services": ["utilities", "electricity", "water", "internet"],
    "Entry and Inspection Rights": ["inspection", "entry", "access", "right to enter"],
    "Damage and Liability": ["damage", "liability", "responsible for"],
    "Late Payment Penalties": ["late payment", "penalty", "interest on overdue"],
    "Scope of Services": ["scope", "services", "deliverables", "work to be performed"],
    "Payment Terms": ["payment", "invoice", "fee", "compensation"],
    "Timeline and Deliverables": ["timeline", "milestones", "deadline", "delivery date"],
    "Liability Limitation": ["limitation of liability", "limit liability", "maximum liability"],
    "Confidentiality": ["confidential", "non-disclosure", "trade secret"],
    "Service Level Agreement (SLA)": ["sla", "service level", "uptime", "availability"],
    "Change Order Process": ["change order", "scope change", "variation"],
    "Indemnification": ["indemnif", "hold harmless", "defend"],
    "Intellectual Property": ["intellectual property", "ip", "copyright", "patent"],
    "Force Majeure": ["force majeure", "act of god", "unforeseeable"],
    "Warranty": ["warranty", "guarantee", "as is"],
    "Definition of Confidential Information": ["confidential information means", "defined as confidential"],
    "Obligations of Receiving Party": ["receiving party shall", "recipient agrees"],
    "Exclusions from Confidentiality": ["exclusion", "not considered confidential", "public domain"],
    "Term and Duration": ["term", "duration", "effective date", "expiration"],
    "Return of Information": ["return", "destroy", "upon termination"],
    "Permitted Disclosures": ["permitted disclosure", "may disclose"],
    "Remedies for Breach": ["remedy", "breach", "damages"],
    "Residual Knowledge": ["residual knowledge", "general knowledge"],
    "Injunctive Relief": ["injunctive", "equitable relief", "specific performance"],
    "Principal Amount": ["principal", "loan amount"],
    "Interest Rate": ["interest rate", "annual percentage", "apr"],
    "Repayment Schedule": ["repayment", "installment", "payment schedule"],
    "Default Conditions": ["default", "event of default"],
    "Collateral (if secured)": ["collateral", "security interest", "pledge"],
    "Prepayment Terms": ["prepayment", "early repayment"],
    "Acceleration Clause": ["acceleration", "immediately due"],
    "Guarantor Terms": ["guarantor", "guarantee", "surety"],
    "Partnership Purpose": ["purpose", "objectives", "business of the partnership"],
    "Capital Contributions": ["capital contribution", "initial contribution"],
    "Profit and Loss Sharing": ["profit", "loss", "distribution", "share of profits"],
    "Management and Voting": ["management", "voting", "decision making"],
    "Withdrawal and Dissolution": ["withdrawal", "dissolution", "winding up"],
    "Buy-Sell Agreement": ["buy-sell", "buyout", "purchase option"],
    "New Partner Admission": ["admission", "new partner"],
    "Accounting and Records": ["accounting", "records", "books", "financial statements"],
    "Product Description": ["product", "goods", "merchandise"],
    "Price and Payment Terms": ["price", "cost", "purchase price"],
    "Delivery Terms": ["delivery", "shipping", "freight"],
    "Returns and Refunds": ["return", "refund", "exchange"],
    "Inspection and Acceptance": ["inspection", "acceptance", "rejection"],
    "Compliance with Laws": ["compliance", "comply with", "applicable laws"],
    "License Grant": ["license grant", "hereby grants", "right to use"],
    "Scope and Restrictions": ["scope", "restriction", "limitation", "permitted use"],
    "License Fee / Royalties": ["license fee", "royalty", "royalties"],
    "Term and Termination": ["term", "termination", "expire"],
    "Intellectual Property Ownership": ["ownership", "owned by", "title"],
    "Sub-licensing Rights": ["sub-license", "sublicense"],
    "Exclusivity": ["exclusive", "exclusivity", "sole"],
    "Audit Rights": ["audit", "inspect", "review records"],
    "Warranty and Indemnification": ["warranty", "indemnif"],
    "Assignment": ["assignment", "assign", "transfer"],
    "Parties Identification": ["party", "parties", "between"],
    "Purpose and Scope": ["purpose", "scope", "objective"],
    "Terms and Conditions": ["terms", "conditions"],
}


@dataclass
class TemplateMatch:
    clause_name: str
    is_present: bool
    is_required: bool
    confidence: float = 0.0
    matched_keywords: List[str] = field(default_factory=list)


@dataclass
class TemplateAnalysis:
    contract_type: str = "other"
    total_required: int = 0
    required_present: int = 0
    required_missing: List[str] = field(default_factory=list)
    total_recommended: int = 0
    recommended_present: int = 0
    recommended_missing: List[str] = field(default_factory=list)
    compliance_score: float = 0.0
    coverage_score: float = 0.0
    matches: List[Dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "contract_type": self.contract_type,
            "total_required": self.total_required,
            "required_present": self.required_present,
            "required_missing": self.required_missing,
            "total_recommended": self.total_recommended,
            "recommended_present": self.recommended_present,
            "recommended_missing": self.recommended_missing,
            "compliance_score": round(self.compliance_score, 1),
            "coverage_score": round(self.coverage_score, 1),
            "matches": self.matches,
        }


def analyze_template_compliance(
    text: str,
    contract_type: str = "other",
) -> TemplateAnalysis:
    """Check how well a contract matches the expected template for its type."""
    result = TemplateAnalysis(contract_type=contract_type)

    template = CONTRACT_TEMPLATES.get(contract_type, CONTRACT_TEMPLATES["other"])
    required = template.get("required", [])
    recommended = template.get("recommended", [])

    text_lower = text.lower()

    result.total_required = len(required)
    result.total_recommended = len(recommended)

    # Check required clauses
    for clause in required:
        present, confidence, matched_kw = _check_clause_presence(clause, text_lower)
        if present:
            result.required_present += 1
        else:
            result.required_missing.append(clause)

        result.matches.append({
            "clause": clause,
            "present": present,
            "required": True,
            "confidence": round(confidence, 2),
            "matched_keywords": matched_kw,
        })

    # Check recommended clauses
    for clause in recommended:
        present, confidence, matched_kw = _check_clause_presence(clause, text_lower)
        if present:
            result.recommended_present += 1
        else:
            result.recommended_missing.append(clause)

        result.matches.append({
            "clause": clause,
            "present": present,
            "required": False,
            "confidence": round(confidence, 2),
            "matched_keywords": matched_kw,
        })

    # Compute scores
    if result.total_required > 0:
        result.compliance_score = (result.required_present / result.total_required) * 100

    total_all = result.total_required + result.total_recommended
    found_all = result.required_present + result.recommended_present
    if total_all > 0:
        result.coverage_score = (found_all / total_all) * 100

    logger.info(
        "Template compliance analysis complete",
        extra={
            "contract_type": contract_type,
            "compliance": result.compliance_score,
            "coverage": result.coverage_score,
            "req_missing": len(result.required_missing),
            "rec_missing": len(result.recommended_missing),
        },
    )

    return result


def _check_clause_presence(
    clause_name: str,
    text_lower: str,
) -> tuple[bool, float, List[str]]:
    """Check if a clause topic is present in the text via keyword matching."""
    keywords = CLAUSE_KEYWORDS.get(clause_name, [])

    if not keywords:
        # Fallback: use clause name words as keywords
        keywords = [w.lower() for w in clause_name.split() if len(w) > 3]

    matched = []
    for kw in keywords:
        if kw in text_lower:
            matched.append(kw)

    if not keywords:
        return False, 0.0, []

    confidence = len(matched) / len(keywords)
    is_present = confidence >= 0.3  # at least 30% of keywords found

    return is_present, confidence, matched
