"""
PDF Report Generation Service.

Generates professional PDF reports for contract analysis results
using reportlab.
"""

from __future__ import annotations

import io
import os
from datetime import datetime
from typing import Any, Dict, List, Optional

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from reportlab.platypus.flowables import KeepTogether

from backend.utils.logger import get_logger

logger = get_logger(__name__)


class ReportColors:
    PRIMARY = colors.HexColor("#3b82f6")
    SUCCESS = colors.HexColor("#22c55e")
    WARNING = colors.HexColor("#eab308")
    DANGER = colors.HexColor("#ef4444")
    DARK = colors.HexColor("#1a1a1a")
    GRAY = colors.HexColor("#6b7280")
    LIGHT_GRAY = colors.HexColor("#f3f4f6")
    WHITE = colors.white


class PDFReportGenerator:
    def __init__(self) -> None:
        self.styles = getSampleStyleSheet()
        self._setup_styles()
        self.elements: List[Any] = []

    def _setup_styles(self) -> None:
        self.styles.add(
            ParagraphStyle(
                name="ReportTitle",
                parent=self.styles["Heading1"],
                fontSize=24,
                textColor=ReportColors.PRIMARY,
                spaceAfter=20,
                fontName="Helvetica-Bold",
            )
        )
        self.styles.add(
            ParagraphStyle(
                name="SectionTitle",
                parent=self.styles["Heading2"],
                fontSize=14,
                textColor=ReportColors.DARK,
                spaceAfter=10,
                spaceBefore=15,
                fontName="Helvetica-Bold",
            )
        )
        self.styles.add(
            ParagraphStyle(
                name="Subsection",
                parent=self.styles["Heading3"],
                fontSize=11,
                textColor=ReportColors.DARK,
                spaceAfter=8,
                spaceBefore=10,
            )
        )
        self.styles.add(
            ParagraphStyle(
                name="NormalText",
                parent=self.styles["Normal"],
                fontSize=10,
                textColor=ReportColors.DARK,
                spaceAfter=6,
                leading=14,
            )
        )
        self.styles.add(
            ParagraphStyle(
                name="SmallText",
                parent=self.styles["Normal"],
                fontSize=9,
                textColor=ReportColors.GRAY,
                spaceAfter=4,
                leading=12,
            )
        )

    def generate_analysis_report(
        self,
        data: Dict[str, Any],
        contract_name: str = "Contract Analysis",
        include_details: bool = True,
    ) -> bytes:
        self.elements = []

        self._add_header(contract_name)
        self._add_metadata(data)
        self._add_risk_assessment(data)
        self._add_recommendation(data)

        if include_details:
            self._add_summary(data)
            self._add_dangerous_clauses(data)
            self._add_missing_clauses(data)
            self._add_obligations(data)
            self._add_dates(data)
            self._add_financial_terms(data)
            self._add_termination(data)
            self._add_questions(data)

        self._add_footer(data)

        buffer = io.BytesIO()
        doc = SimpleDocTemplate(
            buffer,
            pagesize=letter,
            rightMargin=0.75 * inch,
            leftMargin=0.75 * inch,
            topMargin=0.5 * inch,
            bottomMargin=0.5 * inch,
        )
        doc.build(self.elements)
        return buffer.getvalue()

    def _add_header(self, title: str) -> None:
        self.elements.append(
            Paragraph(
                f"<b>ContractAI</b> - Contract Analysis Report",
                self.styles["ReportTitle"],
            )
        )
        self.elements.append(Spacer(1, 10))

        data = [
            [
                Paragraph(f"<b>Contract:</b> {title}", self.styles["SmallText"]),
                Paragraph(
                    f"<b>Generated:</b> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
                    self.styles["SmallText"],
                ),
            ]
        ]
        table = Table(data, colWidths=[3.5 * inch, 3.5 * inch])
        table.setStyle(
            TableStyle(
                [
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("BACKGROUND", (0, 0), (-1, -1), ReportColors.LIGHT_GRAY),
                    ("TOPPADDING", (0, 0), (-1, -1), 8),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                ]
            )
        )
        self.elements.append(table)
        self.elements.append(Spacer(1, 20))

    def _add_metadata(self, data: Dict[str, Any]) -> None:
        meta = []
        if data.get("request_id"):
            meta.append(f"ID: {data['request_id']}")
        if data.get("contract_type"):
            meta.append(f"Type: {data['contract_type'].title()}")
        if data.get("model_used"):
            meta.append(f"Model: {data['model_used']}")
        if data.get("tokens_used"):
            meta.append(f"Tokens: {data['tokens_used']}")

        if meta:
            self.elements.append(Paragraph("Analysis Metadata", self.styles["SectionTitle"]))
            meta_text = " | ".join(meta)
            self.elements.append(Paragraph(meta_text, self.styles["SmallText"]))
            self.elements.append(Spacer(1, 15))

    def _add_risk_assessment(self, data: Dict[str, Any]) -> None:
        self.elements.append(Paragraph("Risk Assessment", self.styles["SectionTitle"]))

        risk_score = data.get("risk_score", 0)
        risk_level = data.get("risk_level", "unknown").upper()

        level_colors = {
            "LOW": ReportColors.SUCCESS,
            "MEDIUM": ReportColors.WARNING,
            "HIGH": ReportColors.DANGER,
            "CRITICAL": ReportColors.DANGER,
        }
        level_color = level_colors.get(risk_level.upper(), ReportColors.GRAY)

        data_table = [
            [
                Paragraph("<b>Risk Score:</b>", self.styles["SmallText"]),
                Paragraph(f"<font color='{level_color.hexstr()}'><b>{risk_score}/10</b></font>", self.styles["NormalText"]),
                Paragraph("<b>Risk Level:</b>", self.styles["SmallText"]),
                Paragraph(f"<font color='{level_color.hexstr()}'><b>{risk_level}</b></font>", self.styles["NormalText"]),
            ]
        ]
        table = Table(data_table, colWidths=[2 * inch, 2.5 * inch, 2 * inch, 2.5 * inch])
        table.setStyle(
            TableStyle(
                [
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.gray),
                    ("TOPPADDING", (0, 0), (-1, -1), 8),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                ]
            )
        )
        self.elements.append(table)
        self.elements.append(Spacer(1, 20))

    def _add_recommendation(self, data: Dict[str, Any]) -> None:
        recommendation = data.get("recommendation", "review").upper()
        reason = data.get("recommendation_reason", "")

        rec_colors = {
            "SIGN": ReportColors.SUCCESS,
            "ACCEPT": ReportColors.SUCCESS,
            "NEGOTIATE": ReportColors.WARNING,
            "REVIEW": ReportColors.WARNING,
            "REJECT": ReportColors.DANGER,
        }
        rec_color = rec_colors.get(recommendation, ReportColors.GRAY)

        self.elements.append(Paragraph("Recommendation", self.styles["SectionTitle"]))

        rec_text = f"<font color='{rec_color.hexstr()}'><b>{recommendation}</b></font>"
        self.elements.append(Paragraph(rec_text, self.styles["NormalText"]))

        if reason:
            self.elements.append(Paragraph(reason, self.styles["SmallText"]))

        self.elements.append(Spacer(1, 20))

    def _add_summary(self, data: Dict[str, Any]) -> None:
        summary = data.get("summary", "")
        if summary:
            self.elements.append(Paragraph("Summary", self.styles["SectionTitle"]))
            self.elements.append(Paragraph(summary, self.styles["NormalText"]))
            self.elements.append(Spacer(1, 15))

    def _add_dangerous_clauses(self, data: Dict[str, Any]) -> None:
        clauses = data.get("dangerous_clauses", [])
        if not clauses:
            return

        self.elements.append(PageBreak())
        self.elements.append(Paragraph("Dangerous Clauses", self.styles["SectionTitle"]))

        for i, clause in enumerate(clauses, 1):
            clause_text = clause.get("clause", "")
            reason = clause.get("reason", "")
            severity = clause.get("severity", "medium").upper()

            severity_colors = {
                "LOW": ReportColors.SUCCESS,
                "MEDIUM": ReportColors.WARNING,
                "HIGH": ReportColors.DANGER,
                "CRITICAL": ReportColors.DANGER,
            }
            color = severity_colors.get(severity, ReportColors.WARNING)

            self.elements.append(
                Paragraph(
                    f"<font color='{color.hexstr()}'><b>{i}. {severity.upper()}:</b> {clause_text}</font>",
                    self.styles["NormalText"],
                )
            )
            if reason:
                self.elements.append(Paragraph(f"Reason: {reason}", self.styles["SmallText"]))
            self.elements.append(Spacer(1, 8))

    def _add_missing_clauses(self, data: Dict[str, Any]) -> None:
        clauses = data.get("missing_clauses", [])
        if not clauses:
            return

        self.elements.append(PageBreak())
        self.elements.append(Paragraph("Missing Clauses", self.styles["SectionTitle"]))

        for i, clause in enumerate(clauses, 1):
            self.elements.append(
                Paragraph(f"{i}. {clause}", self.styles["NormalText"])
            )
        self.elements.append(Spacer(1, 15))

    def _add_obligations(self, data: Dict[str, Any]) -> None:
        obligations = data.get("key_obligations", {})
        if not obligations:
            return

        self.elements.append(PageBreak())
        self.elements.append(Paragraph("Key Obligations", self.styles["SectionTitle"]))

        party_a = obligations.get("party_a", [])
        party_b = obligations.get("party_b", [])

        if party_a:
            self.elements.append(Paragraph("<b>Party A Obligations:</b>", self.styles["Subsection"]))
            for ob in party_a:
                self.elements.append(Paragraph(f"• {ob}", self.styles["SmallText"]))
            self.elements.append(Spacer(1, 10))

        if party_b:
            self.elements.append(Paragraph("<b>Party B Obligations:</b>", self.styles["Subsection"]))
            for ob in party_b:
                self.elements.append(Paragraph(f"• {ob}", self.styles["SmallText"]))

        self.elements.append(Spacer(1, 15))

    def _add_dates(self, data: Dict[str, Any]) -> None:
        dates = data.get("important_dates", [])
        if not dates:
            return

        self.elements.append(PageBreak())
        self.elements.append(Paragraph("Important Dates", self.styles["SectionTitle"]))

        for d in dates:
            event = d.get("event", "")
            date = d.get("date", "")
            if event:
                self.elements.append(Paragraph(f"<b>{event}:</b> {date}", self.styles["SmallText"]))

        self.elements.append(Spacer(1, 15))

    def _add_financial_terms(self, data: Dict[str, Any]) -> None:
        terms = data.get("financial_terms", [])
        if not terms:
            return

        self.elements.append(PageBreak())
        self.elements.append(Paragraph("Financial Terms", self.styles["SectionTitle"]))

        for term in terms:
            self.elements.append(Paragraph(f"• {term}", self.styles["SmallText"]))

        self.elements.append(Spacer(1, 15))

    def _add_termination(self, data: Dict[str, Any]) -> None:
        conditions = data.get("termination_conditions", [])
        if not conditions:
            return

        self.elements.append(PageBreak())
        self.elements.append(Paragraph("Termination Conditions", self.styles["SectionTitle"]))

        for cond in conditions:
            self.elements.append(Paragraph(f"• {cond}", self.styles["SmallText"]))

        self.elements.append(Spacer(1, 15))

    def _add_questions(self, data: Dict[str, Any]) -> None:
        questions = data.get("questions_to_ask", [])
        if not questions:
            return

        self.elements.append(PageBreak())
        self.elements.append(
            Paragraph("Questions to Ask Before Signing", self.styles["SectionTitle"])
        )

        for i, q in enumerate(questions, 1):
            self.elements.append(Paragraph(f"{i}. {q}", self.styles["NormalText"]))

        self.elements.append(Spacer(1, 15))

    def _add_footer(self, data: Dict[str, Any]) -> None:
        self.elements.append(PageBreak())

        footer_text = """
        This report is generated by ContractAI and is intended for informational purposes only. 
        It does not constitute legal advice. Please consult with a qualified legal professional 
        before making any legal decisions.
        """
        self.elements.append(Paragraph(footer_text, self.styles["SmallText"]))


