from collections.abc import Iterator
from pathlib import PurePosixPath
from time import monotonic
from urllib.parse import parse_qs, unquote, urlsplit

import httpx
from fastapi import HTTPException, status

from app.services.challenge_content import ALLOWED_ATTACHMENT_TYPES

from app.config import Settings


CTFD_REQUEST_TIMEOUT = httpx.Timeout(8.0, connect=3.0)
CTFD_FILE_READ_TIMEOUT_SECONDS = 5.0
CTFD_FILE_TIMEOUT = httpx.Timeout(CTFD_FILE_READ_TIMEOUT_SECONDS, connect=3.0)
CTFD_FILE_MAX_BYTES = 50 * 1024 * 1024
CTFD_FILE_MAX_DURATION_SECONDS = 60.0
CTFD_FILE_CHUNK_SIZE = 64 * 1024
INTEGRATION_HEADER = "X-TechGaule-Integration-Key"


class CtfdIntegrationClient:
    def __init__(self, settings: Settings):
        try:
            value = settings.ctfd_internal_url
            parsed = urlsplit(value if "://" in value else f"//{value}")
            parsed_port = parsed.port
        except ValueError as error:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="CTFd integration is not configured.",
            ) from error
        if (
            len(settings.ctfd_integration_secret) < 32
            or parsed.scheme not in {"", "http"}
            or parsed.hostname is None
            or "." in parsed.hostname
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
        self.base_url = f"http://{parsed.hostname}:{parsed_port}"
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
        if PurePosixPath(decoded_path).suffix.casefold() not in ALLOWED_ATTACHMENT_TYPES:
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail="CTFd attachment type is not allowed.",
            )

        started_at = monotonic()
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

        content_length = response.headers.get("content-length")
        if content_length is not None:
            if (
                len(content_length) > 20
                or not content_length.isascii()
                or not content_length.isdecimal()
            ):
                response.close()
                client.close()
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="CTFd returned an invalid attachment size.",
                )
            if int(content_length) > CTFD_FILE_MAX_BYTES:
                response.close()
                client.close()
                raise HTTPException(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    detail="CTFd attachment exceeds the download size limit.",
                )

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
        stream_deadline = started_at + max(
            0,
            CTFD_FILE_MAX_DURATION_SECONDS - CTFD_FILE_READ_TIMEOUT_SECONDS,
        )

        def content() -> Iterator[bytes]:
            total_bytes = 0
            try:
                for chunk in response.iter_bytes(chunk_size=CTFD_FILE_CHUNK_SIZE):
                    if monotonic() > stream_deadline:
                        raise HTTPException(
                            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                            detail="CTFd attachment transfer timed out.",
                        )
                    total_bytes += len(chunk)
                    if total_bytes > CTFD_FILE_MAX_BYTES:
                        raise HTTPException(
                            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                            detail="CTFd attachment exceeds the download size limit.",
                        )
                    yield chunk
            except httpx.HTTPError as error:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="CTFd attachment transfer failed.",
                ) from error
            finally:
                response.close()
                client.close()

        return content(), safe_name, "application/octet-stream"
