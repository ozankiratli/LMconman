"""The conversation endpoints: one's own conversations and their messages,
sending a message or regenerating a reply, whose reply streams back as
server-sent events while it is written, and counting a draft with the
conversation before it is sent, for the context meter.

A reply is written apart from any page, as lib/lmcm/replies.py runs it: the
page that sends a message follows its reply, and so does a page that opens
the conversation while it is being written, from its first event. A page that
goes away only stops following. A reply is stored when it ends: complete,
failed with its error, or stopped, with what had arrived, when the person
stops it, POST .../stop, or the application stops. A conversation has one
reply being written at a time.

A person's message may have images attached, from their own files. Every
image on the conversation's path is sent with each message, read from disk,
to a model that reads images or is not known not to; a model known not to is
sent the text alone, and refuses new images.

A reply waits for its turn in its connection's line (lib/lmcm/line.py), and
then, when the server keeps a line of its own, in that one.

The events a reply streams are "user", with the id of the person's message it
answers, when the request added one; "queue" while it waits in a line, with
the number of requests "ahead" of it, and 0 when its turn comes; "delta" for
each piece, with its "content" and "reasoning"; and at the end "done", with
the reply's id, its state and its counts, or "failed", with its id and its
error; or "error" with a refusal's key, if the reply could not be stored; or,
for a reply stopped, "done" with the state "stopped" alone.

Each conversation, as GET gives it, says whether its reply is being written,
"replying", and one alone, "replying_to", which message that reply answers.
"""

import asyncio
import base64
import json
from collections.abc import AsyncGenerator, AsyncIterator

import anyio
from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from lmcm import files, keys, meter, relay, servers, sessions
from lmcm.accounts import db
from lmcm.db import Refused, call, connect

SEARCH_CHATS = 50
router = APIRouter(prefix="/api")

TITLE_LENGTH = 60


def title_from(content: str) -> str:
    """A title made from a first message: its first line that has text, its
    spaces run together, at most TITLE_LENGTH characters."""
    for line in content.splitlines():
        words = " ".join(line.split())
        if words:
            return words[:TITLE_LENGTH].rstrip()
    return ""


def chat_messages(system_prompt: str, path: list[dict]) -> list[dict]:
    """The messages sent to the model: the system prompt, when there is one,
    then the conversation's path, leaving out failed replies. A message with
    images attached carries their ids as "image_ids"."""
    messages = [{"role": "system", "content": system_prompt}] if system_prompt.strip() else []
    for message in path:
        if message["role"] == "assistant" and message["state"] == "failed":
            continue
        entry = {"role": message["role"], "content": message["content"]}
        image_ids = [f["file_id"] for f in message.get("files") or [] if f["kind"] == "image"]
        if image_ids:
            entry["image_ids"] = image_ids
        messages.append(entry)
    return messages


async def history(conn, token_hash: bytes, conversation_id: int, parent_id: int | None) -> list[dict]:
    """The path a message sent after PARENT_ID follows: the path the
    conversation shows, up to PARENT_ID, a reply on it, or none of it when
    PARENT_ID is null; refuses any other parent as parent_invalid."""
    if parent_id is None:
        return []
    shown = await call(conn, "messages", token_hash, conversation_id)
    place = next((i for i, m in enumerate(shown) if m["message_id"] == parent_id and m["role"] == "assistant"),
                 None)
    if place is None:
        raise Refused("parent_invalid")
    return shown[:place + 1]


async def attachable(conn, token_hash: bytes, file_ids: list[int], access: dict) -> None:
    """Refuses FILE_IDS unless each is one of one's own images, as
    no_such_file or file_not_an_image, and unless the model ACCESS describes
    is not known to read no images, as model_reads_no_images."""
    if not file_ids:
        return
    kinds = {f["file_id"]: f["kind"] for f in await call(conn, "files", token_hash)}
    for file_id in file_ids:
        if file_id not in kinds:
            raise Refused("no_such_file")
        if kinds[file_id] != "image":
            raise Refused("file_not_an_image")
    if access["images"] is False:
        raise Refused("model_reads_no_images")