def generate_pdf_report(
    data: Dict[str, Any],
    contract_name: str = "Contract Analysis",
) -> bytes:
    generator = PDFReportGenerator()
    return generator.generate_analysis_report(data, contract_name)


def generate_comparison_report(
    original_data: Dict[str, Any],
    new_data: Dict[str, Any],
    comparison: Dict[str, Any],
) -> bytes:
    generator = PDFReportGenerator()
    generator.elements = []

    generator._add_header("Contract Comparison Report")
    generator.elements.append(
        Paragraph("Contract Comparison", generator.styles["SectionTitle"])
    )

    differences = comparison.get("key_differences", [])
    for diff in differences:
        aspect = diff.get("aspect", "")
        original = diff.get("original", "")
        new = diff.get("new", "")
        impact = diff.get("impact", "")
        severity = diff.get("severity", "medium").upper()

        severity_colors = {
            "LOW": ReportColors.SUCCESS,
            "MEDIUM": ReportColors.WARNING,
            "HIGH": ReportColors.DANGER,
        }
        color = severity_colors.get(severity, ReportColors.WARNING)

        generator.elements.append(
            Paragraph(
                f"<font color='{color.hexstr()}'><b>{aspect}:</b></font>",
                generator.styles["NormalText"],
            )
        )
        generator.elements.append(
            Paragraph(f"Original: {original}", generator.styles["SmallText"])
        )
        generator.elements.append(
            Paragraph(f"New: {new}", generator.styles["SmallText"])
        )
        if impact:
            generator.elements.append(
                Paragraph(f"Impact: {impact}", generator.styles["SmallText"])
            )
        generator.elements.append(Spacer(1, 10))

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        rightMargin=0.75 * inch,
        leftMargin=0.75 * inch,
        topMargin=0.5 * inch,
        bottomMargin=0.5 * inch,
    )
    doc.build(generator.elements)
    return buffer.getvalue()