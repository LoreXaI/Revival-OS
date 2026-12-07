#!/usr/bin/env python3
"""Verify offline kit signing with disposable files and generated key pairs."""

import os
from pathlib import Path
import runpy
import shutil
import stat
import subprocess
import sys
import tempfile


HERE = Path(__file__).resolve().parent
SIGN = HERE / "sign-update.py"
SCRIPT = runpy.run_path(str(SIGN))
KERNEL = "6.12.119-revival-fixture"
ROOT_UUID = "11111111-2222-4333-8444-555555555555"
STATE_UUID = "66666666-7777-4888-8999-aaaaaaaaaaaa"
MIB = 1024**2


def call(args, **kwargs):
    result = subprocess.run(args, capture_output=True, text=True, **kwargs)
    if result.returncode:
        raise AssertionError((str(args[0]), result.stderr, result.stdout))
    return result.stdout


def filesystem(path, size, uuid, tree=None):
    with path.open("xb") as stream:
        stream.truncate(size)
    inputs = ["-d", tree] if tree else []
    call(["mke2fs", "-q", "-F", "-t", "ext4", "-U", uuid, *inputs, path])


def fixture(work):
    files = work / "inputs"
    files.mkdir()
    tree = work / "tree"
    (tree / "etc/revival").mkdir(parents=True)
    (tree / "etc/revival/state-uuid").write_text(STATE_UUID + "\n")
    modules = tree / "lib/modules" / KERNEL
    modules.mkdir(parents=True)
    (modules / "modules.dep").write_text("fixture.ko:\n")
    for role in ("candidate", "rollback"):
        (tree / "marker").write_text(f"{role} image fixture\n")
        filesystem(files / f"{role}.ext4", 128 * MIB, ROOT_UUID, tree)
    state = work / "state.ext4"
    filesystem(state, 256 * MIB, STATE_UUID)
    before = work / "incumbent.raw"
    with before.open("xb") as stream:
        stream.truncate(512 * MIB)
    call(["sfdisk", "--quiet", "--no-reread", "--no-tell-kernel", before],
         input="label: gpt\nunit: sectors\nstart=2048,size=262144,type=linux\n"
               "start=264192,size=524288,type=linux\n")
    with before.open("r+b") as output:
        for offset, path in ((MIB, files / "rollback.ext4"), (129 * MIB, state)):
            output.seek(offset)
            with path.open("rb") as source:
                shutil.copyfileobj(source, output, MIB)
    for kind in ("ed25519", "rsa"):
        for label in (kind, "other-" + kind):
            key = work / f"{label}.key.pem"
            options = ["-pkeyopt", "rsa_keygen_bits:2048"] if kind == "rsa" else []
            call(["openssl", "genpkey", "-algorithm", kind.upper(), *options, "-out", key])
            call(["openssl", "pkey", "-in", key, "-pubout", "-out", work / f"{label}.pub.pem"])
    args = {
        "before": before, "candidate": files / "candidate.ext4", "rollback": files / "rollback.ext4",
        "kernel-release": KERNEL,
        "ed25519-key": work / "ed25519.key.pem", "ed25519-public-key": work / "ed25519.pub.pem",
        "rsa-key": work / "rsa.key.pem", "rsa-public-key": work / "rsa.pub.pem",
    }
    return files, args


def signing(output, args):
    options = {**args, "output": output}
    return subprocess.run([sys.executable, SIGN, *(part for key, value in options.items()
                                                   for part in ("--" + key, str(value)))],
                          text=True, capture_output=True, timeout=90)


def expect_failure(function, message):
    try:
        function()
    except ValueError as error:
        assert message in str(error), error
    else:
        raise AssertionError(f"expected a failed verification containing {message!r}")