async def with_images(request: Request, conn, token_hash: bytes, messages: list[dict],
                      access: dict) -> list[dict]:
    """MESSAGES with their image_ids replaced by "images", each its file's
    "mime_type" and its bytes in base64 as "data"; for a model known not to
    read images, without them. Refuses an image whose file is gone from disk
    as file_missing."""
    taken = []
    for message in messages:
        image_ids = message.get("image_ids")
        message = {k: v for k, v in message.items() if k != "image_ids"}
        if image_ids and access["images"] is not False:
            message["images"] = []
            for file_id in image_ids:
                found = (await call(conn, "file_access", token_hash, file_id))[0]
                path = files.file_path(request, found["account_id"], found["path"])
                if not path.is_file():
                    raise Refused("file_missing")
                message["images"].append({"mime_type": found["mime_type"],
                                          "data": base64.b64encode(path.read_bytes()).decode()})
        taken.append(message)
    return taken


def event(name: str, data: dict) -> str:
    """One server-sent event."""
    return f"event: {name}\ndata: {json.dumps(data)}\n\n"


async def reply(request: Request, token_hash: bytes, pending_id: int, access: dict, messages: list[dict],
                output_limit: int | None, user_id: int | None) -> AsyncIterator[str]:
    """Streams the model's reply to MESSAGES as events, and stores it when it
    ends as the reply start_reply recorded as PENDING_ID with TOKEN_HASH,
    whether that session still exists or not. Stopped, cancelled or closed,
    it is stored as stopped, with what had arrived."""
    config = request.app.state.config
    content: list[str] = []
    reasoning: list[str] = []
    usage = relay.Usage(None, None)
    state, error = "complete", None

    async def store() -> int:
        async with connect(config.db) as conn:
            return (await call(conn, "finish_reply", token_hash, pending_id, "".join(content),
                               "".join(reasoning) or None, state, error,
                               usage.prompt_tokens, usage.completion_tokens))[0]["finish_reply"]

    if user_id is not None:
        yield event("user", {"message_id": user_id})
    ticket = request.app.state.lines.ticket(access["connection_id"], access["requests_at_a_time"])
    try:
        try:
            api_key = keys.decrypt(config.encryption_key, access["api_key"]) if access["api_key"] else None
            waited = False
            async for ahead in ticket.places():
                waited = True
                yield event("queue", {"ahead": ahead})
            if waited:
                yield event("queue", {"ahead": 0})
            async with servers.client(getattr(request.app.state, "server_transport", None)) as http:
                async for item in relay.stream(http, access, api_key, messages, output_limit):
                    if isinstance(item, relay.Place):
                        yield event("queue", {"ahead": item.ahead})
                    elif isinstance(item, relay.Piece):
                        content.append(item.content)
                        reasoning.append(item.reasoning)
                        yield event("delta", {"content": item.content, "reasoning": item.reasoning})
                    else:
                        usage = item
        finally:
            ticket.leave()
    except keys.UndecryptableKey:
        state, error = "failed", "key_undecryptable"
    except relay.RelayFailed as e:
        state, error = "failed", e.text
    except (asyncio.CancelledError, GeneratorExit):
        state = "stopped"
        with anyio.CancelScope(shield=True):
            await store()
        raise
    try:
        message_id = await store()
    except Refused as e:
        yield event("error", {"error": e.key})
        return
    if state == "failed":
        yield event("failed", {"message_id": message_id, "error": error})
    else:
        yield event("done", {"message_id": message_id, "state": state,
                             "prompt_tokens": usage.prompt_tokens, "completion_tokens": usage.completion_tokens})


async def ready_model(conn, token_hash: bytes, conversation_id: int) -> tuple[dict, dict]:
    """One's own conversation and what the backend needs to use its model,
    refusing a conversation with no model as no_model, before anything is
    added to it."""
    conversation = (await call(conn, "conversation", token_hash, conversation_id))[0]
    if conversation["model_id"] is None:
        raise Refused("no_model")
    access = (await call(conn, "model_access", token_hash, conversation["model_id"]))[0]
    return conversation, access


