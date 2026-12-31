"""The file endpoints: uploading an image into one's own folder, and listing,
reading and deleting one's own files.

An upload is the request's body, the file's bytes, with its name in the query.
It is written to disk as it arrives, and refused as file_too_large once it
passes storage.max_upload_mb; the speech endpoints receive audio the same way.
An image is recognized by its first bytes, as PNG, JPEG or GIF, and audio as
WAV, FLAC, Ogg, WebM, MP4 or MP3, whatever the name says. A file lives at
<storage.root_path>/<account id>/<path>, and an uploaded image's path is
images/<random name>.<extension>.
"""

import logging
import secrets
from pathlib import Path, PurePosixPath

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import FileResponse

from lmconman import sessions, storage
from lmconman.accounts import db
from lmconman.db import Refused, call, connect

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api")

NAME_LENGTH = 255
HEAD = 16
IMAGE_TYPES = (
    (b"\x89PNG\r\n\x1a\n", "image/png", "png"),
    (b"\xff\xd8\xff", "image/jpeg", "jpg"),
    (b"GIF87a", "image/gif", "gif"),
    (b"GIF89a", "image/gif", "gif"),
)


def image_type(head: bytes) -> tuple[str, str] | None:
    """The MIME type and extension of an image whose first bytes are HEAD, or
    None for anything but PNG, JPEG and GIF."""
    for signature, mime_type, extension in IMAGE_TYPES:
        if head.startswith(signature):
            return mime_type, extension
    return None


def audio_type(head: bytes) -> tuple[str, str] | None:
    """The MIME type and extension of audio whose first bytes are HEAD: WAV,
    FLAC, Ogg, WebM, MP4 or MP3; None for anything else. MP3 is an ID3 tag, or
    an MPEG audio frame's sync bits with a layer given."""
    if head[:4] == b"RIFF" and head[8:12] == b"WAVE":
        return "audio/wav", "wav"
    if head.startswith(b"fLaC"):
        return "audio/flac", "flac"
    if head.startswith(b"OggS"):
        return "audio/ogg", "ogg"
    if head.startswith(b"\x1a\x45\xdf\xa3"):
        return "audio/webm", "webm"
    if head[4:8] == b"ftyp":
        return "audio/mp4", "m4a"
    if head.startswith(b"ID3") or (len(head) > 1 and head[0] == 0xFF and head[1] & 0xE0 == 0xE0
                                   and head[1] & 0x06):
        return "audio/mpeg", "mp3"
    return None


def refuse_declared_size(request: Request) -> None:
    """Refuses a request whose declared length passes storage.max_upload_mb,
    as file_too_large, before its body is read."""
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > request.app.state.config.storage.max_upload_mb * 1024 * 1024:
        raise Refused("file_too_large")


async def receive(request: Request, part: Path) -> tuple[int, bytes]:
    """Writes the request's body to PART, a new file, as it arrives, refusing
    it as file_too_large once it passes storage.max_upload_mb; its size and its
    first HEAD bytes."""
    limit = request.app.state.config.storage.max_upload_mb * 1024 * 1024
    size, head = 0, b""
    with part.open("xb") as f:
        async for chunk in request.stream():
            size += len(chunk)
            if size > limit:
                raise Refused("file_too_large")
            head += chunk[:HEAD - len(head)]
            f.write(chunk)
    return size, head


def clean_name(name: str, fallback: str) -> str:
    """NAME's last part, without its folders or control characters, trimmed
    and at most NAME_LENGTH characters; FALLBACK when nothing is left."""
    name = PurePosixPath(name.replace("\\", "/")).name
    name = "".join(c for c in name if c.isprintable()).strip()
    return name[:NAME_LENGTH].strip() or fallback


def file_path(request: Request, account_id: str, path: str) -> Path:
    """Where the file at PATH in the account ACCOUNT_ID's folder is on disk."""
    return storage.account_folder(request.app.state.config, account_id) / path


def remove_from_disk(request: Request, account_id: str, path: str) -> bool:
    """Removes the file at PATH in the account ACCOUNT_ID's folder; false,
    with the reason logged, when that fails."""
    try:
        file_path(request, account_id, path).unlink(missing_ok=True)
    except OSError:
        log.exception("could not remove file %s of account %s", path, account_id)
        return False
    return True


@router.get("/files")
async def files(token_hash: bytes = Depends(sessions.current), conn=Depends(db)) -> list[dict]:
    """One's own files, newest first, with how many messages each is attached
    to."""
    return await call(conn, "files", token_hash)


@router.post("/files")
async def upload(request: Request, name: str = Query("", max_length=1000),
                 token_hash: bytes = Depends(sessions.current)) -> dict:
    """Adds an image, the request's body, to one's own files under NAME,
    refusing one larger than storage.max_upload_mb as file_too_large, and
    anything but a PNG, JPEG or GIF image as file_type_invalid. The database
    is asked only before and after the body arrives."""
    config = request.app.state.config
    refuse_declared_size(request)
    async with connect(config.db) as conn:
        account = (await call(conn, "session_check", token_hash))[0]
    if account["must_change_password"]:
        raise Refused("password_change_required")

    folder = file_path(request, account["account_id"], "images")
    folder.mkdir(parents=True, exist_ok=True)
    stem = secrets.token_hex(16)
    part = folder / f"{stem}.part"
    try:
        size, head = await receive(request, part)
        found = image_type(head)
        if found is None:
            raise Refused("file_type_invalid")
        mime_type, extension = found
        path = f"images/{stem}.{extension}"
        final = folder / f"{stem}.{extension}"
        part.rename(final)
        given = clean_name(name, f"image.{extension}")
        try:
            async with connect(config.db) as conn:
                file_id = (await call(conn, "add_file", token_hash, "image", path, given, size,
                                      mime_type))[0]["add_file"]
        except BaseException:
            final.unlink(missing_ok=True)
            raise
    finally:
        part.unlink(missing_ok=True)
    return {"file_id": file_id, "kind": "image", "name": given, "size": size, "mime_type": mime_type}


@router.get("/files/{file_id}")
async def read(file_id: int, request: Request, token_hash: bytes = Depends(sessions.current),
               conn=Depends(db)) -> FileResponse:
    """One of one's own files, an image shown in the page and anything else
    downloaded, under the name it was given; file_missing when the record
    remains and the file on disk does not."""
    access = (await call(conn, "file_access", token_hash, file_id))[0]
    path = file_path(request, access["account_id"], access["path"])
    if not path.is_file():
        raise Refused("file_missing")
    disposition = "inline" if access["mime_type"].startswith("image/") else "attachment"
    return FileResponse(path, media_type=access["mime_type"], filename=access["name"],
                        content_disposition_type=disposition,
                        headers={"X-Content-Type-Options": "nosniff", "Content-Security-Policy": "sandbox",
                                 "Cache-Control": "private"})


@router.delete("/files/{file_id}")
async def delete(file_id: int, request: Request, token_hash: bytes = Depends(sessions.current),
                 conn=Depends(db)) -> dict:
    """Deletes one of one's own files, its record and then the file on disk,
    detaching it from the messages it was attached to. If removing it from
    disk fails, that is logged, and the answer says "removed": false."""
    account = (await call(conn, "session_check", token_hash))[0]
    path = (await call(conn, "delete_file", token_hash, file_id))[0]["delete_file"]
    return {"deleted": file_id, "removed": remove_from_disk(request, account["account_id"], path)}
