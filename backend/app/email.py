import logging
from typing import Any

import httpx

from app.config import Settings

logger = logging.getLogger(__name__)

BREVO_API_URL = "https://api.brevo.com/v3/smtp/email"


class EmailDeliveryError(RuntimeError):
    pass


class EmailSender:
    def __init__(self, settings: Settings):
        self.settings = settings

    def send(self, recipient: str, subject: str, text: str) -> None:
        settings = self.settings
        api_key = (settings.brevo_api_key or "").strip()
        sender_email = (settings.mail_from or "").strip()
        if not api_key or not sender_email:
            raise EmailDeliveryError("Brevo email delivery is not configured.")

        payload: dict[str, Any] = {
            "sender": {"name": "TechGaule", "email": sender_email},
            "to": [{"email": recipient}],
            "subject": subject,
            "htmlContent": f"<p>{text}</p>",
            "textContent": text,
        }
        headers = {
            "accept": "application/json",
            "api-key": api_key,
            "content-type": "application/json",
        }

        timeout = httpx.Timeout(connect=5.0, read=10.0, write=10.0, pool=5.0)
        try:
            with httpx.Client(timeout=timeout) as client:
                response = client.post(BREVO_API_URL, headers=headers, json=payload)
        except httpx.HTTPError as exc:
            logger.warning("Brevo email request failed: %s", type(exc).__name__)
            raise EmailDeliveryError("Email provider could not deliver the message.") from None

        if response.status_code not in (200, 201, 202):
            logger.warning(
                "Brevo API rejected email request with status %s.", response.status_code
            )
            raise EmailDeliveryError("Email provider could not deliver the message.") from None
