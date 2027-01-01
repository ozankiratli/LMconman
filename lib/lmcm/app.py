"""The LMconman web application.

Run with Uvicorn, which calls create_app:

    .venv/bin/uvicorn --app-dir lib --factory lmcm.app:create_app --host 127.0.0.1 --port 8642
"""

import mimetypes
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from lmcm import accounts, connections, conversations, exports, files, find_out, line, nextcloud, replies, speech
from lmcm import config as configuration
from lmcm import version
from lmcm.db import Refused, call, connect

# The HTTP status of a refusal, by its key; any other key is 400. A key naming
# something that does not exist is 404, and one naming something already taken
# is 409.
STATUS = {
    "session_invalid": 401,
    "wrong_credentials": 401,
    "not_admin": 403,
    "password_change_required": 403,
    "deactivated": 403,
    "sign_up_closed": 403,
    "own_servers_closed": 403,
    "password_login_off": 403,
    "nextcloud_login_off": 403,
    "origin_refused": 403,
    "no_account": 404,
    "file_missing": 404,
    "already_linked": 409,
    "reply_running": 409,
    "file_too_large": 413,
    "file_type_invalid": 415,
    "transcription_failed": 502,
}

# Python before 3.14 does not know the type of the font's file.
mimetypes.add_type("font/woff2", ".woff2")

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}

# The interface's files, served at /.
WEB = Path(__file__).resolve().parent.parent / "web"

# Headers every answer carries unless it sets its own: the page may load
# scripts, styles, fonts and images only from its own origin, and runs no
# inline script or style; and a browser asks again before it reuses an answer
# it keeps.
PAGE_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' blob:; "
        "font-src 'self'; connect-src 'self'; media-src 'self' blob:; object-src 'none'; "
        "base-uri 'none'; form-action 'self'; frame-ancestors 'none'"),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-cache",
}


def status_for(key: str) -> int:
    """The HTTP status that answers the refusal KEY."""
    if key in STATUS:
        return STATUS[key]
    if key.startswith("no_such_"):
        return 404
    if key.endswith("_taken"):
        return 409
    return 400


def create_app(config: configuration.Config | None = None) -> FastAPI:
    """The application, run with CONFIG, or with the configuration
    configuration.load() reads. FastAPI's own documentation pages are off:
    they load their scripts from outside the household's network."""
    config = config or configuration.load()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        """Does not start on a database that lacks a migration. Forgets the
        replies recorded as being written when the application starts, and stops
        those being written when it stops."""
        async with connect(config.db) as conn:
            await version.check_migrations(conn)
            await call(conn, "forget_pending_replies")
        yield
        await app.state.replies.stop_all()

    app = FastAPI(title="LMconman", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.state.config = config
    app.state.lines = line.Lines()
    app.state.replies = replies.Replies()
    public = urlsplit(config.server.public_url)
    own_origin = f"{public.scheme}://{public.netloc}"

    @app.middleware("http")
    async def same_origin(request: Request, call_next):
        """Refuses a request that changes something when its Origin header
        names another site than server.public_url; a request without one
        passes. Adds PAGE_HEADERS to every answer that does not set them."""
        origin = request.headers.get("origin")
        if request.method not in SAFE_METHODS and origin is not None and origin != own_origin:
            response = JSONResponse({"error": "origin_refused"}, status_code=403)
        else:
            response = await call_next(request)
        for name, value in PAGE_HEADERS.items():
            response.headers.setdefault(name, value)
        return response

    @app.exception_handler(Refused)
    async def refused(request: Request, exc: Refused) -> JSONResponse:
        return JSONResponse({"error": exc.key, **exc.detail}, status_code=status_for(exc.key))

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, exc: RequestValidationError) -> JSONResponse:
        fields = sorted({".".join(str(p) for p in error["loc"][1:]) for error in exc.errors()})
        return JSONResponse({"error": "request_invalid", "fields": fields}, status_code=400)

    app.include_router(accounts.router)
    app.include_router(nextcloud.pages)
    app.include_router(nextcloud.router)
    app.include_router(connections.router)
    app.include_router(find_out.router)
    app.include_router(conversations.router)
    app.include_router(exports.router)
    app.include_router(files.router)
    app.include_router(speech.router)

    @app.get("/api/health")
    async def health() -> dict:
        """Whether the backend reaches its database and finds the schema
        seeded."""
        async with connect(config.db) as conn:
            await call(conn, "sign_up_open")
        return {"status": "ok"}

    app.mount("/", StaticFiles(directory=WEB, html=True), name="web")
    return app
