#!/usr/bin/env python3
"""Verify the ARM SWUpdate profile using only signed synthetic bundles."""

import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("swupdate", type=Path)
    parser.add_argument("target", type=Path, help="Buildroot target root for QEMU's ARM loader")
    parser.add_argument("libraries", type=Path, help="staged ARM SWUpdate libraries")
    parser.add_argument("--qemu", type=Path, required=True)
    args = parser.parse_args()
    swupdate, target, libraries, qemu = (
        arg.resolve(strict=True) for arg in (args.swupdate, args.target, args.libraries, args.qemu)
    )

    with tempfile.TemporaryDirectory(prefix="revival-swu-test-") as directory:
        work = Path(directory)
        runtime = work / "run"
        runtime.mkdir(mode=0o700)
        settings = work / "swupdate.cfg"
        settings.write_text("globals: {};\n")
        for key in ("test", "untrusted"):
            subprocess.run(
                ["openssl", "genpkey", "-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:2048",
                 "-out", work / (key + ".private.pem")], check=True, capture_output=True,
            )
            subprocess.run(
                ["openssl", "pkey", "-in", work / (key + ".private.pem"), "-pubout",
                 "-out", work / (key + ".public.pem")], check=True, capture_output=True,
            )

        payload = work / "fixture-data"
        payload.write_bytes(b"Revival staging data\n")
        (work / "app.json").write_text('{"name":"swu-fixture","version":"1.0"}\n')
        with tarfile.open(work / "payload.tar", "w") as archive:
            archive.add(payload, arcname="app/fixture-data")
        artifacts = ("app.json", "payload.tar")
        expected = {name: hashlib.sha256((work / name).read_bytes()).hexdigest() for name in artifacts}
        description = work / "sw-description"
        signature = work / "sw-description.sig"
        write_probe = work / "must-not-create"

        def describe(handler="dummy", include_hash=True):
            entries = []
            for name in artifacts:
                hash_field = f' sha256 = "{expected[name]}";' if include_hash or name == artifacts[0] else ""
                entries.append(f'{{ filename = "{name}"; type = "{handler}"; path = "{write_probe}";{hash_field} }}')
            description.write_text('software = { version = "1.0"; files = (' + ", ".join(entries) + "); };\n")

        def bundle(name, sign=True, include_signature=True):
            if sign:
                subprocess.run(
                    ["openssl", "dgst", "-sha256", "-sign", work / "test.private.pem",
                     "-out", signature, description], check=True,
                )
            names = [description.name]
            if include_signature:
                names.append(signature.name)
            names.extend(artifacts)
            path = work / (name + ".swu")
            with path.open("wb") as stream:
                subprocess.run(["cpio", "--quiet", "-o", "-H", "crc"], cwd=work, stdout=stream,
                               input=("\n".join(names) + "\n").encode(), check=True)
            return path

        def check(name, path, outcome, key="test", reason=None):
            command = [qemu, "-cpu", "arm926", "-L", target,
                       "-E", f"LD_LIBRARY_PATH={libraries}:{target / 'usr/lib'}",
                       swupdate, "-v", "-c", "-f", settings, "-i", path]
            if key:
                command.extend(("-k", work / (key + ".public.pem")))
            result = subprocess.run(command, cwd=work, env=os.environ | {
                "TMPDIR": str(runtime), "RUNTIME_DIRECTORY": str(runtime), "OPENSSL_CONF": "/dev/null",
            }, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=30)
            assert (result.returncode == 0) == outcome, (name, result.returncode, result.stdout)
            if reason:
                assert reason.casefold() in result.stdout.casefold(), (name, result.stdout)
            assert not write_probe.exists(), "Verifier changed the declared install path"
            print(f"PASS {name}")

        describe()
        good = bundle("valid")
        check("RSA signed bundle, both payload hashes", good, True)
        check("untrusted RSA key", good, False, key="untrusted")
        check("public key required", good, False, key=None)
        check("missing signature", bundle("unsigned", sign=False, include_signature=False), False)
        description.write_text(description.read_text().replace('version = "1.0"', 'version = "2.0"'))
        check("changed description with original signature", bundle("changed-description", sign=False), False)
        describe()
        original = (work / "payload.tar").read_bytes()
        (work / "payload.tar").write_bytes(original[:-1] + bytes([original[-1] ^ 1]))
        check("changed payload with valid CPIO CRC", bundle("changed-payload"), False, reason="hash")
        (work / "payload.tar").write_bytes(original)
        describe(include_hash=False)
        check("signed description missing payload hash", bundle("missing-hash"), False, reason="hash")
        describe(handler="raw")
        check("raw handler unavailable", bundle("raw-handler"), False, reason="handler")


if __name__ == "__main__":
    main()
