"""Export and import of one's own conversations.

An export is downloaded at once, and nothing of it is kept. In JSON it is

    {"format": "lmconman-conversations", "version": 1, "exported_at": TIME,
     "conversations": [CONVERSATION, ...]}

each conversation as export_conversations gives it, every version of its
messages, each image's path replaced by its bytes in base64, "data". It holds
every one of one's own conversations, those chosen, one conversation, several
of its messages, or one message, the last as a conversation holding the
message, after the person's message it answers when it is a reply. Several
messages are a conversation too, each following the one chosen before it. An image whose file is missing from disk is left
out. In Markdown, for reading, each conversation is its title, then the path
it shows, from its first message to its leaf, each message under who wrote it
and when, a reply's reasoning quoted before it, and an image by its name.

An import is such a JSON file, of any of those sizes, sent as the request's
body, and refused as file_too_large once it passes storage.max_upload_mb.
Each of its conversations becomes one of one's own, as import_conversations
makes it, all of them or none: each image is written into one's folder first,
at images/<random name>.<extension>, its type taken from its first bytes, and
the files written are removed when the database refuses the import. A file
that is not of this format is refused as import_invalid, and an image that is
not a PNG, JPEG or GIF as file_type_invalid.
"""

import base64
import binascii
import json
import re
import secrets
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ValidationError

from lmconman import sessions, storage
from lmconman.accounts import db
from lmconman.db import Refused, call
from lmconman.files import clean_name, image_type, refuse_declared_size

router = APIRouter(prefix="/api")

FORMAT = "lmconman-conversations"
VERSION = 1
# Each export format's media type and the extension of its file's name.
FORMATS = {"json": ("application/json", "json"), "markdown": ("text/markdown; charset=utf-8", "md")}


class ExportedImage(BaseModel):
    name: str
    mime_type: str = ""
    data: str


class ExportedMessage(BaseModel):
    id: int
    parent: int | None = None
    role: str
    content: str = ""
    reasoning: str | None = None
    model: str | None = None
    connection: str | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    state: str = "complete"
    error: str | None = None
    created_at: datetime
    images: list[ExportedImage] = []


class ExportedModel(BaseModel):
    name: str
    connection: str


class ExportedConversation(BaseModel):
    title: str = ""
    created_at: datetime
    updated_at: datetime | None = None
    system_prompt: str = ""
    output_limit: int | None = None
    model: ExportedModel | None = None
    leaf: int | None = None
    messages: list[ExportedMessage] = []


class ExportFile(BaseModel):
    format: Literal["lmconman-conversations"]
    version: Literal[1]
    conversations: list[ExportedConversation]


# Exporting ---------------------------------------------------------------------

async def with_images(request: Request, conn, token_hash: bytes, conversations: list[dict]) -> list[dict]:
    """CONVERSATIONS, as the database gives them, each image's path replaced by
    the file's bytes in base64; an image whose file is gone is left out."""
    account_id = (await call(conn, "session_check", token_hash))[0]["account_id"]
    folder = storage.account_folder(request.app.state.config, account_id)
    for conversation in conversations:
        for message in conversation["messages"]:
            images = []
            for image in message["images"]:
                path = folder / image["path"]
                if path.is_file():
                    images.append({"name": image["name"], "mime_type": image["mime_type"],
                                   "data": base64.b64encode(path.read_bytes()).decode()})
            message["images"] = images
    return conversations


def when(value: str) -> str:
    """VALUE, a time as the database gives it, in UTC to the minute."""
    return datetime.fromisoformat(value).astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def as_markdown(conversations: list[dict]) -> str:
    """CONVERSATIONS in Markdown, each the path it shows."""
    parts = []
    for conversation in conversations:
        by_id = {m["id"]: m for m in conversation["messages"]}
        path, at = [], conversation["leaf"]
        while at in by_id:
            path.append(by_id[at])
            at = by_id[at]["parent"]
        lines = [f"# {conversation['title'] or 'Untitled'}", ""]
        for message in reversed(path):
            who = "You" if message["role"] == "user" else (
                f"{message['model']} on {message['connection']}" if message["connection"] else message["model"])
            lines += [f"**{who}**, {when(message['created_at'])}", ""]
            if message["reasoning"]:
                lines += ["> " + line if line else ">" for line in ["Reasoning:", *message["reasoning"].splitlines()]]
                lines.append("")
            if message["content"]:
                lines += [message["content"], ""]
            lines += [f"*Image: {image['name']}*" for image in message["images"]]
            if message["images"]:
                lines.append("")
            if message["state"] == "failed":
                lines += [f"*The reply failed: {message['error']}*", ""]
            elif message["state"] == "stopped":
                lines += ["*Stopped.*", ""]
        parts.append("\n".join(lines).rstrip() + "\n")
    return "\n---\n\n".join(parts)


def slug(text: str) -> str:
    """TEXT as part of a file's name: lowercase letters and digits, joined by
    dashes, at most 60 characters."""
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60].strip("-")


