"""The connection endpoints: the household's connections, which an admin
manages, and each account's own, which its owner manages, under
/admin/connections and /own/connections, each pair doing the same with the
database functions of its scope; an admin's list of every account's own
connections; the endpoints for one connection or model, which act for
whoever manages it; and the models a signed-in account may use. Also the
check of one connection, which the scheduled refresh shares.

A connection's key is encrypted here before it reaches the database, and
decrypted only to be sent to its server; no endpoint returns it.
"""

import asyncio

import httpx
from fastapi import APIRouter, Depends, Request
from psycopg.types.json import Jsonb
from pydantic import BaseModel

from lmconman import keys, servers, sessions
from lmconman.accounts import db
from lmconman.config import Config
from lmconman.db import Refused, call

router = APIRouter(prefix="/api")


def stored_key(config: Config, api_key: str | None) -> tuple[bytes | None, bytes | None]:
    """API_KEY, without whitespace at either end, encrypted for the database,
    and its fingerprint; both None when there is no key, or it is empty."""
    key = (api_key or "").strip()
    if not key:
        return None, None
    return keys.encrypt(config.encryption_key, key), keys.fingerprint(config.encryption_key, key)


async def check_connection(config: Config, http: httpx.AsyncClient, access: dict) -> servers.Check:
    """Checks the connection ACCESS describes, a row of connection_access
    or refresh_targets: decrypts its key and checks its server, with its
    timeouts. A key the configured secret does not open fails the check as
    key_undecryptable."""
    api_key = None
    if access["api_key"] is not None:
        try:
            api_key = keys.decrypt(config.encryption_key, access["api_key"])
        except keys.UndecryptableKey:
            return servers.Check(None, "key_undecryptable", None)
    return await servers.check(http, access["base_url"], access["protocol"], api_key,
                               access["connect_timeout"], access["answer_timeout"])


def recorded(result: servers.Check) -> tuple:
    """RESULT as the database's record of a check takes it: the protocol
    detected, the error, and the models as JSON."""
    models = Jsonb(result.models) if result.models is not None else None
    return result.detected, result.error, models


def http_client(request: Request) -> httpx.AsyncClient:
    """An HTTP client for the model servers, through the application's
    server_transport when one is set."""
    return servers.client(getattr(request.app.state, "server_transport", None))


# Using the models -------------------------------------------------------------

@router.get("/models")
async def models(token_hash: bytes = Depends(sessions.current), conn=Depends(db)) -> list[dict]:
    """The models the last checks found, on the household's connections and
    one's own, with whether each is one's own, what each can do and its
    window."""
    return await call(conn, "models", token_hash)


@router.get("/models/loaded")
async def loaded_models(request: Request, token_hash: bytes = Depends(sessions.current),
                        conn=Depends(db)) -> dict:
    """The ids of the models one may use whose servers say they have them
    loaded, as "loaded", asking each connection's server once, all at once, as
    servers.loaded does; a connection whose key cannot be read, or whose
    server says nothing, marks none of its models."""
    config = request.app.state.config
    by_connection: dict[int, list[dict]] = {}
    for model in await call(conn, "models", token_hash):
        by_connection.setdefault(model["connection_id"], []).append(model)
    asked = []
    for listed in by_connection.values():
        try:
            access = (await call(conn, "model_access", token_hash, listed[0]["model_id"]))[0]
            api_key = keys.decrypt(config.encryption_key, access["api_key"]) if access["api_key"] else None
        except (Refused, keys.UndecryptableKey):
            continue
        asked.append((listed, access, api_key))
    async with http_client(request) as http:
        found = await asyncio.gather(*(servers.loaded(http, access["base_url"], access["protocol"], api_key)
                                       for _, access, api_key in asked))
    return {"loaded": sorted(model["model_id"] for (listed, _, _), names in zip(asked, found)
                             for model in listed if names and model["name"] in names)}


# Managing connections ---------------------------------------------------------

class NewConnection(BaseModel):
    name: str
    base_url: str
    protocol: str | None = None
    api_key: str | None = None
    connect_timeout: int = servers.CONNECT_TIMEOUT
    answer_timeout: int = servers.ANSWER_TIMEOUT
    requests_at_a_time: int | None = None


class ConnectionChange(BaseModel):
    name: str
    base_url: str
    protocol: str | None = None
    connect_timeout: int
    answer_timeout: int
    requests_at_a_time: int | None


class TryConnection(BaseModel):
    base_url: str
    protocol: str | None = None
    api_key: str | None = None
    connection_id: int | None = None
    connect_timeout: int = servers.CONNECT_TIMEOUT
    answer_timeout: int = servers.ANSWER_TIMEOUT


class KeyChange(BaseModel):
    api_key: str | None = None


class ModelSettings(BaseModel):
    chat: bool | None = None
    images: bool | None = None
    speech: bool | None = None
    context: int | None = None


class ModelEnabled(BaseModel):
    enabled: bool


# The household's connections, and one's own --------------------------------

