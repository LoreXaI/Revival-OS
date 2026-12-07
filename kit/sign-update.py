#!/usr/bin/env python3
"""Sign an offline two-partition Revival system update with separately trusted keys."""

import argparse
import ctypes
import hashlib
import os
from pathlib import Path
import runpy
import shutil
import signal
import subprocess
import sys
import tempfile
from contextlib import ExitStack


SYSTEM = Path(__file__).resolve().parents[1] / "buildroot/full-system"
PLANNER = SYSTEM / "usb-release-update.py"
ASSEMBLER = SYSTEM / "swupdate/make-system-bundle.py"
plan_tools = runpy.run_path(str(PLANNER))
bundle_tools = runpy.run_path(str(ASSEMBLER))
MEMBERS = ("release.json", "release.sig", "candidate.ext4.gz", "rollback.ext4.gz")
ED25519 = bytes.fromhex("302a300506032b6570032100")
BUNDLE = "system-update.swu"
CHUNK = 1 << 20
AT_FDCWD = -100
RENAME_NOREPLACE = 1


def command(args, failure, *, details=False, **kwargs):
    try:
        return subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, start_new_session=True,
                              check=True, **kwargs).stdout
    except subprocess.CalledProcessError as error:
        if details and error.stderr:
            failure += "\n" + error.stderr.decode(errors="replace").strip()
        raise ValueError(failure) from None


def fd_path(stream):
    # The assembler starts OpenSSL in a grandchild that closes inherited fds.
    return f"/proc/{os.getpid()}/fd/{stream.fileno()}"


def key_pair(private, public, kind):
    if not 0 < os.fstat(private.fileno()).st_size <= 65536 or not 0 < os.fstat(public.fileno()).st_size <= 8192:
        raise ValueError(f"{kind}: key file size out of range")
    supplied = command(["openssl", "pkey", "-pubin", "-in", fd_path(public), "-pubout", "-outform", "DER"],
                       f"{kind}: expected a trusted PEM public key")
    derived = command(["openssl", "pkey", "-in", fd_path(private), "-passin", "pass:",
                       "-pubout", "-outform", "DER"], f"{kind}: expected a readable unencrypted PEM private key")
    if supplied != derived:
        raise ValueError(f"{kind}: private key does not match the trusted public key")
    if kind == "Ed25519":
        if len(derived) != 44 or not derived.startswith(ED25519):
            raise ValueError("the release key pair must use Ed25519")
    else:
        command(["openssl", "rsa", "-in", fd_path(private), "-passin", "pass:", "-check", "-noout"],
                "the outer update key pair must use RSA")


def file_hash(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def archive_member(stream, inode, name, limit, capture=False):
    header = stream.read(110)
    if not header.startswith(b"070702") or len(header) != 110:
        raise ValueError("invalid or truncated SWUpdate CPIO header")
    length = int(header[54:62], 16)
    checksum = int(header[102:110], 16)
    if not (0 < length <= limit if limit else length == 0):
        raise ValueError(f"invalid SWUpdate member length: {name}")
    expected = bundle_tools["cpio_header"](inode, name, length, checksum)
    if header + stream.read(len(expected) - len(header)) != expected:
        raise ValueError(f"unexpected SWUpdate member, metadata or order: {name}")
    digest, crc, data = hashlib.sha256(), 0, bytearray()
    remaining = length
    while remaining:
        chunk = stream.read(min(CHUNK, remaining))
        if not chunk:
            raise ValueError(f"truncated SWUpdate member: {name}")
        remaining -= len(chunk)
        digest.update(chunk)
        crc += sum(chunk)
        if capture:
            data.extend(chunk)
    padding = -length % 4
    if crc & 0xFFFFFFFF != checksum or stream.read(padding) != bytes(padding):
        raise ValueError(f"invalid SWUpdate member checksum or padding: {name}")
    return digest.hexdigest(), bytes(data)


def verify_swu(path, trusted_rsa_key, manifest, signature, scratch):
    """Verify the exact CPIO profile, all enclosed hashes and the RSA signature."""
    limit = bundle_tools["MAX_BUNDLE"]
    with path.open("rb") as stream:
        if not 0 < os.fstat(stream.fileno()).st_size <= limit:
            raise ValueError("SWUpdate bundle size out of range")
        _, description = archive_member(stream, 1, "sw-description", 4096, capture=True)
        _, signed = archive_member(stream, 2, "sw-description.sig", 4096, capture=True)
        hashes = [archive_member(stream, index, name, bound)[0] for index, (name, bound) in
                  enumerate(zip(MEMBERS, (16384, 64, limit, limit)), 3)]
        archive_member(stream, 7, "TRAILER!!!", 0)
        trailer = -stream.tell() % 512
        if stream.read(trailer + 1) != bytes(trailer):
            raise ValueError("unexpected data at the end of the SWUpdate bundle")
    if hashes[:2] != [file_hash(manifest), file_hash(signature)]:
        raise ValueError("SWUpdate bundle does not contain the verified release manifest and signature")
    rows = [f'  {{ filename = "{name}"; type = "dummy"; sha256 = "{digest}"; }}'
            for name, digest in zip(MEMBERS, hashes)]
    expected = ('software = {\n version = "1.0";\n files: (\n' + ",\n".join(rows) + "\n );\n};\n").encode()
    if description != expected:
        raise ValueError("the SWUpdate descriptor does not match the enclosed members")
    descriptor, rsa_signature = scratch / "sw-description", scratch / "sw-description.sig"
    descriptor.write_bytes(description)
    rsa_signature.write_bytes(signed)
    command(["openssl", "dgst", "-sha256", "-verify", trusted_rsa_key, "-sigopt", "rsa_padding_mode:pkcs1",
             "-signature", rsa_signature, descriptor], "SWUpdate RSA signature did not verify")


def publish(source, destination):
    """Publish a complete directory without replacing a concurrently created path."""
    rename = getattr(ctypes.CDLL(None, use_errno=True), "renameat2", None)
    if rename is None:
        raise ValueError("the Linux host must support renameat2 for atomic publication")
    rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    rename.restype = ctypes.c_int
    if rename(AT_FDCWD, os.fsencode(source), AT_FDCWD, os.fsencode(destination), RENAME_NOREPLACE):
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), destination)


