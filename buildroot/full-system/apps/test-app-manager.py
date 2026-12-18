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
import signal
import subprocess
from tempfile import TemporaryDirectory
from unittest.mock import patch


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
    compiler = ["cc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                f'-DAPP_UID={os.getuid()}', f'-DAPP_SWUPDATE="{checker}"',
                f'-DAPP_STATE="{state}"', f'-DAPP_TRUST="{trust}"',
                f'-DAPP_RUN="{runtime}"',
                '-DAPP_AMULE_RUNTIME="/usr/bin/true"',
                '-DAPP_MEDIA_RUNTIME="/usr/bin/true"',
                f'-DAPP_STATE_CHECK="/usr/bin/true"', f'-DAPP_SWUPDATE_CONFIG="{config}"',
                "-I", args.jansson / "include", HERE / "revival-apps.c", args.jansson / "lib/libjansson.a",
                "-lcrypto", "-lz"]
    command(*compiler, "-o", binary)

    def invoke(*args, archive=None, expected=0, manager=binary):
        result = subprocess.run([manager, *args], input=archive, capture_output=True, timeout=30)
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

    # Offline payloads have no priority-aware launcher, even with valid hints.
    manifests = [{"schema": 2}, {"work": {}}, {"schema": 3, "work": {}}]
    manifests.extend({"schema": 2, "work": {"default": value, "workloads": {}}}
                     for value in ("ordinary", "background"))
    for bad in manifests:
        assert invoke("install", archive=bundle("1.2.0", 11, **bad), expected=2)["error"] == "manifest_invalid"
    try:
        builder["work_hints"](builder["PROFILE"], "background", [])
    except ValueError:
        pass
    else:
        raise AssertionError("offline fixtures have no priority-aware launcher")
    materialized("1.1.0", 22)
    command("cc", "-std=c11", "-Wall", "-Wextra", "-Werror", HERE / "test-work-launch.c",
            "-o", work / "priority")
    test_managed_identity(work, args, invoke, key, runtime, state, compiler)
    test_media_work(work, args, invoke, key, runtime, state)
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
        default = builder["work_hints"](builder["AMULE_PROFILE"], "background", [])
        builder["build"](upgrade, metadata | {"version": "3.2.1"} | default, upgraded_payload, key)
        forged = work / "amule-scanner.swu"
        request = {"default": "ordinary", "workloads": {"scanner": "background"}}
        builder["build"](forged, metadata | {"schema": 2, "work": request}, upgraded_payload, key)
        assert invoke("inspect", forged, expected=2)["error"] == "manifest_invalid"
        with (runtime / "revival-amule.service.lock").open("rb") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            assert invoke("install", upgrade, expected=3)["error"] == "amule_stop_required"
            assert invoke("uninstall", "amule", expected=3)["error"] == "amule_stop_required"
        assert invoke("install", upgrade)["app"]["version"] == "3.2.1"
        assert not installed.exists()
        assert invoke("materialize", "amule")["declared_work"] == default["work"]
        assert (installed / ".background").read_bytes() == b"service\n"
        assert marker.read_text() == upgraded_revision
        assert invoke("rollback", "amule")["app"]["version"] == "3.2.0"
        assert not marker.exists()
        invoke("materialize", "amule")
        assert not (installed / ".background").exists()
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


