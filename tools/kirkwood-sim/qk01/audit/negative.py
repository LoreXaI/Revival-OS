"""Independent Q5 packet and reconciliation checks, including recomputed hashes."""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parent.parent)]
import bridge
from k6.common import decode

FROZEN = "8d391c55a2dd7da788fc364f5f6cdf9bc596ebe9ac52ec95d5e2f1d9cdda0b6a"


def need(ok, what):
    if not ok:
        raise ValueError(what)


def reject(call):
    try:
        call()
    except ValueError as exc:
        return str(exc)[:160]
    raise AssertionError("invalid input accepted")


def reconcile(packet, result):
    events = packet["guest"]["events"]
    members = packet["guest"]["storage"]["members"]
    expected = {m: {"requests": 0, "bytes": 0, "flushes": 0, "fua": 0} for m in members}
    seen = set()
    for e in events:
        need(e["id"] not in seen, "event charged twice")
        seen.add(e["id"])
        row = expected[e["member"]]
        row["requests"] += 1
        row["bytes"] += e["sectors"] * 512
        row["flushes"] += int(e["op"] == "flush")
        row["fua"] += int(e["fua"])
    st = result["storage"]
    need(st["clock"] == "virtual" and st["dropped"] == st["residual"] == 0,
         "invalid replay scope or incomplete work")
    need(st["offered"] == st["completed"] == len(seen), "input/output count")
    need(st["bytes"] == sum(x["bytes"] for x in expected.values()), "member byte balance")
    need(set(st["by_member"]) == set(expected), "non-observed member")
    for m, stats in expected.items():
        need(all(st["by_member"][m][k] == v for k, v in stats.items()), "member ledger")
    return expected


def sign(packet):
    packet["digest"] = bridge.fingerprint(packet)
    return packet


def inactive_cost():
    # Keep a credible, gap-free synthetic read/write workload without barriers.
    packet = bridge.fixture()
    for event in packet["guest"]["events"]:
        if event["op"] == "flush":
            event.update(op="read", sector=0, sectors=8)
    original = bridge.replay(sign(packet))
    changed = bridge.replay(packet, {"flush_ns": 10 * original["costs"]["flush_ns"]})
    need(original["storage"]["flushes"] == original["storage"]["fua"] == 0, "barrier present")
    for field in ("functional", "storage", "feedback"):
        need(original[field] == changed[field], "unused cost changed " + field)
    return {"control": "no flush or FUA", "unchanged": ["functional", "storage", "feedback"]}


def regress_snapshot(guest):
    stats = guest["storage"]["stats"]
    # Direct's internal difference remains unchanged. Only the transition
    # between independent measurement windows regresses.
    amount = stats["direct_before"]["sdb"]["write_sectors"]
    for key in ("direct_before", "direct_after"):
        stats[key]["sdb"]["write_sectors"] -= amount


def swap_paths(guest):
    st = guest["storage"]
    st["direct_sha256"], st["buffered_sha256"] = st["buffered_sha256"], st["direct_sha256"]


