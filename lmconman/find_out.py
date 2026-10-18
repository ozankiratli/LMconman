"""Finding out what the models of a connection one manages can do, where
neither their server reported it nor it was set: whether a model chats, by asking it for a
reply of one token; whether it reads images, by asking it the color of two
plain pictures of different colors, one after the other, each sent before the
question; and, on the OpenAI-compatible protocol, whether it transcribes, by
sending it a short spoken text, whose transcript must have at least half of
its words, in order. A model known not to chat, or whose chat test failed, is
not asked about a picture. What a test finds is recorded as found by testing:
yes when it succeeds, no when the server refuses the request, the model names
a picture's color wrongly, or its transcript has too little of the text; a
failure that says nothing of the model, such as a server out of reach, records
nothing. Each outcome gives the server's answer, or what the model said of the
picture, or its transcript, and a transcript's accuracy. All of a connection's
models are tested for what nothing says yet; one model alone is tested again
for what was tested before. Each test loads the model on its server, as any
request to it does, and the models are tested one after another, every test
of one, its window's included, before the next. Once a model's tests have
run, the connection is checked again while the model is loaded, so that what
a server reports only of a model it has loaded, as llama.cpp's router does,
is recorded too.

Then, given a guess, on the OpenAI-compatible protocol, a model that chats and
whose window nothing gives, not even that check, has its window found by a
search: prompts of plain words, each for a reply of one token, from the guess,
WINDOW_UP
times longer after one the server takes and WINDOW_DOWN times shorter after
one it refuses, until one taken and one refused bracket the window; then their
average, until the two are less than WINDOW_TOLERANCE of the one taken apart,
or one token.
A try the server refuses with
a client error, a status in the 400s, is too long; any other failure ends the
search, and records nothing. The window recorded is the longest prompt taken,
as the server counted it in its answer, or as meter.estimate counts it where
the answer gives no count. A search whose tries reach WINDOW_CEILING with none
refused records nothing. Its outcome gives the window and the number of tries.

A further test, whether a model describes audio, sending it the spoken text in
a chat message, runs only while DESCRIBING is True, and what it finds is not
recorded.

Each test, and each try of a search, waits for its own turn in the
connection's line (lmconman/line.py).
"""

import base64
import contextlib
import difflib
import random
import re
import struct
import zlib
from pathlib import Path

import httpx
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from lmconman import keys, meter, relay, sessions
from lmconman.accounts import db
from lmconman.connections import check_connection, http_client, recorded
from lmconman.db import Refused, call

router = APIRouter(prefix="/api")

# What the chat test sends; its reply is limited to one token.
GREETING = [{"role": "user", "content": "Hello"}]

# The image test's colors, by name and RGB, its question, and the limit of
# each reply, in tokens.
COLORS = {"red": (230, 30, 30), "green": (20, 160, 40), "blue": (30, 60, 230), "yellow": (250, 210, 20)}
QUESTION = "What color is this picture? Answer with one word."
PICTURE_LIMIT = 32

# The audio test's text, which dev/speech/speak.py speaks into CLIP, and is
# spoken again whenever it changes; the share of its words, in percent, that
# a transcript must have.
SPEECH = ("Explain this: A lighthouse stands on the rocks at the harbor entrance. Its lamp turns all night, and "
          "ships use the light to find the safe channel into the port.")
CLIP = Path(__file__).with_name("find_out.wav")
HEARD = 50

# The describing test, sent only while DESCRIBING is True: the starts of
# words an answer about CLIP would name, how many of them it must name, and
# the limit of its reply, in tokens.
DESCRIBING = False
KEY_WORDS = ("lighthouse", "ship", "harbo", "coast", "beacon", "navigat", "guid", "sailor")
NAMED = 2
DESCRIBE_LIMIT = 200

