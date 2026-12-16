import gzip
import hashlib
import io
import json
import os
import subprocess
from pathlib import Path

import pytest
from revival_manager.kit.runner import Enrollment, Recipe
from revival_manager.platform import bridge, wsl


def test_setup_requires_consent_before_any_io(monkeypatch):
    monkeypatch.setattr(wsl, "_command", lambda *_: pytest.fail("unapproved command"))
    with pytest.raises(ValueError, match="CONSENT"):
        wsl.setup_wsl("enable", consent=False)
    with pytest.raises(ValueError, match="CONSENT"):
        wsl.setup_wsl("setup", consent=False)


def test_managed_setup_and_resume(monkeypatch, tmp_path):
    exe = tmp_path / "wsl.exe"
    exe.touch()
    root = tmp_path / "spazio à"
    monkeypatch.setattr(wsl, "executable", lambda: exe)
    monkeypatch.setattr(wsl, "_root", lambda: root)
    monkeypatch.setattr(wsl.platform, "system", lambda: "Windows")
    monkeypatch.setattr(wsl.platform, "machine", lambda: "AMD64")
    monkeypatch.setattr(
        wsl, "_owned", lambda: (root / "imported").read_text() == wsl.BASE_SHA256
    )
    monkeypatch.setattr(
        wsl,
        "_download",
        lambda path: path.write_bytes(gzip.compress(b"verified image")),
    )
    monkeypatch.setattr(
        wsl.shutil, "disk_usage", lambda path: type("Disk", (), {"free": 16 << 30})
    )
    monkeypatch.setattr(bridge, "exchange", lambda *args: {"blockers": [], "tools": {}})
    calls = []

    def command(*args, **kwargs):
        calls.append(args)
        result = b""
        if args == ("--list", "--verbose") and any(a[0] == "--import" for a in calls):
            result = "* Revival-Manager  Stopped  2\r\n".encode("utf-16-le")
        if args[0] == "--import":
            assert (
                args[1] == wsl.DISTRO
                and args[3].read_bytes() == b"verified image"
                and args[-1] == "2"
            )
        return subprocess.CompletedProcess(args, 0, result)

    monkeypatch.setattr(wsl, "_command", command)
    assert wsl.setup_wsl("enable", consent=True)["state"] == "restart-required"
    assert wsl.setup_wsl("setup", consent=True)["ready"]
    assert wsl.setup_wsl("setup", consent=True)["ready"]
    assert sum(a[0] == "--import" for a in calls) == 1
    builds = [a for a in calls if wsl.DTC_URL in a]
    assert len(builds) == 2
    for cmd in builds:
        assert cmd[cmd.index("--user") + 1] == "revival"
        assert wsl.DTC_SHA256 in cmd
    assert "PATH=" + wsl.PATH in wsl.guest_command("id", user="root")
    assert not any("--unregister" in a for a in calls)
    monkeypatch.setattr(wsl, "_owned", lambda: False)
    with pytest.raises(ValueError, match="WSL2_UNQUALIFIED"):
        wsl.setup_wsl("setup", consent=True)


def test_wrong_bootstrap_digest(tmp_path, monkeypatch):
    from contextlib import contextmanager

    import httpx

    @contextmanager
    def response(*args, **kwargs):
        yield httpx.Response(
            200, content=b"modified", request=httpx.Request("GET", wsl.BASE)
        )

    monkeypatch.setattr(wsl.httpx, "stream", response)
    with pytest.raises(ValueError, match="IMAGE_DIGEST"):
        wsl._download(tmp_path / "base.tar.gz")


@pytest.mark.parametrize(
    "name", ["/outside", "../outside", "NUL.bin", "a\\b", "a:b", "AUX", "trailing."]
)
def test_guest_output_names(tmp_path, name):
    with pytest.raises(ValueError, match="WSL_OUTPUT_NAME"):
        bridge._receive(io.BytesIO(), tmp_path, {name: [0, "ignored"]})


@pytest.mark.parametrize(("data", "error"), [(b"1", "INTERRUPTED"), (b"12", "DIGEST")])
def test_readback_rejects_truncation_or_corruption(tmp_path, data, error):
    with pytest.raises(ValueError, match=error):
        bridge._receive(
            io.BytesIO(data),
            tmp_path,
            {"usb/usb.img": [2, hashlib.sha256(b"ok").hexdigest()]},
        )


@pytest.mark.skipif(
    "REVIVAL_TEST_PREVIEW_2" not in os.environ or os.name != "posix",
    reason="Local Linux subprocess with real, pinned archives",
)
def test_real_guest_transport(tmp_path, monkeypatch):
    argv = bridge._argv()
    assert argv[argv.index("--user") + 1] == "revival"
    monkeypatch.setattr(bridge, "_argv", lambda: argv[-5:])
    monkeypatch.setattr(bridge, "require_managed", lambda: None)
    folder = tmp_path / "Prova à"
    folder.mkdir()
    host = Path(os.environ["REVIVAL_TEST_PREVIEW_2"])
    sample = json.loads(
        (Path(__file__).parents[2] / "docs/kit-example.json").read_text()
    )
    recipe = Recipe(
        host / sample["source"],
        sample["source_sha256"],
        sample["commit"],
        host / sample["kit"],
        sample["kit_sha256"],
    )
    password = "synthetic test only"
    bridge.windows_identity(folder, "test", password)
    assert {p.name for p in folder.iterdir()} == {"administrator", "device.vault"}
    inv = folder / "ethernet.ini"
    inv.write_text(
        "[eth0]\naddress=02:10:11:12:13:14\nPHYAD: 0\n[eth1]\naddress=02:10:11:12:13:15\nPHYAD: 1\n"
    )
    for mode in ("standard", "update"):
        target = Enrollment(
            folder / "device.vault",
            "test",
            sample["kernel_release"],
            "none",
            inv if mode == "standard" else None,
            512 << 20,
            (folder / "standard/usb/usb.img") if mode == "update" else None,
        )
        steps = []
        report = bridge.windows_prepare(
            recipe, folder / mode, mode, target, password, steps.append
        )
        assert steps[-1] == "wsl-readback"
        assert password not in json.dumps(report)
        assert report["mode"] == mode
        if mode == "update":
            assert (
                "extract-rollback" in steps
                and "signed/system-update.swu" in report["outputs"]
            )


def test_nested_virtualization_is_an_explicit_failure(monkeypatch):
    def failed(*args, **kwargs):
        return subprocess.CompletedProcess(
            args,
            1,
            b"",
            "Wsl/Service/CreateVm/HCS/HCS_E_HYPERV_NOT_INSTALLED".encode("utf-16-le"),
        )

    monkeypatch.setattr(wsl.subprocess, "run", failed)
    with pytest.raises(ValueError, match="WSL_VIRTUALIZATION_UNAVAILABLE"):
        wsl._command("--status")


def test_dtc_requires_separate_strings_after_binary_roundtrip(monkeypatch):
    from revival_manager.platform import _supports_dts_string_lists

    def compiler(argv, *, input, **kwargs):
        if argv[3] == "dts":
            return subprocess.CompletedProcess(argv, 0, b"binary")
        assert input == b"binary"
        return subprocess.CompletedProcess(argv, 0, rendered)

    monkeypatch.setattr(subprocess, "run", compiler)
    rendered = rb'compatible = "revival,host\0revival,test";'
    assert not _supports_dts_string_lists("dtc")
    rendered = b'compatible = "revival,host", "revival,test";'
    assert _supports_dts_string_lists("dtc")