def sign(args):
    if not args.output.name or args.output.name == "..":
        raise ValueError("expected a new output directory")
    destination = args.output.parent.resolve(strict=True) / args.output.name
    if os.path.lexists(destination):
        raise ValueError("the output directory must not already exist")
    before_path = args.before.absolute()
    with tempfile.TemporaryDirectory(prefix=".revival-sign-", dir=destination.parent) as temp:
        work = Path(temp)
        roots, output = work / "roots", work / "output"
        roots.mkdir(mode=0o700)
        output.mkdir(mode=0o700)
        with ExitStack() as stack:
            regular = plan_tools["regular"]
            before = stack.enter_context(regular(before_path))
            for name, path in (("ed25519", args.ed25519_key), ("rsa", args.rsa_key)):
                secret = stack.enter_context(regular(path))
                public = stack.enter_context(regular(getattr(args, name + "_public_key")))
                key_pair(secret, public, "Ed25519" if name == "ed25519" else "RSA")
                if name == "ed25519":
                    ed_key, ed_public = fd_path(secret), work / "release-public.pem"
                    ed_public.write_bytes(command(["openssl", "pkey", "-pubin", "-in", fd_path(public), "-pubout"],
                                                  "could not read the trusted Ed25519 public key"))
                else:
                    rsa_key, rsa_public = fd_path(secret), fd_path(public)
            for role in ("candidate", "rollback"):
                image = stack.enter_context(regular(getattr(args, role)))
                if os.fstat(image.fileno()).st_size != bundle_tools["ROOT_BYTES"]:
                    raise ValueError(f"{role} root image must be 128 MiB")
                with (roots / f"{role}.ext4").open("xb") as staged:
                    shutil.copyfileobj(image, staged, CHUNK)
            context = [roots, before_path, "--kernel-release", args.kernel_release]
            manifest, signature = roots / "release.json", roots / "release.sig"
            manifest.write_bytes(command([sys.executable, PLANNER, "plan", *context],
                                         "USB update layout or root images did not pass planning", details=True))
            command(["openssl", "pkeyutl", "-sign", "-rawin", "-inkey", ed_key, "-passin", "pass:",
                     "-in", manifest, "-out", signature], "Ed25519 release signature failed")
            command([sys.executable, PLANNER, "verify", *context, "--trusted-key", ed_public],
                    "signed release did not pass USB image verification", details=True)
            command([sys.executable, ASSEMBLER, roots, ed_public, rsa_key, output / BUNDLE],
                    "could not assemble the signed SWUpdate bundle", env={**os.environ, "TMPDIR": str(work)})
            verify_swu(output / BUNDLE, rsa_public, manifest, signature, work)
            if not os.path.samestat(os.fstat(before.fileno()), before_path.lstat()):
                raise ValueError("the offline USB image path changed")
            shutil.copyfile(manifest, output / manifest.name)
            shutil.copyfile(signature, output / signature.name)
        names = (BUNDLE, "release.json", "release.sig")
        (output / "SHA256SUMS").write_text("".join(f"{file_hash(output / name)}  {name}\n" for name in names),
                                           encoding="ascii")
        for path in output.iterdir():
            path.chmod(0o600)
            with path.open("rb") as stream:
                os.fsync(stream.fileno())
        directory = os.open(output, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
        publish(output, destination)
    return destination


def interrupted(_signal, _frame):
    raise KeyboardInterrupt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", type=Path, required=True, help="regular offline GPT disk image of the incumbent USB")
    parser.add_argument("--candidate", type=Path, required=True, help="candidate ext4 p1 image")
    parser.add_argument("--rollback", type=Path, required=True, help="ext4 image identical to the incumbent p1")
    parser.add_argument("--kernel-release", required=True, help="exact release of the kernel already in service")
    for kind in ("ed25519", "rsa"):
        parser.add_argument(f"--{kind}-key", type=Path, required=True, help="unencrypted signing key in PEM format")
        parser.add_argument(f"--{kind}-public-key", type=Path, required=True, help="independently trusted PEM public key")
    parser.add_argument("--output", type=Path, required=True, help="new directory in an existing parent")
    args = parser.parse_args()
    os.umask(0o077)
    signal.signal(signal.SIGTERM, interrupted)
    try:
        destination = sign(args)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Could not sign the update. {error}\n")
    except KeyboardInterrupt:
        parser.exit(130, "Signing interrupted.\n")
    print(destination / BUNDLE)


if __name__ == "__main__":
    main()
