import hashlib
import os
import secrets
from urllib.parse import urlsplit

import requests
from flask import abort, current_app, redirect, request, session
from sqlalchemy import text

from CTFd.cache import clear_team_session, clear_user_session
from CTFd.models import Teams, Users, db
from CTFd.plugins import bypass_csrf_protection
from CTFd.utils import get_config
from CTFd.utils.security.auth import login_user, logout_user
from CTFd.utils.user import authed, get_current_user


API_URL = os.environ.get(
    "TECHGAULE_API_URL", "http://api:8000/api/v1/ctfd/sso"
).rstrip("/")
INTEGRATION_SECRET = os.environ.get("TECHGAULE_INTEGRATION_SECRET", "")
RETURN_URL = os.environ.get("TECHGAULE_RETURN_URL", "http://localhost:3000/ctf")
REQUEST_TIMEOUT = 3


def _validate_config():
    parsed = urlsplit(RETURN_URL)
    production = os.environ.get("ENVIRONMENT", "development") == "production"
    if (
        len(INTEGRATION_SECRET) < 32
        or parsed.scheme not in {"http", "https"}
        or not parsed.netloc
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
        or (production and parsed.scheme != "https")
    ):
        raise RuntimeError("CTFd TechGaule identity integration is not configured.")


def _post_backend(path, payload):
    try:
        response = requests.post(
            f"{API_URL}/{path}",
            json=payload,
            headers={"X-TechGaule-Integration-Key": INTEGRATION_SECRET},
            timeout=REQUEST_TIMEOUT,
        )
    except requests.RequestException:
        current_app.logger.exception("TechGaule identity API is unavailable.")
        abort(503)
    if response.status_code == 401:
        abort(401)
    if response.status_code == 404:
        abort(404)
    if response.status_code == 409:
        abort(409)
    if response.status_code == 403:
        abort(403)
    if response.status_code >= 500:
        abort(503)
    if not response.ok:
        abort(400)
    try:
        return response.json()
    except requests.exceptions.JSONDecodeError:
        current_app.logger.error("TechGaule identity API returned an invalid response.")
        abort(503)


def _validate_identity(data):
    if not isinstance(data, dict):
        abort(503)
    if (
        not isinstance(data.get("subject"), int)
        or data["subject"] <= 0
        or not isinstance(data.get("team_subject"), int)
        or data["team_subject"] <= 0
        or not isinstance(data.get("name"), str)
        or not data["name"]
        or not isinstance(data.get("email"), str)
        or not data["email"]
        or not isinstance(data.get("team_name"), str)
        or not data["team_name"]
        or not isinstance(data.get("is_captain"), bool)
    ):
        abort(503)
    return data


def _synchronize_identity(data):
    if db.session.get_bind().dialect.name == "postgresql":
        lock_ids = {
            int.from_bytes(
                hashlib.sha256(f"{kind}:{value}".encode("ascii")).digest()[:8],
                byteorder="big",
                signed=True,
            )
            for kind, value in (
                ("team", data["team_subject"]),
                ("user", data["subject"]),
            )
        }
        for lock_id in sorted(lock_ids):
            db.session.execute(
                text("SELECT pg_advisory_xact_lock(:lock_id)"),
                {"lock_id": lock_id},
            )

    user = Users.query.filter_by(oauth_id=data["subject"]).first()
    if user is None:
        if Users.query.filter_by(email=data["email"]).first() is not None:
            abort(409)
        user = Users(
            name=data["name"],
            email=data["email"],
            password=secrets.token_urlsafe(48),
            oauth_id=data["subject"],
            verified=True,
        )
        db.session.add(user)
        db.session.flush()
    elif user.type != "user":
        abort(409)
    else:
        conflicting_email = Users.query.filter_by(email=data["email"]).first()
        if conflicting_email is not None and conflicting_email.id != user.id:
            abort(409)
        user.name = data["name"]
        user.email = data["email"]
        user.verified = True

    team = Teams.query.filter_by(oauth_id=data["team_subject"]).first()
    if team is None:
        team = Teams(
            name=data["team_name"],
            password=secrets.token_urlsafe(48),
            oauth_id=data["team_subject"],
            captain_id=user.id if data["is_captain"] else None,
        )
        db.session.add(team)
        db.session.flush()
    else:
        team.name = data["team_name"]
        if data["is_captain"]:
            team.captain_id = user.id

    if user.team_id is not None and user.team_id != team.id:
        abort(409)

    team_size_limit = int(get_config("team_size", default=0) or 0)
    if user.team_id is None and team_size_limit and len(team.members) >= team_size_limit:
        abort(409)
    user.team_id = team.id
    db.session.commit()
    clear_user_session(user_id=user.id)
    clear_team_session(team_id=team.id)
    return user, team


def load(app):
    _validate_config()
    if os.environ.get("ENVIRONMENT", "development") != "development":
        app.config["SESSION_COOKIE_SECURE"] = True
        app.config["PREFERRED_URL_SCHEME"] = "https"

    preset_configs = dict(app.config.get("PRESET_CONFIGS") or {})
    preset_configs["registration_visibility"] = "private"
    preset_configs["user_mode"] = "teams"
    app.config["PRESET_CONFIGS"] = preset_configs

    @app.before_request
    def enforce_techgaule_identity():
        if request.endpoint == "auth.register":
            abort(404)
        if not authed():
            return None

        user = get_current_user()
        if user is None or user.type == "admin":
            return None
        if user.oauth_id is None or user.team_id is None:
            logout_user()
            abort(403)

        result = _post_backend(
            "status",
            {
                "ctfd_subject": user.oauth_id,
                "ctfd_user_id": user.id,
                "ctfd_team_id": user.team_id,
            },
        )
        if not isinstance(result, dict) or result.get("active") is not True:
            logout_user()
            abort(403)
        captain_id = result.get("captain_id")
        if captain_id is not None and (
            not isinstance(captain_id, int) or captain_id <= 0
        ):
            abort(503)
        team = Teams.query.get(user.team_id)
        if team is None:
            logout_user()
            abort(403)
        if team.captain_id != captain_id:
            team.captain_id = captain_id
            db.session.commit()
            clear_team_session(team_id=team.id)
        return None

    @app.route("/plugins/techgaule/sso", methods=["POST"])
    @bypass_csrf_protection
    def techgaule_sso():
        token = request.form.get("token", "")
        if not 40 <= len(token) <= 200:
            abort(400)

        data = _validate_identity(_post_backend("consume", {"token": token}))
        user, team = _synchronize_identity(data)
        _post_backend(
            "link",
            {
                "ctfd_subject": data["subject"],
                "ctfd_user_id": user.id,
                "ctfd_team_subject": data["team_subject"],
                "ctfd_team_id": team.id,
            },
        )
        session.clear()
        login_user(user)
        return redirect(RETURN_URL, code=303)
