from collections.abc import Iterator
from pathlib import PurePosixPath
from urllib.parse import parse_qs, unquote, urlsplit

import httpx
from fastapi import HTTPException, status

from app.config import Settings


CTFD_REQUEST_TIMEOUT = httpx.Timeout(8.0, connect=3.0)
CTFD_FILE_TIMEOUT = httpx.Timeout(30.0, connect=3.0)
INTEGRATION_HEADER = "X-TechGaule-Integration-Key"


class CtfdIntegrationClient:
    def __init__(self, settings: Settings):
        try:
            parsed = urlsplit(settings.ctfd_internal_url)
            parsed_port = parsed.port
        except ValueError as error:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="CTFd integration is not configured.",
            ) from error
        if (
            len(settings.ctfd_integration_secret) < 32
            or parsed.scheme != "http"
            or parsed.hostname != "ctfd"
            or parsed_port != 8000
            or parsed.username
            or parsed.password
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
        ):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="CTFd integration is not configured.",
            )
        self.base_url = "http://ctfd:8000"
        self.integration_secret = settings.ctfd_integration_secret

    def request_json(self, endpoint: str, payload: dict) -> object:
        try:
            with httpx.Client(
                timeout=CTFD_REQUEST_TIMEOUT,
                follow_redirects=False,
            ) as client:
                response = client.post(
                    f"{self.base_url}{endpoint}",
                    json=payload,
                    headers={INTEGRATION_HEADER: self.integration_secret},
                )
        except httpx.HTTPError as error:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="CTFd is temporarily unavailable.",
            ) from error

        if 300 <= response.status_code < 400:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="CTFd returned an unexpected redirect.",
            )
        if response.status_code == status.HTTP_404_NOT_FOUND:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="CTFd resource not found.",
            )
        if response.status_code == status.HTTP_403_FORBIDDEN:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="CTFd denied access to this resource.",
            )
        if response.status_code == status.HTTP_400_BAD_REQUEST:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="CTFd rejected the request.",
            )
        if response.status_code == status.HTTP_429_TOO_MANY_REQUESTS:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="CTFd is rate limiting this request.",
            )
        if response.status_code >= 500 or response.status_code == status.HTTP_401_UNAUTHORIZED:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="CTFd is temporarily unavailable.",
            )
        if not response.is_success:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="CTFd rejected the integration request.",
            )

        try:
            body = response.json()
        except ValueError as error:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="CTFd returned an invalid response.",
            ) from error
        if (
            not isinstance(body, dict)
            or body.get("success") is not True
            or "data" not in body
        ):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="CTFd returned an invalid response.",
            )
        return body["data"]

    def open_attachment(self, file_location: str) -> tuple[Iterator[bytes], str, str]:
        try:
            parsed = urlsplit(file_location)
        except ValueError as error:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="CTFd returned an invalid attachment location.",
            ) from error
        query = parse_qs(parsed.query)
        decoded_path = unquote(parsed.path)
        if (
            parsed.scheme
            or parsed.netloc
            or parsed.username
            or parsed.password
            or parsed.fragment
            or not decoded_path.startswith("/files/")
            or query.keys() != {"token"}
            or len(query["token"]) != 1
            or not query["token"][0]
            or ".." in PurePosixPath(decoded_path).parts
        ):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="CTFd returned an invalid attachment location.",
            )

        try:
            client = httpx.Client(
                timeout=CTFD_FILE_TIMEOUT,
                follow_redirects=False,
            )
            response = client.send(
                client.build_request("GET", f"{self.base_url}{file_location}"),
                stream=True,
            )
        except httpx.HTTPError as error:
            if "client" in locals():
                client.close()
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="CTFd is temporarily unavailable.",
            ) from error

        if 300 <= response.status_code < 400:
            response.close()
            client.close()
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="CTFd returned an unexpected redirect.",
            )
        if response.status_code == status.HTTP_404_NOT_FOUND:
            response.close()
            client.close()
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="CTFd attachment not found.",
            )
        if response.status_code == status.HTTP_403_FORBIDDEN:
            response.close()
            client.close()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="CTFd denied access to this attachment.",
            )
        if not response.is_success:
            response.close()
            client.close()
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="CTFd is temporarily unavailable.",
            )

        name = PurePosixPath(decoded_path).name
        safe_name = "".join(
            character if character.isascii() and (character.isalnum() or character in "._-") else "_"
            for character in name
        ) or "ctfd-attachment"

        def content() -> Iterator[bytes]:
            try:
                yield from response.iter_bytes()
            except httpx.HTTPError as error:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="CTFd attachment transfer failed.",
                ) from error
            finally:
                response.close()
                client.close()

        return content(), safe_name, "application/octet-stream"
