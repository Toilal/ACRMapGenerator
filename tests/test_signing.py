"""The author's key, its backup and a stage pack's signature (core/signing.py)."""

import base64
import json

import pytest

from acr_map_generator.core import signing

PACK = b'{"schema": "acrmg/pack"}'


@pytest.fixture
def key():
    assert signing.ensure_key()
    return signing.public_key()


def _changed(sig: bytes, **keys) -> bytes:
    return json.dumps({**json.loads(sig), **keys}).encode()


def test_the_key_is_made_once(key):
    assert not signing.ensure_key() and signing.public_key() == key
    assert len(base64.b64decode(key)) == 32 and len(signing.fingerprint(key)) == 19


def test_a_damaged_key_is_never_replaced(key):
    signing.key_path().write_text("x", encoding="utf-8")
    with pytest.raises(signing.SigningError):
        signing.ensure_key()
    assert signing.key_path().read_text(encoding="utf-8") == "x"


def test_a_signature_is_of_these_bytes_only(key):
    sig = signing.sign_pack(PACK)
    assert signing.check_pack(sig, PACK) == key
    with pytest.raises(signing.SigningError, match="changed"):
        signing.check_pack(sig, PACK + b" ")


def test_the_signature_is_plain_ed25519_over_the_purpose_and_the_bytes(key):
    """As docs/acrmgpack.md has it, checked without the module's own constants: another program must agree."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    d = json.loads(signing.sign_pack(PACK))
    assert set(d) == {"schema", "version", "algorithm", "public_key", "signature"}
    pub = Ed25519PublicKey.from_public_bytes(base64.b64decode(d["public_key"]))
    pub.verify(base64.b64decode(d["signature"]), b"acrmg-pack-v1\x0a" + PACK)


def test_a_signature_for_another_purpose_is_not_a_packs(key):
    k = signing._read(signing.key_path())
    for signed in (PACK, b"acrmg-hub-key-v1\n" + PACK):
        other = base64.b64encode(k.sign(signed)).decode()
        with pytest.raises(signing.SigningError):
            signing.check_pack(_changed(signing.sign_pack(PACK), signature=other), PACK)


@pytest.mark.parametrize(
    "change, says",
    [
        ({"version": 2}, "newer"),
        ({"version": True}, "newer"),
        ({"algorithm": "rsa"}, "newer"),
        ({"schema": "x"}, "damaged"),
        ({"public_key": "AAAA"}, "damaged"),
        ({"public_key": None}, "damaged"),
        ({"signature": "*" * 88}, "damaged"),
    ],
)
def test_a_wrong_signature_file_is_refused_with_the_reason(key, change, says):
    with pytest.raises(signing.SigningError, match=says):
        signing.check_pack(_changed(signing.sign_pack(PACK), **change), PACK)


@pytest.mark.parametrize("sig", [b"", b"\xff", b"[]", b"[" * 100_000, b" " * 70_000])
def test_what_is_no_signature_file_is_refused(sig):
    with pytest.raises(signing.SigningError):
        signing.check_pack(sig, PACK)


@pytest.mark.parametrize("password", ["", "비밀 word"])
def test_the_backup_gives_the_key_back(key, tmp_path, password):
    assert not signing.backed_up()
    f = signing.backup(tmp_path / "key.pem", password)
    assert signing.backed_up() and not signing.restore(f, password)
    signing.key_path().unlink()
    if password:
        for wrong in ("", "other"):
            with pytest.raises(signing.PasswordNeeded):
                signing.restore(f, wrong)
        assert not signing.has_key()
    assert signing.restore(f, password) and signing.public_key() == key and signing.backed_up()


def test_restoring_keeps_the_key_that_was_here(key, tmp_path):
    f = signing.backup(tmp_path / "key.pem")
    signing.key_path().unlink()
    signing.ensure_key()
    other = signing.public_key()
    assert not signing.backed_up()  # the backup is of the first one
    assert signing.restore(f) and signing.public_key() == key
    kept = [p for p in signing.key_path().parent.iterdir() if p != signing.key_path()]
    assert len(kept) == 1 and signing._public(signing._read(kept[0])) == base64.b64decode(other)


def test_a_key_of_another_kind_is_refused(tmp_path):
    from cryptography.hazmat.primitives import serialization as s
    from cryptography.hazmat.primitives.asymmetric import ec

    f = tmp_path / "ec.pem"
    f.write_bytes(
        ec.generate_private_key(ec.SECP256R1()).private_bytes(s.Encoding.PEM, s.PrivateFormat.PKCS8, s.NoEncryption())
    )
    with pytest.raises(signing.SigningError):
        signing.restore(f)
    assert not signing.has_key()
