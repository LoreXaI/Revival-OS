#!/usr/bin/env python3
"""Reconcile the closure diagnostic GETs and export only anonymous SIM-06 rows."""

import argparse
from collections import Counter
import json
from pathlib import Path
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "qualification-8m"))
import exchange
from plan import BASE


PROVIDER_SEQUENCE = [("afalg", 120), ("afalg", 128), ("afalg", 8192),
                     ("software", 120), ("software", 8192), ("afalg", 256)]


def providers(source):
    exchange.require(exchange.read(source/"cleanup.json")["verified"] and
                     not (source/"scope.private.json").exists(), "provider cleanup")
    data = dict(profile="p0-provider", kernel_notes_sha256=exchange.KERNEL, rows=[])
    hashes = {}
    for i, (arm, kib) in enumerate(PROVIDER_SEQUENCE, 1):
        case = source/f"case-{i:02d}"
        proof_path, trace_path = case/"proof.json", case/"trace.txt"
        proof = exchange.read(proof_path)
        expected = Counter({f"{v['event']} {v['message_bytes']}\n".encode():v["events"]
                            for v in proof["proof"]["events"]})
        exchange.require(Counter(trace_path.read_bytes().splitlines(keepends=True)) == expected and
                         exchange.read(case/"negotiate.json")["negotiated_read_write_trans"][0] == kib*1024 and
                         not (case/"attempt.json").exists(), "provider trace and negotiation")
        data["rows"].append(dict(sequence=i,**proof))
        hashes[f"r{i}_proof"] = exchange.sha(proof_path.read_bytes())
        hashes[f"r{i}_trace"] = exchange.sha(trace_path.read_bytes())
    with patch.object(exchange,"PLAN",PROVIDER_SEQUENCE):
        rows = exchange.diag_rows(data)
    return rows, hashes


def write(batch, source, target):
    if batch == "closure-provider":
        rows, hashes = providers(source)
        for i,row in enumerate(rows,1):
            row.update(session_id=batch,run_id=f"r{i}",pair_id=f"{batch}-{row['read_max_bytes']}")
    else:
        rows,hashes,_ = exchange.copy_rows(source)
        exchange.verify_copy(rows)
        for row in rows:
            row.update(session_id=batch,pair_id=f"{batch}-1")
    windows = b"".join(exchange.encode(row) for row in rows)
    tcp = b""
    manifest = exchange.metadata(batch, rows, hashes, windows, tcp)
    manifest["source_base"] = BASE
    target.mkdir()
    for name,value in (("manifest.json",exchange.encode(manifest)), ("windows.jsonl",windows), ("tcp.jsonl",tcp)):
        (target/name).write_bytes(value)
    print(f"{batch} {len(rows)} rows, {exchange.sha((target/'manifest.json').read_bytes())}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch", choices=("closure-provider", "closure-copy-diag"))
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    args = parser.parse_args()
    write(args.batch,args.source,args.target)
