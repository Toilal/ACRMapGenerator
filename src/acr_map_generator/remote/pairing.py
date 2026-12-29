"""Pairing: the PC with the game shows a key, typed once in the app that draws. Each side proves to the other that it
knows the key, for the certificate it sees on this connection, without sending the key: a machine in between has another
certificate, and its proofs do not match. The key is random and long enough (80 bits) not to be found from a proof."""

from __future__ import annotations

import hashlib
import hmac
import secrets

ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # without I, O, 0 and 1, read one for the other
LENGTH = 16
REMOTE, APP = "remote", "app"  # whose proof it is


def new_key() -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(LENGTH))


def shown(key: str) -> str:
    return "-".join(key[i : i + 4] for i in range(0, len(key), 4))


def typed(text: str) -> str:
    """The key as typed, spaces and dashes or not, in small letters or not; ValueError when it cannot be one."""
    key = "".join(c for c in str(text).upper() if c.isalnum())
    if len(key) != LENGTH or any(c not in ALPHABET for c in key):
        raise ValueError(f"the key has {LENGTH} letters and digits, as the other PC shows it")
    return key


def proof(key: str, who: str, fingerprint: str, app_nonce: str, remote_nonce: str) -> str:
    text = "|".join(("acrmg-pair-1", who, fingerprint, app_nonce, remote_nonce))
    return hmac.new(key.encode(), text.encode(), hashlib.sha256).hexdigest()


def same(a, b: str) -> bool:
    return isinstance(a, str) and hmac.compare_digest(a.encode(), b.encode())
