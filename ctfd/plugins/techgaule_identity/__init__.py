import hashlib
import math
import os
import re
import secrets
from datetime import datetime, timezone
from urllib.parse import urlencode, urlsplit

import requests
from flask import abort, current_app, jsonify, redirect, request, session
from sqlalchemy import text
from sqlalchemy.exc import ArgumentError
from sqlalchemy.engine import make_url

from CTFd.cache import clear_team_session, clear_user_session
from CTFd.models import Solves, Teams, Unlocks, Users, db
from CTFd.plugins import bypass_csrf_protection
from CTFd.utils import get_config
from CTFd.utils.security.auth import login_user, logout_user
from CTFd.utils.security.csrf import generate_nonce
from CTFd.utils.security.signing import hmac
from CTFd.utils.user import authed, get_current_user


API_HOSTPORT = os.environ.get("TECHGAULE_API_HOSTPORT", "").strip()
API_URL = (
    f"http://{API_HOSTPORT}/api/v1/ctfd/sso"
    if API_HOSTPORT
    else os.environ.get("TECHGAULE_API_URL", "http://api:8000/api/v1/ctfd/sso").rstrip("/")
)
INTEGRATION_SECRET = os.environ.get("TECHGAULE_INTEGRATION_SECRET", "")
RETURN_URL = os.environ.get("TECHGAULE_RETURN_URL", "http://localhost:3000/ctf")
REQUEST_TIMEOUT = 3
TRUSTED_API_URL = "http://api:8000/api/v1/ctfd/sso"
_PLACEHOLDER_MARKERS = (
    "change-me",
    "changeme",
    "default",
    "development",
    "example",
    "password",
    "placeholder",
    "replace",
    "sample",
    "secret",
    "test",
    "your-",
    "your_",
)


def _validate_production_secret(name, value):
    normalized = value.casefold()
    if not value or len(value) < 43 or any(
        marker in normalized for marker in _PLACEHOLDER_MARKERS
    ):
        raise RuntimeError(f"{name} must be a high-entropy, non-placeholder secret.")

    frequencies = [value.count(character) / len(value) for character in set(value)]
    entropy = -sum(frequency * math.log2(frequency) for frequency in frequencies)
    if entropy < 3.5:
        raise RuntimeError(f"{name} must be a high-entropy, non-placeholder secret.")


def _validate_config():
    production = os.environ.get("ENVIRONMENT", "development") == "production"
    try:
        parsed = urlsplit(RETURN_URL)
        parsed.port
    except ValueError:
        raise RuntimeError(
            "CTFd TechGaule identity integration is not configured."
        ) from None
    try:
        api = urlsplit(API_URL)
        api_port = api.port
    except ValueError:
        api = None
        api_port = None
    trusted_api_url = (
        api is not None
        and api.scheme == "http"
        and api.hostname is not None
        and "." not in api.hostname
        and api_port == 8000
        and api.username is None
        and api.password is None
        and api.path == "/api/v1/ctfd/sso"
        and not api.query
        and not api.fragment
    )
    if (
        len(INTEGRATION_SECRET) < 32
        or not trusted_api_url
        or parsed.hostname is None
        or parsed.scheme not in {"http", "https"}
        or not parsed.netloc
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
        or (production and parsed.scheme != "https")
    ):
        raise RuntimeError("CTFd TechGaule identity integration is not configured.")
    if production:
        database_url = os.environ.get("DATABASE_URL", "")
        try:
            parsed_database_url = make_url(database_url)
            database_port = parsed_database_url.port
        except (ArgumentError, TypeError, ValueError):
            raise RuntimeError(
                "CTFd DATABASE_URL must be a valid PostgreSQL connection URL."
            ) from None
        if (
            parsed_database_url.drivername not in {"postgresql", "postgresql+psycopg2"}
            or not parsed_database_url.host
            or not parsed_database_url.username
            or not parsed_database_url.password
            or (
                database_port is not None
                and not 1 <= database_port <= 65535
            )
        ):
            raise RuntimeError(
                "CTFd DATABASE_URL must use PostgreSQL with an explicit username and password."
            )

        secrets_to_validate = (
            ("CTFd SECRET_KEY", os.environ.get("SECRET_KEY", "")),
            ("CTFD_DATABASE_URL password", parsed_database_url.password),
            ("CTFD_INTEGRATION_SECRET", INTEGRATION_SECRET),
        )
        unique_values = set()
        for name, value in secrets_to_validate:
            _validate_production_secret(name, value)
            if value in unique_values:
                raise RuntimeError(f"{name} must be independently generated.")
            unique_values.add(value)