def test_managed_identity(work, args, invoke, key, runtime, state, compiler):
    # Rebind one existing tree format only in a private test binary. The
    # standard manager must reject both signed versions under the new ID.
    identity = "orchid-" + os.urandom(5).hex()
    alternate = work / "test-manager"
    command(*compiler, f'-DAPP_MEDIA_ID="{identity}"', "-o", alternate)

    def manage(*args, **kwargs):
        return invoke(*args, manager=alternate, **kwargs)

    tree = work / identity
    (tree / "licenses").mkdir(parents=True)
    (tree / "licenses/fixture").write_text("Synthetic fixture")
    (tree / "bin").mkdir()
    source = HERE / "test-work-tree.c"
    command(args.arm_cc, "-marm", "-march=armv5te", "-pthread", "-Wall", "-Wextra", "-Werror",
            source, "-o", tree / "bin/minidlnad")
    profile = builder["MEDIA_PROFILE"]
    data = builder["application_tree"](tree, profile)
    manifest = {"schema": 1, "id": identity, "name": "Orchid", "abi": builder["AMULE_ABI"],
                "profile": profile, "requires": ["revival-app-api-v2"]}
    old, upgrade = work / "old.swu", work / "upgrade.swu"
    request = builder["work_hints"](profile, "background", [])
    builder["build"](old, manifest | {"version": "1.0.0"}, data, key)
    builder["build"](upgrade, manifest | {"version": "1.1.0"} | request, data, key)
    for path in (old, upgrade):
        assert invoke("install", path, expected=4)["error"] == "application_incompatible"

    installed = runtime / "revival-apps" / identity / "payload"
    marker = installed / ".background"
    executable = installed / "bin/minidlnad"
    if args.qemu:
        payload = [args.qemu, "-cpu", "arm926", "-L", args.sysroot, executable]
    else:
        payload = [work / "host-tree"]
        command("cc", "-pthread", source, "-o", payload[0])
    probe = work / "priority"
    initial = os.getpriority(os.PRIO_PROCESS, 0)
    background = max(5, initial)

    def launch(expected, fault=None):
        assert executable.read_bytes() == (tree / "bin/minidlnad").read_bytes()
        env = os.environ.copy()
        if fault:
            env[fault] = "1"
        with subprocess.Popen(["cat"], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL) as sibling:
            result = command(probe, marker, *payload, env=env)
            rows = [line.split() for line in result.stdout.decode().splitlines()]
            assert [r[0] for r in rows] == ["service", "child", "grandchild", "thread"], rows
            assert len({r[1] for r in rows[:3]}) == 3 and rows[3][1] == rows[2][1], rows
            assert rows[1][2] == rows[0][1] and rows[2][2] == rows[1][1], rows
            assert all(int(r[3]) == expected for r in rows), rows
            assert os.getpriority(os.PRIO_PROCESS, 0) == initial
            assert os.getpriority(os.PRIO_PROCESS, sibling.pid) == initial
            if fault:
                assert b"priority unavailable" in result.stderr, result

    assert "declared_work" not in manage("inspect", old)["app"]
    manage("install", old)
    assert "declared_work" not in manage("materialize", identity)
    assert not marker.exists()
    launch(initial)
    assert manage("inspect", upgrade)["app"]["declared_work"] == request["work"]
    manage("install", upgrade)
    assert not installed.exists()
    assert manage("materialize", identity)["declared_work"] == request["work"]
    assert marker.read_bytes() == b"service\n"
    launch(background)
    launch(initial, "TEST_NO_GETPRIORITY")
    if initial < 5:
        launch(initial, "TEST_DENY_SETPRIORITY")
    failed = subprocess.run([probe, marker, work / "missing"], capture_output=True, timeout=5)
    assert failed.returncode == 127
    crashed = subprocess.run([probe, marker, "/bin/sh", "-c", "kill -KILL $$"], timeout=5,
                             capture_output=True)
    assert crashed.returncode == -signal.SIGKILL
    # Restart after a failed exec or crash begins from the ordinary supervisor.
    manage("materialize", identity)
    launch(background)
    manage("rollback", identity)
    assert not installed.exists()
    assert "declared_work" not in manage("materialize", identity)
    assert not marker.exists()
    launch(initial)
    manage("uninstall", identity)
    assert not installed.exists()
    (state / "apps/registry" / identity).unlink()
    print("PASS signed new ID, exec, setsid, descendants, thread, sibling, fallback, restart, rollback",
          "ARM926" if args.qemu else "host replica", initial, background, initial)


