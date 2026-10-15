"""Values signed with a secret, for the short-lived cookies of signing in
through Nextcloud. A signed value is the value and the time it was signed, as
JSON in URL-safe base64, a dot, and an HMAC-SHA256 of that text and the value's
purpose; a value signed for one purpose is refused for another. Whoever holds
a signed value can read it, and cannot change it.
"""

import base64
import hashlib
import hmac
import json
import time

# Seconds a signed value's time may be ahead of the clock that checks it.
CLOCK_SLACK = 60


def _encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _mac(secret: str, purpose: str, payload: str) -> str:
    return _encode(hmac.new(secret.encode(), f"{purpose}.{payload}".encode(), hashlib.sha256).digest())


def sign(secret: str, purpose: str, value) -> str:
    """VALUE, anything JSON holds, signed with SECRET for PURPOSE, at the time
    now."""
    data = json.dumps({"v": value, "t": int(time.time())}, separators=(",", ":"))
    payload = _encode(data.encode())
    return f"{payload}.{_mac(secret, purpose, payload)}"


def unsign(secret: str, purpose: str, signed: str | None, max_age: int):
    """The value in SIGNED, when SECRET signed it for PURPOSE at most MAX_AGE
    seconds ago; None for anything else, a missing value included."""
    if not signed or signed.count(".") != 1:
        return None
    payload, mac = signed.split(".")
    if not hmac.compare_digest(mac.encode(), _mac(secret, purpose, payload).encode()):
        return None
    try:
        data = json.loads(_decode(payload))
    except ValueError:
        return None
    if not isinstance(data, dict) or not isinstance(data.get("t"), int) or "v" not in data:
        return None
    if not -CLOCK_SLACK <= time.time() - data["t"] <= max_age:
        return None
    return data["v"]
