import logging
import re
import secrets
from hmac import compare_digest
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response, status
from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2 import id_token
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.dependencies import (
    CSRF_COOKIE,
    SESSION_COOKIE,
    cookie_options,
    get_current_session,
    get_current_user,
    require_csrf,
)
from app.email import EmailDeliveryError, EmailSender
from app.models import (
    AuditLog,
    EmailVerificationToken,
    LoginAttempt,
    PasswordResetToken,
    Role,
    User,
    UserProfile,
    UserRole,
    UserSession,
    Notification,
    UserActivity,
    utcnow,
)
from app.modules.identity.presenters import user_response
from app.schemas import (
    LoginRequest,
    GoogleSignInRequest,
    PasswordChangeRequest,
    PasswordResetConfirmRequest,
    PasswordResetRequest,
    RegistrationRequest,
    RegistrationResponse,
    TokenRequest,
    UserProfileUpdate,
    UserResponse,
)
from app.security import digest_token, generate_token, hash_password, new_expiry, verify_password

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["authentication"])

LOGIN_LIMIT = 5
LOGIN_WINDOW = timedelta(minutes=15)
RESET_WINDOW = timedelta(hours=1)
EMAIL_ACTION_LIMIT = 3
EMAIL_ACTION_IP_LIMIT = 10
TOKEN_TTL = timedelta(hours=24)
DUMMY_PASSWORD_HASH = hash_password("invalid-login-dummy-password")
REGISTRATION_MESSAGE = "If registration can proceed, check your email for next steps."
PASSWORD_RESET_MESSAGE = "If an account matches that email, password reset instructions will be sent."
VERIFICATION_MESSAGE = "If verification is needed, an email will be sent."


def get_email_sender() -> EmailSender:
    return EmailSender(get_settings())


def _client_hash(request: Request) -> str:
    remote = request.client.host if request.client else "unknown"
    return digest_token(remote)


def _record_attempt(
    db: Session,
    *,
    action: str,
    identifier: str,
    client_hash: str,
    succeeded: bool,
) -> None:
    db.add(
        LoginAttempt(
            action=action,
            identifier_hash=digest_token(identifier.lower()),
            client_hash=client_hash,
            succeeded=succeeded,
        )
    )


def _is_limited(
    db: Session,
    *,
    action: str,
    identifier: str,
    client_hash: str,
    limit: int,
    window: timedelta,
) -> bool:
    if db.get_bind().dialect.name == "postgresql":
        lock_key = ":".join(
            [action, digest_token(identifier.lower()), client_hash]
        )
        db.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
            {"lock_key": lock_key},
        )
    cutoff = utcnow() - window
    count = db.scalar(
        select(func.count(LoginAttempt.id)).where(
            LoginAttempt.action == action,
            LoginAttempt.identifier_hash == digest_token(identifier.lower()),
            LoginAttempt.client_hash == client_hash,
            LoginAttempt.created_at >= cutoff,
            LoginAttempt.succeeded.is_(False),
        )
    )
    return int(count or 0) >= limit


def _email_action_global_hash(action: str) -> str:
    return digest_token(f"global-email-action:{action}")


def _email_action_is_limited(
    db: Session,
    *,
    action: str,
    email: str,
    client_hash: str,
) -> bool:
    return _is_limited(
        db,
        action=f"{action}_account",
        identifier=email,
        client_hash=_email_action_global_hash(action),
        limit=EMAIL_ACTION_LIMIT,
        window=RESET_WINDOW,
    ) or _is_limited(
        db,
        action=f"{action}_ip",
        identifier="all",
        client_hash=client_hash,
        limit=EMAIL_ACTION_IP_LIMIT,
        window=RESET_WINDOW,
    )


def _record_email_action_attempt(
    db: Session,
    *,
    action: str,
    email: str,
    client_hash: str,
) -> None:
    _record_attempt(
        db,
        action=f"{action}_account",
        identifier=email,
        client_hash=_email_action_global_hash(action),
        succeeded=False,
    )
    _record_attempt(
        db,
        action=f"{action}_ip",
        identifier="all",
        client_hash=client_hash,
        succeeded=False,
    )


def _is_expired(value: datetime) -> bool:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value <= utcnow()


