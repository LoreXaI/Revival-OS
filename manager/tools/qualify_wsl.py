"""Manual GitHub-hosted Windows qualification. No local runner or WSL 1 fallback."""

import json
import os
import platform
import re
import secrets
import sys
import tempfile
from pathlib import Path

from revival_manager.catalog import _blob
from revival_manager.catalog.public import _PINS, _SOURCE, _prepare_source, _Transport
from revival_manager.catalog.transport import DOWNLOADS
from revival_manager.kit.archive import digest
from revival_manager.kit.guided import inspect_folder, quick
from revival_manager.platform import wsl

TAG = "v1.0-rc25-preview.2"
KERNEL_SHA = "ffd3207d487386e91d24222a84cfca6ea0242b43e3b211456e69a2744deaffbc"


def require(condition, code):
    if not condition:
        raise ValueError(code)


def fixture(work):
    """Use only the two immutable inputs pinned by this Manager build."""
    folder = work / "kit verificato"
    folder.mkdir()
    pin = _PINS[TAG]
    for item in pin["assets"]:
        if item["role"] not in ("source", "kit"):
            continue
        url = (
            _SOURCE + pin["commit"]
            if item["role"] == "source"
            else DOWNLOADS + TAG + "/" + item["name"]
        )
        path = _blob(
            work / "cache",
            item["sha256"],
            item["size"],
            url,
            _Transport(None, item, lambda _: None),
        )
        path.rename(folder / item["name"])
    _prepare_source(folder, pin["commit"], pin["recipe"])
    metadata = inspect_folder(folder)
    require(metadata["commit"] == pin["commit"], "SOURCE_COMMIT")
    return metadata


def exercise(work, report):
    report["stage"] = "verified-inputs"
    kit = fixture(work)
    report["firmware_commit"] = kit["commit"]
    password = secrets.token_urlsafe(32)
    params = {
        **kit,
        "consent": True,
        "parent": str(work),
        "device": "synthetic-lab",
        "mode": "standard",
        "panel": "none",
        "create": True,
        "bytes": 512 << 20,
        "eth0": "02:10:11:12:13:14",
        "eth1": "02:10:11:12:13:15",
    }

    for mode in ("standard", "update"):
        report["stage"] = mode
        steps = []

        def progress(step, steps=steps):
            steps.append(step)
            print(step)

        result = quick(params, password, progress)
        folder = Path(result["folder"])
        output = folder / "output"
        witness = result["report"]
        require(
            "wsl-transfer" in steps and steps[-1] == "wsl-readback", "BRIDGE_NOT_USED"
        )
        require(
            witness["commit"] == kit["commit"] and witness["mode"] == mode,
            "REPORT_SCOPE",
        )
        require(
            json.loads((output / "report.json").read_bytes()) == witness,
            "REPORT_READBACK",
        )
        require(password not in json.dumps(witness), "PASSPHRASE_IN_REPORT")
        require(
            all(
                digest(output / name) == sha for name, sha in witness["outputs"].items()
            ),
            "HOST_READBACK",
        )
        if mode == "standard":
            require(
                result["new_identity"] and (folder / "administrator").is_file(),
                "MISSING_IDENTITY",
            )
            require(
                digest(output / "rescue/revival-direct.uImage") == KERNEL_SHA,
                "KERNEL_DIGEST",
            )
            require(
                "pack-rescue" in steps
                and (output / "rescue/RootFS1-stock.bin").is_file(),
                "RESCUE_PAIR",
            )
            assembly = json.loads((output / "usb/assembly.json").read_bytes())
            usb = output / "usb/usb.img"
            require(
                usb.stat().st_size == params["bytes"]
                and digest(usb) == assembly["sha256"]["usb.img"],
                "USB_READBACK",
            )
            require(assembly["kernel_release"] == kit["kernel"], "KERNEL_RELEASE")
            params.update(
                mode="update",
                create=False,
                vault=str(folder / "device.vault"),
                before=str(usb),
            )
        else:
            require(
                not result["new_identity"]
                and "extract-rollback" in steps
                and "sign-update" in steps,
                "UPDATE_STEPS",
            )
            signed = json.loads((output / "signed/release.json").read_bytes())
            require(
                signed["images"]["rollback"] == assembly["sha256"]["root.ext4"],
                "INCUMBENT_MISMATCH",
            )
            require(
                signed["images"]["candidate"] == digest(output / "root.ext4"),
                "CANDIDATE_MISMATCH",
            )
            require(
                signed["layout"] == assembly["layout"]
                and signed["state_uuid"] == assembly["state_uuid"],
                "STATE_MISMATCH",
            )
            require(
                (output / "signed/system-update.swu").stat().st_size > 0,
                "BUNDLE_MISSING",
            )
        report[mode] = {"steps": steps, "files_verified": len(witness["outputs"])}