def modify_cpio(archive, selected):
    # Swap two distinct bytes in a member, preserving its simple CPIO checksum.
    with archive.open("r+b") as stream:
        for _ in range(7):
            header = stream.read(110)
            assert header.startswith(b"070702")
            length = int(header[54:62], 16)
            name = stream.read(int(header[94:102], 16)).rstrip(b"\0")
            start = (stream.tell() + 3) // 4 * 4
            stream.seek(start)
            if name == selected:
                data = stream.read(min(length, 256))
                other = next(index for index, value in enumerate(data) if value != data[0])
                stream.seek(start)
                stream.write(bytes([data[other]]))
                stream.seek(start + other)
                stream.write(data[:1])
                return
            stream.seek(start + (length + 3) // 4 * 4)
    raise AssertionError(f"member absent: {selected!r}")


def run(work):
    files, args = fixture(work)
    output = work / "signed"
    result = signing(output, args)
    assert result.returncode == 0, result.stderr
    assert Path(result.stdout.strip()) == output / "system-update.swu"
    assert stat.S_IMODE(output.stat().st_mode) == 0o700
    assert {path.name for path in output.iterdir()} == {"system-update.swu", "release.json", "release.sig", "SHA256SUMS"}
    assert all(stat.S_IMODE(path.stat().st_mode) == 0o600 for path in output.iterdir())
    call(["sha256sum", "--check", "SHA256SUMS"], cwd=output)
    for name in ("release.json", "release.sig"):
        shutil.copyfile(output / name, files / name)
    check = [sys.executable, SCRIPT["PLANNER"], "verify", files, args["before"], "--kernel-release", KERNEL,
             "--trusted-key", args["ed25519-public-key"]]
    call(check)

    def rejected(name, override, reason):
        destination = work / name
        response = signing(destination, {**args, **override})
        assert response.returncode != 0 and reason in response.stderr, response.stderr
        assert not destination.exists() and not list(work.glob(".revival-sign-*"))

    rejected("bad-ed", {"ed25519-public-key": work / "other-ed25519.pub.pem"}, "does not match")
    rejected("bad-rsa", {"rsa-public-key": work / "other-rsa.pub.pem"}, "does not match")
    encrypted = work / "encrypted.key.pem"
    call(["openssl", "pkey", "-in", args["ed25519-key"], "-aes-256-cbc", "-out", encrypted,
          "-passout", "pass:synthetic-only"])
    rejected("password-encrypted", {"ed25519-key": encrypted}, "unencrypted PEM private key")
    aliased = work / "aliased.ext4"
    aliased.symlink_to(args["candidate"])
    rejected("bad-link", {"candidate": aliased}, "expected a regular file")
    rejected("bad-incumbent", {"rollback": args["candidate"]}, "did not pass planning")
    assert signing(output, args).returncode != 0
    call(["sha256sum", "--check", "SHA256SUMS"], cwd=output)
    source, occupied = work / "staged", work / "occupied"
    source.mkdir()
    occupied.mkdir()
    try:
        SCRIPT["publish"](source, occupied)
    except FileExistsError:
        assert source.is_dir() and occupied.is_dir()
    else:
        raise AssertionError("an existing empty output directory was replaced")

    with (files / "release.json").open("ab") as manifest:
        manifest.write(b" ")
    assert subprocess.run(check, capture_output=True).returncode != 0

    scratch = work / "checks"
    scratch.mkdir()

    def verify(path, key=args["rsa-public-key"]):
        SCRIPT["verify_swu"](path, key, output / "release.json", output / "release.sig", scratch)

    good = output / "system-update.swu"
    expect_failure(lambda: verify(good, work / "other-rsa.pub.pem"), "RSA signature")
    for member, error in ((b"sw-description.sig", "RSA signature"), (b"candidate.ext4.gz", "descriptor")):
        altered = work / "altered.swu"
        shutil.copyfile(good, altered)
        modify_cpio(altered, member)
        expect_failure(lambda: verify(altered), error)
    with altered.open("ab") as archive:
        archive.write(b"extra")
    expect_failure(lambda: verify(altered), "unexpected data")


if __name__ == "__main__":
    os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix="revival-test-sign-") as directory:
        run(Path(directory))
    print("PASS offline signatures, key mismatches, incumbent identity, no-clobber publication and tamper rejection")
