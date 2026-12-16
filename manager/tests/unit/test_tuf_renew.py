"""Public-only renewal transactions with throwaway online identities."""

import importlib
import json
import shutil
from pathlib import Path

import pytest
from filelock import FileLock, Timeout
from test_tuf_publication import new_keys, root_signed
from tuf.api.exceptions import RepositoryError


class Mirror:
    repo = "LoreXaI/revival-tuf-lab"
    fail = False

    def __init__(self, path):
        self.files = {p.name: p.read_bytes() for p in path.iterdir()}
        self.writes = 0

    def read(self, name):
        return self.files.get(name)

    public = read

    def check_heads(self, root, targets):
        assert (
            f"{root}.root.json" in self.files
            and f"{targets}.targets.json" in self.files
        )

    def versions(self):
        return {
            int(n.split(".")[0]) for n in self.files if n.endswith(".snapshot.json")
        }

    def verify_assets(self, catalog):
        assert catalog["releases"] == []

    def publish(self, name, snap, stamp, prior):
        assert self.files.setdefault(name, snap) == snap
        if self.files.get("timestamp.json") == stamp:
            return
        assert self.files.pop("timestamp.json", prior) == prior
        if self.fail:
            raise OSError("interrupted")
        self.files["timestamp.json"] = stamp
        self.writes += 1