def _send_token_email(
    sender: EmailSender,
    *,
    recipient: str,
    subject: str,
    path: str,
    token: str,
) -> None:
    frontend = get_settings().frontend_origin.rstrip("/")
    sender.send(
        recipient,
        subject,
        f"Use this secure, single-use link to continue:\n\n{frontend}{path}#token={token}\n\n"
        "If you did not request this, you can ignore this message.",
    )


def _send_registration_verification_email(
    sender: EmailSender,
    recipient: str,
    token: str,
) -> None:
    try:
        _send_token_email(
            sender,
            recipient=recipient,
            subject="Verify your TechGaule email",
            path="/verify-email",
            token=token,
        )
    except EmailDeliveryError:
        logger.warning("Registration verification email could not be delivered.")


def _new_session(db: Session, user: User) -> tuple[str, str, UserSession]:
    session_token = generate_token()
    csrf_token = generate_token()
    expires_at = new_expiry(days=get_settings().session_ttl_days)
    session = UserSession(
        user_id=user.id,
        token_hash=digest_token(session_token),
        csrf_token_hash=digest_token(csrf_token),
        expires_at=expires_at,
    )
    db.add(session)
    return session_token, csrf_token, session


def _set_auth_cookies(response: Response, session_token: str, csrf_token: str) -> None:
    options = cookie_options()
    response.set_cookie(
        SESSION_COOKIE,
        session_token,
        max_age=get_settings().session_ttl_days * 24 * 60 * 60,
        **options,
    )
    response.set_cookie(
        CSRF_COOKIE,
        csrf_token,
        max_age=get_settings().session_ttl_days * 24 * 60 * 60,
        **options,
    )


