"""Loopback HTTPS fixture reproducing the dashboard contract, no NAS needed."""

import datetime
import json
import ssl
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

from revival_manager import resident
from revival_manager.core import Journal
from revival_manager.device import inventory
from revival_manager.service import perform


def certificate(folder):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "revival.invalid")])
    now = datetime.datetime.now(datetime.UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(minutes=1))
        .not_valid_after(now + datetime.timedelta(hours=1))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(
            x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False
        )
        .sign(key, hashes.SHA256())
    )
    folder.mkdir()
    pem = folder / "test.pem"
    pem.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    private = folder / "test.key"
    private.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    return pem, private


@pytest.fixture
def local(tmp_path, monkeypatch):
    address = "192.168.10.11"
    journal = Journal(tmp_path / "journal")
    journal.put("device", inventory("TS-419P+", address, "Revival", "1.90"))
    server_cert, private = certificate(tmp_path / "local")
    file = tmp_path / "test.swu"
    file.write_bytes(b"fixture")
    options = {
        "action": "inspect",
        "consent": True,
        "offline": False,
        "address": address,
        "user": "owner",
        "password": "test-password",
        "file": str(file),
        "certificate": str(server_cert),
    }
    log = []
    cookie = resident.SESSION + "=" + "d" * 64
    app = {
        "id": "amule",
        "name": "aMule",
        "abi": "arm",
        "version": "2.0",
        "current_version": None,
    }
    upload = "a" * 32

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            assert self.path == resident.SYSTEM
            self.reply(
                {
                    "capable": True,
                    "phase": "empty",
                    "available_kib": 18000,
                    "limit": 80000,
                }
            )

        def reply(self, data, auth=False):
            self.send_response(200)
            if auth:
                self.send_header(
                    "Set-Cookie", cookie + "; Path=/; Secure; HttpOnly; SameSite=Strict"
                )
            self.end_headers()
            self.wfile.write(json.dumps(data).encode())

        def do_POST(self):
            action = self.path.split("=")[-1]
            log.append(action)
            data = self.rfile.read(int(self.headers["Content-Length"]))
            assert self.headers["X-Revival-Admin"] == "1"
            assert self.headers["Origin"] == f"https://{address}:{resident.PORT}"
            if action == "login":
                assert json.loads(data) == {
                    "username": "owner",
                    "password": "test-password",
                }
                return self.reply(
                    {"username": "owner", "authenticated": True, "administrator": True},
                    True,
                )
            assert self.headers["Cookie"] == cookie
            if action == "logout":
                return self.reply({"authenticated": False})
            if action in ("install", "inspect"):
                assert data == b"fixture"
                return self.reply({"app": dict(app, installed=action == "install")})
            if action == "begin":
                return self.reply({"phase": "uploading", "chunk": 3, "token": upload})
            if action == "chunk":
                offset = int(self.headers["X-Revival-Update"].split(":")[1])
                assert data == b"fixture"[offset : offset + 3]
                return self.reply({"bytes": offset + len(data), "token": upload})
            assert action == "verify" and json.loads(data) == {"token": upload}
            self.reply({"phase": "verifying", "token": upload})

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(server_cert, private)
        server.socket = tls.wrap_socket(server.socket, server_side=True)
        monkeypatch.setattr(resident, "PORT", server.server_port)
        original = resident.HTTPSConnection

        def route(host, port, **kw):
            assert host == address
            return original("127.0.0.1", port, **kw)

        monkeypatch.setattr(resident, "HTTPSConnection", route)
        thread = threading.Thread(
            target=server.serve_forever, args=(0.01,), daemon=True
        )
        thread.start()
        try:
            yield journal, options, log
        finally:
            server.shutdown()
            thread.join(2)


def test_two_consents_and_no_saved_password(local):
    j, p, log = local
    review = perform(j, "resident", p)
    assert log == ["login", "inspect", "logout"]
    assert perform(j, "resident", dict(p, action="install", review=review))["installed"]
    assert log[-4:] == ["login", "inspect", "install", "logout"]
    for path in j.root.rglob("*"):
        if path.is_file():
            assert b"test-password" not in path.read_bytes()
            assert b"d" * 64 not in path.read_bytes()


def test_changed_package_and_wrong_certificate(local, tmp_path):
    j, p, log = local
    review = perform(j, "resident", p)
    Path(p["file"]).write_bytes(b"changed")
    with pytest.raises(ValueError, match="NAS_CHANGED"):
        perform(j, "resident", dict(p, action="install", review=review))
    assert "install" not in log
    log.clear()
    wrong, _ = certificate(tmp_path / "different")
    with pytest.raises(ValueError, match="NAS_CHANGED"):
        perform(
            j,
            "resident",
            dict(p, action="install", review=review, certificate=str(wrong)),
        )
    assert not log
    with pytest.raises(ValueError, match="NAS_CERTIFICATE"):
        perform(j, "resident", dict(p, certificate=str(wrong)))
    assert not log


def test_staging_never_arms_or_reboots(local):
    j, p, log = local
    assert perform(j, "resident", dict(p, action="status"))["phase"] == "empty"
    assert perform(j, "resident", dict(p, action="stage")) == {
        "phase": "verifying",
        "bytes": 7,
    }
    assert log[2:] == ["login", "begin", "chunk", "chunk", "chunk", "verify", "logout"]


@pytest.mark.parametrize(
    "changes",
    [
        {"offline": True},
        {"action": "arm"},
        {"consent": False},
        {"address": "192.168.10.12"},
    ],
)
def test_preflight(local, changes):
    j, p, log = local
    with pytest.raises(ValueError, match="NAS_"):
        perform(j, "resident", dict(p, **changes))
    assert not log
