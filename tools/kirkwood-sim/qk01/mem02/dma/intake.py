# SPDX-License-Identifier: GPL-3.0-or-later
"""One frozen physical pair. Read private receipts offline, emit allowlisted fields only."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

from mem02.dma import contract as c
from ram.study import check, unique

MASTER = "7faddb35efb0c50807b04a22201de976c77f867108dbc11c883100a984b1c7b5"
K5 = {"X0D": "58fec203bbb1ec095db772128180639228e24bb9aaf21b2bf587fe1eef514728",
      "X1D": "81dd80fa35c1e00ea43671a65d4cb2d3f663c018572b198abf589a9acaf4c1f6"}
MEM = "3bc8ada958ca68b8e4560ef910f7d5fef465f6ca075ec7a547c37eade8df2910"
FIELDS = ["id", "rotation", "op", "size_B", "mode", "reps", "wall_ns", "writer_ns",
          "nvcsw", "nivcsw", *c.PHASES, "dma_residual_ns"]
PHASES = ("full", "partial", "check")


def file_sha(path):
    return sha256(path.read_bytes()).hexdigest()


def verify_files(root, files):
    for name, digest in files.items():
        path = (root / name).resolve()
        check(path.is_relative_to(root.resolve()) and file_sha(path) == digest, "source " + name)


def ledger(folder, profile, evidence, success):
    """K5 indexes the very same jobs. Never append its timings."""
    path = folder / profile / "manifest.json"
    check(file_sha(path) == K5[profile], "K5 pin")
    m = c.load(path)
    check(m["original_evidence_sha256"] == evidence and m["fit_allowed"] is False, "K5 source")
    verify_files(path.parent, m["file_hashes"])
    rows = [json.loads(line, object_pairs_hook=unique)
            for line in (path.parent / "windows.jsonl").read_text().splitlines()]
    excluded = [r["window_id"] for r in rows if r["status"] == "precondition_failed"]
    check([r["window_id"] for r in rows if r["status"] == "success"] == success
          and len(set(success + excluded)) == len(rows), "K5 coverage")
    return dict(success=len(success), excluded=excluded)


def raid(text, profile):
    """Preserve the counter before full writes, never charge it to those writes."""
    check(text.count("CHECK last=check degraded=0 mismatch=0 ") == 2 and
          text.count("TEARDOWN complete") == 2 and
          f"PASS XOR_RAID_LAB_V1 profile={profile} phases=2 diagnostic=N sys=ro" in text,
          "RAID check or cleanup")
    slots = re.findall(r"^BACKING slot=([0-2]) bytes=4194304 sha256=([0-9a-f]{64})$", text, re.M)
    check([s for s, _ in slots] == list("012012") and slots[:3] == slots[3:], "backing")
    matches = re.findall(r"^MULTI (\w+) enable=([NY]) submitted=(\d+) completed=(\d+) bytes=(\d+)$",
                         text, re.M)
    stages = [f"{when}_{op}" for op in PHASES for when in ("before", "after")]
    check([(stage, flag) for stage, flag, *_ in matches] ==
          [(stage, flag) for flag in "NY" for stage in stages], "RAID order")
    totals = []
    for _, flag, submitted, completed, size in matches:
        check(submitted == completed and int(size) == 4096 * int(completed), "RAID completion")
        if flag == "Y":
            totals.append(int(completed))
        else:
            check(int(submitted) == 0, "inactive counters")
    check(totals == sorted(totals) and totals[1] == totals[2] and totals[3] == totals[4],
          "unexpected events across boundaries")
    return dict(checks=2, mismatch=0, diagnostic_off=None,
                enabled_completed=dict(before_full=totals[0], **{
                    name: totals[2*i+1]-totals[2*i] for i, name in enumerate(PHASES)}),
                total_completed=totals[-1], total_B=totals[-1]*4096), slots[:3]


def coexist(folder):
    result = []
    for step in c.load(folder / "plan.json"):
        row = c.load(folder / (step["id"]+".json"))
        tx = row["cesa"]
        check(step == row["plan"] and tx["ok"] is True and tx["sha256_ok"] == tx["tag_ok"] == 1
              and tx["bound_cbc"] == "mv-cbc-aes" and tx["bound_ecb"] == "mv-ecb-aes"
              and tx["message_B"] == 8388688 and tx["end_ns"]-tx["start_ns"] == tx["wall_ns"],
              "CESA receipt")
        item = dict(id=step["id"], mode=step["mode"], tx_ns=tx["wall_ns"],
                    verify_ns=tx["verify_wall_ns"], thread_cpu_ns=tx["thread_cpu_ns"])
        for key in ("cpu", "xor"):
            if key not in step["mode"].split("-"):
                continue
            r = row[key]
            if key == "xor":
                check(step["xor_command"] == "dma0 xor3 16384 2808", "coexist geometry")
                c.validate_row(r, step["xor_command"], r["seq"], 0)
            else:
                check(r["verified"] is True and r["logical_B"] == 512*c.MIB, "CPU copy")
            item[key] = [r[k]-tx["start_ns"] for k in ("start_ns", "end_ns")]
            for phase, lo, hi in (("transform", 0, item["tx_ns"]),
                                  ("verify", item["tx_ns"], item["tx_ns"]+item["verify_ns"])):
                a, b = item[key]
                check(max(0, min(b, hi)-max(a, lo)) == row[f"{key}_with_{phase}_ns"], "overlap")
        result.append(item)
    check(len(result) == 12, "coexist coverage")
    return result


def extract(root):
    master = root / "exchange-final"
    inventory = master / "SHA256SUMS"
    check(file_sha(inventory) == MASTER, "exchange pin")
    verify_files(master, {name: h for h, name in
                          (s.split() for s in inventory.read_text().splitlines())})
    result = dict(schema="mem02-xor-v1", source_kind="physical", fit_allowed=False,
                  profile_update=False, fields=FIELDS, profiles={})
    prior = None
    for profile in K5:
        folder = master / profile
        evidence = c.load(folder / "evidence.json")
        check(evidence["profile"] == profile and evidence["fit_allowed"] is False, "profile")
        verify_files(root, evidence["files"])
        live = root / (profile+"-live-01")
        plan = c.load(folder / "matrix-plan.json")
        batch = c.load(folder / "matrix-batch.json")
        valid = c.validate(batch, plan)
        check(valid == c.load(folder / "matrix-validated.json") and valid["profile"] == profile
              and valid["source_kind"] == "physical" and valid["purpose"] == "matrix"
              and valid["evidence_sha256"] == file_sha(folder / "evidence.json"), "matrix binding")
        success = []
        if profile == "X0D":
            pilot = c.validate(c.load(folder / "pilot-batch.json"), c.load(folder / "pilot-plan.json"))
            check(pilot == c.load(folder / "pilot-validated.json") and pilot["purpose"] == "pilot",
                  "pilot")
            success.extend(s["id"] for s in pilot["samples"])
            result.update(contract=valid["contract"], plan_sha256=valid["plan_sha256"],
                          coexist=coexist(live / "coexist"))
        check(valid["plan_sha256"] == result["plan_sha256"] and valid["contract"] == result["contract"],
              "different plans")
        success.extend(s["id"] for s in valid["samples"])
        success.extend(f"{flag}-{name}" for flag in "NY" for name in PHASES)
        if profile == "X0D":
            success.extend(r["id"] for r in result["coexist"])
        coverage = ledger(root / "exchange-k5", profile, valid["evidence_sha256"], success)
        counters, slots = raid((live / "raid.stdout").read_text(), profile)
        check(prior is None or prior == slots, "backing differs by kernel")
        prior = slots
        samples = []
        for point in valid["samples"]:
            flat = {**point, **(point["dma_phases_ns"] or {})}
            samples.append([flat.get(k) for k in FIELDS])
        result["profiles"][profile] = dict(samples=samples, raid=counters, coverage=coverage,
                                           evidence_sha256=valid["evidence_sha256"])
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("archive", type=Path)
    print(json.dumps(extract(cli.parse_args().archive), sort_keys=True, separators=(",", ":")))
