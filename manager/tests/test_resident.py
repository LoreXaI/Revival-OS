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
def nas():
    return {
        "app": {
            "id": "amule",
            "profile": "amule-headless-v1",
            "name": "aMule",
            "abi": "arm",
            "version": "2.0",
            "current_version": None,
        },
        "telemetry": {
            "runtime": "native",
            "uptime_seconds": 500,
            "storage_maintenance": {
                "schema": 1,
                "status": "running",
                "job": "raid-check",
                "jobs": [
                    {
                        "job": "raid-check",
                        "state": "running",
                        "overdue": True,
                        "progress": {"completed": 42, "total": 100},
                        "last_verified": {"result": "mismatch", "time": 1000},
                    },
                    {
                        "job": "smart-long",
                        "state": "retry_wait",
                        "reason": "retry_daily",
                        "next_retry": 1797400000,
                    },
                ],
            },
            "storage_workload": {
                "schema": 1,
                "uptime_s": 170,
                "signal": "maintenance",
                "md_action": "check",
                "md_speed_kib_s": 8192,
            },
            "private": "do-not-export",
        },
    }


@pytest.fixture
def local(tmp_path, monkeypatch, nas):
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
    app = nas["app"]
    upload = "a" * 32

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            assert self.headers["Cookie"] == cookie
            if self.path in (resident.TELEMETRY, resident.WORKLOAD):
                log.append(self.path)
                if self.path == resident.WORKLOAD and "reject" in nas:
                    self.send_error(nas["reject"])
                    return
                return self.reply(nas["telemetry"])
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
    assert "declared_work" not in review["app"]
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


@pytest.mark.parametrize("identity", ["media", "new-fixture"])
def test_review_declared_work_again_before_install(local, nas, identity):
    journal, params, log = local
    work = {"default": "ordinary", "workloads": {"scanner": "background"}}
    nas["app"].update(id=identity, profile="readymedia-v1", declared_work=work)
    review = perform(journal, "resident", params)
    assert review["app"]["declared_work"] == work
    install = dict(params, action="install", review=json.loads(json.dumps(review)))
    nas["app"]["declared_work"] = {"default": "background", "workloads": {}}
    with pytest.raises(ValueError, match="NAS_CHANGED"):
        perform(journal, "resident", install)
    assert "install" not in log and log[-1] == "logout"
    nas["app"]["declared_work"] = work
    assert perform(journal, "resident", install)["installed"]


@pytest.mark.parametrize("profile", [None, "../private", "invalid\n", "a" * 33])
def test_invalid_profile_stops_review(local, nas, profile):
    journal, params, log = local
    work = {"default": "ordinary", "workloads": {}}
    nas["app"].update(profile=profile, declared_work=work)
    with pytest.raises(ValueError, match="NAS_PROTOCOL"):
        perform(journal, "resident", params)
    assert log == ["login", "inspect", "logout"]


def test_new_profile_and_tasks_use_the_existing_review(local, nas):
    journal, params, log = local
    work = {
        "default": "ordinary",
        "workloads": {"preview": "ordinary", "index": "background"},
    }
    nas["app"].update(id="new-service", profile="new-profile-v1", declared_work=work)
    review = perform(journal, "resident", params)
    assert review["app"]["declared_work"] == work
    assert review["app"]["profile"] == "new-profile-v1"
    assert log == ["login", "inspect", "logout"]
    nas["app"]["declared_work"]["workloads"]["index"] = "ordinary"
    with pytest.raises(ValueError, match="NAS_CHANGED"):
        perform(journal, "resident", dict(params, action="install", review=review))
    assert "install" not in log and log[-1] == "logout"


def test_invalid_work_identity_stops_review(local, nas):
    journal, params, log = local
    nas["app"].update(
        id="bad/id", declared_work={"default": "ordinary", "workloads": {}}
    )
    with pytest.raises(ValueError, match="NAS_PROTOCOL"):
        perform(journal, "resident", params)
    assert log == ["login", "inspect", "logout"]


def test_review_binds_profile_even_when_class_is_unchanged(local, nas):
    journal, params, log = local
    nas["app"].update(declared_work={"default": "background", "workloads": {}})
    review = perform(journal, "resident", params)
    nas["app"]["profile"] = "readymedia-v1"
    with pytest.raises(ValueError, match="NAS_CHANGED"):
        perform(journal, "resident", dict(params, action="install", review=review))
    assert "install" not in log and log[-1] == "logout"


@pytest.mark.parametrize(
    "data",
    [
        None,
        {},
        {"default": "ordinary", "workloads": []},
        {"default": "protected", "workloads": {}},
        {"default": "background", "workloads": {"index": "ordinary"}},
        {"default": "ordinary", "workloads": {"../private": "background"}},
        {"default": "ordinary", "workloads": {"scanner": "protected"}},
        {"default": "ordinary", "workloads": {"a" * 33: "ordinary"}},
        {
            "default": "ordinary",
            "workloads": {f"worker-{i}": "background" for i in range(250)},
        },
        {"default": "ordinary", "workloads": {}, "command": "ignored"},
    ],
)
def test_invalid_declaration_stops_review(local, nas, data):
    journal, params, log = local
    nas["app"]["declared_work"] = data
    with pytest.raises(ValueError, match="NAS_PROTOCOL"):
        perform(journal, "resident", params)
    assert log == ["login", "inspect", "logout"]


