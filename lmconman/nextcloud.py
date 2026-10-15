"""Signing in through Nextcloud, with OAuth 2.0's authorization code grant.

/auth/nextcloud sends the browser to Nextcloud's authorize address, keeping a
random state, and whether the person signs in or connects the account signed
in, in a signed cookie. Nextcloud sends the browser back to
/auth/nextcloud/callback, which checks the state, exchanges the code for a
token, asks Nextcloud's profile address once who the token's user is, and drops
the token. Who Nextcloud verified then goes to the page at #/nextcloud in a
second signed cookie, and the page signs that person in, signs them up with a
username, or connects the account signed in, through the API below. A failure
on the way back sends the browser to #/nextcloud?failed= and the failure's key.
"""

import logging
import secrets

import httpx
from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel

from lmconman import sessions, signed
from lmconman.accounts import account, db, start_session
from lmconman.config import Config
from lmconman.db import Refused, call

log = logging.getLogger(__name__)

pages = APIRouter()
router = APIRouter(prefix="/api")

PROVIDER = "nextcloud"
# Seconds each cookie lasts: the trip to Nextcloud and back, and then choosing
# a username.
STATE_AGE = 600
VERIFIED_AGE = 600
# Seconds each request to Nextcloud may take.
TIMEOUT = 15.0


class NextcloudFailed(Exception):
    """Nextcloud could not be reached, refused the code or the token, or
    answered in a form this module does not read."""


def state_cookie(config: Config) -> str:
    return f"{config.auth.cookie_name}_nextcloud_state"


def verified_cookie(config: Config) -> str:
    return f"{config.auth.cookie_name}_nextcloud"


def set_cookie(response: Response, config: Config, name: str, value: str, max_age: int) -> None:
    """Sends VALUE in the cookie NAME for MAX_AGE seconds: hidden from the
    page's scripts, over HTTPS when the configuration says so, and sent with
    a navigation to this site from another."""
    response.set_cookie(name, value, max_age=max_age, path="/", httponly=True,
                        secure=config.auth.cookie_secure, samesite="lax")


def clear_cookie(response: Response, config: Config, name: str) -> None:
    response.delete_cookie(name, path="/", httponly=True, secure=config.auth.cookie_secure, samesite="lax")


def to_page(config: Config, failed: str | None = None) -> RedirectResponse:
    """Sends the browser to #/nextcloud, with FAILED's key when given, and
    forgets the state cookie."""
    response = RedirectResponse("/#/nextcloud" + (f"?failed={failed}" if failed else ""), status_code=302)
    clear_cookie(response, config, state_cookie(config))
    return response


async def who(request: Request, code: str) -> str:
    """The id of the Nextcloud user CODE was given for: CODE exchanged for a
    token at the token address, and the token used once, at the profile
    address. Raises NextcloudFailed."""
    nextcloud = request.app.state.config.nextcloud
    transport = getattr(request.app.state, "server_transport", None)
    try:
        async with httpx.AsyncClient(transport=transport, timeout=TIMEOUT, follow_redirects=False) as http:
            token = await http.post(nextcloud.token_url, data={
                "grant_type": "authorization_code", "code": code, "redirect_uri": nextcloud.redirect_uri,
                "client_id": nextcloud.client_id, "client_secret": nextcloud.client_secret,
            })
            if token.status_code != 200:
                raise NextcloudFailed(f"the token address answered {token.status_code}")
            access_token = token.json().get("access_token")
            if not isinstance(access_token, str) or not access_token:
                raise NextcloudFailed("the token address gave no access_token")
            profile = await http.get(nextcloud.profile_url, headers={
                "Authorization": f"Bearer {access_token}", "OCS-APIRequest": "true", "Accept": "application/json",
            })
        if profile.status_code != 200:
            raise NextcloudFailed(f"the profile address answered {profile.status_code}")
        subject = profile.json()["ocs"]["data"]["id"]
    except NextcloudFailed:
        raise
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError) as e:
        raise NextcloudFailed(f"{type(e).__name__}: {e}") from None
    if subject is None or str(subject).strip() == "":
        raise NextcloudFailed("the profile gave no user id")
    return str(subject)


# The trip to Nextcloud and back ------------------------------------------------

