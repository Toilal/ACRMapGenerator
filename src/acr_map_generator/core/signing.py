"""The author's key and the signature every stage pack has (docs/acrmgpack.md, "Signature").

The key is Ed25519, one for all the packs made on this PC, in the app data folder (keys/author.pem). It is made at the
first export and goes nowhere but into the backup its owner saves. A signature shows that two packs are by the same key:
whoever has the key can sign as its owner, and without it no pack of theirs can be updated under it."""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
from datetime import UTC, datetime
from pathlib import Path

from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from . import paths

SCHEMA, VERSION, ALGORITHM = "acrmg/signature", 1, "ed25519"
PACK = b"acrmg-pack-v1\n"  # before what is signed: a signature made for something else never counts as a pack's
SIG_MAX = 64 * 1024  # bytes of a pack.sig


class SigningError(ValueError):
    pass


class PasswordNeeded(SigningError):
    """The key file has a password, and none or a wrong one was given."""


# --- the key ---


def key_path() -> Path:
    return paths.app_data_dir() / "keys" / "author.pem"


def has_key() -> bool:
    return key_path().is_file()


def _read(path: Path, password: str = "") -> Ed25519PrivateKey:
    try:
        data = path.read_bytes()
    except OSError as e:
        raise SigningError(f"{path} cannot be read: {e}") from None
    try:
        key = serialization.load_pem_private_key(data, password.encode("utf-8") if password else None)
    except TypeError:  # it has a password and none was given, or the other way round
        if password:
            return _read(path)
        raise PasswordNeeded(f"{path.name} has a password") from None
    except (ValueError, UnsupportedAlgorithm):
        if password:
            raise PasswordNeeded(f"{path.name}: the password is wrong, or the file is damaged") from None
        raise SigningError(f"{path} is not a key file") from None
    if not isinstance(key, Ed25519PrivateKey):
        raise SigningError(f"{path} is not a key of this app")
    return key


def _pem(key: Ed25519PrivateKey, password: str = "") -> bytes:
    how = serialization.BestAvailableEncryption(password.encode("utf-8")) if password else serialization.NoEncryption()
    return key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, how)


def _write_new(path: Path, data: bytes) -> None:
    """A key file written whole to the disk, for its owner only (Windows: the app data folder's own rights). Never over
    one that is there: FileExistsError."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())


def ensure_key() -> bool:
    """Make the author's key when there is none; True when it was made now. One that is there but cannot be read is an
    error, never replaced."""
    if has_key():
        _read(key_path())
        return False
    try:
        _write_new(key_path(), _pem(Ed25519PrivateKey.generate()))
    except FileExistsError:  # another window of the app was quicker
        return False
    return True


def _public(key: Ed25519PrivateKey | Ed25519PublicKey) -> bytes:
    pub = key.public_key() if isinstance(key, Ed25519PrivateKey) else key
    return pub.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)


def public_key() -> str:
    """The author's public key, base64, as in pack.sig."""
    return base64.b64encode(_public(_read(key_path()))).decode("ascii")


def fingerprint(public: str) -> str:
    """A public key short enough to compare by eye: "3f2a 91c0 7be4 d118", the start of its SHA-256."""
    h = hashlib.sha256(base64.b64decode(public)).hexdigest()[:16]
    return " ".join(h[i : i + 4] for i in range(0, 16, 4))


# --- its backup ---


def backup(dst: Path, password: str = "") -> Path:
    """The key into a file its owner keeps, with a password when one is given; the app then knows it is backed up."""
    dst = Path(dst)
    key = _read(key_path())
    tmp = dst.with_name(dst.name + ".part")
    tmp.unlink(missing_ok=True)
    _write_new(tmp, _pem(key, password))
    if _public(_read(tmp, password)) != _public(key):
        tmp.unlink()
        raise SigningError(f"{dst} was not written properly: save the backup somewhere else")
    tmp.replace(dst)
    s = paths.load_settings()
    s["key_backup"] = public_key()
    paths.save_settings(s)
    return dst


def backed_up() -> bool:
    """Whether a backup of this very key was saved."""
    return has_key() and paths.load_settings().get("key_backup") == public_key()


def restore(src: Path, password: str = "") -> bool:
    """The key of a backup file as this PC's; False when it is this PC's already. Another one that was here is kept
    beside it (author-<date>.pem), never lost. PasswordNeeded: ask for the password, then again."""
    key = _read(Path(src), password)
    here = key_path()
    if has_key():
        try:
            if _public(_read(here)) == _public(key):
                return False
        except SigningError:
            pass  # damaged: that is what the backup is for
        here.rename(here.with_name(f"author-{datetime.now(UTC):%Y%m%d-%H%M%S-%f}.pem"))
    _write_new(here, _pem(key))
    s = paths.load_settings()
    s["key_backup"] = public_key()
    paths.save_settings(s)
    return True


# --- a pack's signature ---


def sign_pack(pack_json: bytes) -> bytes:
    """The pack.sig of these exact bytes of pack.json, by the author's key."""
    key = _read(key_path())
    doc = {
        "schema": SCHEMA,
        "version": VERSION,
        "algorithm": ALGORITHM,
        "public_key": base64.b64encode(_public(key)).decode("ascii"),
        "signature": base64.b64encode(key.sign(PACK + pack_json)).decode("ascii"),
    }
    return (json.dumps(doc, indent=1) + "\n").encode("ascii")


def _bytes(doc: dict, name: str, size: int) -> bytes:
    text = doc.get(name)
    try:
        raw = base64.b64decode(text, validate=True) if isinstance(text, str) else b""
    except (binascii.Error, ValueError):
        raw = b""
    if len(raw) != size or base64.b64encode(raw).decode("ascii") != text:
        raise SigningError(f"the pack's signature is damaged ({name})")
    return raw


def check_pack(pack_sig: bytes, pack_json: bytes) -> str:
    """The public key that signed this pack.json. SigningError, with a reason for a player, when it is not signed right."""
    if len(pack_sig) > SIG_MAX:
        raise SigningError("the pack's signature is damaged (too long)")
    try:
        doc = json.loads(pack_sig.decode("utf-8"))
    except (ValueError, RecursionError):
        doc = None
    if not isinstance(doc, dict) or doc.get("schema") != SCHEMA:
        raise SigningError("the pack's signature is damaged")
    if type(doc.get("version")) is not int or doc["version"] != VERSION or doc.get("algorithm") != ALGORITHM:
        raise SigningError("the pack is signed in a way this version does not know: made with a newer app")
    public, signature = _bytes(doc, "public_key", 32), _bytes(doc, "signature", 64)
    try:
        Ed25519PublicKey.from_public_bytes(public).verify(signature, PACK + pack_json)
    except (InvalidSignature, ValueError):
        raise SigningError("the pack was changed after its author signed it") from None
    return doc["public_key"]
