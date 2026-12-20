"""One private 16 MiB GET per arm, using the guarded K5 diagnostic runner."""
import argparse
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

import fault_probe
import sites


def reduce_site(original, raw, wire, proof, arm):
    # Reuse all relay, binary, selector, provider and digest checks. The site
    # observer has no control records so an AEAD timing slice is not supplied.
    original(None, wire, proof, arm)
    if raw is None:
        return None
    records = sites.parse_site(raw, 137)
    sites.check([r["message_bytes"] for r in records] == [122960]*136+[65616], "READ geometry")
    result = sites.summarize(records)
    return dict(result, minor=result["thread_minflt"],
                thread_cpu_ns=sum(r["thread_cpu_ns"] for r in records))


def site_folder(*, dir, prefix):
    sites.check(prefix == "b1-probe-", "unexpected batch")
    return tempfile.mkdtemp(dir=dir, prefix="b1-sites-")


def run(provider, probe, expected_sha, paired):
    diag = fault_probe.load(provider)
    for path in (Path(__file__), Path(sites.__file__), Path(__file__).with_name("sites.c")):
        diag.PINS[path] = fault_probe.digest(path)
    # Scope the alternate decoder and output prefix to the imported adapter.
    # No changes to the historical runner, locks, guards or cleanup.
    with patch.object(fault_probe, "reduce_probe", reduce_site), \
         patch.object(fault_probe, "tempfile", SimpleNamespace(mkdtemp=site_folder)):
        fault_probe.run(diag, probe, expected_sha, paired)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider-dir", required=True, type=Path)
    parser.add_argument("--probe", required=True, type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--paired", action="store_true")
    parser.add_argument("--run", action="store_true")
    args = parser.parse_args()
    if args.run:
        run(args.provider_dir.resolve(), args.probe, args.sha256, args.paired)
    else:
        print("Dry run", "8 paired cases" if args.paired else "2 cases with site probe")