@pages.get("/auth/nextcloud")
async def start(request: Request, link: bool = False) -> RedirectResponse:
    """Sends the browser to Nextcloud to sign in, or, with LINK, to connect
    the account signed in."""
    config = request.app.state.config
    if config.nextcloud is None:
        return to_page(config, "nextcloud_login_off")
    state = secrets.token_urlsafe(24)
    url = httpx.URL(config.nextcloud.authorize_url, params={
        "client_id": config.nextcloud.client_id, "response_type": "code",
        "redirect_uri": config.nextcloud.redirect_uri, "state": state,
    })
    response = RedirectResponse(str(url), status_code=302)
    kept = signed.sign(config.auth.state_secret, "state", {"state": state, "intent": "link" if link else "sign-in"})
    set_cookie(response, config, state_cookie(config), kept, STATE_AGE)
    return response


@pages.get("/auth/nextcloud/callback")
async def callback(request: Request) -> RedirectResponse:
    """Where Nextcloud sends the browser back: checks the state, learns who
    signed in, and hands that to the page."""
    config = request.app.state.config
    if config.nextcloud is None:
        return to_page(config, "nextcloud_login_off")
    kept = signed.unsign(config.auth.state_secret, "state", request.cookies.get(state_cookie(config)), STATE_AGE)
    query = request.query_params
    if not isinstance(kept, dict) or not secrets.compare_digest(query.get("state", "").encode(),
                                                                str(kept.get("state", "")).encode()):
        return to_page(config, "nextcloud_state")
    if query.get("error") or not query.get("code"):
        return to_page(config, "nextcloud_denied")
    try:
        subject = await who(request, query["code"])
    except NextcloudFailed as e:
        log.warning("signing in through Nextcloud failed: %s", e)
        return to_page(config, "nextcloud_failed")
    response = to_page(config)
    handed = signed.sign(config.auth.state_secret, "verified", {"subject": subject, "intent": kept["intent"]})
    set_cookie(response, config, verified_cookie(config), handed, VERIFIED_AGE)
    return response


# What the page asks, with who Nextcloud verified --------------------------------

def verified(request: Request) -> dict:
    """Who Nextcloud verified for this browser, and what for, refusing while
    Nextcloud sign-in is off and when the cookie is missing or too old."""
    config = request.app.state.config
    if config.nextcloud is None:
        raise Refused("nextcloud_login_off")
    value = signed.unsign(config.auth.state_secret, "verified", request.cookies.get(verified_cookie(config)),
                          VERIFIED_AGE)
    if not isinstance(value, dict):
        raise Refused("nextcloud_expired")
    return value


class NextcloudSignUp(BaseModel):
    username: str


@router.get("/auth/nextcloud/verified")
async def show_verified(value: dict = Depends(verified)) -> dict:
    """Who Nextcloud verified: the user's id, and whether they sign in or
    connect the account signed in."""
    return {"subject": value["subject"], "intent": value["intent"]}


@router.post("/auth/nextcloud/sign-in")
async def sign_in(request: Request, response: Response, value: dict = Depends(verified),
                  conn=Depends(db)) -> dict:
    """Signs in the account the Nextcloud user is connected to."""
    config = request.app.state.config
    me = await start_session(conn, request, response, "sign_in_identity", PROVIDER, value["subject"], value["subject"])
    clear_cookie(response, config, verified_cookie(config))
    return me


@router.post("/auth/nextcloud/sign-up")
async def sign_up(body: NextcloudSignUp, request: Request, response: Response, value: dict = Depends(verified),
                  conn=Depends(db)) -> dict:
    """Creates an account for the Nextcloud user, with BODY's username and no
    password, the admin if it is the first, and signs it in."""
    config = request.app.state.config
    me = await start_session(conn, request, response, "sign_up_identity", PROVIDER, value["subject"],
                             value["subject"], body.username, None)
    clear_cookie(response, config, verified_cookie(config))
    return me


@router.post("/me/nextcloud")
async def connect_account(request: Request, response: Response, value: dict = Depends(verified),
                          token_hash: bytes = Depends(sessions.current), conn=Depends(db)) -> dict:
    """Connects one's own account to the Nextcloud user."""
    config = request.app.state.config
    await call(conn, "link_identity", token_hash, PROVIDER, value["subject"], value["subject"])
    clear_cookie(response, config, verified_cookie(config))
    return await account(conn, token_hash)


@router.delete("/me/nextcloud")
async def disconnect_account(token_hash: bytes = Depends(sessions.current), conn=Depends(db)) -> dict:
    """Disconnects one's own account from Nextcloud."""
    await call(conn, "unlink_identity", token_hash, PROVIDER)
    return await account(conn, token_hash)
