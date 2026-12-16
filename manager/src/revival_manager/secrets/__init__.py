"""Portable, passphrase-protected device identities. No default key or recovery bypass."""

import base64
import json
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

MAGIC = b"RevivalVault\x01"
FILES = (
    "host-key",
    "administrator.pub",
    "release.key",
    "release.pub",
    "swupdate.key",
    "swupdate.pub",
)


def _cipher(password: str, salt: bytes) -> AESGCM:
    if len(password) < 12:
        raise ValueError("VAULT_PASSPHRASE_TOO_SHORT")
    key = Scrypt(salt=salt, length=32, n=2**16, r=8, p=1).derive(password.encode())
    return AESGCM(key)


def _read(path: Path, limit: int) -> bytes:
    if path.is_symlink() or not path.is_file() or not 0 < path.stat().st_size <= limit:
        raise ValueError("VAULT_INPUT_INVALID")
    return path.read_bytes()


def _validate(files: dict[str, bytes]):
    if set(files) != set(FILES):
        raise ValueError("VAULT_FIELDS_INVALID")
    for role, expected in (
        ("release", ed25519.Ed25519PrivateKey),
        ("swupdate", rsa.RSAPrivateKey),
    ):
        private = serialization.load_pem_private_key(files[role + ".key"], None)
        public = serialization.load_pem_public_key(files[role + ".pub"])
        if not isinstance(private, expected) or private.public_key() != public:
            raise ValueError("VAULT_KEY_MISMATCH")
        if role == "swupdate" and private.key_size < 2048:
            raise ValueError("VAULT_RSA_TOO_SMALL")
    if not isinstance(
        serialization.load_ssh_public_key(files["administrator.pub"]),
        ed25519.Ed25519PublicKey,
    ):
        raise TypeError("VAULT_ADMIN_INVALID")


def import_identity(source: Path, vault: Path, device: str, password: str):
    """Import the six files from the kit walkthrough. Never replace an existing vault."""
    if not device.strip():
        raise ValueError("VAULT_DEVICE_REQUIRED")
    files = {name: _read(source / name, 65536) for name in FILES}
    _validate(files)
    body = json.dumps(
        {k: base64.b64encode(v).decode() for k, v in files.items()}
    ).encode()
    salt, nonce = os.urandom(16), os.urandom(12)
    encrypted = _cipher(password, salt).encrypt(nonce, body, MAGIC + device.encode())
    with tempfile.TemporaryDirectory(dir=vault.parent) as temp:
        path = Path(temp) / "backup"
        with path.open("xb") as f:
            path.chmod(0o600)
            f.write(MAGIC + salt + nonce + encrypted)
            f.flush()
            os.fsync(f.fileno())
        os.link(path, vault)


@contextmanager
def unlock(vault: Path, device: str, password: str, workspace: Path):
    """Only materialize inside a transient private Linux directory."""
    if os.name != "posix" or os.geteuid() == 0:
        raise ValueError("VAULT_PRIVATE_LINUX_REQUIRED")
    blob = _read(vault, 1 << 20)
    if not blob.startswith(MAGIC) or len(blob) < len(MAGIC) + 44:
        raise ValueError("VAULT_INVALID")
    data = blob[len(MAGIC) :]
    try:
        body = _cipher(password, data[:16]).decrypt(
            data[16:28], data[28:], MAGIC + device.encode()
        )
    except InvalidTag:
        raise ValueError("VAULT_UNLOCK_FAILED") from None
    files = {k: base64.b64decode(v, validate=True) for k, v in json.loads(body).items()}
    _validate(files)
    with tempfile.TemporaryDirectory(dir=workspace) as temp:
        for name, value in files.items():
            with os.fdopen(
                os.open(Path(temp) / name, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600),
                "wb",
            ) as f:
                f.write(value)
        yield Path(temp)
