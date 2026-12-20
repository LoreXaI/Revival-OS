#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the actual S1 package guard on synthetic host files only."""
from hashlib import sha256
from pathlib import Path
import subprocess
import tempfile


DAEMON = "usr/libexec/revival/samba-s1/smbd"
FILES = (
    "usr/sbin/smbd",
    "usr/libexec/revival/samba-cesa/smbd",
    "usr/lib/revival/samba-cesa/libgnutls.so.30",
    "usr/lib/libnettle.so.8.10",
    "usr/lib/samba/libcli-smb-common-private-samba.so",
    "usr/lib/samba/libsmbd-base-private-samba.so",
    DAEMON,
    "usr/lib/revival/samba-s1/tx.so",
)


def package_guard():
    source = (Path(__file__).resolve().parents[1] / "revival-smb-read-only").read_text()
    start = source.index("s1_packaged() {")
    body = source[start:source.index("\n}\n", start) + 3]
    if body.count("cd / && sha256sum") != 1:
        raise ValueError("review package guard root")
    return body.replace("cd / && sha256sum", "cd . && sha256sum") + (
        's1_daemon=$1\ns1_manifest=SHA256SUMS\ns1_packaged\n'
    )


def main(root):
    guard = package_guard()

    def fixture(name):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        data = name.encode("ascii")
        path.write_bytes(data)
        return f"{sha256(data).hexdigest()}  {name}\n"

    rows = [fixture(name) for name in FILES]
    (root / DAEMON).chmod(0o700)
    cases = [
        ("complete", rows, True),
        ("prefix", rows[:1], False),
        ("duplicate", rows + rows[:1], False),
        ("substitution", rows[:-1] + rows[:1], False),
        ("extra", rows + [fixture("unlisted")], False),
        ("mismatch", rows[:-1] + ["0" * 64 + rows[-1][64:]], False),
    ]
    for i, name in enumerate(FILES):
        cases.append((f"missing {name}", rows[:i] + rows[i+1:], False))
    cases.append(("restored", rows, True))

    failed = []
    for label, contents, expected in cases:
        (root / "SHA256SUMS").write_text("".join(contents), encoding="ascii")
        result = subprocess.run(["sh", "-c", guard, "guard", DAEMON], cwd=root, timeout=5)
        if result.returncode != (0 if expected else 1):
            failed.append(f"{label} (exit {result.returncode})")
    if failed:
        raise SystemExit(f"FAIL {len(failed)}/{len(cases)}: " + ", ".join(failed))
    print(f"PASS {len(cases)}/{len(cases)} synthetic S1 package checks")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as work:
        main(Path(work))