# The window test: how many times longer a try is after a pass, and shorter
# after a failure; how close, as a share of the pass, the longest pass and the
# shortest failure come before the search ends; the longest try, in tokens as
# meter.estimate counts them; and the words its prompts repeat.
WINDOW_UP = 6
WINDOW_DOWN = 3
WINDOW_TOLERANCE = 0.05
WINDOW_CEILING = 1048576
FILLER = ("the river runs past the old mill and the children watch the boats go by in the late afternoon light "
          "while a dog sleeps under a bench near the bridge ")

# The failures that find a model does not do what was tested: the server's
# refusal of the request, a picture's color not named, a transcript with too
# little of SPEECH, and an answer that does not describe CLIP.
REFUSALS = {"http_400", "http_404", "http_405", "http_415", "http_422", "http_501", "image_unseen",
            "speech_unheard", "audio_undescribed"}


def picture(rgb: tuple[int, int, int], size: int = 64) -> bytes:
    """A PNG of SIZE by SIZE pixels, every one of the color RGB."""
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    rows = (b"\x00" + bytes(rgb) * size) * size
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def filler(length: int) -> str:
    """FILLER repeated and cut to LENGTH tokens as meter.estimate counts them."""
    size = length * meter.BYTES_PER_TOKEN
    return (FILLER * (size // len(FILLER) + 1))[:size]


def words(text: str) -> list[str]:
    """TEXT's words, lowercased, without punctuation."""
    return re.findall(r"[a-z0-9']+", text.lower())


def accuracy(transcript: str) -> int:
    """The percentage, rounded down, of SPEECH's words that TRANSCRIPT has, in
    their order."""
    spoken = words(SPEECH)
    blocks = difflib.SequenceMatcher(None, spoken, words(transcript), autojunk=False).get_matching_blocks()
    return sum(block.size for block in blocks) * 100 // len(spoken)


def known(model: dict, name: str, again: bool = False) -> bool | int | None:
    """What is known of NAME, chat, images, speech or context, of MODEL, a row
    of connection_models: what was set, else what the server reported, else,
    unless AGAIN, what a test found; else None."""
    tested = () if again else (model[f"tested_{name}"],)
    return next((v for v in (model[f"set_{name}"], model[f"reported_{name}"], *tested) if v is not None), None)


def unknown(model: dict, name: str, again: bool = False) -> bool:
    """Whether NAME, chat, images, speech or context, is not known of MODEL, a
    row of connection_models: neither reported, nor set, nor, unless AGAIN,
    found by a test."""
    return known(model, name, again) is None


def verdict(failure: str | None) -> bool | None:
    """What a test whose failure is FAILURE found: True when it succeeded;
    False when the server refused the request, or the model answered wrongly,
    as REFUSALS name them; None when the failure says nothing of the model."""
    if failure is None:
        return True
    return False if failure.split(":", 1)[0] in REFUSALS else None


async def reply(http: httpx.AsyncClient, target: dict, api_key: str | None, messages: list[dict],
                output_limit: int) -> str:
    """The reply of the model TARGET describes to MESSAGES, its whitespace
    made single spaces; raises RelayFailed as relay.stream does."""
    said = []
    async for item in relay.stream(http, target, api_key, messages, output_limit):
        if isinstance(item, relay.Piece):
            said.append(item.content)
    return " ".join("".join(said).split())


# Each test gives a pair: None, or the failure, as a reply records it; and the
# accuracy of a transcript, or None.

async def chats(http: httpx.AsyncClient, target: dict, api_key: str | None) -> tuple[str | None, None]:
    """None when the model TARGET describes answers a request for a reply of
    one token; otherwise the failure."""
    try:
        await reply(http, target, api_key, GREETING, 1)
    except relay.RelayFailed as e:
        return e.text, None
    return None, None


async def sees(http: httpx.AsyncClient, target: dict, api_key: str | None) -> tuple[str | None, None]:
    """None when the model TARGET describes names the color of two plain
    pictures of different colors, asked one after the other, each picture
    sent before the question; otherwise the failure, or image_unseen, with
    what the model said after a colon when it said anything."""
    for name in random.sample(sorted(COLORS), 2):
        image = {"mime_type": "image/png", "data": base64.b64encode(picture(COLORS[name])).decode()}
        try:
            text = await reply(http, target, api_key, [{"role": "user", "content": QUESTION, "images": [image]}],
                               PICTURE_LIMIT)
        except relay.RelayFailed as e:
            return e.text, None
        if not re.search(rf"\b{name}\b", text, re.IGNORECASE):
            return (f"image_unseen: {text[:100]}" if text else "image_unseen"), None
    return None, None


async def transcribes(http: httpx.AsyncClient, target: dict, api_key: str | None) -> tuple[str | None, int | None]:
    """None when the model TARGET describes, sent CLIP to transcribe, gives a
    transcript with HEARD percent of SPEECH's words or more; otherwise the
    failure, or speech_unheard, with the transcript after a colon when it has
    anything. Then the transcript's accuracy, when there is one."""
    try:
        text = await relay.transcribe(http, target, api_key, CLIP.read_bytes(), CLIP.name, "audio/wav", None)
    except relay.RelayFailed as e:
        return e.text, None
    text, measured = " ".join(text.split()), accuracy(text)
    if measured < HEARD:
        return (f"speech_unheard: {text[:100]}" if text else "speech_unheard"), measured
    return None, measured


async def describes(http: httpx.AsyncClient, target: dict, api_key: str | None) -> tuple[str | None, int | None]:
    """None when the model TARGET describes, sent CLIP alone in a chat message,
    answers with fewer than HEARD percent of SPEECH's words and names NAMED of
    KEY_WORDS or more; otherwise the failure, or audio_undescribed, with what
    the model said after a colon when it said anything. Then the answer's
    accuracy, as a transcript's."""
    audio = {"format": "wav", "data": base64.b64encode(CLIP.read_bytes()).decode()}
    try:
        text = await reply(http, target, api_key, [{"role": "user", "content": "", "audio": [audio]}],
                           DESCRIBE_LIMIT)
    except relay.RelayFailed as e:
        return e.text, None
    measured = accuracy(text)
    named = [word for word in KEY_WORDS if re.search(rf"\b{word}", text, re.IGNORECASE)]
    if measured >= HEARD or len(named) < NAMED:
        return (f"audio_undescribed: {text[:100]}" if text else "audio_undescribed"), measured
    return None, measured


async def window(http: httpx.AsyncClient, target: dict, api_key: str | None,
                 guess: int, turn=contextlib.nullcontext) -> tuple[str | None, int | None, int]:
    """None when the search the module describes, from GUESS, finds the window
    of the model TARGET describes; otherwise the failure that ended it, the
    last client error when a try of one token was refused, or window_unbounded
    when WINDOW_CEILING was taken. Then the window, and the number of tries.
    Each try is sent within TURN(), an async context manager."""
    tried, counts, refused = 0, {}, None

    async def taken(length: int) -> bool:
        nonlocal tried, refused
        tried += 1
        count = None
        try:
            async with turn():
                async for item in relay.stream(http, target, api_key, [{"role": "user", "content": filler(length)}],
                                               1):
                    if isinstance(item, relay.Usage):
                        count = item.prompt_tokens
        except relay.RelayFailed as e:
            if not e.key.startswith("http_4"):
                raise
            refused = e.text
            return False
        counts[length] = count if isinstance(count, int) and count > 0 else length
        return True

    low = high = None
    length = min(guess, WINDOW_CEILING)
    try:
        while low is None or high is None:
            if await taken(length):
                low = length
                if length >= WINDOW_CEILING:
                    return "window_unbounded", None, tried
                length = min(length * WINDOW_UP, WINDOW_CEILING)
            else:
                high = length
                if length == 1:
                    return refused, None, tried
                length = max(1, length // WINDOW_DOWN)
        while high - low > 1 and high - low >= WINDOW_TOLERANCE * low:
            middle = (low + high) // 2
            if await taken(middle):
                low = middle
            else:
                high = middle
    except relay.RelayFailed as e:
        return e.text, None, tried
    return None, counts[low], tried


class FindOut(BaseModel):
    model_id: int | None = None
    guess: int | None = None


@router.post("/connections/{connection_id}/find-out")
async def find_out_connection(connection_id: int, request: Request, body: FindOut | None = None,
                              token_hash: bytes = Depends(sessions.current), conn=Depends(db)) -> dict:
    """Tests the models of a connection one manages for what is not known of
    them, or the one model_id names for what its server does not report and is
    not set, tested before or not, model by model: records what a model's tests
    found, checks the connection again once a test of it has run, and then,
    given a guess, in tokens, searches from it for the model's window if it is
    still unknown; returns each test's outcome, and the connection and its
    models as they then are. Refuses a guess below 1, a connection whose protocol is not known yet,
    one whose key cannot be read, and a model_id that is not among the models
    its server listed at the last check."""
    body = body or FindOut()
    if body.guess is not None and body.guess < 1:
        raise Refused("guess_invalid")
    config = request.app.state.config
    access = (await call(conn, "connection_access", token_hash, connection_id))[0]
    protocol = access["protocol"] or access["detected_protocol"]
    if protocol is None:
        raise Refused("protocol_unknown")
    api_key = None
    if access["api_key"] is not None:
        try:
            api_key = keys.decrypt(config.encryption_key, access["api_key"])
        except keys.UndecryptableKey:
            raise Refused("key_undecryptable") from None
    models = [m for m in await call(conn, "connection_models", token_hash, connection_id) if m["present"]]
    again = body.model_id is not None
    if again:
        models = [m for m in models if m["model_id"] == body.model_id]
        if not models:
            raise Refused("no_such_model")

    def target_of(model: dict) -> dict:
        return {"model_name": model["name"], "base_url": access["base_url"], "protocol": protocol, "context": None,
                "connect_timeout": access["connect_timeout"], "answer_timeout": access["answer_timeout"]}

    outcomes = []

    def turn():
        return request.app.state.lines.turn(connection_id, access["requests_at_a_time"])

    def report(model: dict, name: str, failure: str | None, **values) -> None:
        outcomes.append({"model_id": model["model_id"], "name": model["name"], "test": name,
                         "succeeded": failure is None, "answer": failure, "accuracy": None, "window": None,
                         "tries": None, **values})

    async with http_client(request) as http:
        for model in models:
            target = target_of(model)
            tests = [("chat", chats)] if unknown(model, "chat", again) else []
            if unknown(model, "images", again) and known(model, "chat", again) is not False:
                tests.append(("images", sees))
            if protocol == "openai" and unknown(model, "speech", again):
                tests.append(("speech", transcribes))
            if DESCRIBING and protocol == "openai" and known(model, "chat", again) is not False:
                tests.append(("describes", describes))
            found = {"chat": None, "speech": None, "images": None}
            failed = set()
            for name, test in tests:
                if name in ("images", "describes") and "chat" in failed:
                    continue
                async with turn():
                    failure, measured = await test(http, target, api_key)
                if name in found:
                    found[name] = verdict(failure)
                if failure is not None:
                    failed.add(name)
                report(model, name, failure, accuracy=measured)
            if any(value is not None for value in found.values()):
                await call(conn, "record_tests", token_hash, model["model_id"], found["chat"], found["speech"],
                           found["images"], None)
            if tests:
                result = await check_connection(config, http, access)
                await call(conn, "record_check", token_hash, connection_id, *recorded(result))
            if protocol != "openai" or body.guess is None:
                continue
            model = next((m for m in await call(conn, "connection_models", token_hash, connection_id)
                          if m["model_id"] == model["model_id"]), None)
            if (model is not None and model["present"] and unknown(model, "context", again)
                    and known(model, "chat") is True):
                failure, found_window, tries = await window(http, target, api_key, body.guess, turn)
                report(model, "context", failure, window=found_window, tries=tries)
                if found_window is not None:
                    await call(conn, "record_tests", token_hash, model["model_id"], None, None, None, found_window)
    return {"tests": outcomes, "connection": (await call(conn, "managed_connection", token_hash, connection_id))[0],
            "models": await call(conn, "connection_models", token_hash, connection_id)}