@router.get("/admin/connections")
async def admin_connections(token_hash: bytes = Depends(sessions.current), conn=Depends(db)) -> list[dict]:
    """The household's connections, with whether each has a key and its last
    check."""
    return await call(conn, "admin_connections", token_hash)


@router.get("/own/connections")
async def own_connections(token_hash: bytes = Depends(sessions.current), conn=Depends(db)) -> list[dict]:
    """One's own connections, with whether each has a key and its last check."""
    return await call(conn, "own_connections", token_hash)


def timeouts() -> dict:
    """A new connection's timeouts, in seconds, when none are given."""
    return {"connect_timeout": servers.CONNECT_TIMEOUT, "answer_timeout": servers.ANSWER_TIMEOUT}


@router.get("/admin/connections/defaults")
async def admin_connection_defaults(token_hash: bytes = Depends(sessions.current), conn=Depends(db)) -> dict:
    """A new connection's timeouts, in seconds, when the admin gives none."""
    await call(conn, "admin_confirm", token_hash)
    return timeouts()


@router.get("/own/connections/defaults")
async def own_connection_defaults(token_hash: bytes = Depends(sessions.current), conn=Depends(db)) -> dict:
    """A new connection's timeouts, in seconds, when none are given, and
    whether one may add one's own: "open"."""
    open_ = (await call(conn, "own_servers_open", token_hash))[0]["own_servers_open"]
    return {**timeouts(), "open": open_}


async def created(function: str, body: NewConnection, request: Request, token_hash: bytes, conn) -> dict:
    """Adds a connection by the database function FUNCTION, its key
    encrypted, with its fingerprint. A protocol of null is detected at its
    check; timeouts not given are the defaults, and requests at a time not
    given, as many as come."""
    key, fingerprint = stored_key(request.app.state.config, body.api_key)
    connection_id = (await call(conn, function, token_hash, body.name, body.base_url, body.protocol, key, fingerprint,
                                body.connect_timeout, body.answer_timeout,
                                body.requests_at_a_time))[0][function]
    return {"connection_id": connection_id}


@router.post("/admin/connections")
async def admin_create_connection(body: NewConnection, request: Request,
                                  token_hash: bytes = Depends(sessions.current), conn=Depends(db)) -> dict:
    """Adds a household connection, as created() does."""
    return await created("admin_create_connection", body, request, token_hash, conn)


@router.post("/own/connections")
async def own_create_connection(body: NewConnection, request: Request,
                                token_hash: bytes = Depends(sessions.current), conn=Depends(db)) -> dict:
    """Adds a connection of one's own, as created() does."""
    return await created("own_create_connection", body, request, token_hash, conn)


async def tried(confirm: str, body: TryConnection, request: Request, token_hash: bytes, conn) -> dict:
    """Checks a connection's values before they are saved, and records
    nothing, once the database function CONFIRM lets it: what the editor
    holds, with the key typed in it, or, when none is typed and the connection
    is saved, its saved key."""
    config = request.app.state.config
    await call(conn, confirm, token_hash)
    for name in ("connect_timeout", "answer_timeout"):
        if getattr(body, name) <= 0:
            raise Refused(f"{name}_invalid")
    api_key = (body.api_key or "").strip() or None
    if api_key is None and body.connection_id is not None:
        saved = (await call(conn, "connection_access", token_hash, body.connection_id))[0]["api_key"]
        if saved is not None:
            try:
                api_key = keys.decrypt(config.encryption_key, saved)
            except keys.UndecryptableKey:
                return {"detected": None, "error": "key_undecryptable", "models": None}
    async with http_client(request) as http:
        result = await servers.check(http, body.base_url, body.protocol, api_key,
                                     body.connect_timeout, body.answer_timeout)
    return {"detected": result.detected, "error": result.error, "models": result.models}


@router.post("/admin/connections/try")
async def admin_try_connection(body: TryConnection, request: Request,
                               token_hash: bytes = Depends(sessions.current), conn=Depends(db)) -> dict:
    """Checks a household connection's values, as tried() does, for an admin."""
    return await tried("admin_confirm", body, request, token_hash, conn)


@router.post("/own/connections/try")
async def own_try_connection(body: TryConnection, request: Request,
                             token_hash: bytes = Depends(sessions.current), conn=Depends(db)) -> dict:
    """Checks the values of a connection of one's own, as tried() does, while
    one may add them."""
    return await tried("own_confirm", body, request, token_hash, conn)


async def checked_all(listing: str, request: Request, token_hash: bytes, conn) -> list[dict]:
    """Checks every connection the database function LISTING lists, at once,
    and records the results; returns the connections as they then are. A
    connection removed meanwhile is skipped."""
    rows = await call(conn, listing, token_hash)
    accesses = [(await call(conn, "connection_access", token_hash, row["connection_id"]))[0] for row in rows]
    async with http_client(request) as http:
        results = await asyncio.gather(*(check_connection(request.app.state.config, http, access)
                                         for access in accesses))
    for row, result in zip(rows, results):
        try:
            await call(conn, "record_check", token_hash, row["connection_id"], *recorded(result))
        except Refused as e:
            if e.key != "no_such_connection":
                raise
    return await call(conn, listing, token_hash)


