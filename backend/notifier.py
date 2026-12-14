"""Farmer real-time notification dispatcher (honest GSM simulation vs real SMS/Email)."""

from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage
from typing import Any

import requests

from backend.config import Config
from backend.database import Database

logger = logging.getLogger(__name__)


class FarmerNotifier:
    """Dispatches intrusion alerts and accurately records simulated vs real delivery."""

    def __init__(self, db: Database, config: Config | None = None) -> None:
        self.db = db
        self.config = config or Config()

    def build_alert_message(
        self,
        *,
        animal_type: str,
        location: str,
        deterrent: str,
        confidence: float | None = None,
        distance_cm: float | None = None,
    ) -> str:
        details: list[str] = []
        if confidence is not None and confidence > 0:
            details.append(f"conf={confidence:.0%}")
        if distance_cm is not None:
            details.append(f"dist={distance_cm:.0f}cm")
        extra = f" ({', '.join(details)})" if details else ""
        return (
            f"[CROP GUARD ALERT] {animal_type.title()} detected at {location}{extra}. "
            f"Deterrent activated: {deterrent}."
        )

    def notify(
        self,
        *,
        animal_type: str,
        location: str,
        deterrent: str,
        confidence: float | None = None,
        distance_cm: float | None = None,
        hardware_gsm_sent: bool = False,
    ) -> dict[str, Any]:
        message = self.build_alert_message(
            animal_type=animal_type,
            location=location,
            deterrent=deterrent,
            confidence=confidence,
            distance_cm=distance_cm,
        )
        results: list[str] = []

        if hardware_gsm_sent:
            self.db.log_sms(
                recipient=self.config.FARMER_PHONE,
                channel="ESP32_SIM800L_HARDWARE",
                message=message,
                status="SENT",
            )
            results.append("ESP32_SIM800L:SENT")

        if self.config.ENABLE_TWILIO_SMS and self.config.TWILIO_ACCOUNT_SID:
            ok = self._send_twilio_sms(message)
            status = "SENT" if ok else "FAILED"
            self.db.log_sms(
                recipient=self.config.FARMER_PHONE,
                channel="TWILIO_SMS",
                message=message,
                status=status,
            )
            results.append(f"Twilio:{status}")

        if self.config.ENABLE_EMAIL_ALERTS and self.config.SMTP_USER:
            ok = self._send_email(animal_type=animal_type, body=message)
            status = "SENT" if ok else "FAILED"
            self.db.log_sms(
                recipient=self.config.FARMER_EMAIL,
                channel="SMTP_EMAIL",
                message=message,
                status=status,
            )
            results.append(f"Email:{status}")

        if not results and self.config.ENABLE_SIMULATED_GSM:
            self.db.log_sms(
                recipient=self.config.FARMER_PHONE,
                channel="SIMULATED_GSM",
                message=message,
                status="SIMULATED (Not Sent)",
            )
            logger.info("Simulated GSM SMS logged for %s: %s", self.config.FARMER_PHONE, message)
            results.append("SIMULATED_GSM:NOT_SENT")
        elif not results:
            results.append("NO_CHANNEL_ENABLED")

        return {"message": message, "summary": ", ".join(results)}

    def _send_twilio_sms(self, message: str) -> bool:
        url = (
            f"https://api.twilio.com/2010-04-01/Accounts/"
            f"{self.config.TWILIO_ACCOUNT_SID}/Messages.json"
        )
        try:
            resp = requests.post(
                url,
                data={
                    "From": self.config.TWILIO_FROM_NUMBER,
                    "To": self.config.FARMER_PHONE,
                    "Body": message,
                },
                auth=(self.config.TWILIO_ACCOUNT_SID, self.config.TWILIO_AUTH_TOKEN),
                timeout=8,
            )
            return 200 <= resp.status_code < 300
        except requests.RequestException as exc:
            logger.warning("Twilio SMS dispatch failed: %s", exc)
            return False

    def _send_email(self, *, animal_type: str, body: str) -> bool:
        msg = EmailMessage()
        msg["Subject"] = f"Crop Protection Alert: {animal_type.title()} Detected"
        msg["From"] = self.config.SMTP_USER
        msg["To"] = self.config.FARMER_EMAIL
        msg.set_content(body)
        try:
            with smtplib.SMTP(self.config.SMTP_SERVER, self.config.SMTP_PORT, timeout=10) as smtp:
                smtp.starttls()
                smtp.login(self.config.SMTP_USER, self.config.SMTP_PASSWORD)
                smtp.send_message(msg)
            return True
        except Exception as exc:
            logger.warning("Email alert dispatch failed: %s", exc)
            return False