def _post_backend(path, payload):
    try:
        response = requests.post(
            f"{API_URL}/{path}",
            json=payload,
            headers={"X-TechGaule-Integration-Key": INTEGRATION_SECRET},
            timeout=REQUEST_TIMEOUT,
            allow_redirects=False,
        )
    except requests.RequestException:
        current_app.logger.exception("TechGaule identity API is unavailable.")
        abort(503)
    if 300 <= response.status_code < 400:
        current_app.logger.error("TechGaule identity API redirected a request; refusing the redirect.")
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
    if response.status_code == 204:
        return None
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
    if db.engine.dialect.name == "postgresql":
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


def _ctfd_api_request(user, method, path, body=None):
    with current_app.test_client() as client:
        with client.session_transaction() as ctfd_session:
            nonce = generate_nonce()
            ctfd_session["id"] = user.id
            ctfd_session["nonce"] = nonce
            ctfd_session["hash"] = hmac(user.password)
            ctfd_session.permanent = True

        headers = {"CSRF-Token": nonce} if method.upper() not in {"GET", "HEAD"} else {}
        options = {"headers": headers}
        if body is not None:
            options["json"] = body
        return client.open(path, method=method, **options)


def _ctfd_response_succeeded(response):
    return 200 <= response.status_code < 300


def _safe_ctfd_api_response(response, include_attempt_status=False):
    if 300 <= response.status_code < 400 or response.status_code >= 500:
        abort(503)

    body = response.get_json(silent=True)
    if include_attempt_status:
        if not isinstance(body, dict) or body.get("success") is not True:
            abort(503)
        data = body.get("data")
        allowed_statuses = {
            "correct",
            "incorrect",
            "already_solved",
            "ratelimited",
            "paused",
            "partial",
        }
        if not isinstance(data, dict):
            abort(503)
        result = data.get("status")
        if not isinstance(result, str) or result not in allowed_statuses:
            result = "unknown"
        return jsonify({"success": True, "data": {"status": result}})

    if not _ctfd_response_succeeded(response):
        return jsonify({"success": False, "error": "CTFd rejected the request."}), response.status_code
    if (
        not isinstance(body, dict)
        or body.get("success") is not True
        or "data" not in body
    ):
        abort(503)
    return jsonify({"success": True, "data": body["data"]})


def _integration_challenge_user():
    if len(INTEGRATION_SECRET) < 32 or not secrets.compare_digest(
        request.headers.get("X-TechGaule-Integration-Key", ""),
        INTEGRATION_SECRET,
    ):
        abort(401)

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        abort(400)
    subject = data.get("ctfd_subject")
    user_id = data.get("ctfd_user_id")
    team_id = data.get("ctfd_team_id")
    if any(
        isinstance(value, bool) or not isinstance(value, int) or value <= 0
        for value in (subject, user_id, team_id)
    ):
        abort(400)
    user = Users.query.filter_by(
        id=user_id,
        oauth_id=subject,
        team_id=team_id,
    ).first()
    if user is None or user.type != "user":
        abort(403)
    return user, data


def _challenge_id(data):
    challenge_id = data.get("challenge_id")
    if isinstance(challenge_id, bool) or not isinstance(challenge_id, int) or challenge_id <= 0:
        abort(400)
    return challenge_id


def _is_valid_flag_submission(submission):
    return (
        isinstance(submission, str)
        and len(submission) <= 4096
        and re.fullmatch(r"TechGaule\{[^{}\r\n]+\}", submission) is not None
    )


def _ctfd_challenge_has_solve(user, challenge_id):
    return (
        Solves.query.filter_by(
            challenge_id=challenge_id,
            team_id=user.team_id,
        ).first()
        is not None
    )


