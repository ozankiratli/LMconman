"""Finding out what a connection's models can do, where neither their server
reported it nor the admin set it: whether a model chats, by asking it for a
reply of one token, and, on the OpenAI-compatible protocol, whether it
transcribes, by sending it half a second of silence. A test that succeeds is
recorded as found by testing; one that fails records nothing, and its outcome
gives the server's answer. Each test loads the model on its server, as any
request to it does, one model after another. The connection is then checked
again, so that what a server reports only of a model it has loaded, as
llama.cpp's router does, is recorded too.
"""

import struct

import httpx
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from lmconman import keys, relay, sessions
from lmconman.accounts import db
from lmconman.connections import check_connection, http_client, recorded
from lmconman.db import Refused, call

router = APIRouter(prefix="/api")

# What the chat test sends; its reply is limited to one token.
GREETING = [{"role": "user", "content": "Hello"}]


def silence(seconds: float = 0.5, rate: int = 16000) -> bytes:
    """SECONDS of silence as a WAV file, 16-bit mono at RATE samples a second."""
    frames = b"\x00\x00" * int(seconds * rate)
    form = struct.pack("<HHIIHH", 1, 1, rate, rate * 2, 2, 16)
    return (b"RIFF" + struct.pack("<I", 36 + len(frames)) + b"WAVE" + b"fmt " + struct.pack("<I", 16) + form
            + b"data" + struct.pack("<I", len(frames)) + frames)


def unknown(model: dict, name: str) -> bool:
    """Whether NAME, chat or speech, is not known of MODEL, a row of
    admin_models: neither reported, nor set, nor found by a test."""
    return model[f"set_{name}"] is None and model[f"reported_{name}"] is None and model[f"tested_{name}"] is None


async def chats(http: httpx.AsyncClient, target: dict, api_key: str | None) -> str | None:
    """None when the model TARGET describes answers a request for a reply of
    one token; otherwise the failure, as a reply records it."""
    try:
        async for _ in relay.stream(http, target, api_key, GREETING, 1):
            pass
    except relay.RelayFailed as e:
        return e.text
    return None


async def transcribes(http: httpx.AsyncClient, target: dict, api_key: str | None) -> str | None:
    """None when the model TARGET describes transcribes half a second of
    silence; otherwise the failure, as a reply records it."""
    try:
        await relay.transcribe(http, target, api_key, silence(), "silence.wav", "audio/wav", None)
    except relay.RelayFailed as e:
        return e.text
    return None


class FindOut(BaseModel):
    model_id: int | None = None


@router.post("/admin/connections/{connection_id}/find-out")
async def admin_find_out(connection_id: int, request: Request, body: FindOut | None = None,
                         token_hash: bytes = Depends(sessions.current), conn=Depends(db)) -> dict:
    """Tests the connection's models, or the one model_id names, for what is
    not known of them, records what succeeded, and checks the connection again;
    returns each test's outcome, and the connection and its models as they then
    are. Refuses a connection whose protocol is not known yet, one whose key
    cannot be read, and a model_id that is not among the models its server
    listed at the last check."""
    config = request.app.state.config
    access = (await call(conn, "admin_connection_access", token_hash, connection_id))[0]
    protocol = access["protocol"] or access["detected_protocol"]
    if protocol is None:
        raise Refused("protocol_unknown")
    api_key = None
    if access["api_key"] is not None:
        try:
            api_key = keys.decrypt(config.encryption_key, access["api_key"])
        except keys.UndecryptableKey:
            raise Refused("key_undecryptable") from None
    models = [m for m in await call(conn, "admin_models", token_hash, connection_id) if m["present"]]
    if body is not None and body.model_id is not None:
        models = [m for m in models if m["model_id"] == body.model_id]
        if not models:
            raise Refused("no_such_model")
    outcomes = []
    async with http_client(request) as http:
        for model in models:
            target = {"model_name": model["name"], "base_url": access["base_url"], "protocol": protocol,
                      "context": None, "connect_timeout": access["connect_timeout"],
                      "answer_timeout": access["answer_timeout"]}
            tests = [("chat", chats)] if unknown(model, "chat") else []
            if protocol == "openai" and unknown(model, "speech"):
                tests.append(("speech", transcribes))
            found = {"chat": None, "speech": None}
            for name, test in tests:
                failure = await test(http, target, api_key)
                if failure is None:
                    found[name] = True
                outcomes.append({"model_id": model["model_id"], "name": model["name"], "test": name,
                                 "succeeded": failure is None, "answer": failure})
            if found["chat"] or found["speech"]:
                await call(conn, "admin_record_tests", token_hash, model["model_id"], found["chat"], found["speech"])
        result = await check_connection(config, http, access)
    await call(conn, "admin_record_check", token_hash, connection_id, *recorded(result))
    connection = next(c for c in await call(conn, "admin_connections", token_hash)
                      if c["connection_id"] == connection_id)
    return {"tests": outcomes, "connection": connection,
            "models": await call(conn, "admin_models", token_hash, connection_id)}
