"""
Email Notification Service.

Sends analysis results via email with PDF attachment.
"""

from __future__ import annotations

import os
import smtplib
from email import encoders
from email.mime.base import MIMEBase
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Any, Dict, List, Optional

from backend.utils.logger import get_logger

logger = get_logger(__name__)


class EmailConfig:
    def __init__(self) -> None:
        self.smtp_host = os.getenv("SMTP_HOST", "")
        self.smtp_port = int(os.getenv("SMTP_PORT", "587"))
        self.smtp_user = os.getenv("SMTP_USER", "")
        self.smtp_password = os.getenv("SMTP_PASSWORD", "")
        self.use_tls = os.getenv("SMTP_USE_TLS", "true").lower() == "true"
        self.from_email = os.getenv("SMTP_FROM_EMAIL", self.smtp_user)
        self.from_name = os.getenv("SMTP_FROM_NAME", "ContractAI")

    def is_configured(self) -> bool:
        return bool(self.smtp_host and self.smtp_user and self.smtp_password)


class EmailService:
    def __init__(self, config: Optional[EmailConfig] = None) -> None:
        self.config = config or EmailConfig()

    def send_analysis_notification(
        self,
        to_email: str,
        contract_name: str,
        result: Dict[str, Any],
        pdf_content: Optional[bytes] = None,
    ) -> bool:
        if not self.config.is_configured():
            logger.warning("Email not configured, skipping notification")
            return False

        risk_score = result.get("risk_score", 0)
        risk_level = result.get("risk_level", "unknown").upper()
        recommendation = result.get("recommendation", "review").upper()
        summary = result.get("summary", "")[:300]

        subject = f"ContractAI: {contract_name} - Risk {risk_level} ({recommendation})"

        body = f"""\
Hi,

Your contract analysis is complete.

Contract: {contract_name}
Risk Score: {risk_score}/10
Risk Level: {risk_level}
Recommendation: {recommendation}

Summary:
{summary}

---
This is an automated message from ContractAI.
Visit http://localhost:5000 to view full results.
"""

        return self._send_email(to_email, subject, body, pdf_content)

    def send_batch_notification(
        self,
        to_email: str,
        results: List[Dict[str, Any]],
    ) -> bool:
        if not self.config.is_configured():
            return False

        total = len(results)
        successful = sum(1 for r in results if r.get("success"))
        failed = total - successful

        subject = f"ContractAI: Batch Analysis Complete ({successful}/{total})"

        body = f"""\
Hi,

Your batch analysis is complete.

Results:
- Total: {total}
- Successful: {successful}
- Failed: {failed}

Summary:
"""

        for i, result in enumerate(results, 1):
            if result.get("success"):
                data = result.get("data", {})
                risk = data.get("risk_score", 0)
                rec = data.get("recommendation", "N/A")
                body += f"\n{i}. Risk {risk}/10 - {rec}"
            else:
                body += f"\n{i}. Failed: {result.get('error', 'Unknown error')}"

        body += """

---
This is an automated message from ContractAI.
"""

        return self._send_email(to_email, subject, body)

    def send_alert(
        self,
        to_email: str,
        alert_type: str,
        message: str,
    ) -> bool:
        if not self.config.is_configured():
            return False

        subject = f"ContractAI Alert: {alert_type}"
        body = f"""\
Hi,

Alert: {alert_type}

Message:
{message}

---
ContractAI System
"""

        return self._send_email(to_email, subject, body)

    def send_daily_summary(
        self,
        to_email: str,
        stats: Dict[str, Any],
    ) -> bool:
        if not self.config.is_configured():
            return False

        total = stats.get("total_analyses", 0)
        avg_score = stats.get("average_risk_score", 0)
        by_risk = stats.get("by_risk_level", {})
        by_rec = stats.get("by_recommendation", {})

        subject = "ContractAI: Daily Summary"

        body = f"""\
Hi,

Here's your daily analysis summary:

Total Analyses: {total}
Average Risk Score: {avg_score}/10

Risk Distribution:
- Low: {by_risk.get('low', 0)}
- Medium: {by_risk.get('medium', 0)}
- High: {by_risk.get('high', 0)}
- Critical: {by_risk.get('critical', 0)}

Recommendations:
- Sign: {by_rec.get('sign', 0)}
- Negotiate: {by_rec.get('negotiate', 0)}
- Reject: {by_rec.get('reject', 0)}
- Review: {by_rec.get('review', 0)}

---
ContractAI Daily Summary
"""

        return self._send_email(to_email, subject, body)

    def _send_email(
        self,
        to_email: str,
        subject: str,
        body: str,
        attachment: Optional[bytes] = None,
        attachment_name: str = "analysis_report.pdf",
    ) -> bool:
        try:
            msg = MIMEMultipart()
            msg["From"] = f"{self.config.from_name} <{self.config.from_email}>"
            msg["To"] = to_email
            msg["Subject"] = subject

            msg.attach(MIMEText(body, "plain", "utf-8"))

            if attachment:
                part = MIMEBase("application", "octet-stream")
                part.set_payload(attachment)
                encoders.encode_base64(part)
                part.add_header(
                    "Content-Disposition",
                    f"attachment; filename= {attachment_name}",
                )
                msg.attach(part)

            with smtplib.SMTP(
                self.config.smtp_host,
                self.config.smtp_port,
            ) as server:
                if self.config.use_tls:
                    server.starttls()

                if self.config.smtp_password:
                    server.login(
                        self.config.smtp_user,
                        self.config.smtp_password,
                    )

                server.sendmail(
                    self.config.from_email,
                    to_email,
                    msg.as_string(),
                )

            logger.info(
                "Email sent",
                extra={"to": to_email, "subject": subject},
            )
            return True

        except Exception as e:
            logger.error(
                "Email send failed",
                extra={"to": to_email, "error": str(e)},
            )
            return False


email_service = EmailService()


def send_analysis_email(
    to_email: str,
    contract_name: str,
    result: Dict[str, Any],
    pdf_content: Optional[bytes] = None,
) -> bool:
    return email_service.send_analysis_notification(
        to_email, contract_name, result, pdf_content
    )


def send_batch_email(
    to_email: str,
    results: List[Dict[str, Any]],
) -> bool:
    return email_service.send_batch_notification(to_email, results)


def send_alert_email(
    alert_type: str,
    message: str,
    recipients: Optional[List[str]] = None,
) -> None:
    if not recipients:
        recipients = os.getenv("ALERT_RECIPIENTS", "").split(",")

    for email in recipients:
        if email.strip():
            email_service.send_alert(email.strip(), alert_type, message)