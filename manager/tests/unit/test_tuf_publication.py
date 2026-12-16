"""Owner ceremony and enrolled client tests. Keys live inside a disposable directory."""

import builtins
import hashlib
import importlib
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from tuf.api.exceptions import DownloadHTTPError, UnsignedMetadataError

from revival_manager import catalog
from revival_manager.catalog import CatalogError, public, transport
from revival_manager.device import PROFILE


@pytest.fixture
def ceremony(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools"))
    tool = importlib.import_module("tuf_catalog")
    monkeypatch.setattr(tool, "password", lambda _: b"test-only disposable input")
    with TemporaryDirectory() as work:
        yield tool, Path(work)


def new_keys(tool, base, monkeypatch):
    owner = base / "owner"
    backup = base / "backup"
    owner.mkdir(parents=True)
    backup.mkdir()
    for role in tool.ROLES:
        monkeypatch.setattr(builtins, "input", lambda _, role=role: role)
        tool.keygen(role, owner, backup)
        assert (
            (owner / f"{role}.pem")
            .read_bytes()
            .startswith(b"-----BEGIN ENCRYPTED PRIVATE KEY")
        )
    return owner


def root_signed(tool, keys, version, previous_keys=None):
    raw = tool.new_root(keys, version)
    for folder in filter(None, [previous_keys, keys]):
        for role in ("root-1", "root-2"):
            raw = tool.sign_root(raw, folder / f"{role}.pem")
    return raw


def test_key_recovery_threshold_rotation(ceremony, monkeypatch):
    tool, work = ceremony
    keys = new_keys(tool, work, monkeypatch)
    restored = work / "restored.pem"
    tool.recover(work / "backup/targets.pem", keys / "targets.pub", restored)
    assert restored.read_bytes() == (keys / "targets.pem").read_bytes()
    with pytest.raises(ValueError, match="Wrong backup"):
        tool.recover(
            work / "backup/snapshot.pem", keys / "targets.pub", work / "wrong.pem"
        )
    with pytest.raises(FileExistsError):
        tool.recover(work / "backup/targets.pem", keys / "targets.pub", restored)
    single = tool.sign_root(tool.new_root(keys, 1), keys / "root-1.pem")
    with pytest.raises(UnsignedMetadataError):
        tool.validate_root(single, tool.sha(single))
    old = root_signed(tool, keys, 1)
    with pytest.raises(ValueError, match="Unapproved"):
        tool.validate_root(old, "0" * 64)
    new = new_keys(tool, work / "next", monkeypatch)
    invalid = root_signed(tool, new, 2)
    with pytest.raises(UnsignedMetadataError):
        tool.validate_root(invalid, tool.sha(invalid), old)
    rotated = root_signed(tool, new, 2, keys)
    assert tool.validate_root(rotated, tool.sha(rotated), old).version == 2


def prepare(work, tag):
    repo = work / "checkout"
    repo.mkdir()

    def git(*args):
        return subprocess.check_output(
            [
                "git",
                "-C",
                str(repo),
                "-c",
                "user.name=Test",
                "-c",
                "user.email=t@example.invalid",
                *args,
            ]
        )

    git("init", "--quiet")
    git("commit", "--allow-empty", "--no-gpg-sign", "-m", "fixture")
    git("tag", "--no-sign", tag)
    commit = git("rev-parse", "HEAD").decode().strip()
    assets = work / "assets" / tag
    assets.mkdir(parents=True)
    items = []
    for role, name, payload in [
        ("source", "source.tar", git("archive", "--format=tar", commit)),
        ("kit", "inputs.tar", b"inert"),
    ]:
        (assets / name).write_bytes(payload)
        items.append(
            {
                "id": role,
                "role": role,
                "type": "tar",
                "name": name,
                "source_commit": commit,
                "release_id": tag,
                "dependencies": [],
                "sha256": hashlib.sha256(payload).hexdigest(),
                "size": len(payload),
            }
        )
    data = json.loads(next(catalog._FIXTURE.glob("*.catalog.json")).read_bytes())
    release = data["releases"][0]
    release.update(
        release_id=tag,
        version="4.0",
        channel="stable",
        source_commit=commit,
        artifacts=items,
        notes="Signed notes",
    )
    release["build_environment"].update(
        recipe=PROFILE["recipe"], kernel_release="synthetic"
    )
    release["qualification"][0].update(scope="host", requires=["source", "kit"])
    return data


def test_enrollment_publication_rotation_and_withdrawal(ceremony, monkeypatch):
    tool, work = ceremony
    tag = "v4.0"
    keys = new_keys(tool, work, monkeypatch)
    raw = root_signed(tool, keys, 1)
    data = prepare(work, tag)
    release = data["releases"][0]
    published = {}
    rows = [
        {
            "tag_name": tag,
            "id": 1,
            "draft": False,
            "prerelease": False,
            "name": "F",
            "published_at": release["published_at"],
            "body": "Unsigned notes",
            "assets": [
                {
                    "name": a["name"],
                    "size": a["size"],
                    "digest": "sha256:" + a["sha256"],
                }
                for a in release["artifacts"]
            ],
        },
        {"tag_name": tool.TAG, "draft": False},
    ]

    def stage(revision, active, root_bytes, previous=None):
        root = tool.validate_root(root_bytes, tool.sha(root_bytes), previous)
        doc = work / "catalog.json"
        data["metadata_version"] = revision
        doc.write_text(json.dumps(data))
        targets = work / f"targets-{revision}"
        output = work / f"publish-{revision}"
        tool.stage_targets(
            root,
            doc,
            work / "assets",
            work / "checkout",
            active / "targets.pem",
            targets,
        )
        tool.finalize(
            targets,
            root,
            root_bytes,
            revision,
            active / "snapshot.pem",
            active / "timestamp.pem",
            output,
        )
        plan = tool.publication(output, root, root_bytes)
        assert list(plan)[-1] == "timestamp.json"
        calls = []

        def fake_upload(command, *, check):
            path = Path(command[4])
            assert command[:4] == ["gh", "release", "upload", tool.TAG] and check
            calls.append(path.name)
            published[path.name] = path.read_bytes()

        remote = {
            "tag_name": tool.TAG,
            "draft": False,
            "assets": [
                {"name": k, "digest": "sha256:" + tool.sha(v)}
                for k, v in published.items()
            ],
        }
        with monkeypatch.context() as m:
            m.setattr(subprocess, "check_output", lambda _: json.dumps(remote).encode())
            m.setattr(subprocess, "run", fake_upload)
            m.setattr(
                tool,
                "_pages",
                lambda source: (
                    rows
                    if source == "releases"
                    else [{"name": tag, "commit": {"sha": release["source_commit"]}}]
                ),
            )
            if not release["withdrawn"]:
                rows[0]["assets"][0]["size"] += 1
                with pytest.raises(ValueError, match="Published release mismatch"):
                    tool.publication(output, root, root_bytes, plan["timestamp.json"])
                rows[0]["assets"][0]["size"] -= 1
            with pytest.raises(ValueError, match="Review timestamp"):
                tool.publication(output, root, root_bytes, "wrong")
            assert not calls
            tool.publication(output, root, root_bytes, plan["timestamp.json"])
        assert calls[-1] == "timestamp.json"
        assert not any(b"PRIVATE KEY" in p for p in published.values())

    def fetch(url):
        if url.startswith(public._API + "releases?"):
            yield json.dumps(rows).encode()
        elif url.startswith(public._API + "tags?"):
            yield json.dumps(
                [{"name": tag, "commit": {"sha": release["source_commit"]}}]
            ).encode()
        elif url.startswith(transport.METADATA):
            name = url.rsplit("/", 1)[1]
            if name not in published:
                raise DownloadHTTPError("missing", 404)
            yield published[name]
        elif url.startswith(transport.DOWNLOADS + tag + "/"):
            yield (work / "assets" / tag / url.rsplit("/", 1)[1]).read_bytes()
        else:
            pytest.fail(url)

    stage(1, keys, raw)
    monkeypatch.setattr(transport, "github", fetch)
    monkeypatch.setattr(public, "github", fetch)
    cache = work / "cache"
    monkeypatch.setattr(catalog, "_PROJECT_ROOT", None)
    client = public.PublicCatalog(cache)
    assert not client.tuf_enabled and not client.refresh()[0]["pinned"]
    monkeypatch.setattr(catalog, "_PROJECT_ROOT", raw)
    (row,) = client.refresh()
    assert row["trust"] == "tuf" and row["notes"] == "Signed notes"
    rows[0]["assets"][0]["size"] += 1
    assert not client.refresh()[0]["pinned"]
    rows[0]["assets"][0]["size"] -= 1
    client.refresh()
    assert client.download(tag, work / "export")["trust"] == "tuf"
    config = json.loads((work / "export/kit.json").read_bytes())
    assert (
        config["kernel_release"] == "synthetic"
        and config["commit"] == release["source_commit"]
    )
    with monkeypatch.context() as m:
        m.setattr(transport, "github", lambda _: pytest.fail("network"))
        m.setattr(public, "github", lambda _: pytest.fail("network"))
        offline = public.PublicCatalog(cache)
        offline.refresh(offline=True)
        offline.download(tag, work / "copy", offline=True)
        direct = catalog.Catalog(cache)
        direct.refresh(offline=True)
        assert direct.fetch(tag, "kit", offline=True).read_bytes() == b"inert"
    next_keys = new_keys(tool, work / "next", monkeypatch)
    rotated = root_signed(tool, next_keys, 2, keys)
    release["withdrawn"] = True
    stage(2, next_keys, rotated, raw)
    other = public.PublicCatalog(cache)
    assert not other.refresh()[0]["pinned"]
    with pytest.raises(CatalogError, match="selection-changed"):
        client.download(tag, work / "after-rotation")
    with pytest.raises(CatalogError, match="unpinned-release"):
        other.download(tag, work / "withdrawn")
    broken = json.loads(published["timestamp.json"])
    broken["signed"]["version"] += 1
    published["timestamp.json"] = json.dumps(broken).encode()
    with pytest.raises(CatalogError, match="untrusted-metadata"):
        other.refresh()
    assert not other.list()


def test_two_backups_and_failed_readback(ceremony, monkeypatch):
    tool, work = ceremony
    first = work / "first"
    second = work / "second"
    first.mkdir()
    with pytest.raises(ValueError, match="Existing directories"):
        tool.keygen("targets", work, first, second)
    second.mkdir()
    with pytest.raises(ValueError, match="Separate"):
        tool.keygen("targets", work, first, first)
    monkeypatch.setattr(builtins, "input", lambda _: "targets")
    key_id = tool.keygen("targets", work, first, second)
    for folder in (work, first, second):
        assert tool.signer(folder / "targets.pem").public_key.keyid == key_id
    with pytest.raises(ValueError, match="fresh locations"):
        tool.keygen("targets", work, first, second)
    monkeypatch.setattr(builtins, "input", lambda _: "snapshot")
    original = Path.read_bytes

    def tamper(path):
        return b"damaged" if path == second / "snapshot.pem" else original(path)

    monkeypatch.setattr(Path, "read_bytes", tamper)
    with pytest.raises(ValueError, match="readback"):
        tool.keygen("snapshot", work, first, second)


def test_sealed_transfer(ceremony, monkeypatch):
    from store_backup import archive
    from types import SimpleNamespace

    tool, root = ceremony
    owner = new_keys(tool, root, monkeypatch)
    src = owner / "targets.pem"
    digest = hashlib.sha256(src.read_bytes()).hexdigest()
    a, b = root / "local", root / "network"
    for folder in (a, b):
        folder.mkdir(mode=0o700)
    # Simulate a distinct mounted share on POSIX. Windows has no POSIX mode guarantee.
    if __import__("os").name != "posix":
        with pytest.raises(ValueError):
            archive(src, digest, a, b)
        return
    with pytest.raises(ValueError, match="filesystem"):
        archive(src, digest, a, b)
    original = Path.stat

    def mounted(path, *args, **kwargs):
        info = original(path, *args, **kwargs)
        if path == b:
            return SimpleNamespace(st_mode=info.st_mode, st_dev=info.st_dev + 1)
        return info

    monkeypatch.setattr(Path, "stat", mounted)
    with pytest.raises(ValueError, match="digest"):
        archive(src, "0" * 64, a, b)
    out = archive(src, digest, a, b)
    assert archive(src, digest, a, b) == out
    assert (a / out).read_bytes() == (b / out).read_bytes() == src.read_bytes()
    (b / out).write_bytes(b"corrupt")
    with pytest.raises(ValueError, match="verification"):
        archive(src, digest, a, b)
    assert (b / out).read_bytes() == b"corrupt"