def _personal_ctfd_statistics(user):
    challenges_response = _ctfd_api_request(user, "GET", "/api/v1/challenges")
    solves_response = _ctfd_api_request(user, "GET", "/api/v1/users/me/solves")
    fails_response = _ctfd_api_request(user, "GET", "/api/v1/users/me/fails")
    responses = (
        challenges_response.get_json(silent=True),
        solves_response.get_json(silent=True),
        fails_response.get_json(silent=True),
    )
    if any(
        not _ctfd_response_succeeded(response)
        or not isinstance(body, dict)
        or body.get("success") is not True
        or "data" not in body
        for response, body in zip(
            (challenges_response, solves_response, fails_response),
            responses,
            strict=True,
        )
    ):
        abort(503)

    challenge_rows, solve_body, fail_body = responses
    challenges = challenge_rows["data"]
    solves = solve_body["data"]
    fail_meta = fail_body.get("meta")
    fail_count = fail_meta.get("count") if isinstance(fail_meta, dict) else None
    if (
        not isinstance(challenges, list)
        or not isinstance(solves, list)
        or not isinstance(fail_body["data"], list)
        or isinstance(fail_count, bool)
        or not isinstance(fail_count, int)
        or fail_count < 0
    ):
        abort(503)
    account = user.account
    score = account.get_score(admin=True)
    rank = account.get_place(admin=True, numeric=True)
    if (
        isinstance(score, bool)
        or not isinstance(score, int)
        or score < 0
        or (
            rank is not None
            and (
                isinstance(rank, bool)
                or not isinstance(rank, int)
                or rank < 0
            )
        )
    ):
        abort(503)

    challenge_by_id = {}
    category_totals = {}
    seen_challenge_ids = set()
    for challenge in challenges:
        if not isinstance(challenge, dict):
            abort(503)
        challenge_id = challenge.get("id")
        name = challenge.get("name")
        category = challenge.get("category")
        challenge_type = challenge.get("type")
        if (
            isinstance(challenge_id, bool)
            or not isinstance(challenge_id, int)
            or challenge_id <= 0
            or challenge_id in seen_challenge_ids
            or not isinstance(name, str)
            or not name
            or not isinstance(category, str)
            or not isinstance(challenge_type, str)
            or not challenge_type
        ):
            abort(503)
        seen_challenge_ids.add(challenge_id)
        if challenge_type == "hidden":
            continue
        challenge_by_id[challenge_id] = {
            "name": name,
            "category": category,
        }
        if category:
            category_totals[category] = category_totals.get(category, 0) + 1

    solve_ids = set()
    recent_solves = []
    for solve in solves:
        if not isinstance(solve, dict):
            abort(503)
        challenge_id = solve.get("challenge_id")
        solved_at = solve.get("date")
        challenge = challenge_by_id.get(challenge_id)
        if (
            isinstance(challenge_id, bool)
            or not isinstance(challenge_id, int)
            or challenge_id <= 0
            or challenge_id in solve_ids
            or not isinstance(solved_at, str)
        ):
            abort(503)
        try:
            parsed_date = datetime.fromisoformat(solved_at.replace("Z", "+00:00"))
        except ValueError:
            abort(503)
        if parsed_date.tzinfo is None:
            parsed_date = parsed_date.replace(tzinfo=timezone.utc)
        solve_ids.add(challenge_id)
        if challenge is not None:
            recent_solves.append(
                {
                    "challenge_name": challenge["name"],
                    "category": challenge["category"],
                    "solved_at": parsed_date.astimezone(timezone.utc).isoformat(),
                }
            )

    category_solved = {}
    for challenge_id in solve_ids:
        challenge = challenge_by_id.get(challenge_id)
        if challenge is not None and challenge["category"]:
            category_solved[challenge["category"]] = (
                category_solved.get(challenge["category"], 0) + 1
            )

    recent_solves.sort(key=lambda item: item["solved_at"], reverse=True)
    successful_submissions = len(solves)
    return {
        "score": score,
        "rank": rank if rank else None,
        "solved_challenges": successful_submissions,
        "submission_count": successful_submissions + fail_count,
        "successful_submissions": successful_submissions,
        "available_challenges": len(challenge_by_id),
        "category_progress": [
            {
                "category": category,
                "solved": category_solved.get(category, 0),
                "available": available,
            }
            for category, available in sorted(
                category_totals.items(),
                key=lambda item: item[0].casefold(),
            )
        ],
        "recent_solves": recent_solves[:10],
    }


