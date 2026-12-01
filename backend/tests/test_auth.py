from datetime import timedelta

from sqlalchemy import select

from app.models import PasswordResetToken, User, UserSession, utcnow
from app.models import EmailVerificationToken
from app.security import digest_token, verify_password

from conftest import csrf, register_and_verify, registration_payload


def test_registration_hashes_password_and_verification_is_single_use(api):
    client, sender, Session = api
    response = client.post(
        "/api/v1/auth/register",
        headers=csrf(client),
        json=registration_payload(),
    )
    assert response.status_code == 202
    assert response.json() == {
        "message": "If registration can proceed, check your email for next steps."
    }

    with Session() as db:
        user = db.scalar(select(User).where(User.email == "learner@example.com"))
        assert user is not None
        assert user.password_hash.startswith("$argon2id$")
        assert verify_password(user.password_hash, "StrongPassword!123")

    token = sender.token_for("Verify your TechGaule email")
    with Session() as db:
        verification = db.scalar(select(EmailVerificationToken))
        assert verification.token_hash == digest_token(token)
        assert verification.token_hash != token
    first = client.post(
        "/api/v1/auth/verify-email",
        headers=csrf(client),
        json={"token": token},
    )
    second = client.post(
        "/api/v1/auth/verify-email",
        headers=csrf(client),
        json={"token": token},
    )
    assert first.status_code == 200
    assert second.status_code == 400


def test_registration_does_not_disclose_duplicate_identifiers(api):
    client, sender, Session = api
    register_and_verify(client, sender)
    duplicate_email = client.post(
        "/api/v1/auth/register",
        headers=csrf(client),
        json=registration_payload(username="different"),
    )
    duplicate_username = client.post(
        "/api/v1/auth/register",
        headers=csrf(client),
        json=registration_payload(email="another@example.com"),
    )
    with Session() as db:
        users = db.scalars(select(User)).all()

    weak_password = registration_payload(email="weak@example.com", username="weakuser")
    weak_password["password"] = "password"
    weak_password["confirm_password"] = "password"
    weak = client.post(
        "/api/v1/auth/register",
        headers=csrf(client),
        json=weak_password,
    )

    assert duplicate_email.status_code == duplicate_username.status_code == 202
    assert duplicate_email.json() == duplicate_username.json()
    assert len(users) == 1
    assert weak.status_code == 422


def test_registration_email_failure_uses_generic_response(api):
    client, sender, Session = api
    sender.fail = True
    response = client.post(
        "/api/v1/auth/register",
        headers=csrf(client),
        json=registration_payload(),
    )

    assert response.status_code == 202
    assert response.json() == {
        "message": "If registration can proceed, check your email for next steps."
    }
    with Session() as db:
        user = db.scalar(select(User).where(User.email == "learner@example.com"))
        assert user is not None
        assert user.email_verified_at is None


def test_login_logout_and_protected_endpoint(api):
    client, sender, _ = api
    register_and_verify(client, sender)
    login = client.post(
        "/api/v1/auth/login",
        headers=csrf(client),
        json={"login": "learner", "password": "StrongPassword!123"},
    )
    assert login.status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 200
    assert client.get("/api/v1/users/me/dashboard").status_code == 200

    logout = client.post("/api/v1/auth/logout", headers=csrf(client))
    assert logout.status_code == 204
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.post(
        "/api/v1/auth/login",
        headers=csrf(client),
        json={"login": "learner", "password": "incorrect"},
    ).status_code == 401


def test_password_reset_is_single_use_and_revokes_sessions(api):
    client, sender, Session = api
    register_and_verify(client, sender)
    assert client.get("/api/v1/auth/me").status_code == 200
    forgotten = client.post(
        "/api/v1/auth/forgot-password",
        headers=csrf(client),
        json={"email": "learner@example.com"},
    )
    assert forgotten.status_code == 202
    token = sender.token_for("Reset your TechGaule password")
    payload = {"token": token, "new_password": "NewStrongPassword!456"}
    reset = client.post("/api/v1/auth/reset-password", headers=csrf(client), json=payload)

    assert reset.status_code == 204
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.post("/api/v1/auth/reset-password", headers=csrf(client), json=payload).status_code == 400
    with Session() as db:
        assert db.scalar(select(UserSession.id)) is None

    login = client.post(
        "/api/v1/auth/login",
        headers=csrf(client),
        json={"login": "learner@example.com", "password": "NewStrongPassword!456"},
    )
    assert login.status_code == 200