def test_media_work(work, args, invoke, key, runtime, state):
    tree = args.media_tree
    if not tree:
        tree = work / "media"
        (tree / "licenses").mkdir(parents=True)
        (tree / "licenses/fixture").write_text("Synthetic test fixture")
        (tree / "bin").mkdir()
        command(args.arm_cc, "-marm", "-march=armv5te", "-nostdlib", "-pie", "-Wl,--build-id=none,-s",
                work / "exit-11-armv5te.S", "-o", tree / "bin/minidlnad")
    payload = builder["application_tree"](tree, builder["MEDIA_PROFILE"])
    metadata = {"schema": 2, "id": "media", "name": "Media", "version": "1.1.0",
                "abi": builder["AMULE_ABI"], "profile": builder["MEDIA_PROFILE"],
                "requires": ["revival-app-api-v2"]}
    # The signed envelope cannot add arbitrary scheduler settings, protected
    # classes, unknown workloads or a manufactured launcher marker.
    invalid = [None, {}, {"default": "ordinary", "workloads": {}, "nice": -20}]
    invalid.extend({"default": value, "workloads": {}} for value in (
        "protected", "realtime", "P0", "ordinary\0extra", False, 0, None))
    invalid.extend({"default": base, "workloads": hints} for base, hints in (
        ("ordinary", []),
        ("ordinary", {"scanner": "protected"}), ("ordinary", {"../scanner": "background"}),
        ("ordinary", {"scanner": 7}), ("ordinary", {"scanner": "background", "http": "ordinary"}),
        ("background", {"scanner": "ordinary"}),
    ))
    for i, request in enumerate(invalid):
        attack = work / f"bad-media-{i}.swu"
        builder["build"](attack, metadata | {"work": request}, payload, key)
        assert invoke("install", attack, expected=2)["error"] == "manifest_invalid"
    # Sign duplicate JSON keys verbatim, before any decoder can coalesce them.
    duplicate = work / "duplicate.swu"
    wire = json.dumps(metadata)[:-1] + (
        ',"work":{"default":"ordinary","workloads":{"scanner":"ordinary","scanner":"background"}}}')
    with patch.object(json, "dumps", return_value=wire):
        builder["build"](duplicate, metadata, payload, key)
    assert invoke("install", duplicate, expected=2)["error"] == "manifest_invalid"
    for base, hints in [("P0", []), ("background", ["scanner=ordinary"]),
                        ("ordinary", ["scanner=background"] * 2)]:
        try:
            builder["work_hints"](metadata["profile"], base, hints)
        except ValueError:
            pass
        else:
            raise AssertionError((base, hints))
    forged = work / "forged-marker.swu"
    files = [(".background", b"service\n"), ("bin/minidlnad", (tree / "bin/minidlnad").read_bytes()),
             ("licenses/fixture", b"fixture")]
    builder["build"](forged, metadata | {"work": {"default": "ordinary", "workloads": {}}},
                     gzip.compress(builder["cpio_crc"](files)), key)
    assert invoke("install", forged, expected=2)["error"] == "application_tree_invalid"

    def package(version, *options):
        path = work / f"media-{version}.swu"
        command("python3", HERE / "make-bundle.py", "--id", "media", "--name", "Media",
                "--tree", tree, "--version", version, "--key", key, "--output", path, *options)
        return path

    # Run the same unprivileged launcher logic in a fresh process. The
    # synthetic fixture does not need a privileged mount namespace or a NAS.
    probe = work / "priority"
    marker = runtime / "revival-apps/media/payload/.background"
    initial = os.getpriority(os.PRIO_PROCESS, 0)

    def start(scope, nice):
        observed = command(probe, marker).stdout.decode()
        assert observed == f"{scope} {nice}", observed
        assert os.getpriority(os.PRIO_PROCESS, 0) == initial

    old = package("1.0.0")
    upgrade = package("1.1.0", "--workload", "scanner=background")
    service = package("1.2.0", "--work-class", "background")
    declaration = {"default": "ordinary", "workloads": {"scanner": "background"}}
    assert "declared_work" not in invoke("inspect", old)["app"]
    assert invoke("inspect", upgrade)["app"]["declared_work"] == declaration
    invoke("install", old)
    invoke("materialize", "media")
    start(0, initial)
    invoke("install", upgrade)
    assert invoke("materialize", "media")["declared_work"] == declaration
    assert (marker.parent / "bin/minidlnad").read_bytes() == (tree / "bin/minidlnad").read_bytes()
    assert marker.read_bytes() == b"scanner\n" and marker.stat().st_mode & 0o777 == 0o444
    start(2, initial)
    with (runtime / "revival-media.service.lock").open("rb") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        for action in ("install", "materialize", "rollback", "uninstall"):
            assert invoke(action, service if action == "install" else "media",
                          expected=3)["error"] == "media_stop_required"
    invoke("rollback", "media")
    assert not marker.parent.exists()
    assert "declared_work" not in invoke("materialize", "media")
    start(0, initial)
    invoke("rollback", "media")
    invoke("materialize", "media")
    start(2, initial)
    invoke("install", service)
    invoke("materialize", "media")
    start(1, max(initial, 5))
    assert command("nice", "-n", "10", probe, marker).stdout.decode() == f"1 {min(19, initial + 10)}"
    marker.chmod(0o644)
    start(0, initial)
    marker.unlink()
    marker.symlink_to(tree / "bin/minidlnad")
    start(0, initial)
    invoke("install", package("1.3.0", "--work-class", "background", "--workload", "scanner=background"))
    invoke("materialize", "media")
    start(1, max(initial, 5))
    invoke("install", package("1.4.0", "--work-class", "ordinary", "--workload", "scanner=ordinary"))
    invoke("materialize", "media")
    assert not marker.exists()
    start(0, initial)
    invoke("uninstall", "media")
    assert not marker.parent.exists()
    (state / "apps/registry/media").unlink()
    print("PASS signed work hints, profile limits, launcher nice, service locks and schema 1 rollback")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("arm-cc", "swupdate", "jansson"):
        parser.add_argument("--" + name, required=True, type=lambda value: Path(value).absolute())
    for name in ("qemu", "sysroot", "swupdate-lib", "amule-tree", "media-tree"):
        parser.add_argument("--" + name, type=lambda value: Path(value).absolute())
    args = parser.parse_args()
    if args.qemu and not (args.sysroot and args.swupdate_lib):
        parser.error("--qemu requires --sysroot and --swupdate-lib")
    with TemporaryDirectory(prefix="revival-app-test-") as directory:
        fixture(Path(directory), args)


if __name__ == "__main__":
    main()
