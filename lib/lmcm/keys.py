"""The connections' keys, encrypted with connections.encryption_key: AES-256-GCM
from the cryptography library, with the AES key derived from the configured
text by HKDF-SHA256. The database keeps what encrypt returns, and a key's
fingerprint, by which it finds a key stored twice without opening either.

A stored key is one version byte, a 12-byte nonce, and the ciphertext with its
16-byte tag. A fingerprint is the HMAC-SHA256 of the key under another key
HKDF-SHA256 derives from the configured text.
"""

import hashlib
import hmac
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

VERSION = b"\x01"
# Part of every stored key's encryption, in the project's former name; changed,
# it leaves every key already stored unreadable.
PURPOSE = b"aiconman connection key"
# What a fingerprint's key is derived for; changed, it gives every key a
# fingerprint unlike the one stored.
FINGERPRINT = b"lmconman connection key fingerprint"
NONCE = 12
TAG = 16


class UndecryptableKey(Exception):
    """A stored key that the configured secret does not open: the secret has
    changed since the key was saved, or the stored bytes are damaged."""


def _cipher(secret: str) -> AESGCM:
    """AES-256-GCM keyed by SECRET, through HKDF-SHA256."""
    key = HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=PURPOSE).derive(secret.encode())
    return AESGCM(key)


def encrypt(secret: str, key: str) -> bytes:
    """KEY, a server's API key, encrypted with SECRET under a new random
    nonce."""
    nonce = os.urandom(NONCE)
    return VERSION + nonce + _cipher(secret).encrypt(nonce, key.encode(), PURPOSE)


def fingerprint(secret: str, key: str) -> bytes:
    """The fingerprint of KEY, a server's API key, under SECRET: the same for
    the same key and secret, 32 bytes."""
    derived = HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=FINGERPRINT).derive(secret.encode())
    return hmac.new(derived, key.encode(), hashlib.sha256).digest()


def decrypt(secret: str, stored: bytes) -> str:
    """The API key STORED holds, raising UndecryptableKey when SECRET does not
    open it."""
    stored = bytes(stored)
    if stored[:1] != VERSION or len(stored) < 1 + NONCE + TAG:
        raise UndecryptableKey("not a stored key of this version")
    try:
        return _cipher(secret).decrypt(stored[1:1 + NONCE], stored[1 + NONCE:], PURPOSE).decode()
    except InvalidTag as e:
        raise UndecryptableKey("the configured secret does not open this key") from e