def test_activity_read_only(local):
    journal, params, log = local
    params.pop("file")
    result = perform(journal, "resident", dict(params, action="activity"))
    assert log == ["login", "/api/telemetry?workload=1", "logout"]
    assert result["activity"] == {
        "status": "running",
        "job": "raid-check",
        "reason": None,
        "jobs": [
            {
                "job": "raid-check",
                "state": "running",
                "overdue": True,
                "percent": 42,
                "smart_passed": None,
                "last_verified": "mismatch",
                "reason": None,
                "next_event": None,
            },
            {
                "job": "smart-long",
                "state": "retry_wait",
                "overdue": False,
                "percent": None,
                "smart_passed": None,
                "last_verified": None,
                "reason": "retry_daily",
                "next_event": 1797400000,
            },
        ],
        "signal": "maintenance",
        "sample_age": 330,
        "sample_expired": False,
        "md_action": "check",
        "check_kib_s": 8192,
    }
    for path in journal.root.rglob("*"):
        if path.is_file():
            assert b"do-not-export" not in path.read_bytes()


def test_legacy_activity(local, nas):
    journal, params, log = local
    nas["reject"] = 400
    del nas["telemetry"]["storage_workload"]
    result = perform(journal, "resident", dict(params, action="activity"))["activity"]
    assert log == ["login", resident.WORKLOAD, resident.TELEMETRY, "logout"]
    assert result["status"] == "running" and result["signal"] is None
    assert result["sample_age"] is result["check_kib_s"] is None


@pytest.mark.parametrize("status", [401, 403, 404, 503])
def test_no_activity_retry_on_error(local, nas, status):
    journal, params, log = local
    nas["reject"] = status
    with pytest.raises(
        ValueError, match="NAS_DENIED" if status in (401, 403) else "NAS_REJECTED"
    ):
        perform(journal, "resident", dict(params, action="activity"))
    assert log == ["login", resident.WORKLOAD, "logout"]


@pytest.mark.parametrize("stamp", [-1, 501, False, None, "170"])
def test_unusable_sample_preserves_job(nas, stamp):
    data = nas["telemetry"]
    data["storage_workload"]["uptime_s"] = stamp
    view = resident.activity(data)
    assert view.signal is view.sample_age is view.check_kib_s is None
    assert view.jobs[0].percent == 42


@pytest.mark.parametrize("uptime", [500.01, 501, 650])
def test_expired_sample_has_only_age(nas, uptime):
    data = nas["telemetry"]
    data["uptime_seconds"] = uptime
    view = resident.activity(data)
    assert view.sample_expired and view.sample_age == int(uptime - 170)
    assert view.md_action is view.signal is view.check_kib_s is None
    assert view.jobs[0].percent == 42


@pytest.mark.parametrize("work", [None, {}, {"schema": 1, "uptime_s": 499}])
def test_missing_or_partial_sample_preserves_decision(nas, work):
    data = nas["telemetry"]
    data["storage_workload"] = work
    schedule = data["storage_maintenance"]
    schedule.update(status="deferred", reason="storage_protection")
    schedule["jobs"][1].update(
        reason="do-not-export", state="observing", progress={"completed": 0, "total": 2}
    )
    view = resident.activity(data)
    assert view.signal is view.check_kib_s is None and not view.sample_expired
    assert view.reason == "storage_protection"
    assert view.jobs[0].state == "observing" and view.jobs[0].percent is None
    assert view.jobs[1].reason is None and view.jobs[1].smart_passed == 0
    assert "do-not-export" not in repr(view)


@pytest.mark.parametrize(
    ("state", "reason", "expected"),
    [
        ("pending", "recovered", 1),
        ("pending", "scheduled", 1),
        ("retry_wait", "retry_cooldown", 1),
        ("attention", "retry_exhausted", 1),
        ("scheduled", "activation", None),
        ("scheduled", "migration", None),
        ("scheduled", "rescheduled", None),
        ("disabled", None, None),
    ],
)
def test_current_smart_passes_and_frozen_md(nas, state, reason, expected):
    data = nas["telemetry"]
    data["storage_workload"]["md_action"] = "frozen"
    data["storage_maintenance"]["jobs"][1].update(
        state=state, reason=reason, progress={"completed": 1, "total": 2}
    )
    view = resident.activity(data)
    assert view.md_action == "frozen" and view.check_kib_s is None
    assert view.jobs[1].reason == reason
    assert view.jobs[1].smart_passed == expected


def test_zero_is_an_observation(nas):
    data = nas["telemetry"]
    work = data["storage_workload"]
    work.update(md_speed_kib_s=0, signal="other")
    assert resident.activity(data).check_kib_s == 0
    work.update(md_speed_kib_s=False)
    assert resident.activity(data).check_kib_s is None
    work.update(md_speed_kib_s=1048577)
    assert resident.activity(data).check_kib_s is None


def test_no_misleading_speed_or_progress(nas):
    data = nas["telemetry"]
    data["storage_workload"]["md_action"] = "recover"
    data["storage_maintenance"]["jobs"][0]["progress"]["total"] = 0
    view = resident.activity(data)
    assert view.check_kib_s is view.jobs[0].percent is None
    assert view.signal == "maintenance"


@pytest.mark.parametrize(
    "changes",
    [
        {"offline": True},
        {"action": "activity", "demo": True},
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
