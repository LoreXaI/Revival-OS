import hashlib
import json
import runpy
import shutil
import subprocess
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

import revival_manager.catalog as api
from revival_manager.catalog import Catalog, CatalogError, transport
from revival_manager.catalog.manifest import parse_catalog

TOOLS = Path(__file__).resolve().parents[2] / "tools"
generate = runpy.run_path(str(TOOLS / "catalog_fixture.py"))["generate"]
check = runpy.run_path(str(TOOLS / "check_release.py"))["check"]
SELECT = ("fixture-preview-1", "source")


@pytest.fixture
def fixture(tmp_path, monkeypatch):
    folder = shutil.copytree(api._FIXTURE, tmp_path / "mirror")
    monkeypatch.setattr(api, "_FIXTURE", folder)
    return folder


@pytest.fixture
def document(fixture):
    return json.loads(next(fixture.glob("*.catalog.json")).read_bytes())


def test_demo_offline_and_cache(tmp_path, fixture, monkeypatch):
    monkeypatch.setattr(api, "_PROJECT_ROOT", None)
    client = Catalog(tmp_path, demo=True)
    with pytest.raises(CatalogError, match="cache-miss"):
        client.refresh(offline=True)
    data = client.refresh()
    assert client.last_sync and client.select() is None
    assert client.select(channel="preview") == data[0]
    assert client.select(channel="preview", model="TS-419P") is None
    assert client.select(channel="preview", profile="unknown") is None
    assert client.select(channel="preview", operation="install") is None
    assert client.select(channel="preview", role="template") is None
    assert client.select(channel="preview", release_id="other") is None
    data[0]["artifacts"][0]["sha256"] = "0" * 64
    path = client.fetch(*SELECT)
    assert hashlib.sha256(path.read_bytes()).hexdigest() == path.name
    (fixture / "demo-source.txt").unlink()
    assert client.fetch(*SELECT) == path  # no second download
    again = Catalog(tmp_path, demo=True)
    again.refresh(offline=True)
    assert again.last_sync == client.last_sync
    assert again.fetch(*SELECT, offline=True) == path
    path.write_bytes(b"X" * path.stat().st_size)
    with pytest.raises(CatalogError, match="cache-miss"):
        again.fetch(*SELECT, offline=True)
    with pytest.raises(CatalogError, match="no-project-root"):
        Catalog(tmp_path).refresh()
    with pytest.raises(CatalogError, match="unknown-asset"):
        client.fetch(*("other", "source"))


def test_bad_signature(tmp_path, fixture):
    timestamp = fixture / "timestamp.json"
    value = json.loads(timestamp.read_bytes())
    value["signed"]["version"] += 1
    timestamp.write_text(json.dumps(value))
    with pytest.raises(CatalogError, match="untrusted-metadata"):
        Catalog(tmp_path, demo=True).refresh()


def test_unknown_signer(tmp_path, fixture):
    generate(tmp_path / "untrusted")
    shutil.copyfile(tmp_path / "untrusted/timestamp.json", fixture / "timestamp.json")
    with pytest.raises(CatalogError, match="untrusted-metadata"):
        Catalog(tmp_path, demo=True).refresh()


def test_expired(tmp_path, fixture):
    generate(fixture, expires=datetime(2001, 1, 1, tzinfo=UTC))
    with pytest.raises(CatalogError, match="expired"):
        Catalog(tmp_path, demo=True).refresh()


def test_altered_manifest(tmp_path, fixture):
    path = next(fixture.glob("*.catalog.json"))
    path.write_bytes(path.read_bytes().replace(b"preview", b"invalid"))
    with pytest.raises(CatalogError, match="digest-mismatch"):
        Catalog(tmp_path, demo=True).refresh()


@pytest.mark.parametrize("change", ["digest", "short", "oversize", "interrupted"])
def test_damaged_asset(tmp_path, fixture, change, monkeypatch):
    client = Catalog(tmp_path, demo=True)
    asset = client.refresh()[0]["artifacts"][0]
    path = fixture / asset["name"]
    data = path.read_bytes()
    if change == "interrupted":
        def drop(repo, url):
            if url.endswith(".txt"):
                yield data[:8]
                raise httpx.ReadError("interrupted")
            yield from original(repo, url)
        original = transport.Repository._fetch
        monkeypatch.setattr(transport.Repository, "_fetch", drop)
    else:
        path.write_bytes({"digest": b"X" + data[1:], "short": data[:-1], "oversize": data + b"!"}[change])
    cache = tmp_path / "fixture-v1/blobs"
    before = list(cache.iterdir())
    with pytest.raises(CatalogError):
        client.fetch(*SELECT)
    assert list(cache.iterdir()) == before