def _unlock_ctfd_hint(user, challenge_id, hint_id):
    challenge_response = _ctfd_api_request(
        user,
        "GET",
        f"/api/v1/challenges/{challenge_id}",
    )
    challenge_body = challenge_response.get_json(silent=True)
    if (
        not _ctfd_response_succeeded(challenge_response)
        or not isinstance(challenge_body, dict)
        or challenge_body.get("success") is not True
        or not isinstance(challenge_body.get("data"), dict)
    ):
        return _safe_ctfd_api_response(challenge_response)
    hints = challenge_body["data"].get("hints")
    if not isinstance(hints, list):
        abort(503)
    hint_ids = []
    for item in hints:
        if (
            not isinstance(item, dict)
            or isinstance(item.get("id"), bool)
            or not isinstance(item.get("id"), int)
            or item["id"] <= 0
        ):
            abort(503)
        hint_ids.append(item["id"])
    if len(set(hint_ids)) != len(hint_ids):
        abort(503)
    hint_ids.sort()
    if hint_id not in hint_ids:
        abort(404)
    unlocked_hint_ids = {
        item.target
        for item in Unlocks.query.filter_by(team_id=user.team_id, type="hints").all()
    }
    if hint_id in unlocked_hint_ids:
        hint = next(item for item in hints if item["id"] == hint_id)
        if "content" in hint:
            if not isinstance(hint.get("content"), str):
                abort(503)
            return jsonify(
                {
                    "success": True,
                    "data": {
                        "id": hint_id,
                        "title": hint.get("title", "Hint"),
                        "cost": hint.get("cost", 0),
                        "content": hint["content"],
                    },
                }
            )
        response = _ctfd_api_request(user, "GET", f"/api/v1/hints/{hint_id}")
        return _safe_ctfd_api_response(response)
    if any(previous_id not in unlocked_hint_ids for previous_id in hint_ids[:hint_ids.index(hint_id)]):
        return jsonify({"success": False, "error": "Unlock earlier hints first."}), 403
    hint = next(item for item in hints if item["id"] == hint_id)
    if "content" in hint:
        if not isinstance(hint.get("content"), str):
            abort(503)

    unlock_response = _ctfd_api_request(
        user,
        "POST",
        "/api/v1/unlocks",
        {"target": hint_id, "type": "hints"},
    )
    if not _ctfd_response_succeeded(unlock_response):
        return _safe_ctfd_api_response(unlock_response)
    response = _ctfd_api_request(user, "GET", f"/api/v1/hints/{hint_id}")
    return _safe_ctfd_api_response(response)


def _redact_submission_log(log_function, action, template, **values):
    if action == "submissions" and "submission" in values:
        values["submission"] = b"[redacted]"
    return log_function(action, template, **values)


def _redact_ctfd_submission_logs():
    from CTFd.api.v1 import challenges as challenges_api

    current_log = challenges_api.log
    if getattr(current_log, "_techgaule_submission_redaction", False):
        return

    def redacted_log(action, template, **values):
        return _redact_submission_log(current_log, action, template, **values)

    redacted_log._techgaule_submission_redaction = True
    challenges_api.log = redacted_log


def load(app):
    _validate_config()
    _redact_ctfd_submission_logs()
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

    @app.route("/plugins/techgaule/challenges/list", methods=["POST"])
    @bypass_csrf_protection
    def techgaule_challenge_list():
        user, data = _integration_challenge_user()
        query = data.get("q")
        query_string = (
            f"?{urlencode({'q': query.strip()[:120]})}"
            if isinstance(query, str) and query.strip()
            else ""
        )
        response = _ctfd_api_request(
            user,
            "GET",
            f"/api/v1/challenges{query_string}",
        )
        return _safe_ctfd_api_response(response)

    @app.route("/plugins/techgaule/challenges/detail", methods=["POST"])
    @bypass_csrf_protection
    def techgaule_challenge_detail():
        user, data = _integration_challenge_user()
        challenge_id = _challenge_id(data)
        response = _ctfd_api_request(
            user,
            "GET",
            f"/api/v1/challenges/{challenge_id}",
        )
        return _safe_ctfd_api_response(response)

    @app.route("/plugins/techgaule/challenges/solved", methods=["POST"])
    @bypass_csrf_protection
    def techgaule_challenge_solved():
        user, data = _integration_challenge_user()
        challenge_id = _challenge_id(data)
        return jsonify({"solved": _ctfd_challenge_has_solve(user, challenge_id)})

    @app.route("/plugins/techgaule/challenges/attempt", methods=["POST"])
    @bypass_csrf_protection
    def techgaule_challenge_attempt():
        user, data = _integration_challenge_user()
        challenge_id = _challenge_id(data)
        submission = data.get("submission")
        if not _is_valid_flag_submission(submission):
            abort(400)
        response = _ctfd_api_request(
            user,
            "POST",
            "/api/v1/challenges/attempt",
            {"challenge_id": challenge_id, "submission": submission},
        )
        return _safe_ctfd_api_response(response, include_attempt_status=True)

    @app.route("/plugins/techgaule/challenges/hints/unlock", methods=["POST"])
    @bypass_csrf_protection
    def techgaule_challenge_hint_unlock():
        user, data = _integration_challenge_user()
        challenge_id = _challenge_id(data)
        hint_id = data.get("hint_id")
        if isinstance(hint_id, bool) or not isinstance(hint_id, int) or hint_id <= 0:
            abort(400)
        return _unlock_ctfd_hint(user, challenge_id, hint_id)

    @app.route("/plugins/techgaule/statistics/me", methods=["POST"])
    @bypass_csrf_protection
    def techgaule_personal_statistics():
        user, _ = _integration_challenge_user()
        return jsonify(_personal_ctfd_statistics(user))
