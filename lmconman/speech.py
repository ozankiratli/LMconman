"""The speech endpoints: transcribing an audio file, as the Transcribe screen
does, keeping the audio and its transcript among one's files; and transcribing
a dictation from the microphone, keeping nothing.

The audio is the request's body, received as an upload is, up to
storage.max_upload_mb, and recognized by its first bytes. It is sent to the
model's server at <base>/audio/transcriptions, the OpenAI-compatible
protocol's endpoint; Ollama's protocol has none. A model whose server speaks
Ollama's protocol, or that is known not to transcribe, is refused before the
audio arrives; one not known either way is asked. A transcription that fails
is transcription_failed, with the server's words as its reason, and keeps
nothing.
"""

import re
import secrets
from pathlib import Path, PurePosixPath

from fastapi import APIRouter, Depends, Query, Request

from lmconman import files, keys, relay, servers, sessions
from lmconman.db import Refused, call, connect

router = APIRouter(prefix="/api")

LANGUAGE = re.compile(r"[a-z]{2}")


async def transcriber(request: Request, token_hash: bytes, model_id: int, language: str) -> tuple[dict, dict]:
    """The account the session belongs to, and what the backend needs to use
    the model MODEL_ID; refuses a LANGUAGE that is not two lowercase letters
    as language_invalid, a body declared too large, an account that must
    change its password, and a model that does not transcribe as
    model_does_not_transcribe, all before the audio arrives."""
    if language and not LANGUAGE.fullmatch(language):
        raise Refused("language_invalid")
    files.refuse_declared_size(request)
    async with connect(request.app.state.config.db) as conn:
        account = (await call(conn, "session_check", token_hash))[0]
        access = (await call(conn, "model_access", token_hash, model_id))[0]
    if account["must_change_password"]:
        raise Refused("password_change_required")
    if access["protocol"] != "openai" or access["speech"] is False:
        raise Refused("model_does_not_transcribe")
    return account, access


async def received(request: Request, part: Path) -> tuple[int, str, str]:
    """The request's body, audio, written to PART: its size, MIME type and
    extension; refuses anything but the audio files.audio_type recognizes as
    file_type_invalid."""
    size, head = await files.receive(request, part)
    found = files.audio_type(head)
    if found is None:
        raise Refused("file_type_invalid")
    return size, *found


async def transcribe(request: Request, access: dict, audio: Path, mime_type: str, extension: str,
                     language: str) -> str:
    """The text the model ACCESS describes hears in the file AUDIO, sent at its
    turn in its connection's line; refuses a transcription that fails as
    transcription_failed, with the reason."""
    config = request.app.state.config
    try:
        api_key = keys.decrypt(config.encryption_key, access["api_key"]) if access["api_key"] else None
        async with request.app.state.lines.turn(access["connection_id"], access["requests_at_a_time"]):
            async with servers.client(getattr(request.app.state, "server_transport", None)) as http:
                return await relay.transcribe(http, access, api_key, audio.read_bytes(), f"audio.{extension}",
                                              mime_type, language or None)
    except keys.UndecryptableKey:
        raise Refused("transcription_failed", {"reason": "key_undecryptable"}) from None
    except relay.RelayFailed as e:
        raise Refused("transcription_failed", {"reason": e.text}) from None


@router.post("/transcriptions")
async def transcription(request: Request, model_id: int = Query(), language: str = Query(""),
                        name: str = Query("", max_length=1000),
                        token_hash: bytes = Depends(sessions.current)) -> dict:
    """Transcribes the request's body, audio named NAME, with the model
    MODEL_ID, in LANGUAGE when given, and keeps the audio and its transcript
    among one's own files: audio/<random name>.<extension> and
    transcripts/<random name>.txt, recorded together or not at all. Gives the
    text, and each file's id, name, size and type."""
    account, access = await transcriber(request, token_hash, model_id, language)
    audio_folder = files.file_path(request, account["account_id"], "audio")
    transcript_folder = files.file_path(request, account["account_id"], "transcripts")
    audio_folder.mkdir(parents=True, exist_ok=True)
    transcript_folder.mkdir(parents=True, exist_ok=True)
    stem = secrets.token_hex(16)
    part = audio_folder / f"{stem}.part"
    written: list[Path] = []
    try:
        size, mime_type, extension = await received(request, part)
        text = await transcribe(request, access, part, mime_type, extension, language)
        audio = audio_folder / f"{stem}.{extension}"
        part.rename(audio)
        written.append(audio)
        transcript = transcript_folder / f"{stem}.txt"
        data = text.encode()
        with transcript.open("xb") as f:
            written.append(transcript)
            f.write(data)
        audio_name = files.clean_name(name, f"audio.{extension}")
        transcript_name = files.clean_name(f"{PurePosixPath(audio_name).stem}.txt", "transcript.txt")
        async with connect(request.app.state.config.db) as conn:
            async with conn.transaction():
                audio_id = (await call(conn, "add_file", token_hash, "audio", f"audio/{stem}.{extension}",
                                       audio_name, size, mime_type))[0]["add_file"]
                transcript_id = (await call(conn, "add_file", token_hash, "transcript",
                                            f"transcripts/{stem}.txt", transcript_name, len(data),
                                            "text/plain"))[0]["add_file"]
    except BaseException:
        for path in written:
            path.unlink(missing_ok=True)
        raise
    finally:
        part.unlink(missing_ok=True)
    return {"text": text,
            "audio": {"file_id": audio_id, "name": audio_name, "size": size, "mime_type": mime_type},
            "transcript": {"file_id": transcript_id, "name": transcript_name, "size": len(data),
                           "mime_type": "text/plain"}}


@router.post("/dictations")
async def dictation(request: Request, model_id: int = Query(), language: str = Query(""),
                    token_hash: bytes = Depends(sessions.current)) -> dict:
    """Transcribes the request's body, audio from the microphone, with the
    model MODEL_ID, in LANGUAGE when given, and gives the text, keeping
    nothing: the audio is written to disk only while it is transcribed."""
    account, access = await transcriber(request, token_hash, model_id, language)
    folder = files.file_path(request, account["account_id"], "audio")
    folder.mkdir(parents=True, exist_ok=True)
    part = folder / f"{secrets.token_hex(16)}.part"
    try:
        _, mime_type, extension = await received(request, part)
        text = await transcribe(request, access, part, mime_type, extension, language)
    finally:
        part.unlink(missing_ok=True)
    return {"text": text}