class EventStream(StreamingResponse):
    """EVENTS as a stream of server-sent events, kept from caches and from
    nginx's buffers, closed when the response ends, however it ends."""

    def __init__(self, events: AsyncGenerator[str, None]):
        super().__init__(events, media_type="text/event-stream",
                         headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
        self.reply_events = events

    async def __call__(self, scope, receive, send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            with anyio.CancelScope(shield=True):
                await self.reply_events.aclose()


def streamed(events: AsyncGenerator[str, None]) -> StreamingResponse:
    """EVENTS as an EventStream."""
    return EventStream(events)


# Conversations -------------------------------------------------------------------

class NewConversation(BaseModel):
    title: str = ""
    model_id: int | None = None


class Search(BaseModel):
    query: str = Field(max_length=200)


class Title(BaseModel):
    title: str


class ModelChoice(BaseModel):
    model_id: int | None


class ConversationSettings(BaseModel):
    system_prompt: str
    output_limit: int | None = None


@router.get("/conversations")
async def conversations(request: Request, token_hash: bytes = Depends(sessions.current),
                        conn=Depends(db)) -> list[dict]:
    """One's own conversations, the most recently changed first, each saying
    whether its reply is being written."""
    replying = request.app.state.replies.ids()
    return [{**row, "replying": row["conversation_id"] in replying}
            for row in await call(conn, "conversations", token_hash)]


def around(text: str, words: list[str]) -> str:
    """The part of TEXT around the first of WORDS, lowercase, found in it."""
    lower = text.lower()
    at = min((found for word in words if (found := lower.find(word)) != -1), default=0)
    start = max(0, at - 200)
    return ("..." if start else "") + text[start:at + 600]


@router.post("/search")
async def search(body: Search, token_hash: bytes = Depends(sessions.current), conn=Depends(db)) -> dict:
    """The conversations of one's own in whose title, or in one of whose
    messages, in any version, every word of the query is, the most recently
    changed first: at most SEARCH_CHATS, "more" true when there are others. Each has up to
    three of those messages, the part of each around the first word, "other"
    true for one not on the path shown, and their "total" number. The query is
    in the body, which the server's log of requests leaves out."""
    words = body.query.lower().split()
    chats: dict[int, dict] = {}
    for row in await call(conn, "search_conversations", token_hash, body.query, SEARCH_CHATS + 1):
        chat = chats.setdefault(row["conversation_id"], {
            **{key: row[key] for key in ("conversation_id", "title", "updated_at", "total")}, "messages": []})
        if row["message_id"] is not None:
            chat["messages"].append({"message_id": row["message_id"], "role": row["role"], "other": row["other"],
                                     "content": around(row["content"], words)})
    return {"chats": list(chats.values())[:SEARCH_CHATS], "more": len(chats) > SEARCH_CHATS}


@router.post("/conversations")
async def create_conversation(body: NewConversation, token_hash: bytes = Depends(sessions.current),
                              conn=Depends(db)) -> dict:
    """Starts a conversation, with a model or none yet."""
    conversation_id = (await call(conn, "create_conversation", token_hash, body.title,
                                  body.model_id))[0]["create_conversation"]
    return {"conversation_id": conversation_id}


@router.get("/conversations/{conversation_id}")
async def conversation(conversation_id: int, request: Request, token_hash: bytes = Depends(sessions.current),
                       conn=Depends(db)) -> dict:
    """One of one's own conversations, with its model and settings, whether
    its reply is being written, and the message that reply answers, or
    null."""
    row = (await call(conn, "conversation", token_hash, conversation_id))[0]
    running = request.app.state.replies.running(conversation_id)
    return {**row, "replying": running is not None, "replying_to": running.parent_id if running else None}


@router.put("/conversations/{conversation_id}/title")
async def rename_conversation(conversation_id: int, body: Title, token_hash: bytes = Depends(sessions.current),
                              conn=Depends(db)) -> dict:
    """Renames one of one's own conversations."""
    await call(conn, "rename_conversation", token_hash, conversation_id, body.title)
    return (await call(conn, "conversation", token_hash, conversation_id))[0]


@router.put("/conversations/{conversation_id}/model")
async def set_conversation_model(conversation_id: int, body: ModelChoice,
                                 token_hash: bytes = Depends(sessions.current), conn=Depends(db)) -> dict:
    """Switches the model of one of one's own conversations."""
    await call(conn, "set_conversation_model", token_hash, conversation_id, body.model_id)
    return (await call(conn, "conversation", token_hash, conversation_id))[0]


@router.put("/conversations/{conversation_id}/settings")
async def set_conversation_settings(conversation_id: int, body: ConversationSettings,
                                    token_hash: bytes = Depends(sessions.current), conn=Depends(db)) -> dict:
    """Sets the system prompt and output limit of one of one's own
    conversations; an output limit of null leaves it to the server."""
    await call(conn, "set_conversation_settings", token_hash, conversation_id, body.system_prompt,
               body.output_limit)
    return (await call(conn, "conversation", token_hash, conversation_id))[0]


@router.get("/conversations/{conversation_id}/files")
async def conversation_files(conversation_id: int, token_hash: bytes = Depends(sessions.current),
                             conn=Depends(db)) -> list[dict]:
    """The files attached to one of one's own conversations, in any version of
    its messages, and to no other: those deleting it with files deletes."""
    return await call(conn, "conversation_files", token_hash, conversation_id)


@router.delete("/conversations/{conversation_id}")
async def delete_conversation(conversation_id: int, request: Request, with_files: bool = False,
                              token_hash: bytes = Depends(sessions.current), conn=Depends(db)) -> dict:
    """Deletes one of one's own conversations, with every version of its
    messages, its reply being written stopped first; and, WITH_FILES, the files
    conversation_files gives, their records and then the files on disk. The
    answer then says how many, "files", and "removed": false if one could not
    be removed from disk."""
    account = (await call(conn, "session_check", token_hash))[0]
    await call(conn, "conversation", token_hash, conversation_id)
    await request.app.state.replies.stop(conversation_id)
    if not with_files:
        await call(conn, "delete_conversation", token_hash, conversation_id)
        return {"deleted": conversation_id}
    paths = [row["delete_conversation_and_files"]
             for row in await call(conn, "delete_conversation_and_files", token_hash, conversation_id)]
    removed = [files.remove_from_disk(request, account["account_id"], path) for path in paths]
    return {"deleted": conversation_id, "files": len(paths), "removed": all(removed)}


# Messages ------------------------------------------------------------------------

class Send(BaseModel):
    content: str
    parent_id: int | None = None
    file_ids: list[int] = []


class Regenerate(BaseModel):
    parent_id: int


@router.get("/conversations/{conversation_id}/messages")
async def messages(conversation_id: int, token_hash: bytes = Depends(sessions.current),
                   conn=Depends(db)) -> list[dict]:
    """The path the conversation shows, with each message's version."""
    return await call(conn, "messages", token_hash, conversation_id)


@router.post("/messages/{message_id}/choose")
async def choose_version(message_id: int, token_hash: bytes = Depends(sessions.current),
                         conn=Depends(db)) -> dict:
    """Shows the version MESSAGE_ID in its conversation, with the newest below
    it at each step."""
    leaf = (await call(conn, "choose_version", token_hash, message_id))[0]["choose_version"]
    return {"leaf_id": leaf}


@router.post("/conversations/{conversation_id}/messages")
async def send(conversation_id: int, body: Send, request: Request, token_hash: bytes = Depends(sessions.current),
               conn=Depends(db)) -> StreamingResponse:
    """Adds the person's message, with FILE_IDS, their images, attached,
    after PARENT_ID, a reply on the path the conversation shows, or opening
    the conversation when it is null, and streams the model's reply. What the
    model is sent is made, its images read, before the message is added.
    Editing a message is sending another after the same reply. The first
    message of an untitled conversation gives it its title. Refuses a
    conversation whose reply is being written as reply_running."""
    request.app.state.replies.refuse_if_running(conversation_id)
    conversation, access = await ready_model(conn, token_hash, conversation_id)
    await attachable(conn, token_hash, body.file_ids, access)
    outgoing = chat_messages(conversation["system_prompt"],
                             await history(conn, token_hash, conversation_id, body.parent_id))
    outgoing.append({"role": "user", "content": body.content, "image_ids": body.file_ids})
    outgoing = await with_images(request, conn, token_hash, outgoing, access)
    user_id = (await call(conn, "add_user_message", token_hash, conversation_id, body.parent_id, body.content,
                          body.file_ids or None))[0]["add_user_message"]
    if body.parent_id is None and not conversation["title"] and title_from(body.content):
        await call(conn, "rename_conversation", token_hash, conversation_id, title_from(body.content))
    pending_id = (await call(conn, "start_reply", token_hash, conversation_id, user_id,
                             conversation["model_id"]))[0]["start_reply"]
    running = request.app.state.replies.start(
        conversation_id, user_id,
        reply(request, token_hash, pending_id, access, outgoing, conversation["output_limit"], user_id))
    return streamed(running.follow())


@router.post("/conversations/{conversation_id}/regenerate")
async def regenerate(conversation_id: int, body: Regenerate, request: Request,
                     token_hash: bytes = Depends(sessions.current), conn=Depends(db)) -> StreamingResponse:
    """Streams another reply to PARENT_ID, a person's message on the path the
    conversation shows, from the conversation's model; the earlier replies
    stay. Refuses a conversation whose reply is being written as
    reply_running."""
    request.app.state.replies.refuse_if_running(conversation_id)
    conversation, access = await ready_model(conn, token_hash, conversation_id)
    path = await call(conn, "messages", token_hash, conversation_id)
    place = next((i for i, m in enumerate(path) if m["message_id"] == body.parent_id and m["role"] == "user"),
                 None)
    if place is None:
        raise Refused("parent_invalid")
    outgoing = await with_images(request, conn, token_hash,
                                 chat_messages(conversation["system_prompt"], path[:place + 1]), access)
    pending_id = (await call(conn, "start_reply", token_hash, conversation_id, body.parent_id,
                             conversation["model_id"]))[0]["start_reply"]
    running = request.app.state.replies.start(
        conversation_id, body.parent_id,
        reply(request, token_hash, pending_id, access, outgoing, conversation["output_limit"], None))
    return streamed(running.follow())


@router.get("/conversations/{conversation_id}/reply")
async def follow_reply(conversation_id: int, request: Request, token_hash: bytes = Depends(sessions.current),
                       conn=Depends(db)) -> StreamingResponse:
    """Streams the reply being written in one's own conversation, from its
    first event; refuses as no_such_reply when none is being written."""
    await call(conn, "conversation", token_hash, conversation_id)
    running = request.app.state.replies.running(conversation_id)
    if running is None:
        raise Refused("no_such_reply")
    return streamed(running.follow())


@router.post("/conversations/{conversation_id}/stop")
async def stop_reply(conversation_id: int, request: Request, token_hash: bytes = Depends(sessions.current),
                     conn=Depends(db)) -> dict:
    """Stops the reply being written in one's own conversation, and answers
    once it is stored as stopped, with what had arrived; refuses as
    no_such_reply when none is being written."""
    await call(conn, "conversation", token_hash, conversation_id)
    if not await request.app.state.replies.stop(conversation_id):
        raise Refused("no_such_reply")
    return {"stopped": conversation_id}


@router.post("/conversations/{conversation_id}/count")
async def count(conversation_id: int, body: Send, request: Request, token_hash: bytes = Depends(sessions.current),
                conn=Depends(db)) -> dict:
    """How much of its model's window one's own conversation takes with
    CONTENT, the draft, sent after PARENT_ID as POST .../messages would send
    it: the system prompt and the path to PARENT_ID, a reply on the path the
    conversation shows, or no path when PARENT_ID is null, then the draft,
    when it has text. Images are left out of the count. Gives what
    meter.measure gives, and "images_left_out", the number of images on the
    path and in FILE_IDS."""
    conversation, access = await ready_model(conn, token_hash, conversation_id)
    messages = chat_messages(conversation["system_prompt"],
                             await history(conn, token_hash, conversation_id, body.parent_id))
    if body.content:
        messages.append({"role": "user", "content": body.content})
    images = sum(len(m.get("image_ids", [])) for m in messages) + len(body.file_ids)
    counted = [{"role": m["role"], "content": m["content"]} for m in messages]
    async with servers.client(getattr(request.app.state, "server_transport", None)) as http:
        measured = await meter.measure(http, access, request.app.state.config.encryption_key, counted,
                                       conversation["output_limit"])
    return {**measured, "images_left_out": images}