@pytest.fixture
def job(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools"))
    service = importlib.import_module("tuf_renew")
    t = service.t
    secret = b"synthetic only test secret"
    monkeypatch.setattr(t, "password", lambda _: secret)
    keys = new_keys(t, tmp_path, monkeypatch)
    raw = root_signed(t, keys, 1)
    root = t.validate_root(raw, t.sha(raw))
    source = tmp_path / "source"
    t.stage_targets(
        root,
        b'{"schema_version":1,"metadata_version":1,"releases":[]}',
        None,
        None,
        keys / "targets.pem",
        source,
    )
    initial = tmp_path / "initial"
    t.finalize(
        source, root, raw, 1, keys / "snapshot.pem", keys / "timestamp.pem", initial
    )
    remote = Mirror(initial)
    creds = tmp_path / "online"
    creds.mkdir()
    for role in ["snapshot", "timestamp"]:
        shutil.copy(keys / (role + ".pem"), creds)
        (creds / (role + ".pass")).write_bytes(secret)
    state = tmp_path / "state"
    state.mkdir()
    policy = {
        "enabled": True,
        "root_sha256": t.sha(raw),
        "initial_timestamp_sha256": t.sha(remote.read("timestamp.json")),
        "repository": remote.repo,
        "timestamp_days": 14,
        "snapshot_days": 30,
    }
    monkeypatch.setattr(t, "password", lambda _: pytest.fail("interactive prompt"))
    return service, [remote, state, policy, raw, creds]


def test_reconcile_and_repeat(job, tmp_path):
    service, args = job
    remote, state, *_ = args
    before = remote.files.copy()
    remote.fail = True
    with pytest.raises(OSError):
        service.run(*args)
    assert "timestamp.json" not in remote.files
    shutil.copytree(state / "pending", tmp_path / "saved")
    remote.fail = False
    status = service.run(*args)
    assert status["version"] == 2 and status["sync"] == ["fresh", "cached"]
    for name, value in before.items():
        if name != "timestamp.json":
            assert remote.read(name) == value
    # Crash after committing status but before cleanup.
    shutil.copytree(tmp_path / "saved", state / "pending")
    assert service.run(*args) == status
    assert not (state / "pending").exists()
    assert remote.writes == 1
    remote.files = before
    with pytest.raises(ValueError, match="Rollback"):
        service.run(*args)


def test_daily_and_new_offline_revision(job, tmp_path, monkeypatch):
    service, args = job
    remote, state, _, raw, _ = args
    t = service.t
    service.run(*args)
    checkpoint = state / "status.json"
    old = json.loads(checkpoint.read_bytes())
    old["next_check"] = "2000-01-01T00:00:00+00:00"
    checkpoint.write_text(json.dumps(old))
    assert service.run(*args)["version"] == 3
    with monkeypatch.context() as m:
        m.setattr(t, "password", lambda _: b"synthetic only test secret")
        root = t.validate_root(raw, t.sha(raw))
        keys = tmp_path / "owner"
        t.stage_targets(
            root,
            b'{"schema_version":1,"metadata_version":2,"releases":[]}',
            None,
            None,
            keys / "targets.pem",
            tmp_path / "manual",
        )
        t.finalize(
            tmp_path / "manual",
            root,
            raw,
            4,
            keys / "snapshot.pem",
            keys / "timestamp.pem",
            tmp_path / "stage",
        )
        remote.files.update(Mirror(tmp_path / "stage").files)
    result = service.run(*args)
    assert (result["version"], result["targets"]) == (5, 2)


def test_lock_policy_and_role(job):
    service, args = job
    remote, state, policy, _, creds = args
    with FileLock(state / "publication.lock"), pytest.raises(Timeout):
        service.run(*args)
    for k, v in [
        ("snapshot_days", None),
        ("timestamp_days", True),
        ("enabled", False),
        ("root_sha256", "0" * 64),
        ("initial_timestamp_sha256", "0" * 64),
        ("repository", "foreign"),
    ]:
        with pytest.raises(ValueError):
            service.run(remote, state, {**policy, k: v}, *args[3:])
    shutil.copy(creds / "timestamp.pem", creds / "snapshot.pem")
    with pytest.raises(ValueError, match="role"):
        service.run(*args)
    assert remote.writes == 0


@pytest.mark.parametrize(
    "suffix", [".targets.json", ".catalog.json", ".snapshot.json", "timestamp.json"]
)
def test_damage_before_signing(job, suffix):
    service, args = job
    remote = args[0]
    name = next(n for n in remote.files if n.endswith(suffix))
    remote.files[name] = (
        remote.files[name]
        .replace(b'"version":1', b'"version":8')
        .replace(b'"releases":[]', b'"releases":[1]')
    )
    with pytest.raises((ValueError, RepositoryError)):
        service.run(*args)
    assert remote.writes == 0


def test_missing_pin(job):
    service, _ = job
    with pytest.raises(ValueError, match="pin"):
        service.t.preflight_targets(
            b'{"schema_version":1,"metadata_version":1,"legacy_tags":["manager-v9999.1.0"],"releases":[]}',
            None,
            None,
        )


def test_explicit_handoff(job, tmp_path, monkeypatch):
    service, args = job
    _, _, policy, _, creds = args
    t = service.t
    monkeypatch.setenv("CREDENTIALS_DIRECTORY", str(creds))
    source = tmp_path / "source"
    output = tmp_path / "approved"
    proof = (source / "1.targets.json").read_bytes()
    command = [
        "tuf_catalog.py",
        "finalize-online",
        str(source),
        "2",
        str(output),
        "--root",
        str(tmp_path / "initial/1.root.json"),
        "--sha256",
        policy["root_sha256"],
        "--approved-targets",
        "0" * 64,
    ]
    monkeypatch.setattr(t.sys, "argv", command)
    with pytest.raises(ValueError, match="handoff"):
        t.main()
    assert not output.exists()
    command[-1] = t.sha(proof)
    t.main()
    assert (output / "1.targets.json").read_bytes() == proof
    assert (output / "2.snapshot.json").exists()


def test_expired_offline_metadata(job):
    service, args = job
    t = service.t
    remote = args[0]
    meta = t.Metadata.from_bytes(remote.files["1.targets.json"])
    meta.signed.expires = t.datetime.now(t.UTC) - t.timedelta(days=1)
    remote.files["1.targets.json"] = meta.to_bytes()
    with pytest.raises(ValueError, match="expired"):
        service.run(*args)
    assert remote.writes == 0


def test_ephemeral_runner_restores_public_only(job, tmp_path):
    from types import SimpleNamespace

    managed = importlib.import_module("tuf_managed")
    service, args = job
    remote, _, policy, raw, credentials = args
    ledger = SimpleNamespace(last=None, pending=None)

    def save(pending):
        ledger.pending = pending

    remote.fail = True
    with pytest.raises(OSError):
        service.run(*args, save=save)
    assert set(ledger.pending) == {"prior", "timestamp", "snapshot"}
    assert "PRIVATE KEY" not in json.dumps(ledger.pending)
    assert all(
        set(json.loads(v)) == {"signatures", "signed"} for v in ledger.pending.values()
    )
    remote.fail = False
    work = tmp_path / "fresh-runner"
    work.mkdir()
    root = service.t.validate_root(raw, policy["root_sha256"])
    managed.restore(work, ledger, remote, raw, root)
    result = service.run(remote, work, policy, raw, credentials, save=save)
    assert result["version"] == 2
    assert remote.files["timestamp.json"] == ledger.pending["timestamp"].encode()


def test_refuse_external_operations(job, monkeypatch):
    managed = importlib.import_module("tuf_managed")
    monkeypatch.setattr(managed.sys, "argv", ["managed", "production"])
    monkeypatch.setenv("GITHUB_REPOSITORY", managed.OPS)
    monkeypatch.setenv("GITHUB_REF", "refs/heads/main")
    monkeypatch.setenv("GITHUB_EVENT_NAME", "schedule")
    for field, value in (
        ("GITHUB_REPOSITORY", "external/fork"),
        ("GITHUB_REF", "refs/heads/topic"),
        ("GITHUB_EVENT_NAME", "pull_request"),
        ("GITHUB_EVENT_NAME", "push"),
    ):
        with monkeypatch.context() as m:
            m.setenv(field, value)
            assert managed.main() == 2


def test_policy_rejects_unsuitable_ttls(job):
    service, args = job
    remote, _, policy, *_ = args
    for changes in (
        {"timestamp_days": None},
        {"timestamp_days": 3, "snapshot_days": 4},
        {"timestamp_days": 15},
        {"snapshot_days": 14},
    ):
        with pytest.raises(ValueError):
            service.policy_check({**policy, **changes}, remote.repo)


def test_next_authorized_release_same_client(job, tmp_path, monkeypatch):
    from test_tuf_publication import prepare
    from tuf.api.exceptions import DownloadHTTPError

    from revival_manager import catalog
    from revival_manager.catalog import public, transport

    service, args = job
    remote, _, _, raw, _ = args
    t = service.t
    tag = "v4.0"
    assert tag not in public._PINS
    data = prepare(tmp_path, tag)
    data["metadata_version"] = 2
    release = data["releases"][0]
    row = {
        "tag_name": tag,
        "id": 1,
        "draft": False,
        "prerelease": False,
        "name": tag,
        "body": "",
        "published_at": release["published_at"],
        "assets": [
            {"name": a["name"], "size": a["size"], "digest": "sha256:" + a["sha256"]}
            for a in release["artifacts"]
        ],
    }

    def fetch(url):
        if url.startswith(public._API + "releases?"):
            yield json.dumps([row]).encode()
        elif url.startswith(public._API + "tags?"):
            yield json.dumps(
                [{"name": tag, "commit": {"sha": release["source_commit"]}}]
            ).encode()
        elif url.startswith(transport.METADATA):
            name = url.split("/")[-1]
            if name not in remote.files:
                raise DownloadHTTPError("missing", 404)
            yield remote.files[name]
        elif url.startswith(transport.DOWNLOADS + tag + "/"):
            yield (tmp_path / "assets" / tag / url.split("/")[-1]).read_bytes()
        else:
            pytest.fail(url)

    monkeypatch.setattr(transport, "github", fetch)
    monkeypatch.setattr(public, "github", fetch)
    monkeypatch.setattr(catalog, "_PROJECT_ROOT", raw)
    client = public.PublicCatalog(tmp_path / "client")
    assert client.refresh()[0]["trust"] == "unverified"
    monkeypatch.setattr(t, "password", lambda _: b"synthetic only test secret")
    root = t.validate_root(raw, t.sha(raw))
    keys = tmp_path / "owner"
    t.stage_targets(
        root,
        json.dumps(data).encode(),
        tmp_path / "assets",
        tmp_path / "checkout",
        keys / "targets.pem",
        tmp_path / "new",
    )
    t.finalize(
        tmp_path / "new",
        root,
        raw,
        2,
        keys / "snapshot.pem",
        keys / "timestamp.pem",
        tmp_path / "approved",
    )
    remote.files.update(Mirror(tmp_path / "approved").files)
    assert client.refresh()[0]["trust"] == "tuf"
    assert client.download(tag, tmp_path / "output")["trust"] == "tuf"


def test_manual_claim_blocks_timer_and_other_digest(job, tmp_path, monkeypatch):
    from base64 import b64decode
    from types import SimpleNamespace

    managed = importlib.import_module("tuf_managed")
    blob = {}

    def api(command, input=None):
        if input is None:
            return json.dumps(
                ([{"name": "renewal.json"}] if blob else [])
                if "contents?" in command[-1]
                else blob
            ).encode()
        record = json.loads(input)
        assert record.get("sha") == blob.get("sha") and record["branch"] == "ops-state"
        blob.update(sha=str(int(blob.get("sha", "0")) + 1), content=record["content"])
        return json.dumps({"content": blob}).encode()

    monkeypatch.setattr(managed.subprocess, "check_output", api)
    managed.manual_reservation("a" * 64)
    with pytest.raises(ValueError):
        managed.manual_reservation("b" * 64)
    ledger = SimpleNamespace(
        last=None, pending=json.loads(b64decode(blob["content"]))["pending"]
    )
    with pytest.raises(ValueError, match="in progress"):
        managed.restore(tmp_path, ledger, None, None, None)
    finish = managed.manual_reservation("a" * 64)
    finish()
    assert json.loads(b64decode(blob["content"]))["pending"] is None


def test_activation_requires_independent_approval(job, tmp_path):
    service, args = job
    activation = importlib.import_module("tuf_activation")
    raw = args[3]
    digest = service.t.sha(raw)
    (tmp_path / "1.root.json").write_bytes(raw)
    lab = tmp_path / "lab.root.json"
    lab.write_bytes(raw)
    (tmp_path / "monitor.json").write_text(json.dumps({"sha256": digest}))
    with pytest.raises(ValueError):
        activation.check(tmp_path, digest)
    lab.write_bytes(b"synthetic lab")
    for value in ("", "true", "0" * 64):
        with pytest.raises(ValueError):
            activation.check(tmp_path, value)
    activation.check(tmp_path, digest)
    (tmp_path / "1.root.json").write_bytes(raw + b" ")
    with pytest.raises(ValueError):
        activation.check(tmp_path, digest)
