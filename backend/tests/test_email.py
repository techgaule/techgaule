import smtplib
from unittest.mock import MagicMock, patch

import pytest

from app.config import get_settings
from app.email import EmailDeliveryError, EmailSender


def email_sender(use_tls: bool) -> EmailSender:
    settings = get_settings().model_copy(
        update={
            "smtp_host": "smtp.example.test",
            "smtp_port": 587 if use_tls else 465,
            "smtp_username": "techgaule",
            "smtp_password": "test-smtp-password",
            "smtp_from_email": "noreply@example.test",
            "smtp_use_tls": use_tls,
        }
    )
    return EmailSender(settings)


@pytest.mark.parametrize("use_tls", [True, False])
def test_email_sender_uses_verified_tls_transport(use_tls):
    client = MagicMock()
    transport = MagicMock()
    transport.__enter__.return_value = client
    context = MagicMock()
    sender = email_sender(use_tls)

    transport_name = "SMTP" if use_tls else "SMTP_SSL"
    with (
        patch(f"app.email.smtplib.{transport_name}", return_value=transport) as constructor,
        patch("app.email.ssl.create_default_context", return_value=context),
    ):
        sender.send("user@example.test", "Test", "Message")

    if use_tls:
        constructor.assert_called_once_with("smtp.example.test", 587, timeout=10)
        client.starttls.assert_called_once_with(context=context)
    else:
        constructor.assert_called_once_with(
            "smtp.example.test",
            465,
            context=context,
            timeout=10,
        )
    client.login.assert_called_once_with("techgaule", "test-smtp-password")
    client.send_message.assert_called_once()


def test_email_sender_suppresses_smtp_error_details():
    client = MagicMock()
    client.login.side_effect = smtplib.SMTPAuthenticationError(
        535,
        b"test-smtp-password must not appear in logs",
    )
    transport = MagicMock()
    transport.__enter__.return_value = client

    with patch("app.email.smtplib.SMTP", return_value=transport):
        with pytest.raises(EmailDeliveryError) as error:
            email_sender(use_tls=True).send("user@example.test", "Test", "Message")

    assert "test-smtp-password" not in str(error.value)
    assert error.value.__suppress_context__ is True
