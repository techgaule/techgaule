from unittest.mock import patch

import httpx
import pytest

from app.config import get_settings
from app.email import EmailDeliveryError, EmailSender


def email_sender() -> EmailSender:
    settings = get_settings().model_copy(
        update={
            "brevo_api_key": "test-brevo-api-key",
            "mail_from": "noreply@example.test",
        }
    )
    return EmailSender(settings)


class FakeResponse:
    def __init__(self, status_code: int = 202) -> None:
        self.status_code = status_code


class FakeClient:
    def __init__(self, *args: object, **kwargs: object) -> None:
        self.kwargs = kwargs
        self.calls: list[dict[str, object]] = []

    def post(
        self,
        url: str,
        headers: dict[str, str],
        json: dict[str, object],
        timeout: httpx.Timeout | None = None,
    ) -> FakeResponse:
        self.calls.append({"url": url, "headers": headers, "json": json, "timeout": timeout})
        return FakeResponse()

    def __enter__(self) -> "FakeClient":
        return self

    def __exit__(self, *args: object) -> None:
        return None


def test_email_sender_posts_to_brevo_with_api_key_header() -> None:
    client = FakeClient()
    sender = email_sender()

    with patch("app.email.httpx.Client", return_value=client) as constructor:
        sender.send("user@example.test", "Verify your email", "Use this link.")

    constructor.assert_called_once()
    assert isinstance(constructor.call_args.kwargs.get("timeout"), httpx.Timeout)
    assert client.calls, "expected a POST call to be recorded"
    call = client.calls[0]
    assert call["url"] == "https://api.brevo.com/v3/smtp/email"
    assert call["headers"]["api-key"] == "test-brevo-api-key"
    assert call["headers"]["accept"] == "application/json"
    assert call["headers"]["content-type"] == "application/json"
    assert call["json"]["sender"]["email"] == "noreply@example.test"
    assert call["json"]["sender"]["name"] == "TechGaule"
    assert call["json"]["to"] == [{"email": "user@example.test"}]
    assert call["json"]["subject"] == "Verify your email"
    assert call["json"]["htmlContent"] == "<p>Use this link.</p>"
    assert call["json"]["textContent"] == "Use this link."


def test_email_sender_raises_when_brevo_not_configured() -> None:
    settings = get_settings().model_copy(update={"brevo_api_key": None, "mail_from": None})
    sender = EmailSender(settings)

    with pytest.raises(EmailDeliveryError):
        sender.send("user@example.test", "Verify your email", "Use this link.")


def test_email_sender_raises_when_brevo_api_key_missing() -> None:
    settings = get_settings().model_copy(
        update={"brevo_api_key": "", "mail_from": "noreply@example.test"}
    )
    sender = EmailSender(settings)

    with pytest.raises(EmailDeliveryError):
        sender.send("user@example.test", "Verify your email", "Use this link.")


def test_email_sender_raises_when_mail_from_missing() -> None:
    settings = get_settings().model_copy(
        update={"brevo_api_key": "test-brevo-api-key", "mail_from": ""}
    )
    sender = EmailSender(settings)

    with pytest.raises(EmailDeliveryError):
        sender.send("user@example.test", "Verify your email", "Use this link.")


def test_email_sender_rejects_non_success_status_without_secret() -> None:
    client = FakeClient()
    sender = email_sender()

    with patch("app.email.httpx.Client", return_value=client), patch.object(
        client, "post", return_value=FakeResponse(status_code=401)
    ):
        with pytest.raises(EmailDeliveryError) as error:
            sender.send("user@example.test", "Verify your email", "Use this link.")

    assert "test-brevo-api-key" not in str(error.value)
    assert error.value.__suppress_context__ is True


def test_email_sender_suppresses_http_error_details() -> None:
    sender = email_sender()

    with patch(
        "app.email.httpx.Client",
        side_effect=httpx.ConnectError("boom"),
    ):
        with pytest.raises(EmailDeliveryError) as error:
            sender.send("user@example.test", "Verify your email", "Use this link.")

    assert "test-brevo-api-key" not in str(error.value)
    assert error.value.__suppress_context__ is True