def check(report):
    report["stage"] = "host"
    require(
        sys.platform == "win32"
        and os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted"
        and os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch",
        "MANUAL_HOSTED_WINDOWS_REQUIRED",
    )
    require(wsl.executable().is_file(), "WSL_MISSING")
    for option in ("--version", "--status"):
        result = wsl._command(option)
        print(
            option,
            result.returncode,
            result.stdout.replace(b"\0", b"").decode(errors="replace")[:600],
        )
    report["stage"] = "setup"
    status = wsl.setup_wsl("setup", consent=True, progress=print)
    require(status["ready"] and status["backend"] == "wsl2", "GUEST_PREFLIGHT_FAILED")
    require(status["tools"]["dtc"].endswith(" 1.7.2"), "DTC_NOT_SELECTED")
    wsl.require_managed()
    report["stage"] = "guest"
    guest = wsl._command(
        *wsl.guest_command(
            "/usr/bin/python3",
            "-I",
            "-c",
            "import os,platform;print(os.geteuid(),platform.release())",
        )
    )
    require(guest.returncode == 0, "GUEST_START_FAILED")
    uid, kernel = guest.stdout.decode().strip().split()
    require(int(uid) > 0 and "wsl2" in kernel.lower(), "EXPECTED_NONROOT_WSL2")
    report.update(kernel=kernel, rootfs_sha256=wsl.BASE_SHA256, tools=status["tools"])
    with tempfile.TemporaryDirectory(prefix="Revival prova à ") as temp:
        exercise(Path(temp), report)
    report.update(status="passed", stage="completed")


def main():
    report = {
        "schema": 1,
        "manager_commit": os.getenv("GITHUB_SHA"),
        "host": platform.version(),
        "image": os.getenv("ImageVersion"),
        "status": "failed",
        "firmware": TAG,
        "scope": "hosted Windows WSL 2 synthetic file assembly and signing only",
    }
    try:
        check(report)
        code = 0
    except Exception as exc:  # noqa: BLE001 - never include private paths or material in artifacts
        error = str(exc)
        report["error"] = (
            error
            if re.fullmatch(
                r"[A-Z][A-Z_0-9]{1,70}|KIT_STEP_FAILED [a-z0-9-]+ \([-0-9]+\)", error
            )
            else type(exc).__name__
        )
        if report["error"] in (
            "WSL_VIRTUALIZATION_UNAVAILABLE",
            "WSL_UNAVAILABLE",
            "WSL_MISSING",
        ):
            report["status"] = "blocked"
            print(
                "::error::WSL 2 cannot start. Check nested virtualization, Virtual Machine Platform and WSL on this runner. No Windows qualification."
            )
        code = 1
    text = json.dumps(report, indent=2)
    print(text)
    Path("wsl-evidence.json").write_text(text + "\n", encoding="utf-8")
    if summary := os.getenv("GITHUB_STEP_SUMMARY"):
        with Path(summary).open("a", encoding="utf-8") as handle:
            handle.write(
                f"## Windows WSL 2 · {report['status']}\n\nStage **{report['stage']}** · {report.get('error', TAG)}\n\nSynthetic files only. No NAS or physical media.\n"
            )
    return code


if __name__ == "__main__":
    raise SystemExit(main())
