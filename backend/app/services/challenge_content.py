from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from pathlib import PurePosixPath
import stat
import zipfile

import bleach
from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException, status
from markdown_it import MarkdownIt

from app.config import Settings


MAX_CHALLENGE_ATTACHMENT_BYTES = 10 * 1024 * 1024
MAX_CHALLENGE_DRAFT_ATTACHMENTS = 5
MAX_CHALLENGE_DRAFT_TOTAL_ATTACHMENT_BYTES = 25 * 1024 * 1024
MAX_ARCHIVE_ENTRIES = 1000
MAX_ARCHIVE_EXPANDED_BYTES = 100 * 1024 * 1024
ALLOWED_ATTACHMENT_TYPES = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".txt": "text/plain",
    ".zip": "application/zip",
    ".pcap": "application/vnd.tcpdump.pcap",
    ".pcapng": "application/x-pcapng",
    ".bin": "application/octet-stream",
    ".elf": "application/octet-stream",
    ".exe": "application/octet-stream",
    ".dll": "application/octet-stream",
    ".so": "application/octet-stream",
}
ALLOWED_MARKDOWN_TAGS = {
    "a",
    "blockquote",
    "br",
    "code",
    "del",
    "em",
    "h1",
    "h2",
    "h3",
    "h4",
    "hr",
    "li",
    "ol",
    "p",
    "pre",
    "strong",
    "table",
    "tbody",
    "td",
    "th",
    "thead",
    "tr",
    "ul",
}


@dataclass(frozen=True)
class ValidatedAttachment:
    filename: str
    media_type: str
    sha256_hex: str


def _fernet(settings: Settings) -> Fernet:
    if not settings.challenge_flag_encryption_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Challenge flag encryption is not configured.",
        )
    try:
        return Fernet(settings.challenge_flag_encryption_key.encode("ascii"))
    except (ValueError, UnicodeEncodeError) as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Challenge flag encryption is not configured correctly.",
        ) from error


def encrypt_flag(flag: str, settings: Settings) -> str:
    return _fernet(settings).encrypt(flag.encode("utf-8")).decode("ascii")


def decrypt_flag(ciphertext: str, settings: Settings) -> str:
    try:
        return _fernet(settings).decrypt(ciphertext.encode("ascii")).decode("utf-8")
    except (InvalidToken, UnicodeEncodeError, UnicodeDecodeError) as error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="The stored challenge flag could not be decrypted.",
        ) from error


def render_safe_markdown(markdown: str) -> str:
    rendered = MarkdownIt("commonmark", {"html": False, "linkify": False}).render(markdown)
    return bleach.clean(
        rendered,
        tags=ALLOWED_MARKDOWN_TAGS,
        attributes={"a": ["href", "title"]},
        protocols={"http", "https", "mailto"},
        strip=True,
    )


def validate_attachment(filename: str, content: bytes) -> ValidatedAttachment:
    if not content or len(content) > MAX_CHALLENGE_ATTACHMENT_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Attachments must be between 1 byte and 10 MiB.",
        )
    if (
        not filename
        or len(filename) > 255
        or "/" in filename
        or "\\" in filename
        or PurePosixPath(filename).name != filename
        or filename in {".", ".."}
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The attachment filename is invalid.",
        )

    extension = PurePosixPath(filename).suffix.lower()
    media_type = ALLOWED_ATTACHMENT_TYPES.get(extension)
    if media_type is None:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=(
                "Only PDF, PNG, JPEG, TXT, ZIP, PCAP, PCAPNG, ELF, EXE, DLL, "
                "SO, and BIN attachments are supported."
            ),
        )

    if extension == ".pdf" and not content.startswith(b"%PDF-"):
        valid_content = False
    elif extension == ".png" and not content.startswith(b"\x89PNG\r\n\x1a\n"):
        valid_content = False
    elif extension in {".jpg", ".jpeg"} and not content.startswith(b"\xff\xd8\xff"):
        valid_content = False
    elif extension == ".txt":
        try:
            decoded = content.decode("utf-8-sig")
            valid_content = not any(
                (ord(character) < 32 and character not in "\t\n\r") or ord(character) == 127
                for character in decoded
            )
        except UnicodeDecodeError:
            valid_content = False
    elif extension == ".zip":
        valid_content = _validate_archive(content)
    elif extension == ".pcap":
        valid_content = content[:4] in {
            b"\xd4\xc3\xb2\xa1",
            b"\xa1\xb2\xc3\xd4",
            b"\x4d\x3c\xb2\xa1",
            b"\xa1\xb2\x3c\x4d",
        } and len(content) >= 24
    elif extension == ".pcapng":
        valid_content = content.startswith(b"\x0a\x0d\x0d\x0a") and len(content) >= 28
    elif extension in {".elf", ".so"}:
        valid_content = content.startswith(b"\x7fELF") and len(content) >= 16
    elif extension in {".exe", ".dll"}:
        valid_content = _is_pe_binary(content)
    else:
        valid_content = True

    if not valid_content:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="The attachment contents do not match the selected file type.",
        )

    safe_filename = "".join(
        character
        if character.isascii() and (character.isalnum() or character in "._-")
        else "_"
        for character in filename
    )
    if not safe_filename or safe_filename.startswith("."):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The attachment filename is invalid.",
        )
    return ValidatedAttachment(
        filename=safe_filename,
        media_type=media_type,
        sha256_hex=sha256(content).hexdigest(),
    )


def _validate_archive(content: bytes) -> bool:
    try:
        with zipfile.ZipFile(BytesIO(content)) as archive:
            entries = archive.infolist()
            if len(entries) > MAX_ARCHIVE_ENTRIES:
                return False
            expanded_size = 0
            for entry in entries:
                normalized_name = entry.filename.replace("\\", "/")
                path = PurePosixPath(normalized_name)
                if (
                    not normalized_name
                    or path.is_absolute()
                    or ".." in path.parts
                    or path.parts and path.parts[0].endswith(":")
                    or stat.S_ISLNK(entry.external_attr >> 16)
                ):
                    return False
                expanded_size += entry.file_size
                if expanded_size > MAX_ARCHIVE_EXPANDED_BYTES:
                    return False
                if entry.file_size > 0 and (
                    entry.compress_size == 0
                    or entry.file_size > entry.compress_size * 200
                ):
                    return False
            return True
    except (OSError, ValueError, zipfile.BadZipFile):
        return False


def _is_pe_binary(content: bytes) -> bool:
    if len(content) < 64 or not content.startswith(b"MZ"):
        return False
    pe_header_offset = int.from_bytes(content[60:64], byteorder="little")
    return (
        64 <= pe_header_offset <= len(content) - 4
        and content[pe_header_offset:pe_header_offset + 4] == b"PE\x00\x00"
    )
