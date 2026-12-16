import os, json
from pathlib import Path
import pytest
from filelock import FileLock, Timeout
from revival_manager.core import Journal, State, changes
from revival_manager.service import perform
from revival_manager.device import PROFILE
from revival_manager.kit.archive import digest
from revival_manager.secrets import unlock


def test_inventory_journal_and_blocking(tmp_path):
    j = Journal(tmp_path)
    data = dict(model="unknown", system="QTS", version="4", address="192.168.10.31")
    assert not perform(j, "inventory", data)["matched"]
    for op in PROFILE["plans"]:
        result = perform(j, "plan", dict(operation=op))
        assert not result["authorized"] and result["blockers"]
        assert j.events()[0]["state"] == "BLOCKED"
    assert data["address"] not in json.dumps(j.events())
    with pytest.raises(ValueError):
        perform(j, "inventory", dict(data, address="127.0.0.1"))
    assert Journal(tmp_path).get("device")["address"] == data["address"]
    assert j.events()[0]["state"] == "FAILED"


def test_no_replay(tmp_path):
    j = Journal(tmp_path)
    j.record("old", "capture", State.RUNNING, "hash")
    with FileLock(str(tmp_path / "job.lock")), pytest.raises(Timeout):
        perform(j, "plan", dict(operation="install"))
    perform(j, "plan", dict(operation="install"))
    assert [r["state"] for r in j.events() if r["job"] == "old"] == [
        "INTERRUPTED",
        "RUNNING",
    ]
    with pytest.raises(ValueError):
        j.run("verify", {}, lambda: False, bool)
    assert j.events()[0]["state"] == "FAILED"


def test_scoped_evidence():
    assert changes(dict(kernel="a", media="b"), dict(kernel="a", media="c")) == [
        "media"
    ]


def test_readback_and_vault_consent(tmp_path):
    j = Journal(tmp_path / "data")
    f = tmp_path / "in"
    f.write_bytes(os.urandom(5000))
    dest = tmp_path / "out"
    assert perform(j, "capture", dict(source=f.as_posix(), output=dest.as_posix()))[
        "sha256"
    ] == digest(f)
    with pytest.raises(ValueError, match="CONSENT"):
        perform(j, "assembly", {"password": "test-only"})
    assert "test-only" not in json.dumps(j.events())


@pytest.mark.skipif(
    not os.getenv("REVIVAL_TEST_PREVIEW_2"),
    reason="Needs exact archives and dropbearkey",
)
def test_guided(tmp_path):
    j = Journal(tmp_path / "data")
    descriptor = Path(__file__).parents[1] / "docs/kit-example.json"
    template = json.loads(descriptor.read_bytes())
    assets = Path(os.environ["REVIVAL_TEST_PREVIEW_2"])
    password = "synthetic only 212"
    folder = tmp_path / "device"
    params = dict(
        password=password,
        create=True,
        consent=True,
        descriptor=str(descriptor),
        source=str(assets / template["source"]),
        kit=str(assets / template["kit"]),
        mode="standard",
        device="lab",
        panel="none",
        destination=str(folder),
        eth0="02:10:11:12:13:14",
        eth1="02:10:11:12:13:15",
        bytes="536870912",
    )
    with pytest.raises(ValueError, match="INCUMBENT"):
        perform(
            j,
            "configure",
            dict(
                params, mode="update", before=params["source"], rollback=params["kit"]
            ),
        )
    result = perform(j, "configure", params)
    assert b"OPENSSH PRIVATE" in (folder / "administrator").read_bytes()
    with unlock(folder / "device.vault", "lab", password, tmp_path) as keys:
        assert (keys / "host-key").is_file()
    report = perform(
        j,
        "assembly",
        dict(
            config=result["config"],
            mode="standard",
            offline=True,
            password=password,
            consent=True,
        ),
    )
    assert report["scope"] == "offline-assembly"
    assert password not in json.dumps(j.events())


@pytest.mark.skipif(
    not os.getenv("REVIVAL_TEST_PREVIEW_2"), reason="Needs local release"
)
def test_easy_mode(tmp_path):
    import shutil

    j = Journal(tmp_path / "journal")
    descriptor = Path(__file__).parents[1] / "docs/kit-example.json"
    template = json.loads(descriptor.read_bytes())
    folder = tmp_path / "archives"
    folder.mkdir()
    shutil.copyfile(descriptor, folder / "kit.json")
    for key in ("source", "kit"):
        shutil.copyfile(
            Path(os.environ["REVIVAL_TEST_PREVIEW_2"]) / template[key],
            folder / template[key],
        )
    detected = perform(j, "folder", {"folder": str(folder)})
    base = dict(
        **detected,
        mode="standard",
        device="nas",
        panel="none",
        eth0="02:10:11:12:13:14",
        eth1="02:10:11:12:13:15",
        bytes="536870912",
        password="test-only synthetic",
        consent=True,
        create=True,
        parent=str(tmp_path),
    )
    result = perform(j, "quick", base)
    dest = Path(result["folder"])
    signed = perform(
        j,
        "quick",
        dict(
            base,
            mode="update",
            create=False,
            vault=str(dest / "device.vault"),
            before=str(dest / "output/usb/usb.img"),
        ),
    )
    assert "extract-rollback" in signed["report"]["steps"]
    assert "signed/system-update.swu" in signed["report"]["outputs"]


def test_announcements():
    from revival_manager.device.discovery import candidate, SERVICES

    kind = SERVICES[0]
    for label in ("QNAP", "Revival", "Storage"):
        item = candidate(kind, label + "." + kind, "192.168.1.8")
        assert item and not item["verified"] and "model" not in item
    assert candidate(kind, "QNAP." + kind, "8.8.8.8") is None
    assert candidate(kind, "QNAP." + kind, "127.0.0.1") is None
