"""Public-only monitoring over a disposable TUF repository and mock mailer."""

import base64
import importlib
import json
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from test_tuf_publication import new_keys, prepare, root_signed
from tuf.api.exceptions import DownloadHTTPError

from revival_manager.catalog import transport


@pytest.fixture
def lab(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools"))
    tool = importlib.import_module("tuf_catalog")
    monitor = importlib.import_module("tuf_monitor")
    monkeypatch.setattr(tool, "password", lambda _: b"test-only disposable input")
    keys = new_keys(tool, tmp_path, monkeypatch)
    bootstrap = root_signed(tool, keys, 1)
    raw = root_signed(tool, keys, 2)
    root = tool.validate_root(raw, tool.sha(raw), bootstrap)
    doc = tmp_path / "catalog.json"
    doc.write_text(json.dumps(prepare(tmp_path, "v4.0")))
    targets = tmp_path / "targets"
    tool.stage_targets(
        root,
        doc,
        tmp_path / "assets",
        tmp_path / "checkout",
        keys / "targets.pem",
        targets,
    )
    remote = {}
    for revision in (2, 3):
        stage = tmp_path / str(revision)
        tool.finalize(
            targets,
            root,
            raw,
            revision,
            keys / "snapshot.pem",
            keys / "timestamp.pem",
            stage,
        )
        remote.update({p.name: p.read_bytes() for p in stage.iterdir()})

    def github(url):
        assert url.startswith(transport.METADATA)
        name = url.rsplit("/", 1)[1]
        if name not in remote:
            raise DownloadHTTPError("test", 404)
        yield remote[name]

    monkeypatch.setattr(transport, "github", github)
    args = SimpleNamespace(
        root=tmp_path / "1.root.json",
        sha256=tool.sha(bootstrap),
        state=tmp_path / "health.json",
        notify=True,
        lab=False,
        timestamp_days=14,
    )
    args.root.write_bytes(bootstrap)
    return monitor, args, remote


def test_monitor_rotation_downgrade_and_recovery(lab, monkeypatch):
    monitor, args, remote = lab
    sent = []
    monkeypatch.setattr(monitor, "send", lambda _, issues: sent.append(issues))
    roles = monitor.inspect_public(args.root.read_bytes(), args.sha256, None)
    assert roles["root"]["version"] == 2
    stamp = datetime.fromisoformat(roles["timestamp"]["expires"])
    now = stamp - timedelta(days=14)
    assert monitor.check(args, now) == 0
    assert sent == []
    good = remote["timestamp.json"]
    remote["timestamp.json"] = (args.root.parent / "2/timestamp.json").read_bytes()
    assert monitor.check(args, now) == 1
    assert json.loads(args.state.read_bytes())["roles"]["timestamp"]["version"] == 3
    remote["timestamp.json"] = b"bad"
    assert monitor.check(args, now) == 1
    assert len(sent) == 1
    remote["timestamp.json"] = good
    assert monitor.check(args, now) == 0
    assert sent[-1] == [] and len(sent) == 2
    args.sha256 = "0" * 64
    assert monitor.check(args, now) == 1
    assert len(sent) == 3


def test_monitor_no_job_dedup_reminder_and_escalation(lab, monkeypatch):
    monitor, args, _remote = lab
    roles = monitor.inspect_public(args.root.read_bytes(), args.sha256, None)
    stamp = datetime.fromisoformat(roles["timestamp"]["expires"])
    sent = []
    monkeypatch.setattr(monitor, "send", lambda _, issues: sent.append(issues))
    at = stamp - timedelta(days=12)
    address, args.notify = args.notify, None
    assert monitor.check(args, at) == 1
    assert sent == []
    args.notify = address
    assert monitor.check(args, at) == 1
    assert "48 ore" in sent[0][0]
    assert monitor.check(args, at + timedelta(days=1)) == 1
    assert len(sent) == 1
    assert monitor.check(args, at + timedelta(days=2)) == 1
    assert len(sent) == 2
    assert monitor.check(args, stamp - timedelta(days=2)) == 1
    assert "Urgente" in sent[-1][-1]
    for days in (7, 30, 60):
        roles["root"]["expires"] = roles["targets"]["expires"] = (
            at + timedelta(days=days)
        ).isoformat()
        issues = monitor.warnings_for(roles, at, 14)
        assert all(f"{days} giorni" in issue for issue in issues[:2])
    assert monitor.warnings_for(roles, stamp - timedelta(hours=12), 3)[-1].startswith(
        "Urgente"
    )


def test_cli_no_notification_and_no_untrusted_data(lab, capsys):
    monitor, args, remote = lab
    command = [
        "--root",
        str(args.root),
        "--sha256",
        args.sha256,
        "--state",
        str(args.state),
    ]
    monitor.main(command)
    assert json.loads(capsys.readouterr().out)["issues"] == []
    remote["timestamp.json"] = b"untrusted-text-from-server"
    with pytest.raises(SystemExit) as failed:
        monitor.main(command)
    assert failed.value.code == 1
    assert "untrusted-text-from-server" not in capsys.readouterr().out
    assert "untrusted-text-from-server" not in args.state.read_text()


def test_private_monitor_lifecycle_and_lab_separation(lab, monkeypatch):
    monitor, args, remote = lab
    monkeypatch.chdir(args.root.parent)
    config = Path("config")
    config.mkdir()
    for name in ("1.root.json", "lab.root.json"):
        (config / name).write_bytes(args.root.read_bytes())
    (config / "monitor.json").write_text(json.dumps({"sha256": args.sha256}))
    activity = []
    file = {}
    repo = f"/repos/{monitor.OPS}"

    def handle(request):
        path = request.url.path
        assert path.startswith(repo)
        if path == repo:
            return httpx.Response(200, json={"private": True})
        if path == repo + "/contents/health.json":
            if request.method == "GET":
                assert request.url.params["ref"] == "ops-health"
                return httpx.Response(200 if file else 404, json=file)
            assert request.method == "PUT"
            data = json.loads(request.content)
            assert data.get("sha") == file.get("sha")
            assert data["branch"] == "ops-health"
            file.update(content=data["content"], sha="new-sha")
            return httpx.Response(200)
        assert path.startswith(repo + "/issues")
        if request.method == "GET":
            return httpx.Response(
                200,
                json=[
                    {
                        "number": 7,
                        "title": monitor.TITLE,
                        "user": {"login": "github-actions[bot]"},
                    }
                ]
                if activity
                else [],
            )
        activity.append((request.method, path, json.loads(request.content)))
        return httpx.Response(200)

    def fake_public(self, name):
        assert self.repo == "LoreXaI/revival-tuf-lab"
        return remote.get(name)

    monkeypatch.setattr(monitor.Provider, "public", fake_public)
    with httpx.Client(
        base_url=f"https://api.github.com{repo}/", transport=httpx.MockTransport(handle)
    ) as api:
        now = datetime.now().astimezone()
        monkeypatch.delenv("TUF_MONITOR_ENABLED", raising=False)
        with pytest.raises(ValueError, match="Inactive"):
            monitor.managed(api, "production", now)
        assert monitor.managed(api, "lab", now) == 0
        stamp = remote.pop("timestamp.json")
        assert monitor.managed(api, "lab", now) == 1
        assert activity == []
        monkeypatch.setenv("TUF_MONITOR_ENABLED", "true")
        assert monitor.managed(api, "production", now) == 0
        assert monitor.managed(api, "production", now) == 0
        assert len(activity) == 1
        assert activity[0][2]["title"] == monitor.TITLE
        remote["timestamp.json"] = stamp
        assert monitor.managed(api, "production", now) == 0
        assert activity[-2][1].endswith("issues/7/comments")
        assert activity[-1][2]["state"] == "closed"
        data = json.loads(base64.b64decode(file["content"]))
        assert data["lab"]["issues"]
        assert data["production"]["issues"] == []
