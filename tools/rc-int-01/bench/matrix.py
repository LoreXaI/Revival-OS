"""Generate offline worksheets, never start jobs or choose the final image."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
from statistics import median_low

import plan

HERE = Path(__file__).resolve().parent
MIB = 1 << 20
P = json.loads((HERE / "policy.json").read_bytes())
C = P["campaign"]
EXTRA = ("rx-tcp-large","rx-tcp-small")
DRIVER = (*plan.LOADS, *EXTRA)
LOADS = plan.MIX + ("SMB+two-clients+NFS8", "SMB-upload")
STACK_ORDERS = ("01", "10", "10", "01")
# NAS perspective. A null NFS offer means no NFS client. Zero means unpaced.
DIRECTIONS = {"upload": "RX", "download-ack": "TX", "bidir": "RX+TX",
              "light": "RX+TX", "SMB-upload": "RX", **dict.fromkeys(EXTRA,"RX")}
EXT = ("phase condition session_id run_id window_id pair_id direction clients nfs_offer_Bps "
       "fixture_rx_B fixture_tx_B stack_order md_expected mode rate_per_direction_Bps").split()


def need(ok, message):
    if not ok:
        raise ValueError(message)


def encode(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)+"\n").encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def offer(load):
    if load.endswith("NFS8"):
        return 8*MIB
    if load.endswith("NFS-free"):
        return 0
    return None


def is_common(row):
    return row["step"]<=5 and row["phase"]!="F3"


def schedule(selected):
    if selected=="common":
        return [r for r in schedule("R0") if is_common(r)]
    need(selected in ("R0", "ETH-H", "R1"), "unsupported selection")
    reference = plan.plan(False, selected, False)
    f1 = [r for r in reference if r[2] == "driver"]
    need(len(f1) == 60 and len(reference)-len(f1) == 32, "unexpected reference")
    out = []

    def add(step, image, phase, load, rep, position, stack, order="", condition="primary",
            mode="fixed", clients=None, nfs=None, size=None):
        d = DIRECTIONS.get(load, "TX")
        n = clients if clients is not None else (2 if "two-clients" in load else 1)
        if size is None:
            size = {"light": 8*65536, "bidir": 32*MIB, "SMB-upload": 16*MIB,
                    "rx-tcp-large": 128*MIB, "rx-tcp-small": 2*MIB}.get(load, 64*MIB)
            if load in LOADS and d == "TX":
                size, mode = 768*MIB, "timed"
        sid = f"{C}-b{step}-{image}-{phase}-{load}".lower()
        row = dict(step=step, image=image, compare=phase, stack=stack, load=load,
                   replicate=rep, order=position, phase=phase, condition=condition,
                   session_id=sid, run_id=f"r{rep}-{position}", window_id="w1",
                   pair_id=f"{sid}-p{rep}", direction=d, clients=n,
                   nfs_offer_Bps=offer(load) if nfs is None else nfs,
                   fixture_rx_B=size if "RX" in d else 0, fixture_tx_B=size if "TX" in d else 0,
                   stack_order=order, md_expected="check" if condition=="maintenance" else "idle",
                   mode=mode, window_s=32 if load in DRIVER else (60 if mode=="timed" else None),
                   rate_per_direction_Bps=size//32 if load in DRIVER and load!="light" else None,
                   probes="off" if mode in ("fixed","timed","final") else "diagnostic",
                   mtu=1500, rx_coal_us=250, tx_coal_us=0, rx_ring=128)
        out.append(row)

    for load in (*DRIVER, *LOADS):
        for rep in range(1, P["aa_pairs"]+1):
            order = "ab" if rep % 2 else "ba"
            for pos in (1, 2):
                add(1, "R0", "AA", load, rep, pos, "S0", order)

    def samba(step, image):
        for pos, stack in enumerate(("S0", "S1"), 1):
            add(step, image, "proof", "full-residual", 1, pos, stack,
                mode="diagnostic", size=49*MIB)
        for load in LOADS:
            condition = "after-dual-and-NFS8" if load.endswith("clients+NFS8") else "primary"
            for rep, order in enumerate(STACK_ORDERS, 1):
                for pos, arm in enumerate(order, 1):
                    add(step, image, "F2", load, rep, pos, "S"+arm, order, condition)

    for step in range(1, 6):
        group = [r for r in f1 if r[0] == step]
        group.extend([[step, group[0][1], "driver", "fixed", load, rep, ""]
                      for load in EXTRA for rep in range(1,4)])
        for _, image, _, _, load, rep, _ in group[::1 if step % 2 else -1]:
            add(step, image, "F1", load, rep, 1, "S0")
        if step == 1:
            samba(step, "R0")  # restore S0 before transition
    if selected != "R0":
        samba(6, selected)
    step = 5 if selected == "R0" else 6
    add(step, selected, "F3", "cancel", 1, 1, "S1", clients=2, mode="diagnostic", size=49*MIB)
    add(step, selected, "F3", "software", 1, 1, "S1", mode="diagnostic", size=49*MIB)
    for pos, stack in enumerate(("S0", "S1"), 1):
        add(step, selected, "F3", "check", 1, pos, stack, "01", "maintenance",
            clients=2, mode="final", size=16*MIB, nfs=8*MIB)
    add(step, selected, "F3", "package", 1, 1, "S1", mode="final", size=49*MIB)
    return out


def metrics(load):
    names = ["tx_frames_per_s", "dashboard_p95_ns", "memavail_min_kib"]
    if load in DRIVER:
        names += ["elapsed_ns"]
        if load in ("upload",*EXTRA):
            names += ["cpu_ns_per_rx_frame"]
        if "RX" in DIRECTIONS[load]:
            names += ["cpu_ns_per_rx_mib"]
        if "TX" in DIRECTIONS[load]:
            names += ["cpu_ns_per_tx_mib"]
    elif load in LOADS:
        names += ["worker_peak_rss_kib"]
        names += ["elapsed_ns"] if load=="SMB-upload" else ["smb_bytes", "smb_max_pause_ns"]
        if offer(load) is not None:
            names += ["nfs_bytes"]
    else:
        raise ValueError("load")
    return names


def calibrate(load, rows):
    """Require every predeclared pair, no pruning, metric values in integer units."""
    expected = [r for r in schedule("R0") if r["phase"]=="AA" and r["load"]==load]
    def suspend(reason):
        return dict(load=load,aa_sha256=sha(encode(rows)),policy_sha256=sha((HERE/"policy.json").read_bytes()),
                    limits={},suspended=True,reason=reason)
    if len(rows)!=len(expected):
        return suspend("incomplete_pairs")
    for row, item in zip(rows, expected):
        need(all(row[k]==item[k] for k in ("session_id","run_id","window_id","pair_id","stack_order")),
             "AA order")
        if row.get("eligible") is not True:
            return suspend("ineligible_control")
    limits = {}
    for key in metrics(load):
        p = P["aa_limits"][key]
        values = [(r.get("metrics") or {}).get(key) for r in rows]
        resolution = [(r.get("resolution") or {}).get(key) for r in rows]
        if not (all(type(v) is int and v >= 0 for v in values)
                and all(type(v) is int and v > 0 for v in resolution)):
            return suspend("missing_or_invalid_"+key)
        diffs = [abs(a-b) for a,b in zip(values[::2], values[1::2])]
        floor = p["floor"] * (2 if key=="smb_bytes" and "two-clients" in load else 1)
        margin = max(floor, max(resolution), max(diffs))
        maximum = p["max"] if "max" in p else median_low(values)*p["max_ppm"]//10**6
        limits[key] = dict(diffs=diffs, margin=margin, maximum=maximum, ok=margin<=maximum)
    return dict(load=load, aa_sha256=sha(encode(rows)), policy_sha256=sha((HERE/"policy.json").read_bytes()),
                limits=limits, suspended=not all(x["ok"] for x in limits.values()))


def freeze(path, selected):
    for name in ("plan.py","decision.json"):
        need(sha((HERE/name).read_bytes()) == P["original"][name], "source drift")
    rows = schedule(selected)
    path.mkdir(parents=True, exist_ok=False)
    (path/"plan.json").write_bytes(encode(rows))
    with (path/"plan.tsv").open("x", newline="") as f:
        writer = csv.DictWriter(f, plan.FIELDS + EXT, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    decision = json.loads((HERE/"decision.json").read_bytes())
    policy = (HERE/"policy.json").read_bytes()
    (path/"policy.json").write_bytes(policy)
    decision["before_opening"]["stop_thresholds_sha256"] = sha(policy)
    common = schedule("common")
    need(len(common)==284 and rows[:len(common)]==common, "prefix drift")
    decision.update(plan_revision=2, common_sha256=sha(encode(common)), scenario=selected, plan_sha256=sha(encode(rows)), approved=False,
                    method_sha256=sha(Path(__file__).read_bytes()))
    (path/"decision.json").write_bytes(encode(decision))
    hashes = {f.name:sha(f.read_bytes()) for f in sorted(path.iterdir())}
    (path/"manifest.json").write_bytes(encode(hashes))
    print(len(rows), "rows", sha(encode(hashes)))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="action", required=True)
    f = sub.add_parser("freeze")
    f.add_argument("selected", choices=["common","R0","ETH-H","R1"])
    f.add_argument("dest", type=Path)
    c = sub.add_parser("calibrate")
    c.add_argument("load", choices=(*DRIVER,*LOADS))
    c.add_argument("file", type=Path)
    a = cli.parse_args()
    if a.action == "freeze":
        freeze(a.dest, a.selected)
    else:
        print(encode(calibrate(a.load, json.loads(a.file.read_bytes()))).decode(), end="")