def test_rollback_and_withdrawal(tmp_path, fixture, document):
    client = Catalog(tmp_path, demo=True)
    client.refresh()
    history = tmp_path / "fixture-v1/sync.json"
    state = json.loads(history.read_bytes())
    state["version"] += 1
    history.write_text(json.dumps(state))
    with pytest.raises(CatalogError, match="stale-catalog"):
        client.refresh()
    assert client.select(channel="preview") is None
    release = document["releases"][0]
    release["withdrawn"] = True
    assert not api.compatible(release, "build", "preview", "TS-419P+", "ts419pplus", None, True, None)


def test_firmware_preview_version_and_physical_update_gate(document):
    release = document["releases"][0]
    profile = ("TS-419P+", "ts419pplus")
    release["version"] = "1.91-rc1"
    release["qualification"][0]["scope"] = "host"
    assert api.compatible(release, "build", "preview", *profile, None, False, None)
    assert not api.compatible(release, "build", "stable", *profile, None, False, None)

    release["supported_operations"].append("update")
    release["compatibility"]["update_from"] = ["1.90"]
    record = {
        "operation": "update", "scope": "host", "evidence": "synthetic gate fixture",
        "limits": "local test only", "requires": ["source"],
    }
    release["qualification"].append(record)
    assert not api.compatible(release, "update", "preview", *profile, "1.90", False, None)

    record["scope"] = "physical"
    assert api.compatible(release, "update", "preview", *profile, "1.90", False, None)
    assert not api.compatible(release, "update", "preview", *profile, "v1.90", False, None)
    release["version"] = "1.90-rc2"
    assert not api.compatible(release, "update", "preview", *profile, "1.90", False, None)


def test_technical_revision_orders_preview_builds(tmp_path, document):
    preview = document["releases"][0]
    revision = deepcopy(preview)
    for release, tag, version, commit in (
        (preview, "v1.91-rc1", "1.91-rc1", "1" * 40),
        (revision, "v1.91-rc1-r2", "1.91rc1.post2", "2" * 40),
    ):
        release.update(release_id=tag, version=version, source_commit=commit)
        for asset in release["artifacts"]:
            asset.update(release_id=tag, source_commit=commit)
        release["qualification"][0]["scope"] = "host"
    document["releases"] = [revision, preview]
    client = Catalog(tmp_path)
    client._releases = parse_catalog(json.dumps(document).encode())["releases"]

    assert client.select(channel="preview") == revision
    assert client.select(channel="preview", release_id=preview["release_id"]) == preview
    assert client.select(channel="stable") is None
    assert client.select("update", channel="preview", current="1.91-rc1") is None


@pytest.mark.parametrize("field,value", [
    ("source_commit", "f" * 40), ("release_id", "other"), ("name", "../source"), ("name", "source\n"),
    ("dependencies", ["source"]), ("dependencies", ["absent"]), ("size", -1),
    ("sha256", "invalid"),
])
def test_bad_asset(document, field, value):
    document["releases"][0]["artifacts"][0][field] = value
    with pytest.raises(CatalogError):
        parse_catalog(json.dumps(document).encode())


def test_format(document):
    with pytest.raises(CatalogError, match="duplicate-field"):
        parse_catalog(b'{"x":0,"x":1}')
    release = document["releases"][0]
    release["channel"] = "stable"
    with pytest.raises(CatalogError, match="channel-mismatch"):
        parse_catalog(json.dumps(document).encode())
    document["schema_version"] = 2
    with pytest.raises(CatalogError, match="invalid-manifest"):
        parse_catalog(json.dumps(document).encode())


def test_selection_filters(tmp_path, document):
    client = Catalog(tmp_path)
    release = document["releases"][0]
    release.update(channel="stable", version="2.10", supported_operations=["update"])
    release["qualification"][0].update(operation="update", scope="emulated")
    release["compatibility"]["update_from"] = ["2.0", "3.0"]
    client._releases = [release]
    assert client.select("update", current="2.0") is None
    release["qualification"][0]["scope"] = "physical"
    older = deepcopy(release)
    older.update(version="2.9", release_id="older")
    client._releases.append(older)
    assert client.select("update", current="2.0") == release
    assert client.select("update", current="2.0", release_id="older") == older
    assert client.select("update", current="3.0") is None
    assert client.select("update", current="1.0") is None
    assert client.select("update") is None
    release["kind"] = "manager"
    older["manager_contract"]["min"] = 2
    assert client.select("update", current="2.0") is None