@router.get("/csrf")
def issue_csrf_token(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    token = generate_token()
    session_token = request.cookies.get(SESSION_COOKIE)
    if session_token:
        session = db.scalar(
            select(UserSession).where(
                UserSession.token_hash == digest_token(session_token),
                UserSession.revoked_at.is_(None),
            )
        )
        if session:
            session.csrf_token_hash = digest_token(token)
            db.commit()
    response.set_cookie(
        CSRF_COOKIE,
        token,
        max_age=60 * 60,
        **cookie_options(),
    )
    return {"csrf_token": token}


@router.post("/register", response_model=RegistrationResponse, status_code=status.HTTP_202_ACCEPTED)
def register(
    payload: RegistrationRequest,
    request: Request,
    response: Response,
    background_tasks: BackgroundTasks,
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
    sender: EmailSender = Depends(get_email_sender),
) -> RegistrationResponse:
    email = str(payload.email).strip().lower()
    username = payload.username.strip().lower()
    client_hash = _client_hash(request)
    role = db.scalar(select(Role).where(Role.scope == "platform", Role.name == "user"))
    if role is None:
        raise HTTPException(status_code=503, detail="Authentication roles are not initialized.")

    if _email_action_is_limited(
        db,
        action="registration",
        email=email,
        client_hash=client_hash,
    ):
        return RegistrationResponse(message=REGISTRATION_MESSAGE)

    if db.scalar(select(User.id).where((User.email == email) | (User.username == username))):
        _record_email_action_attempt(
            db,
            action="registration",
            email=email,
            client_hash=client_hash,
        )
        db.commit()
        return RegistrationResponse(message=REGISTRATION_MESSAGE)

    password_hash = hash_password(payload.password)
    user = User(username=username, email=email, password_hash=password_hash)
    db.add(user)
    db.flush()
    db.add(UserProfile(user_id=user.id, full_name=payload.full_name.strip()))
    db.add(UserRole(user_id=user.id, role_id=role.id))

    raw_token = generate_token()
    db.add(
        EmailVerificationToken(
            user_id=user.id,
            token_hash=digest_token(raw_token),
            expires_at=new_expiry(minutes=int(TOKEN_TTL.total_seconds() / 60)),
        )
    )
    db.add(AuditLog(actor_user_id=user.id, event_type="auth.registration"))
    db.add(UserActivity(
        user_id=user.id,
        event_type="auth.registration",
        description="Created a TechGaule account",
        metadata_json=None,
    ))
    db.add(Notification(
        user_id=user.id,
        title="Welcome to TechGaule",
        message="Your account is ready. Verify your email and begin learning.",
    ))
    _record_email_action_attempt(
        db,
        action="registration",
        email=email,
        client_hash=client_hash,
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        logger.info("Registration ignored because a unique identifier already exists.")
        _record_email_action_attempt(
            db,
            action="registration",
            email=email,
            client_hash=client_hash,
        )
        db.commit()
        return RegistrationResponse(message=REGISTRATION_MESSAGE)

    background_tasks.add_task(
        _send_registration_verification_email,
        sender,
        email,
        raw_token,
    )
    db.refresh(user)
    response.headers["Cache-Control"] = "no-store"
    return RegistrationResponse(message=REGISTRATION_MESSAGE)


@router.post("/login", response_model=UserResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> UserResponse:
    client_hash = _client_hash(request)
    login_id = payload.login.strip().lower()
    if _is_limited(
        db,
        action="login",
        identifier=login_id,
        client_hash=client_hash,
        limit=LOGIN_LIMIT,
        window=LOGIN_WINDOW,
    ):
        raise HTTPException(status_code=429, detail="Too many login attempts. Try again later.")

    user = db.scalar(select(User).where((User.email == login_id) | (User.username == login_id)))
    valid_password = verify_password(
        user.password_hash if user else DUMMY_PASSWORD_HASH,
        payload.password,
    )
    if user is None or not valid_password or user.status != "active" or user.email_verified_at is None:
        _record_attempt(
            db,
            action="login",
            identifier=login_id,
            client_hash=client_hash,
            succeeded=False,
        )
        db.commit()
        raise HTTPException(status_code=401, detail="Unable to log in. Check your details and verify your email.")

    now = utcnow()
    user.last_login_at = now
    _record_attempt(
        db,
        action="login",
        identifier=login_id,
        client_hash=client_hash,
        succeeded=True,
    )
    db.add(AuditLog(actor_user_id=user.id, event_type="auth.login"))
    session_token, csrf_token, _session = _new_session(db, user)
    db.commit()
    db.refresh(user)
    _set_auth_cookies(response, session_token, csrf_token)
    response.headers["Cache-Control"] = "no-store"
    return user_response(db, user)


@router.get("/google/config")
def google_sign_in_config() -> dict[str, str | bool | None]:
    client_id = get_settings().google_client_id
    return {"enabled": bool(client_id), "client_id": client_id}


@router.get("/google/nonce")
def issue_google_nonce(response: Response) -> dict[str, str]:
    if not get_settings().google_client_id:
        raise HTTPException(status_code=404, detail="Google sign-in is not configured.")
    nonce = generate_token()
    response.set_cookie("tg_google_nonce", nonce, max_age=600, **cookie_options())
    response.headers["Cache-Control"] = "no-store"
    return {"nonce": nonce}


def _new_google_username(db: Session, email: str) -> str:
    local_part = email.split("@", 1)[0].lower()
    stem = re.sub(r"[^a-z0-9_.-]", "", local_part).strip("._-") or "learner"
    stem = stem[:23]
    for _ in range(8):
        candidate = f"{stem}-{secrets.token_hex(4)}"
        if db.scalar(select(User.id).where(User.username == candidate)) is None:
            return candidate
    raise HTTPException(status_code=503, detail="Could not create an account. Please try again.")


@router.post("/google", response_model=UserResponse)
def google_sign_in(
    payload: GoogleSignInRequest,
    request: Request,
    response: Response,
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> UserResponse:
    settings = get_settings()
    client_id = settings.google_client_id
    nonce = request.cookies.get("tg_google_nonce", "")
    if not client_id or not nonce:
        raise HTTPException(status_code=401, detail="Google sign-in expired. Please try again.")

    client_hash = _client_hash(request)
    if _is_limited(
        db,
        action="google_login",
        identifier=client_hash,
        client_hash=client_hash,
        limit=LOGIN_LIMIT,
        window=LOGIN_WINDOW,
    ):
        raise HTTPException(status_code=429, detail="Too many sign-in attempts. Try again later.")

    try:
        claims = id_token.verify_oauth2_token(
            payload.credential,
            GoogleRequest(timeout=5),
            audience=client_id,
        )
    except (ValueError, GoogleAuthError, OSError) as exc:
        logger.info("Google sign-in token verification failed: %s", type(exc).__name__)
        _record_attempt(
            db,
            action="google_login",
            identifier=client_hash,
            client_hash=client_hash,
            succeeded=False,
        )
        db.commit()
        raise HTTPException(status_code=401, detail="Unable to verify Google sign-in. Please try again.") from exc

    if not compare_digest(str(claims.get("nonce", "")), nonce):
        raise HTTPException(status_code=401, detail="Google sign-in expired. Please try again.")
    subject = claims.get("sub")
    email = str(claims.get("email", "")).strip().lower()
    if not subject or not email or claims.get("email_verified") is not True:
        raise HTTPException(status_code=401, detail="Google must verify your email address to sign in.")

    user = db.scalar(select(User).where(User.google_subject == subject))
    created_account = False
    if user is None:
        user = db.scalar(select(User).where(func.lower(User.email) == email))
        if user is not None:
            if user.email_verified_at is None:
                raise HTTPException(status_code=409, detail="Verify your email before connecting Google sign-in.")
            if user.google_subject and user.google_subject != subject:
                raise HTTPException(status_code=409, detail="This account is connected to another Google account.")
            user.google_subject = subject
        else:
            if not payload.accept_terms:
                raise HTTPException(status_code=400, detail="Accept the Terms of Service and Privacy Policy to create your account.")
            role = db.scalar(select(Role).where(Role.scope == "platform", Role.name == "user"))
            if role is None:
                raise HTTPException(status_code=503, detail="Authentication roles are not initialized.")
            user = User(
                username=_new_google_username(db, email),
                email=email,
                password_hash=hash_password(generate_token()),
                google_subject=subject,
                email_verified_at=utcnow(),
            )
            created_account = True
            db.add(user)
            db.flush()
            display_name = str(claims.get("name") or email.split("@", 1)[0]).strip()[:120]
            picture = claims.get("picture")
            safe_picture = picture if isinstance(picture, str) and picture.startswith("https://") else None
            db.add(UserProfile(user_id=user.id, full_name=display_name or "TechGaule learner", profile_picture_url=safe_picture))
            db.add(UserRole(user_id=user.id, role_id=role.id))
            db.add(Notification(
                user_id=user.id,
                title="Welcome to TechGaule",
                message="Your account is ready. Start learning and practicing.",
            ))
            db.add(UserActivity(
                user_id=user.id,
                event_type="auth.registration",
                description="Created a TechGaule account with Google",
                metadata_json=None,
            ))

    if user.status != "active":
        raise HTTPException(status_code=403, detail="This account is not available.")

    now = utcnow()
    user.last_login_at = now
    _record_attempt(
        db,
        action="google_login",
        identifier=email,
        client_hash=client_hash,
        succeeded=True,
    )
    db.add(AuditLog(actor_user_id=user.id, event_type="auth.google_registration" if created_account else "auth.google_login"))
    if created_account:
        db.add(UserActivity(
            user_id=user.id,
            event_type="auth.login",
            description="Signed in with Google",
            metadata_json=None,
        ))
    session_token, csrf_token, _session = _new_session(db, user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        logger.info("Google sign-in could not link an identity due to a unique account conflict.")
        raise HTTPException(status_code=409, detail="This Google account could not be connected. Sign in with your existing account.") from exc
    db.refresh(user)
    _set_auth_cookies(response, session_token, csrf_token)
    response.delete_cookie("tg_google_nonce", path="/", secure=settings.cookie_secure, httponly=True, samesite="lax")
    response.headers["Cache-Control"] = "no-store"
    return user_response(db, user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request,
    response: Response,
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> Response:
    session_token = request.cookies.get(SESSION_COOKIE)
    if session_token:
        session = db.scalar(
            select(UserSession).where(UserSession.token_hash == digest_token(session_token))
        )
        if session and session.revoked_at is None:
            session.revoked_at = utcnow()
            db.add(AuditLog(actor_user_id=session.user_id, event_type="auth.logout"))
            db.commit()
    response.delete_cookie(SESSION_COOKIE, path="/", secure=get_settings().cookie_secure, httponly=True, samesite="lax")
    response.delete_cookie(CSRF_COOKIE, path="/", secure=get_settings().cookie_secure, httponly=True, samesite="lax")
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.post("/forgot-password", status_code=status.HTTP_202_ACCEPTED)
def forgot_password(
    payload: PasswordResetRequest,
    request: Request,
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
    sender: EmailSender = Depends(get_email_sender),
) -> dict[str, str]:
    client_hash = _client_hash(request)
    email = str(payload.email).strip().lower()
    if _email_action_is_limited(
        db,
        action="password_reset",
        email=email,
        client_hash=client_hash,
    ):
        return {"message": PASSWORD_RESET_MESSAGE}

    user = db.scalar(select(User).where(User.email == email, User.status == "active"))
    if user:
        db.query(PasswordResetToken).filter(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.used_at.is_(None),
        ).update({PasswordResetToken.used_at: utcnow()}, synchronize_session=False)
        raw_token = generate_token()
        db.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=digest_token(raw_token),
                expires_at=new_expiry(minutes=60),
            )
        )
        try:
            _send_token_email(
                sender,
                recipient=email,
                subject="Reset your TechGaule password",
                path="/reset-password",
                token=raw_token,
            )
        except EmailDeliveryError:
            db.rollback()
            logger.warning("Password reset email delivery is unavailable.")
            _record_email_action_attempt(
                db,
                action="password_reset",
                email=email,
                client_hash=client_hash,
            )
            db.commit()
            return {"message": PASSWORD_RESET_MESSAGE}
        db.add(AuditLog(actor_user_id=user.id, event_type="auth.password_reset_requested"))
    _record_email_action_attempt(
        db,
        action="password_reset",
        email=email,
        client_hash=client_hash,
    )
    db.commit()
    return {"message": PASSWORD_RESET_MESSAGE}


@router.post("/reset-password", status_code=status.HTTP_204_NO_CONTENT)
def reset_password(
    payload: PasswordResetConfirmRequest,
    response: Response,
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> Response:
    token_row = db.scalar(
        select(PasswordResetToken).where(
            PasswordResetToken.token_hash == digest_token(payload.token),
            PasswordResetToken.used_at.is_(None),
        ).with_for_update()
    )
    if token_row is None or _is_expired(token_row.expires_at):
        raise HTTPException(status_code=400, detail="This password reset link is invalid or expired.")

    user = db.get(User, token_row.user_id)
    if user is None or user.status != "active":
        raise HTTPException(status_code=400, detail="This password reset link is invalid or expired.")
    token_row.used_at = utcnow()
    user.password_hash = hash_password(payload.new_password)
    db.query(PasswordResetToken).filter(
        PasswordResetToken.user_id == user.id,
        PasswordResetToken.id != token_row.id,
        PasswordResetToken.used_at.is_(None),
    ).update({PasswordResetToken.used_at: utcnow()}, synchronize_session=False)
    db.query(UserSession).filter(UserSession.user_id == user.id).delete(synchronize_session=False)
    db.add(AuditLog(actor_user_id=user.id, event_type="auth.password_reset_completed"))
    db.commit()
    response.delete_cookie(
        SESSION_COOKIE,
        path="/",
        secure=get_settings().cookie_secure,
        httponly=True,
        samesite="lax",
    )
    response.delete_cookie(
        CSRF_COOKIE,
        path="/",
        secure=get_settings().cookie_secure,
        httponly=True,
        samesite="lax",
    )
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.post("/verify-email", response_model=UserResponse)
def verify_email(
    payload: TokenRequest,
    response: Response,
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> UserResponse:
    token_row = db.scalar(
        select(EmailVerificationToken).where(
            EmailVerificationToken.token_hash == digest_token(payload.token),
            EmailVerificationToken.used_at.is_(None),
        ).with_for_update()
    )
    if token_row is None or _is_expired(token_row.expires_at):
        raise HTTPException(status_code=400, detail="This verification link is invalid or expired.")
    user = db.get(User, token_row.user_id)
    if user is None or user.status != "active":
        raise HTTPException(status_code=400, detail="This verification link is invalid or expired.")

    now = utcnow()
    token_row.used_at = now
    user.email_verified_at = now
    db.add(AuditLog(actor_user_id=user.id, event_type="auth.email_verified"))
    session_token, csrf_token, _session = _new_session(db, user)
    db.commit()
    db.refresh(user)
    _set_auth_cookies(response, session_token, csrf_token)
    return user_response(db, user)


@router.post("/resend-verification", status_code=status.HTTP_202_ACCEPTED)
def resend_verification(
    payload: PasswordResetRequest,
    request: Request,
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
    sender: EmailSender = Depends(get_email_sender),
) -> dict[str, str]:
    client_hash = _client_hash(request)
    email = str(payload.email).strip().lower()
    if _email_action_is_limited(
        db,
        action="email_verification",
        email=email,
        client_hash=client_hash,
    ):
        return {"message": VERIFICATION_MESSAGE}
    user = db.scalar(select(User).where(User.email == email, User.status == "active"))
    if user is None or user.email_verified_at is not None:
        _record_email_action_attempt(
            db,
            action="email_verification",
            email=email,
            client_hash=client_hash,
        )
        db.commit()
        return {"message": VERIFICATION_MESSAGE}

    db.query(EmailVerificationToken).filter(
        EmailVerificationToken.user_id == user.id,
        EmailVerificationToken.used_at.is_(None),
    ).update({EmailVerificationToken.used_at: utcnow()}, synchronize_session=False)
    raw_token = generate_token()
    db.add(
        EmailVerificationToken(
            user_id=user.id,
            token_hash=digest_token(raw_token),
            expires_at=new_expiry(minutes=24 * 60),
        )
    )
    try:
        _send_token_email(
            sender,
            recipient=user.email,
            subject="Verify your TechGaule email",
            path="/verify-email",
            token=raw_token,
        )
    except EmailDeliveryError:
        db.rollback()
        logger.warning("Verification email delivery is unavailable.")
        _record_email_action_attempt(
            db,
            action="email_verification",
            email=email,
            client_hash=client_hash,
        )
        db.commit()
        return {"message": VERIFICATION_MESSAGE}
    _record_email_action_attempt(
        db,
        action="email_verification",
        email=email,
        client_hash=client_hash,
    )
    db.commit()
    return {"message": VERIFICATION_MESSAGE}


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(
    payload: PasswordChangeRequest,
    response: Response,
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> Response:
    if not verify_password(user.password_hash, payload.current_password):
        raise HTTPException(status_code=400, detail="Current password is incorrect.")
    if verify_password(user.password_hash, payload.new_password):
        raise HTTPException(status_code=400, detail="Choose a password you have not used before.")

    user.password_hash = hash_password(payload.new_password)
    db.query(UserSession).filter(UserSession.user_id == user.id).delete(
        synchronize_session=False
    )
    session_token, csrf_token, _session = _new_session(db, user)
    db.add(AuditLog(actor_user_id=user.id, event_type="auth.password_changed"))
    db.commit()
    _set_auth_cookies(response, session_token, csrf_token)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get("/me", response_model=UserResponse)
def me(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserResponse:
    return user_response(db, user)


@router.patch("/me", response_model=UserResponse)
def update_profile(
    payload: UserProfileUpdate,
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> UserResponse:
    profile = db.get(UserProfile, user.id)
    if profile is None:
        raise HTTPException(status_code=404, detail="Profile not found.")
    payload_data = payload.model_dump(exclude_unset=True)
    username = payload_data.pop("username", None)
    if username is not None:
        normalized = username.strip().lower()
        existing = db.scalar(
            select(User.id).where(User.username == normalized, User.id != user.id)
        )
        if existing:
            raise HTTPException(status_code=409, detail="Username is already in use.")
        user.username = normalized
    for field, value in payload_data.items():
        if field == "profile_picture_url" and value is not None:
            value = str(value)
            if not value.startswith("https://"):
                raise HTTPException(status_code=422, detail="Profile picture URLs must use HTTPS.")
        if field in {"website", "github_url", "linkedin_url"} and value is not None:
            value = str(value)
        setattr(profile, field, value)
    db.add(AuditLog(actor_user_id=user.id, event_type="profile.updated"))
    db.commit()
    db.refresh(user)
    return user_response(db, user)