def download(conversations: list[dict], kind: str, name: str) -> Response:
    """CONVERSATIONS as a file of KIND, json or markdown, for the browser to
    save under NAME and the kind's extension."""
    media_type, extension = FORMATS[kind]
    if kind == "json":
        body = json.dumps({"format": FORMAT, "version": VERSION,
                           "exported_at": datetime.now(timezone.utc).isoformat(),
                           "conversations": conversations}, ensure_ascii=False, indent=2) + "\n"
    else:
        body = as_markdown(conversations)
    return Response(body.encode(), media_type=media_type,
                    headers={"Content-Disposition": f'attachment; filename="{name}.{extension}"'})


@router.get("/export")
async def export_all(request: Request, kind: Literal["json", "markdown"] = Query("json", alias="format"),
                     chosen: list[int] | None = Query(None, alias="conversation"),
                     token_hash: bytes = Depends(sessions.current), conn=Depends(db)) -> Response:
    """Every one of one's own conversations, or those CHOSEN, as a file of the
    format asked for."""
    rows = await call(conn, "export_conversations", token_hash, chosen)
    conversations = [row["conversation"] for row in rows]
    if kind == "json":
        conversations = await with_images(request, conn, token_hash, conversations)
    return download(conversations, kind, f"lmconman-conversations-{datetime.now(timezone.utc):%Y-%m-%d}")


@router.get("/conversations/{conversation_id}/export")
async def export_conversation(conversation_id: int, request: Request,
                              kind: Literal["json", "markdown"] = Query("json", alias="format"),
                              chosen: list[int] | None = Query(None, alias="message"),
                              token_hash: bytes = Depends(sessions.current), conn=Depends(db)) -> Response:
    """One of one's own conversations, every version of its messages, or those
    CHOSEN alone, as a file of the format asked for."""
    if chosen is None:
        rows = await call(conn, "export_conversations", token_hash, [conversation_id])
        conversations = [row["conversation"] for row in rows]
    else:
        conversations = [(await call(conn, "export_messages", token_hash, conversation_id, chosen))[0]["export_messages"]]
    if kind == "json":
        conversations = await with_images(request, conn, token_hash, conversations)
    name = slug(conversations[0]["title"]) or f"conversation-{conversation_id}"
    return download(conversations, kind, name if chosen is None else f"{name}-messages")


@router.get("/messages/{message_id}/export")
async def export_message(message_id: int, request: Request,
                         kind: Literal["json", "markdown"] = Query("json", alias="format"),
                         token_hash: bytes = Depends(sessions.current), conn=Depends(db)) -> Response:
    """One message of one's own conversations, after the person's message it
    answers when it is a reply, as a file of the format asked for."""
    conversation = (await call(conn, "export_message", token_hash, message_id))[0]["export_message"]
    conversations = [conversation]
    if kind == "json":
        conversations = await with_images(request, conn, token_hash, conversations)
    return download(conversations, kind, f"{slug(conversation['title']) or 'conversation'}-message-{message_id}")


# Importing ---------------------------------------------------------------------

async def received(request: Request) -> bytes:
    """The request's body, refused as file_too_large once it passes
    storage.max_upload_mb."""
    limit = request.app.state.config.storage.max_upload_mb * 1024 * 1024
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > limit:
            raise Refused("file_too_large")
    return bytes(body)


@router.post("/import")
async def import_conversations(request: Request, token_hash: bytes = Depends(sessions.current),
                               conn=Depends(db)) -> dict:
    """Imports the conversations of an export file, the request's body, as
    the module describes; returns their ids, in order."""
    refuse_declared_size(request)
    body = await received(request)
    try:
        exported = ExportFile.model_validate_json(body)
    except ValidationError:
        raise Refused("import_invalid") from None
    account_id = (await call(conn, "session_check", token_hash))[0]["account_id"]
    folder = storage.account_folder(request.app.state.config, account_id) / "images"
    written = []
    try:
        conversations = []
        for conversation in exported.conversations:
            item = conversation.model_dump(mode="json")
            for message, given in zip(item["messages"], conversation.messages):
                message["images"] = []
                for image in given.images:
                    try:
                        data = base64.b64decode(image.data, validate=True)
                    except (binascii.Error, ValueError):
                        raise Refused("import_invalid") from None
                    found = image_type(data[:16])
                    if found is None:
                        raise Refused("file_type_invalid")
                    mime_type, extension = found
                    stem = secrets.token_hex(16)
                    folder.mkdir(parents=True, exist_ok=True)
                    path = folder / f"{stem}.{extension}"
                    path.write_bytes(data)
                    written.append(path)
                    message["images"].append({"path": f"images/{stem}.{extension}", "mime_type": mime_type,
                                              "name": clean_name(image.name, f"image.{extension}"),
                                              "size": len(data)})
            conversations.append(item)
        ids = (await call(conn, "import_conversations", token_hash, Jsonb(conversations)))[0]
    except BaseException:
        for path in written:
            path.unlink(missing_ok=True)
        raise
    return {"conversation_ids": ids["import_conversations"]}