@router.post("/admin/connections/check-all")
async def admin_check_all(request: Request, token_hash: bytes = Depends(sessions.current),
                          conn=Depends(db)) -> list[dict]:
    """Checks every household connection, as checked_all() does."""
    return await checked_all("admin_connections", request, token_hash, conn)


@router.post("/own/connections/check-all")
async def own_check_all(request: Request, token_hash: bytes = Depends(sessions.current),
                        conn=Depends(db)) -> list[dict]:
    """Checks every connection of one's own, as checked_all() does."""
    return await checked_all("own_connections", request, token_hash, conn)


@router.get("/admin/member-connections")
async def admin_member_connections(token_hash: bytes = Depends(sessions.current), conn=Depends(db)) -> list[dict]:
    """Every account's own connections, with the owner's username and the
    names of their models; never a key."""
    return await call(conn, "admin_member_connections", token_hash)


@router.delete("/admin/member-connections/{connection_id}")
async def admin_delete_member_connection(connection_id: int, token_hash: bytes = Depends(sessions.current),
                                         conn=Depends(db)) -> dict:
    """Removes an account's own connection and its models."""
    await call(conn, "admin_delete_member_connection", token_hash, connection_id)
    return {"deleted": connection_id}


# One connection or model, for whoever manages it ---------------------------------

@router.put("/connections/{connection_id}")
async def update_connection(connection_id: int, body: ConnectionChange,
                            token_hash: bytes = Depends(sessions.current), conn=Depends(db)) -> dict:
    """Changes a connection's name, base URL, protocol, timeouts and requests
    at a time."""
    await call(conn, "update_connection", token_hash, connection_id, body.name, body.base_url,
               body.protocol, body.connect_timeout, body.answer_timeout, body.requests_at_a_time)
    return {"connection_id": connection_id}


@router.put("/connections/{connection_id}/key")
async def set_connection_key(connection_id: int, body: KeyChange, request: Request,
                             token_hash: bytes = Depends(sessions.current), conn=Depends(db)) -> dict:
    """Replaces a connection's key; null or an empty key removes it."""
    key, fingerprint = stored_key(request.app.state.config, body.api_key)
    await call(conn, "set_connection_key", token_hash, connection_id, key, fingerprint)
    return {"connection_id": connection_id, "has_key": key is not None}


@router.delete("/connections/{connection_id}")
async def delete_connection(connection_id: int, token_hash: bytes = Depends(sessions.current),
                            conn=Depends(db)) -> dict:
    """Removes a connection and its models."""
    await call(conn, "delete_connection", token_hash, connection_id)
    return {"deleted": connection_id}


@router.get("/connections/{connection_id}/models")
async def connection_models(connection_id: int, token_hash: bytes = Depends(sessions.current),
                            conn=Depends(db)) -> list[dict]:
    """Every model a check of the connection has found, with what the server
    reported, what was set, and what a test found."""
    return await call(conn, "connection_models", token_hash, connection_id)


@router.put("/models/{model_id}")
async def set_model(model_id: int, body: ModelSettings, token_hash: bytes = Depends(sessions.current),
                    conn=Depends(db)) -> dict:
    """Sets what a model can do and its window; null follows the server."""
    await call(conn, "set_model", token_hash, model_id, body.chat, body.images, body.speech, body.context)
    return {"model_id": model_id, **body.model_dump()}


@router.put("/models/{model_id}/enabled")
async def set_model_enabled(model_id: int, body: ModelEnabled, token_hash: bytes = Depends(sessions.current),
                            conn=Depends(db)) -> dict:
    """Enables a model, or disables it: a disabled model is in no one's list,
    and nothing is sent to it."""
    await call(conn, "set_model_enabled", token_hash, model_id, body.enabled)
    return {"model_id": model_id, "enabled": body.enabled}


@router.delete("/models/{model_id}")
async def delete_model(model_id: int, token_hash: bytes = Depends(sessions.current), conn=Depends(db)) -> dict:
    """Removes a model; a later check that finds it adds it again, as new."""
    await call(conn, "delete_model", token_hash, model_id)
    return {"model_id": model_id}


@router.post("/connections/{connection_id}/check")
async def check(connection_id: int, request: Request, token_hash: bytes = Depends(sessions.current),
                conn=Depends(db)) -> dict:
    """Checks a connection now and records the result; returns the connection
    and its models as they then are."""
    access = (await call(conn, "connection_access", token_hash, connection_id))[0]
    async with http_client(request) as http:
        result = await check_connection(request.app.state.config, http, access)
    await call(conn, "record_check", token_hash, connection_id, *recorded(result))
    return {"connection": (await call(conn, "managed_connection", token_hash, connection_id))[0],
            "models": await call(conn, "connection_models", token_hash, connection_id)}