def test_staged_source(tmp_path, document):
    def git(*args):
        return subprocess.check_output(["git", "-C", str(tmp_path), "-c", "user.name=Test",
                                        "-c", "user.email=t@example.invalid", *args])

    git("init", "--quiet")
    git("commit", "--allow-empty", "--no-gpg-sign", "-m", "fixture")
    git("tag", "--no-sign", SELECT[0])
    release = document["releases"][0]
    asset = release["artifacts"][0]
    release["qualification"][0]["scope"] = "host"
    payload = git("archive", "--format=tar", "HEAD")
    (tmp_path / asset["name"]).write_bytes(payload)
    asset["size"] = len(payload)
    asset["sha256"] = hashlib.sha256(payload).hexdigest()
    with pytest.raises(CatalogError, match="tag-mismatch"):
        check(json.dumps(document).encode(), SELECT[0], tmp_path, tmp_path)
    release["source_commit"] = asset["source_commit"] = git("rev-parse", "HEAD").decode().strip()
    assert check(json.dumps(document).encode(), SELECT[0], tmp_path, tmp_path)["assets"] == 1
    (tmp_path / asset["name"]).write_bytes(b"wrong")
    with pytest.raises(CatalogError, match="invalid-file"):
        check(json.dumps(document).encode(), SELECT[0], tmp_path, tmp_path)


def test_local_staging(tmp_path):
    stage = runpy.run_path(str(TOOLS / "stage_local.py"))["stage"]

    def git(*args):
        return subprocess.check_output(["git", "-C", str(tmp_path), "-c", "user.name=Test",
                                        "-c", "user.email=t@example.invalid", *args])

    git("init", "--quiet")
    git("commit", "--allow-empty", "--no-gpg-sign", "-m", "fixture")
    git("tag", "--no-sign", "v2")
    template = tmp_path / "example.json"
    kit = tmp_path / "kit.tar"
    kit.write_bytes(b"fixture")
    config = {"contract": 1, "mode": "standard", "commit": git("rev-parse", "HEAD").decode().strip(),
              "kit": kit.name, "kit_sha256": hashlib.sha256(kit.read_bytes()).hexdigest(),
              "source": "source.tar",
              "source_sha256": hashlib.sha256(git("archive", "--format=tar", "HEAD")).hexdigest()}
    template.write_text(json.dumps(config))
    target = tmp_path / "workspace"
    assert stage("v2", template, tmp_path, target, tmp_path)["origin"] == "local-developer"
    assert json.loads((target / "kit.json").read_bytes()) == config
    with pytest.raises(FileExistsError):
        stage("v2", template, tmp_path, target, tmp_path)
    kit.write_bytes(b"altered")
    with pytest.raises(ValueError, match="Kit differs"):
        stage("v2", template, tmp_path, tmp_path / "new", tmp_path)
    assert not (tmp_path / "new").exists()


@pytest.mark.parametrize("response,code", [(429, "access-limited"), (403, "access-limited"),
                                            (302, "download-failed"), (500, "download-failed")])
def test_github_errors(tmp_path, fixture, monkeypatch, response, code):
    monkeypatch.setattr(api, "_PROJECT_ROOT", (fixture / "1.root.json").read_bytes())

    def request(req):
        assert str(req.url) == transport.METADATA + "2.root.json"
        return httpx.Response(response, headers={"Location": "https://invalid.invalid"})

    client = httpx.Client(transport=httpx.MockTransport(request))
    monkeypatch.setattr(transport.httpx, "Client", lambda **kwargs: client)
    with pytest.raises(CatalogError, match=code):
        Catalog(tmp_path).refresh()


def test_github_transport(tmp_path, fixture, monkeypatch):
    monkeypatch.setattr(api, "_PROJECT_ROOT", (fixture / "1.root.json").read_bytes())
    original = httpx.Client

    def request(req):
        if req.url.host == "github.com":
            assert str(req.url).startswith(transport.DOWNLOADS)
            if req.url.path.endswith("2.root.json"):
                return httpx.Response(404)
            return httpx.Response(302, headers={
                "Location": "https://release-assets.githubusercontent.com" + req.url.path})
        assert req.url.host == "release-assets.githubusercontent.com"
        raw = (fixture / req.url.path.rsplit("/", 1)[-1]).read_bytes()
        return httpx.Response(200, stream=httpx.ByteStream(raw))

    monkeypatch.setattr(transport.httpx, "Client",
                        lambda **opts: original(transport=httpx.MockTransport(request), **opts))
    client = Catalog(tmp_path)
    client.refresh()
    assert client.select(channel="preview") is None  # synthetic evidence cannot qualify a real build
    assert client.fetch(*SELECT).read_bytes() == (fixture / "demo-source.txt").read_bytes()
