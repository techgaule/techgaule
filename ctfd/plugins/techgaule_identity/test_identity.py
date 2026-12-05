import secrets
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from flask import Flask, jsonify, request, session
from werkzeug.exceptions import HTTPException

import techgaule_identity as plugin


class FakeUnlockQuery:
    def __init__(self, unlocked=()):
        self.unlocked = list(unlocked)
        self.filters = None

    def filter_by(self, **filters):
        self.filters = filters
        return self

    def all(self):
        return self.unlocked


class CTFdIdentityPluginTests(unittest.TestCase):
    def test_flag_submission_requires_the_techgaule_format_and_length_limit(self):
        self.assertTrue(plugin._is_valid_flag_submission("TechGaule{valid_flag}"))
        self.assertFalse(plugin._is_valid_flag_submission("flag{invalid}"))
        self.assertFalse(plugin._is_valid_flag_submission("TechGaule{nested{flag}}"))
        self.assertFalse(plugin._is_valid_flag_submission("TechGaule{" + "x" * 4096 + "}"))

    def test_production_requires_independent_high_entropy_credentials(self):
        ctfd_secret = secrets.token_hex(32)
        database_password = secrets.token_hex(32)
        integration_secret = secrets.token_hex(32)
        production_environment = {
            "ENVIRONMENT": "production",
            "SECRET_KEY": ctfd_secret,
            "DATABASE_URL": (
                "postgresql+psycopg2://ctfd:"
                f"{database_password}@ctfd-postgres:5432/ctfd"
            ),
        }
        with (
            patch.object(plugin, "API_URL", plugin.TRUSTED_API_URL),
            patch.object(plugin, "INTEGRATION_SECRET", integration_secret),
            patch.object(plugin, "RETURN_URL", "https://techgaule.example/ctf"),
            patch.dict("os.environ", production_environment),
        ):
            plugin._validate_config()

        unsafe_values = (
            "replace-this-with-a-random-64-character-hex-secret",
            "A" * 64,
        )
        for unsafe_value in unsafe_values:
            with (
                self.subTest(secret="unsafe"),
                patch.object(plugin, "API_URL", plugin.TRUSTED_API_URL),
                patch.object(plugin, "INTEGRATION_SECRET", integration_secret),
                patch.object(plugin, "RETURN_URL", "https://techgaule.example/ctf"),
                patch.dict(
                    "os.environ",
                    {**production_environment, "SECRET_KEY": unsafe_value},
                ),
            ):
                with self.assertRaises(RuntimeError) as raised:
                    plugin._validate_config()
                self.assertNotIn(unsafe_value, str(raised.exception))

        with (
            patch.object(plugin, "API_URL", plugin.TRUSTED_API_URL),
            patch.object(plugin, "INTEGRATION_SECRET", ctfd_secret),
            patch.object(plugin, "RETURN_URL", "https://techgaule.example/ctf"),
            patch.dict("os.environ", production_environment),
        ):
            with self.assertRaisesRegex(RuntimeError, "independently generated"):
                plugin._validate_config()

    def test_backend_url_is_restricted_to_internal_api_service(self):
        with (
            patch.object(plugin, "API_URL", plugin.TRUSTED_API_URL),
            patch.object(
                plugin,
                "INTEGRATION_SECRET",
                "test-ctfd-integration-secret-with-at-least-32-characters",
            ),
            patch.object(plugin, "RETURN_URL", "http://localhost:3000/ctf"),
            patch.dict("os.environ", {"ENVIRONMENT": "development"}),
        ):
            plugin._validate_config()

        for url in (
            "http://169.254.169.254/latest/meta-data",
            "http://attacker.example/api/v1/ctfd/sso",
            "http://api:8000@attacker.example/api/v1/ctfd/sso",
            "https://api:8000/api/v1/ctfd/sso",
            "http://api:8000/api/v1/ctfd/sso?target=attacker",
        ):
            with (
                self.subTest(url=url),
                patch.object(plugin, "API_URL", url),
                patch.object(
                    plugin,
                    "INTEGRATION_SECRET",
                    "test-ctfd-integration-secret-with-at-least-32-characters",
                ),
                patch.object(plugin, "RETURN_URL", "http://localhost:3000/ctf"),
                patch.dict("os.environ", {"ENVIRONMENT": "development"}),
            ):
                with self.assertRaises(RuntimeError):
                    plugin._validate_config()

    def test_backend_redirect_is_rejected_without_following_it(self):
        redirect_response = plugin.requests.Response()
        redirect_response.status_code = 302
        app = Flask(__name__)

        with (
            patch.object(plugin.requests, "post", return_value=redirect_response) as post,
            patch.object(
                plugin,
                "INTEGRATION_SECRET",
                "test-ctfd-integration-secret-with-at-least-32-characters",
            ),
            app.app_context(),
        ):
            with self.assertRaises(HTTPException) as raised:
                plugin._post_backend("status", {})

        self.assertEqual(raised.exception.code, 503)
        self.assertFalse(post.call_args.kwargs["allow_redirects"])
        self.assertEqual(post.call_args.kwargs["timeout"], plugin.REQUEST_TIMEOUT)

    def test_backend_accepts_successful_empty_link_response(self):
        response = plugin.requests.Response()
        response.status_code = 204
        app = Flask(__name__)

        with (
            patch.object(plugin.requests, "post", return_value=response),
            patch.object(
                plugin,
                "INTEGRATION_SECRET",
                "test-ctfd-integration-secret-with-at-least-32-characters",
            ),
            app.app_context(),
        ):
            self.assertIsNone(plugin._post_backend("link", {}))

    def test_return_url_rejects_unsafe_components(self):
        for url in (
            "javascript:alert(1)",
            "http://user@localhost:3000/ctf",
            "http://localhost:3000/ctf?next=https://attacker.example",
            "http://localhost:3000/ctf#fragment",
        ):
            with (
                self.subTest(url=url),
                patch.object(plugin, "API_URL", plugin.TRUSTED_API_URL),
                patch.object(
                    plugin,
                    "INTEGRATION_SECRET",
                    "test-ctfd-integration-secret-with-at-least-32-characters",
                ),
                patch.object(plugin, "RETURN_URL", url),
                patch.dict("os.environ", {"ENVIRONMENT": "development"}),
            ):
                with self.assertRaises(RuntimeError):
                    plugin._validate_config()

    def test_backend_outage_returns_service_unavailable(self):
        app = Flask(__name__)

        with (
            patch.object(
                plugin.requests,
                "post",
                side_effect=plugin.requests.ConnectionError("connection refused"),
            ),
            app.app_context(),
        ):
            with self.assertRaises(HTTPException) as raised:
                plugin._post_backend("status", {})

        self.assertEqual(raised.exception.code, 503)

    def test_ctfd_api_proxy_uses_the_mapped_user_session_and_csrf_nonce(self):
        app = Flask(__name__)
        app.secret_key = "test-session-secret"

        @app.route("/api/v1/challenges/attempt", methods=["POST"])
        def challenge_attempt():
            return jsonify(
                {
                    "user_id": session.get("id"),
                    "nonce": session.get("nonce"),
                    "csrf_header": request.headers.get("CSRF-Token"),
                    "session_hash": session.get("hash"),
                }
            )

        user = SimpleNamespace(id=42, password="ctfd-password-hash")
        with app.app_context(), patch.object(plugin, "generate_nonce", return_value="test-nonce"):
            response = plugin._ctfd_api_request(
                user,
                "POST",
                "/api/v1/challenges/attempt",
                {"challenge_id": 7, "submission": "flag{example}"},
            )

        body = response.get_json()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(body["user_id"], 42)
        self.assertEqual(body["nonce"], "test-nonce")
        self.assertEqual(body["csrf_header"], "test-nonce")
        self.assertTrue(body["session_hash"])

    def test_attempt_proxy_does_not_return_ctfd_message_or_submitted_flag(self):
        app = Flask(__name__)

        class FakeResponse:
            status_code = 200

            def __init__(self, result_status):
                self.result_status = result_status

            def get_json(self, silent=False):
                return {
                    "success": True,
                    "data": {
                        "status": self.result_status,
                        "message": "flag{secret} was not accepted",
                    },
                }

        for result_status in ("correct", "incorrect"):
            with app.app_context():
                response = plugin._safe_ctfd_api_response(
                    FakeResponse(result_status),
                    include_attempt_status=True,
                )

            self.assertEqual(
                response.get_json(),
                {"success": True, "data": {"status": result_status}},
            )

    def test_attempt_proxy_sanitizes_unknown_ctfd_results(self):
        app = Flask(__name__)

        class FakeResponse:
            status_code = 200

            @staticmethod
            def get_json(silent=False):
                return {
                    "success": True,
                    "data": {
                        "status": ["unexpected"],
                        "message": "sensitive upstream response",
                    },
                }

        with app.app_context():
            response = plugin._safe_ctfd_api_response(
                FakeResponse(),
                include_attempt_status=True,
            )

        self.assertEqual(response.get_json(), {"success": True, "data": {"status": "unknown"}})

    def test_submission_log_redaction_preserves_non_submission_log_data(self):
        recorded = []

        def fake_log(action, template, **values):
            recorded.append((action, template, values))

        plugin._redact_submission_log(
            fake_log,
            "submissions",
            "submitted {submission}",
            submission=b"flag{secret}",
            challenge_id=7,
        )
        plugin._redact_submission_log(
            fake_log,
            "auth",
            "signed in {name}",
            name="learner",
        )

        self.assertEqual(recorded[0][2]["submission"], b"[redacted]")
        self.assertEqual(recorded[0][2]["challenge_id"], 7)
        self.assertEqual(recorded[1][2]["name"], "learner")

    def test_ctfd_challenge_logger_is_wrapped_to_redact_submissions(self):
        recorded = []

        def fake_log(action, template, **values):
            recorded.append((action, template, values))

        app = Flask(__name__)
        with app.app_context():
            from CTFd.api.v1 import challenges

            original_log = challenges.log
            try:
                challenges.log = fake_log
                plugin._redact_ctfd_submission_logs()
                challenges.log(
                    "submissions",
                    "submitted {submission}",
                    submission=b"flag{secret}",
                )
            finally:
                challenges.log = original_log

        self.assertEqual(recorded[0][2]["submission"], b"[redacted]")

    def test_integration_challenge_identity_requires_exact_ctfd_user_and_team(self):
        lookups = []

        class FakeQuery:
            def filter_by(self, **values):
                lookups.append(values)
                return self

            def first(self):
                return None

        app = Flask(__name__)
        payload = {"ctfd_subject": 7, "ctfd_user_id": 42, "ctfd_team_id": 11}
        with (
            app.test_request_context(
                "/plugins/techgaule/challenges/list",
                method="POST",
                json=payload,
                headers={
                    "X-TechGaule-Integration-Key":
                        "test-ctfd-integration-secret-with-at-least-32-characters"
                },
            ),
            patch.object(
                plugin,
                "INTEGRATION_SECRET",
                "test-ctfd-integration-secret-with-at-least-32-characters",
            ),
            patch.object(plugin, "Users", SimpleNamespace(query=FakeQuery())),
        ):
            with self.assertRaises(HTTPException) as raised:
                plugin._integration_challenge_user()

        self.assertEqual(raised.exception.code, 403)
        self.assertEqual(
            lookups,
            [{"id": 42, "oauth_id": 7, "team_id": 11}],
        )

    def test_solve_check_is_scoped_to_the_mapped_ctfd_team(self):
        lookups = []

        class FakeSolveQuery:
            def filter_by(self, **filters):
                lookups.append(filters)
                return self

            def first(self):
                return object()

        with patch.object(plugin, "Solves", SimpleNamespace(query=FakeSolveQuery())):
            solved = plugin._ctfd_challenge_has_solve(
                SimpleNamespace(id=42, team_id=11),
                7,
            )

        self.assertTrue(solved)
        self.assertEqual(lookups, [{"challenge_id": 7, "team_id": 11}])

    def test_hint_unlock_uses_ctfd_unlock_api_before_reading_content(self):
        app = Flask(__name__)
        responses = [
            SimpleNamespace(
                status_code=200,
                get_json=lambda silent=False: {
                    "success": True,
                    "data": {"hints": [{"id": 7, "title": "Hint", "cost": 5}]},
                },
            ),
            SimpleNamespace(status_code=200),
            SimpleNamespace(
                status_code=200,
                get_json=lambda silent=False: {
                    "success": True,
                    "data": {
                        "id": 7,
                        "title": "Hint",
                        "cost": 5,
                        "content": "Inspect the headers.",
                    },
                },
            ),
        ]
        user = SimpleNamespace(id=42, team_id=11)
        unlock_query = FakeUnlockQuery()
        with (
            app.app_context(),
            patch.object(plugin, "Unlocks", SimpleNamespace(query=unlock_query)),
            patch.object(
                plugin,
                "_ctfd_api_request",
                side_effect=responses,
            ) as api_request,
        ):
            response = plugin._unlock_ctfd_hint(user, 11, 7)

        self.assertEqual(response.get_json()["data"]["content"], "Inspect the headers.")
        self.assertEqual(unlock_query.filters, {"team_id": 11, "type": "hints"})
        self.assertEqual(
            [call.args[1:3] for call in api_request.call_args_list],
            [
                ("GET", "/api/v1/challenges/11"),
                ("POST", "/api/v1/unlocks"),
                ("GET", "/api/v1/hints/7"),
            ],
        )
        self.assertEqual(
            api_request.call_args_list[1].args[3],
            {"target": 7, "type": "hints"},
        )

    def test_hint_unlock_preserves_ctfd_insufficient_points_failure(self):
        app = Flask(__name__)
        responses = [
            SimpleNamespace(
                status_code=200,
                get_json=lambda silent=False: {
                    "success": True,
                    "data": {"hints": [{"id": 7, "title": "Hint", "cost": 5}]},
                },
            ),
            SimpleNamespace(
                status_code=400,
                get_json=lambda silent=False: {
                    "success": False,
                    "errors": {"score": "Not enough points"},
                },
            ),
        ]
        with (
            app.app_context(),
            patch.object(plugin, "Unlocks", SimpleNamespace(query=FakeUnlockQuery())),
            patch.object(
                plugin,
                "_ctfd_api_request",
                side_effect=responses,
            ),
        ):
            response = plugin._unlock_ctfd_hint(SimpleNamespace(id=42, team_id=11), 11, 7)

        self.assertEqual(response[1], 400)
        self.assertEqual(response[0].get_json()["error"], "CTFd rejected the request.")

    def test_hint_unlock_requires_earlier_hints_to_be_unlocked(self):
        app = Flask(__name__)
        challenge = SimpleNamespace(
            status_code=200,
            get_json=lambda silent=False: {
                "success": True,
                "data": {
                    "hints": [
                        {"id": 7, "title": "First", "cost": 0},
                        {"id": 8, "title": "Second", "cost": 0},
                    ]
                },
            },
        )
        unlock_query = FakeUnlockQuery()
        with (
            app.app_context(),
            patch.object(plugin, "Unlocks", SimpleNamespace(query=unlock_query)),
            patch.object(plugin, "_ctfd_api_request", return_value=challenge) as api_request,
        ):
            response = plugin._unlock_ctfd_hint(
                SimpleNamespace(id=42, team_id=11),
                5,
                8,
            )

        self.assertEqual(response[1], 403)
        self.assertEqual(unlock_query.filters, {"team_id": 11, "type": "hints"})
        self.assertEqual(api_request.call_count, 1)

    def test_personal_statistics_use_self_endpoints_and_hide_locked_challenge_details(self):
        app = Flask(__name__)
        responses = [
            SimpleNamespace(
                status_code=200,
                get_json=lambda silent=False: {
                    "success": True,
                    "data": [
                        {"id": 11, "name": "Header Hunt", "category": "Web", "type": "standard"},
                        {"id": 12, "name": "???", "category": "???", "type": "hidden"},
                    ],
                },
            ),
            SimpleNamespace(
                status_code=200,
                get_json=lambda silent=False: {
                    "success": True,
                    "data": [
                        {"challenge_id": 11, "date": "2026-12-01T10:00:00+00:00"},
                        {"challenge_id": 12, "date": "2026-12-01T09:00:00+00:00"},
                    ],
                },
            ),
            SimpleNamespace(
                status_code=200,
                get_json=lambda silent=False: {
                    "success": True,
                    "data": [],
                    "meta": {"count": 3},
                },
            ),
        ]
        user = SimpleNamespace(
            id=42,
            team_id=11,
            account=SimpleNamespace(
                get_score=lambda admin: 425,
                get_place=lambda admin, numeric: 3,
            ),
        )
        with app.app_context(), patch.object(
            plugin,
            "_ctfd_api_request",
            side_effect=responses,
        ) as api_request:
            result = plugin._personal_ctfd_statistics(user)

        self.assertEqual(
            [call.args[1:3] for call in api_request.call_args_list],
            [
                ("GET", "/api/v1/challenges"),
                ("GET", "/api/v1/users/me/solves"),
                ("GET", "/api/v1/users/me/fails"),
            ],
        )
        self.assertEqual(result["score"], 425)
        self.assertEqual(result["rank"], 3)
        self.assertEqual(result["solved_challenges"], 2)
        self.assertEqual(result["submission_count"], 5)
        self.assertEqual(result["available_challenges"], 1)
        self.assertEqual(result["category_progress"], [{"category": "Web", "solved": 1, "available": 1}])
        self.assertEqual(
            result["recent_solves"],
            [
                {
                    "challenge_name": "Header Hunt",
                    "category": "Web",
                    "solved_at": "2026-12-01T10:00:00+00:00",
                }
            ],
        )
        self.assertNotIn("???", str(result))

    def test_personal_statistics_reject_invalid_upstream_counts(self):
        app = Flask(__name__)
        responses = [
            SimpleNamespace(
                status_code=200,
                get_json=lambda silent=False: {
                    "success": True,
                    "data": [
                        {"id": 11, "name": "Header Hunt", "category": "Web", "type": "standard"},
                    ],
                },
            ),
            SimpleNamespace(
                status_code=200,
                get_json=lambda silent=False: {
                    "success": True,
                    "data": [],
                },
            ),
            SimpleNamespace(
                status_code=200,
                get_json=lambda silent=False: {
                    "success": True,
                    "data": [],
                    "meta": {"count": "many"},
                },
            ),
        ]
        with app.app_context(), patch.object(
            plugin,
            "_ctfd_api_request",
            side_effect=responses,
        ):
            with self.assertRaises(HTTPException) as raised:
                plugin._personal_ctfd_statistics(
                    SimpleNamespace(
                        id=42,
                        team_id=11,
                        account=SimpleNamespace(
                            get_score=lambda admin: 0,
                            get_place=lambda admin, numeric: None,
                        ),
                    )
                )

        self.assertEqual(raised.exception.code, 503)

    def test_personal_statistics_fail_safely_when_ctfd_self_api_is_unavailable(self):
        app = Flask(__name__)
        unavailable = SimpleNamespace(
            status_code=503,
            get_json=lambda silent=False: {"success": False},
        )
        with app.app_context(), patch.object(
            plugin,
            "_ctfd_api_request",
            return_value=unavailable,
        ):
            with self.assertRaises(HTTPException) as raised:
                plugin._personal_ctfd_statistics(
                    SimpleNamespace(
                        id=42,
                        team_id=11,
                        account=SimpleNamespace(
                            get_score=lambda admin: 0,
                            get_place=lambda admin, numeric: None,
                        ),
                    )
                )

        self.assertEqual(raised.exception.code, 503)


if __name__ == "__main__":
    unittest.main()
