#!/usr/bin/env python3
"""Verify the offline package lifecycle with the real SWUpdate verifier."""

import argparse
import fcntl
import gzip
import hashlib
import json
import os
from pathlib import Path
import runpy
import shlex
import shutil
import subprocess
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
builder = runpy.run_path(str(HERE / "make-bundle.py"))


def command(*args, **kwargs):
    return subprocess.run(args, check=True, timeout=60, capture_output=True, **kwargs)


def fixture(work, args):
    state = work / "state"
    state.mkdir(mode=0o700)
    runtime = work / "run"
    runtime.mkdir(mode=0o755)
    key, wrong_key, trust = (work / name for name in ("sign.pem", "wrong.pem", "trust.pem"))
    for private in (key, wrong_key):
        command("openssl", "genpkey", "-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:2048", "-out", private)
    command("openssl", "pkey", "-in", key, "-pubout", "-out", trust)
    trust.chmod(0o644)
    checker = work / "verifier"
    verifier = [str(args.swupdate)]
    if args.qemu:
        verifier = [str(args.qemu), "-cpu", "arm926", "-L", str(args.sysroot),
                    "-E", f"LD_LIBRARY_PATH={args.swupdate_lib}", str(args.swupdate)]
    checker.write_text("#!/bin/sh\nexec " + shlex.join(verifier) + ' "$@"\n')
    checker.chmod(0o700)
    config = work / "app-swupdate.cfg"
    config.write_bytes((HERE / config.name).read_bytes())
    config.chmod(0o644)
    binary = work / "revival-apps"
    command("cc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
            f'-DAPP_UID={os.getuid()}', f'-DAPP_SWUPDATE="{checker}"',
            f'-DAPP_STATE="{state}"', f'-DAPP_TRUST="{trust}"',
            f'-DAPP_RUN="{runtime}"',
            '-DAPP_AMULE_RUNTIME="/usr/bin/true"',
            f'-DAPP_STATE_CHECK="/usr/bin/true"', f'-DAPP_SWUPDATE_CONFIG="{config}"',
            "-I", args.jansson / "include", HERE / "revival-apps.c", args.jansson / "lib/libjansson.a",
            "-lcrypto", "-lz", "-o", binary)

    def invoke(*args, archive=None, expected=0):
        result = subprocess.run([binary, *args], input=archive, capture_output=True, timeout=30)
        assert result.returncode == expected, (args, result)
        return json.loads(result.stdout)

    def elf(code, arch="armv5te"):
        assembly = work / f"exit-{code}-{arch}.S"
        binary = assembly.with_suffix("")
        assembly.write_text(f".syntax unified\n.arm\n.global _start\n_start:\n"
                            f"  mov r0, #{code}\n  mov r7, #1\n  svc #0\n"
                            '.section .note.GNU-stack,"",%progbits\n')
        command(args.arm_cc, "-marm", f"-march={arch}", "-nostdlib", "-static", "-no-pie",
                "-Wl,--build-id=none,-s", assembly, "-o", binary)
        return binary.read_bytes()

    def bundle(version, code, signer=key, *, arch="armv5te", executable=None, **override):
        destination = work / f"bundle-{len(list(work.glob('bundle-*')))}.swu"
        metadata = {"schema": 1, "id": "fixture-app", "name": "Applicazione di prova", "version": version,
                    "abi": builder["ABI"], "profile": builder["PROFILE"], "requires": ["revival-app-api-v1"]}
        builder["build"](destination, metadata | override, executable or elf(code, arch), signer)
        return destination.read_bytes()

    def materialized(version, code):
        state = invoke("materialize", "fixture-app")
        path = runtime / "revival-apps/fixture-app/app.elf"
        assert state == {"schema": 1, "id": "fixture-app", "version": version, "path": str(path)}, state
        assert path.stat().st_mode & 0o777 == 0o555 and path.read_bytes() == elf(code)
        if args.qemu:
            process = subprocess.run([args.qemu, "-cpu", "arm926", path], capture_output=True, timeout=5)
            assert process.returncode == code, process
        return path

    first = bundle("1.0.0", 11)
    second = bundle("1.1.0", 22)
    assert invoke("list") == {"schema": 1, "apps": []}
    assert not (state / "apps").exists()
    inspection = invoke("inspect", archive=first)["app"]
    assert inspection["version"] == "1.0.0" and not inspection["installed"], inspection
    assert inspection["abi"] == builder["ABI"] and inspection["requires"] == ["revival-app-api-v1"], inspection
    assert invoke("list")["apps"] == []
    assert invoke("install", archive=bundle("1.0.0", 11, wrong_key), expected=2)["error"] == "package_signature_invalid"
    assert invoke("install", archive=bundle("1.0.0", 11, requires=["unknown"]), expected=4)["error"] == "application_incompatible"
    assert invoke("install", archive=bundle("1.0.0", 11, arch="armv7-a"), expected=4)["error"] == "application_incompatible"
    assert not builder["armv5_file"](work / "exit-11-armv7-a")
    oversized = elf(11).ljust(builder["MAX_PAYLOAD"] + 1, b"\0")
    assert invoke("inspect", archive=bundle("1.0.0", 11, executable=oversized), expected=2)["error"] == "package_format_invalid"
    assert invoke("install", archive=first[:-513], expected=2)["error"] == "package_format_invalid"
    modified = first.replace(b'type = "dummy"', b'type = "raw  "', 1)
    assert invoke("install", archive=modified, expected=2)["error"] == "package_policy_invalid"
    assert invoke("install", archive=first)["app"]["version"] == "1.0.0"
    running_artifact = materialized("1.0.0", 11)
    saved_data = state / "apps/data/fixture-app/preferences"
    saved_data.write_bytes(b"persistente")
    assert invoke("install", archive=second)["app"]["previous_version"] == "1.0.0"
    assert not running_artifact.exists()
    materialized("1.1.0", 22)
    assert invoke("install", archive=first, expected=3)["error"] == "version_conflict"
    previous = state / "apps/packages/fixture-app/1.0.0.swu"
    assert previous.read_bytes() == first
    previous.write_bytes(first[:1024])
    assert invoke("rollback", "fixture-app", expected=2)["error"] == "package_format_invalid"
    assert invoke("list")["apps"][0]["version"] == "1.1.0"
    assert running_artifact.exists()
    previous.write_bytes(first)
    assert invoke("rollback", "fixture-app")["app"]["version"] == "1.0.0"
    assert not running_artifact.exists()
    materialized("1.0.0", 11)
    assert invoke("rollback", "fixture-app")["app"]["version"] == "1.1.0"
    materialized("1.1.0", 22)
    assert not invoke("uninstall", "fixture-app")["app"]["installed"]
    assert not running_artifact.exists()
    assert invoke("materialize", "fixture-app", expected=3)["error"] == "app_not_installed"
    assert not list((state / "apps/packages/fixture-app").iterdir())
    assert saved_data.read_bytes() == b"persistente"
    assert invoke("install", archive=first, expected=3)["error"] == "version_conflict"
    assert invoke("install", archive=second)["app"]["version"] == "1.1.0"
    assert saved_data.read_bytes() == b"persistente"
    assert not (state / "apps/staging/upload.swu").exists()
    if args.amule_tree:
        amule_payload = builder["amule_payload"](args.amule_tree)
        metadata = {"schema": 1, "id": "amule", "name": "aMule", "version": "3.2.0",
                    "abi": builder["AMULE_ABI"], "profile": builder["AMULE_PROFILE"],
                    "requires": ["revival-app-api-v2"]}
        a = work / "amule.swu"
        builder["build"](a, metadata, amule_payload, key)
        inspect = invoke("inspect", a)["app"]
        assert inspect["id"] == "amule" and inspect["profile"] == builder["AMULE_PROFILE"]
        malformed = work / "amule-malformed.swu"
        builder["build"](malformed, metadata, gzip.compress(b"not an application archive"), key)
        assert invoke("install", malformed, expected=2)["error"] == "application_tree_invalid"
        assert invoke("install", a)["app"]["version"] == "3.2.0"
        result = invoke("materialize", "amule")
        installed = runtime / "revival-apps/amule/payload"
        assert Path(result["path"]) == installed and (installed / ".version").read_text() == "3.2.0\n"
        assert (installed / "bin/amuled").read_bytes() == (args.amule_tree / "bin/amuled").read_bytes()
        assert (installed / "share/amuleapi-static/index.html").stat().st_mode & 0o777 == 0o444
        marker = installed / ".asset-revision"
        original_revision = hashlib.sha256(amule_payload).hexdigest() + "\n"
        assert marker.read_text() == original_revision and marker.stat().st_mode & 0o777 == 0o444
        data_dir = state / "apps/data/amule"
        state_file = data_dir / "settings"
        state_file.write_text("persistent")
        upgrade = work / "amule-upgrade.swu"
        upgraded_tree = shutil.copytree(args.amule_tree, work / "upgraded-tree")
        upgraded_asset = upgraded_tree / "share/amuleapi-static/js/api.js"
        upgraded_asset.chmod(0o644)
        with upgraded_asset.open("ab") as asset:
            asset.write(b"\n/* Asset revision test */\n")
        upgraded_payload = builder["amule_payload"](upgraded_tree)
        upgraded_revision = hashlib.sha256(upgraded_payload).hexdigest() + "\n"
        assert upgraded_revision != original_revision
        builder["build"](upgrade, metadata | {"version": "3.2.1"}, upgraded_payload, key)
        with (runtime / "revival-amule.service.lock").open("rb") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            assert invoke("install", upgrade, expected=3)["error"] == "amule_stop_required"
            assert invoke("uninstall", "amule", expected=3)["error"] == "amule_stop_required"
        assert invoke("install", upgrade)["app"]["version"] == "3.2.1"
        assert not installed.exists()
        invoke("materialize", "amule")
        assert marker.read_text() == upgraded_revision
        assert invoke("rollback", "amule")["app"]["version"] == "3.2.0"
        assert not marker.exists()
        invoke("materialize", "amule")
        assert marker.read_text() == original_revision
        assert not invoke("uninstall", "amule")["app"]["installed"]
        assert not installed.exists() and state_file.read_text() == "persistent"
        (state / "apps/registry/amule").unlink()
        print("PASS signed aMule tree, malformed package, running service guard, asset revision, upgrade, rollback and data retention")
    registry = state / "apps/registry"
    (registry / "fixture-app").unlink()
    for index in range(32):
        record = registry / (f"a{index:02d}" + "a" * 29)
        record.write_text(json.dumps({"schema": 1, "name": '"' * 64, "highest": "65535.65535.65535",
                                      "current": "65535.65535.65535", "previous": "65534.65535.65535"}))
        record.chmod(0o600)
    maximum = command(binary, "list").stdout
    assert len(json.loads(maximum)["apps"]) == 32 and len(maximum) == 8534, len(maximum)
    print("PASS signed SWU lifecycle, rollback materialization, invalidation, tampering and persistent app data")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("arm-cc", "swupdate", "jansson"):
        parser.add_argument("--" + name, required=True, type=lambda value: Path(value).absolute())
    for name in ("qemu", "sysroot", "swupdate-lib", "amule-tree"):
        parser.add_argument("--" + name, type=lambda value: Path(value).absolute())
    args = parser.parse_args()
    if args.qemu and not (args.sysroot and args.swupdate_lib):
        parser.error("--qemu requires --sysroot and --swupdate-lib")
    with TemporaryDirectory(prefix="revival-app-test-") as directory:
        fixture(Path(directory), args)


if __name__ == "__main__":
    main()
