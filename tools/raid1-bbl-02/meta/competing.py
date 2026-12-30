#!/usr/bin/env python3
"""SPDX-License-Identifier: GPL-3.0-or-later
Check ambiguity and archived mdadm partial writes with synthetic files only.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from check import SMALL, PAGE, UUID, check, checksum, member, put, sample, stage


def run(cmd, root, guest):
    pair = [root / f"member{i}" for i in (0, 1)]
    count = 0

    def observe(verb, expected, folder):
        nonlocal count
        p = subprocess.run([*cmd, verb, *pair, folder], capture_output=True,
                           timeout=12, text=True)
        count += 1
        if expected == "refused":
            check(p.returncode == 1 and not p.stdout, (verb, p))
            return ""
        check(p.returncode == 0 and p.stdout.count("\n") == 1, (verb, p))
        status, token, uuid = p.stdout.split()
        check(status == expected, (verb, p))
        if expected != "unsupported":
            check(uuid == UUID and len(token) == 64 and int(token, 16), verb)
        return token

    empty = root / "empty"
    empty.mkdir(mode=0o700)
    for version in (10, 12):
        recorded = root / f"recorded{version}"
        recorded.mkdir(mode=0o700)
        for i, path in enumerate(pair):
            stage(path, SMALL, member(i, version=version, ready=version == 12),
                  version=version)
        if version == 10:
            observe("save", "legacy", recorded)
        for i, path in enumerate(pair):
            # Same array UUID and newer creation time, at the MD 1.1 offset.
            header = member(i, version=12)
            put(header, 64, "Q", 12345)
            put(header, 144, "Q", 0)
            checksum(header)
            with path.open("r+b") as f:
                for damage in (False, True):
                    if damage:
                        header[216] ^= 1
                    f.seek(0)
                    f.write(header)
                    f.flush()
                    observe("plan", "unsupported", empty)
                    observe("save", "refused", empty)
                    check(not list(empty.iterdir()), "unexpected archive")
                    if version == 10:
                        observe("reconcile", "refused", recorded)
                f.seek(0)
                f.write(bytes(PAGE))
            observe("plan", "legacy" if version == 10 else "ready", empty)
    failures = []
    if guest:
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "md"))
        from replay import receipt, metadata_failure
        for i in (0, 1):
            case = f"sb{i}"
            _, text = receipt(guest / case, "meta-fault.sh", case)
            metadata_failure(text, (guest / case / "trace").read_text())
            folder = root / case
            folder.mkdir(mode=0o700)
            for tag in ("exact", case):
                for j, path in enumerate(pair):
                    blob = sample(guest / tag / path.name, SMALL)
                    if tag == case:
                        source = "exact" if i == j else "exact-migrate"
                        check(blob == sample(guest / source / path.name, SMALL), case)
                    stage(path, SMALL, blob[PAGE:], blob[:PAGE])
                if tag == "exact":
                    token = observe("save", "legacy", folder)
            check(observe("plan", "mixed", folder) == token, case)
            observe("save", "refused", empty)
            observe("verify", "refused", folder)
            check(observe("reconcile", "mixed", folder) == token, case)
            failures.append(case)
    return dict(result="pass", calls=count, competing_v11=[10, 12],
                replayed_partial_rc0=failures)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--guest", type=Path)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    check(args.command, "supply fixture command")
    os.umask(0o077)
    with tempfile.TemporaryDirectory() as tmp:
        print(json.dumps(run(args.command, Path(tmp), args.guest), sort_keys=True))