def exercise(packet):
    need(hashlib.sha256((HERE / "EXPECTATIONS.md").read_bytes()).hexdigest() == FROZEN,
         "preregistration changed")
    bridge.validate(packet)
    base = bridge.replay(packet)
    need(base == bridge.replay(packet), "unstable replay")
    ledger = reconcile(packet, base)
    need(len(packet["guest"]["events"]) >= 2, "need a trace")
    negatives = {}
    # Re-seal the mutated content. A mere digest mismatch must not mask a semantic error.
    cases = {
        "omission": lambda g: g["events"].pop(0),
        "truncated_tail": lambda g: g["events"].pop(),
        "duplicate_id": lambda g: g["events"][1].update(id=g["events"][0]["id"]),
        "out_of_order": lambda g: g["events"].reverse(),
        "incompatible_clock": lambda g: g["events"][0].update(clock="nas"),
        "counter_as_event": lambda g: g["events"][0].update(source="counter_delta"),
        "completion_before_issue": lambda g: g["events"][0].update(complete=g["events"][0]["submit"]-1),
        "replicated_input": lambda g: g["events"].extend(deepcopy(g["events"])),
        "physical_MAC_label": lambda g: g["guest"].update(driver="mv643xx_eth"),
        "base_change": lambda g: g["guest"].update(inputs_unchanged=False),
        "failed_release": lambda g: g["storage"].update(released=False),
        "dropped_events": lambda g: g["storage"].update(losses=1),
        "wrong_data_digest": lambda g: g["storage"].update(direct_sha256="0"*64),
        "swapped_paths": swap_paths,
        "snapshot_regression": regress_snapshot,
        "fua_on_read": lambda g: next(e for e in g["events"] if e["op"] == "read").update(fua=True),
    }
    for name, edit in cases.items():
        copy = deepcopy(packet)
        edit(copy["guest"])
        sign(copy)
        negatives[name] = reject(lambda: bridge.validate(copy))
    copy = deepcopy(packet)
    copy["scenario"]["seed"] += 1
    sign(copy)
    negatives["different_seed"] = reject(lambda: bridge.validate(copy))
    for key, value in (("reserve","s3"), ("source_kind","physical")):
        copy = deepcopy(packet)
        copy["run"][key] = value
        sign(copy)
        negatives[key] = reject(lambda: bridge.validate(copy))
    if packet["run"]["source_kind"] == "emulated":
        copy = deepcopy(packet)
        copy["run"]["source_kind"] = "synthetic"
        sign(copy)
        negatives["synthetic_relabel"] = reject(lambda: bridge.validate(copy))
    for key, value in (("fit_allowed",True), ("cost_owner","md-logical")):
        copy = deepcopy(packet)
        copy["quality"][key] = value
        sign(copy)
        negatives[key] = reject(lambda: bridge.validate(copy))
    copy = deepcopy(packet)
    copy["digest"] = "0"*64
    negatives["packet_digest"] = reject(lambda: bridge.validate(copy))
    truncated = json.dumps(packet).encode()[:-1]
    negatives["truncated_json"] = reject(lambda: decode(truncated))

    # Disallow a second RAID1 expansion also at the downstream result boundary.
    duplicate = deepcopy(base)
    st = duplicate["storage"]
    for field in ("offered", "completed", "bytes"):
        st[field] *= 2
    for m in st["by_member"].values():
        for field in ("requests", "bytes"):
            m[field] *= 2
    negatives["second_mapping"] = reject(lambda: reconcile(packet, duplicate))

    shifts = []
    for name in ("origin", "completion"):
        copy = deepcopy(packet)
        shift = 7_000_000_000
        if name == "origin":
            for window in copy["guest"]["guest"].get("phase_windows", {}).values():
                window[0] += shift
                window[1] += shift
            for job in copy["guest"]["services"]:
                obs = job["observations"]
                for key in ("smb_submit_ns", "smb_complete_ns", "nfs_submit_ns", "nfs_join_ns"):
                    if key in obs:
                        obs[key] += shift
                if "get" in obs:
                    for key in ("start_ns","end_ns"):
                        obs["get"][key] += shift
                if "mixed_sample" in obs:
                    for key in ("lo_ns","hi_ns"):
                        obs["mixed_sample"][key] += shift
        for e in copy["guest"]["events"]:
            if name == "origin":
                e["submit"] += shift
                e["complete"] += shift
            else:
                e["complete"] = (e["complete"] + e["submit"]) // 2
        alternate = bridge.replay(sign(copy))
        for field in ("finish_ns", "cpu_ns", "irq", "queue_wait_ns", "bytes", "completed",
                      "trace_sha256"):
            need(base["storage"][field] == alternate["storage"][field], "host dependency " + field)
        shifts.append(name)

    key = "sector_ns"
    before = base["costs"][key]
    need(before > 0, "positive sector price")
    interventions = []
    for factor in (2, 20):
        after = factor * before
        alternate = bridge.replay(packet, {key: after})
        need(reconcile(packet, alternate) == ledger, "cost changed work")
        for field in ("functional", "feedback"):
            need(base[field] == alternate[field], "cost leakage " + field)
        added = {}
        for member, totals in ledger.items():
            def hdd(result):
                return result["storage"]["by_member"][member]["hdd_ns"]
            delta = hdd(alternate) - hdd(base)
            need(delta == totals["bytes"]//512 * (after-before), "sector price sensitivity")
            added[member] = delta
        need(sum(added.values()) > 0, "empty intervention")
        interventions.append(dict(sector_ns=after, added_hdd_ns=added))
    bridge.validate(packet)
    return dict(case=packet["scenario"]["id"], digest=packet["digest"], ledger=ledger,
                expected_failures=negatives, host_invariance=shifts, deterministic=True,
                baseline_sector_ns=before, interventions=interventions)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("packet", nargs="?", type=Path)
    args = cli.parse_args()
    report = {"preregistration_sha256": FROZEN, "synthetic": exercise(bridge.fixture()),
              "irrelevant_cost": inactive_cost()}
    if args.packet:
        report["captured"] = exercise(decode(args.packet.read_bytes()))
    print(json.dumps(report, indent=2, sort_keys=True, allow_nan=False))
