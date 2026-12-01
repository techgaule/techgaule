import smtplib
import ssl
from email.message import EmailMessage

from app.config import Settings


class EmailDeliveryError(RuntimeError):
    pass


class EmailSender:
    def __init__(self, settings: Settings):
        self.settings = settings

    def send(self, recipient: str, subject: str, text: str) -> None:
        settings = self.settings
        if not all(
            [
                settings.smtp_host,
                settings.smtp_from_email,
                settings.smtp_username,
                settings.smtp_password,
            ]
        ):
            raise EmailDeliveryError("SMTP email delivery is not configured.")

        message = EmailMessage()
        message["Subject"] = subject
        message["From"] = settings.smtp_from_email
        message["To"] = recipient
        message.set_content(text)

        try:
            if settings.smtp_use_tls:
                with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
                    smtp.starttls(context=ssl.create_default_context())
                    smtp.login(settings.smtp_username, settings.smtp_password)
                    smtp.send_message(message)
            else:
                with smtplib.SMTP_SSL(
                    settings.smtp_host,
                    settings.smtp_port,
                    context=ssl.create_default_context(),
                    timeout=10,
                ) as smtp:
                    smtp.login(settings.smtp_username, settings.smtp_password)
                    smtp.send_message(message)
        except (OSError, smtplib.SMTPException) as exc:
            raise EmailDeliveryError("Email provider could not deliver the message.") from exc
