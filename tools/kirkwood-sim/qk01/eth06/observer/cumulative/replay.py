"""Replay public QK-01 multi-GET projections. No hardware provider inference."""
from hashlib import sha256
import json
from pathlib import Path
import sys

from .session import measure
from .. import app_v2 as base

ROOT = "f84e7320300dc3f706383d9da3c0f14327514caa1ff747437447821bc6e63794"
DSO = {"A": "9d021320e7a89860dded4e09bedfd49477c44c97a62933fe8f60a963c58f3c1e",
       "B": "6606ecf61ce54b8b0c3f5b6a21521421e07b8216d770fe899c1a74bd7dcf8327"}
SERVER = "3f59253ddf403bc37a519322bcd51d3de6faccf709a4aa6a7860977f332db48f"
CLIENT = "05b8a3f871e5748a2a3dcba73cc3ec1e33255a3187922058f15aa4d20737821c"
DOSES = (1, 5, 10, 20)


def check(valid, label):
    if not valid:
        raise ValueError(label)


def reduce_arm(row):
    arm, n = row["arm"], row["gets"]
    check(arm in DSO and type(n) is int and n in DOSES, "arm/dose")
    check(row["provider"] is None and row["fit_allowed"] is False, "scope")
    check(all(row[k] is True for k in ("complete", "exited", "stopped",
          "pid_start_continuity", "guest_socket_stable", "one_client_socket_at_edges")),
          "session/closure")
    pins = row["pins"]
    check(pins["dso"] == DSO[arm] and pins["p1"] == ROOT and
          pins["smbd"] == SERVER and row["client_sha256"] == CLIENT, "build")
    check(row["raw_verified"] is (not (arm == "A" and n == 1)), "archive")
    check(len(row["blocks"]) == n and len(row["boundaries"]) == n+1, "incomplete")
    prev, spans = -1, []
    for i, block in enumerate(row["blocks"]):
        expected = list(range(7*i+1, 7*i+8))
        check(block["global_seq"] == expected == sorted(block["recv_order"]),
              "read continuity")
        check(block["cipher_id"] == 1 and block["bytes"] == base.SIZE and
              block["sha256"] == base.FIXTURE, "integrity")
        check(prev < block["command_ns"] <= block["start_ns"] < block["end_ns"]
              <= block["last_stat_ns"] <= block["close_observed_ns"] <= block["deleted_ns"],
              "command or closure")
        base.marks(block)
        spans.append({k: block[k] for k in ("start_ns", "end_ns")})
        prev = block["deleted_ns"]
    data = measure(n, row["boundaries"], spans)
    check(not data["missing_boundaries"], "missing guest sample")
    total = data["cumulative"]
    check(total["payload_mib"] == 49*n and
          total["elapsed_ns"] == total["active_ns"] + total["gap_ns"], "dose")
    for key in ("user_ticks", "system_ticks", "worker_ticks"):
        check(total[key] == sum(s[key] for s in data["per_get"]), key)
        if n > 1:
            check(total[key] == data["first"][key] + data["steady"][key], key)
    return data


def replay(rows):
    check(len(rows) == 8 and {(r["arm"], r["gets"]) for r in rows}
          == {(a, n) for a in DSO for n in DOSES}, "matrix")
    for key in ("receipt_sha256", "trace_sha256"):
        check(len({row[key] for row in rows if base.digest(row[key])}) == 8, key)
    result = {}
    for row in rows:
        arm = reduce_arm(row)
        result[row["arm"] + str(row["gets"])] = {
            k: arm[k] for k in ("cumulative", "first", "steady")}
    return dict(sessions=result, gets=sum(r["gets"] for r in rows),
                raw_sessions=sum(r["raw_verified"] for r in rows),
                fit_allowed=False, authorizes_load=False, hardware_score=None)


if __name__ == "__main__":
    root = Path(sys.argv[1])
    doc = json.loads((root / "manifest.json").read_bytes())
    for name in ("sessions.json", "result.json"):
        check(sha256((root / name).read_bytes()).hexdigest() == doc["attachments"][name],
              "attachment")
    actual = replay(json.loads((root / "sessions.json").read_bytes()))
    check(actual == json.loads((root / "result.json").read_bytes()), "reduction")
    print("PASS", actual["gets"], "GETs,", actual["raw_sessions"], "archived CSVs")