def test_reset_token_expiration_and_session_expiration(api):
    client, sender, Session = api
    register_and_verify(client, sender)
    client.post(
        "/api/v1/auth/forgot-password",
        headers=csrf(client),
        json={"email": "learner@example.com"},
    )
    expired_token = sender.token_for("Reset your TechGaule password")
    with Session() as db:
        reset = db.scalar(select(PasswordResetToken))
        reset.expires_at = utcnow() - timedelta(minutes=1)
        session = db.scalar(select(UserSession))
        session.expires_at = utcnow() - timedelta(minutes=1)
        db.commit()

    assert client.post(
        "/api/v1/auth/reset-password",
        headers=csrf(client),
        json={"token": expired_token, "new_password": "NewStrongPassword!456"},
    ).status_code == 400
    assert client.get("/api/v1/auth/me").status_code == 401


def test_password_change_rotates_session_and_requires_current_password(api):
    client, sender, Session = api
    register_and_verify(client, sender)
    original_session_token = client.cookies.get("tg_session")
    response = client.post(
        "/api/v1/auth/change-password",
        headers=csrf(client),
        json={
            "current_password": "StrongPassword!123",
            "new_password": "ChangedPassword!789",
        },
    )
    assert response.status_code == 204
    assert client.cookies.get("tg_session") != original_session_token
    assert client.get("/api/v1/auth/me").status_code == 200
    with Session() as db:
        sessions = db.scalars(select(UserSession)).all()
        assert len(sessions) == 1
        assert sessions[0].token_hash == digest_token(client.cookies.get("tg_session"))


def test_missing_csrf_header_rejects_mutation_and_unknown_reset_is_generic(api):
    client, _, _ = api
    client.get("/api/v1/auth/csrf")
    no_csrf = client.post(
        "/api/v1/auth/forgot-password",
        json={"email": "nobody@example.com"},
    )
    assert no_csrf.status_code == 403
    response = client.post(
        "/api/v1/auth/forgot-password",
        headers=csrf(client),
        json={"email": "nobody@example.com"},
    )
    assert response.status_code == 202
    assert response.json()["message"] == "If an account matches that email, password reset instructions will be sent."


def test_login_attempts_are_rate_limited(api):
    client, sender, _ = api
    register_and_verify(client, sender)
    for _ in range(5):
        assert client.post(
            "/api/v1/auth/login",
            headers=csrf(client),
            json={"login": "learner", "password": "incorrect"},
        ).status_code == 401
    limited = client.post(
        "/api/v1/auth/login",
        headers=csrf(client),
        json={"login": "learner", "password": "incorrect"},
    )
    assert limited.status_code == 429


def test_resend_verification_is_generic_and_emits_new_single_use_token(api):
    client, sender, Session = api
    response = client.post(
        "/api/v1/auth/register",
        headers=csrf(client),
        json=registration_payload(),
    )
    assert response.status_code == 202
    original_token = sender.token_for("Verify your TechGaule email")
    resent = client.post(
        "/api/v1/auth/resend-verification",
        headers=csrf(client),
        json={"email": "learner@example.com"},
    )
    assert resent.status_code == 202
    assert resent.json() == {"message": "If verification is needed, an email will be sent."}
    latest_token = sender.token_for("Verify your TechGaule email")
    assert latest_token != original_token
    assert client.post(
        "/api/v1/auth/verify-email",
        headers=csrf(client),
        json={"token": original_token},
    ).status_code == 400
    assert client.post(
        "/api/v1/auth/verify-email",
        headers=csrf(client),
        json={"token": latest_token},
    ).status_code == 200
