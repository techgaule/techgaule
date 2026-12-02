from __future__ import annotations

from typing import Any
from urllib.parse import urlsplit

import httpx
from fastapi import HTTPException, status

from app.config import Settings


PUBLISH_TIMEOUT = httpx.Timeout(10.0, connect=3.0)
DIFFICULTY_TAGS = {
    "beginner": "beginner",
    "easy": "easy",
    "intermediate": "intermediate",
    "advanced": "advanced",
    "expert": "expert",
}


class CtfdAdminClient:
    def __init__(self, settings: Settings):
        try:
            parsed = urlsplit(settings.ctfd_internal_url)
            port = parsed.port
        except ValueError as error:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="CTFd publishing is not configured.",
            ) from error
        if (
            not settings.ctfd_admin_token
            or len(settings.ctfd_admin_token) < 32
            or parsed.scheme != "http"
            or parsed.hostname != "ctfd"
            or port != 8000
            or parsed.username
            or parsed.password
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
        ):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="CTFd publishing is not configured.",
            )
        self.base_url = "http://ctfd:8000"
        self.token = settings.ctfd_admin_token

    def _request(
        self,
        method: str,
        endpoint: str,
        *,
        payload: dict[str, Any] | None = None,
        data: dict[str, str] | None = None,
        files: dict[str, tuple[str, bytes, str]] | None = None,
    ) -> Any:
        try:
            with httpx.Client(timeout=PUBLISH_TIMEOUT, follow_redirects=False) as client:
                response = client.request(
                    method,
                    f"{self.base_url}{endpoint}",
                    json=payload,
                    data=data,
                    files=files,
                    headers={"Authorization": f"Token {self.token}"},
                )
        except httpx.HTTPError as error:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="CTFd publishing outcome could not be confirmed.",
            ) from error
        if 300 <= response.status_code < 400:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="CTFd returned an unexpected redirect.",
            )
        if not response.is_success:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="CTFd rejected or could not confirm the publishing request.",
            )
        try:
            body = response.json()
        except ValueError as error:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="CTFd returned an invalid publishing response.",
            ) from error
        if (
            not isinstance(body, dict)
            or body.get("success") is not True
            or "data" not in body
        ):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="CTFd returned an invalid publishing response.",
            )
        return body["data"]

    def get_json(self, endpoint: str) -> Any:
        return self._request("GET", endpoint)

    def create_challenge(
        self,
        *,
        title: str,
        description: str,
        category: str,
        point_value: int,
        challenge_type: str,
    ) -> int:
        data = self._request(
            "POST",
            "/api/v1/challenges",
            payload={
                "name": title,
                "description": description,
                "category": category,
                "value": point_value,
                "type": challenge_type,
                "state": "hidden",
            },
        )
        if not isinstance(data, dict) or type(data.get("id")) is not int or data["id"] < 1:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="CTFd returned an invalid challenge identifier.",
            )
        return data["id"]

    def get_challenge(self, challenge_id: int) -> dict[str, Any]:
        data = self._request("GET", f"/api/v1/challenges/{challenge_id}")
        if (
            not isinstance(data, dict)
            or type(data.get("id")) is not int
            or data["id"] != challenge_id
            or data.get("state") not in {"visible", "hidden", "locked"}
            or not isinstance(data.get("name"), str)
            or not isinstance(data.get("category"), str)
            or type(data.get("value")) is not int
        ):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="CTFd returned invalid challenge metadata.",
            )
        return {
            "id": data["id"],
            "state": data["state"],
            "name": data["name"],
            "category": data["category"],
            "value": data["value"],
        }

    def add_static_flag(self, challenge_id: int, flag: str) -> None:
        existing = self._request(
            "GET",
            f"/api/v1/flags?challenge_id={challenge_id}",
        )
        if not isinstance(existing, list) or any(
            not isinstance(item, dict) for item in existing
        ):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="CTFd returned invalid flag metadata.",
            )
        if any(item.get("type") == "static" and item.get("content") == flag for item in existing):
            return
        self._request(
            "POST",
            "/api/v1/flags",
            payload={
                "challenge_id": challenge_id,
                "type": "static",
                "content": flag,
            },
        )

    def add_difficulty_tag(self, challenge_id: int, difficulty: str) -> None:
        existing = self._request(
            "GET",
            f"/api/v1/tags?challenge_id={challenge_id}",
        )
        if not isinstance(existing, list) or any(
            not isinstance(item, dict) for item in existing
        ):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="CTFd returned invalid tag metadata.",
            )
        tag_value = f"difficulty:{DIFFICULTY_TAGS[difficulty]}"
        if any(item.get("value") == tag_value for item in existing):
            return
        self._request(
            "POST",
            "/api/v1/tags",
            payload={
                "challenge_id": challenge_id,
                "value": tag_value,
            },
        )

    def upload_attachment(
        self,
        challenge_id: int,
        *,
        filename: str,
        content: bytes,
        media_type: str,
        location: str,
    ) -> None:
        self._request(
            "POST",
            "/api/v1/files",
            data={
                "type": "challenge",
                "challenge_id": str(challenge_id),
                "location": location,
            },
            files={"file": (filename, content, media_type)},
        )

    def hide_challenge(self, challenge_id: int) -> None:
        self._request(
            "PATCH",
            f"/api/v1/challenges/{challenge_id}",
            payload={"state": "hidden"},
        )

    def set_challenge_visible(self, challenge_id: int) -> None:
        self._request(
            "PATCH",
            f"/api/v1/challenges/{challenge_id}",
            payload={"state": "visible"},
        )
