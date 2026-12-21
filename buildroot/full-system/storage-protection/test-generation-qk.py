#!/usr/bin/env python3
"""Replay the QK-01 guest receipt offline. No mount, service or hardware access."""
import hashlib
import json
from pathlib import Path
import sys


def verify(result):
    pending_ids = result["pending_ids"]
    assert len(pending_ids) == 2
    completed = result["committed"]
    assert len(completed) == 4
    assert [row["id"] for row in completed[:2]] == pending_ids
    assert [row["current"] for row in completed] == [False, True, True, True]
    assert all(row["capacity_rc"] == 0 and row["policy_match"] for row in completed)
    critical = result["critical"]
    for receipts in (completed, critical):
        ids = [row["id"] for row in receipts]
        assert ids == sorted(set(ids)) and ids[0] > 0
    assert [row["input_uptime"] for row in critical] == [100, 160, 161]
    assert [row["current"] for row in critical] == [False, False, True]
    assert [row["mode"] for row in critical] == ["paused", "shutdown", "paused"]
    assert critical[1] == result["last_confirmed"]
    assert critical[1]["reason"] == "protective-shutdown"
    assert critical[2]["reason"] == "-"


def extract(folder):
    events = (folder / "events").read_bytes()
    remaining = events.decode()
    rows = []
    while remaining.strip():
        row, stop = json.JSONDecoder().raw_decode(remaining.lstrip())
        rows.append(row)
        remaining = remaining.lstrip()[stop:]
    pending, drain, finished, hot = rows
    assert all(row["submit"] for row in pending)
    assert finished["receipts"][:2] == drain["receipts"]
    for history in rows[1:]:
        assert history["receipts"][-1]["id"] == history["evaluated_id"]
    assert not hot.get("shutdown_episode")
    log = (folder / "console").read_text()
    assert "QK_IDLE_DONE" in log and "Kernel panic" not in log
    assert "QK_CLAIM_VERIFIED" in log.splitlines()
    for role in ("health-thermal", "health-sample", "events-sample"):
        assert "last-skip-" + role in log
    result = dict(events_sha256=hashlib.sha256(events).hexdigest(),
                  pending_ids=[row["id"] for row in pending], committed=finished["receipts"],
                  critical=hot["receipts"], last_confirmed=hot["last_confirmed"])
    verify(result)
    return result


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) < 2:
        raise SystemExit("use python3 test-generation-qk.py GUEST_DIR or RECEIPT.json ...")
    for item in map(Path, sys.argv[1:]):
        if item.is_dir():
            print(json.dumps(extract(item), indent=2))
        else:
            verify(json.loads(item.read_bytes()))
            print("PASS", item.name)
