# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline READ-04, clock of delivery vs aggregate storage activity. No fit."""
import argparse
import json
from pathlib import Path
from statistics import median, correlation
from subprocess import check_output

from .first import M, require, sha
from .measured import ROOT, load

REV = "57ddd1e936bdc7f8054deec28b848eaaf5d40a73"
BASE = REV + ":wiki/docs/testing/evidence/raid1-read-phy/nfs-v1/"
PINS = {
    "single": "370e92ac62c4f924d765a330bc2ff86254cb511e9049b2b6f9abdbfea2731280",
    "tandem": "2f9422123da38dcb7a1fb672beb5949f5b066a5fb87610b12f5b95f7b3e5b17f",
}
LONG_NS = 350_000_000  # descriptive partition of the observed peaks, not a timeout


def peaks(steps):
    return [dict(mib=i+1, ms=n/1e6, preceding_ms=sum(steps[:i])/1e6)
            for i, n in enumerate(steps) if n >= LONG_NS]


def cadence(traces):
    # No join across files. The first step is accounted separately in every run.
    spans = [r["step_ns"] for r in traces]
    tails = [s[1:] for s in spans]
    lags = {str(k): round(median(correlation(t[:-k], t[k:]) for t in tails), 6)
            for k in range(1, 33)}
    return dict(n_steps=sum(map(len, spans)), n_first_long=sum(s[0] >= LONG_NS for s in spans),
                n_rest_long=sum(len(peaks(t)) for t in tails),
                rest_max_ms=max(map(max, tails))/1e6, rest_median_pearson_lag_mib=lags)


def history():
    data = {}
    for kind, digest in PINS.items():
        raw = check_output(["git", "show", BASE+kind+".json"], cwd=Path(__file__).parent)
        require(sha(raw) == digest, kind)
        data[kind] = json.loads(raw)
    return data


def nfs_row(kind, i, r):
    before, _, drained = r["frames"]
    def disk(key):
        x, y = before["disk"][key], drained["disk"][key]
        return dict(reads=y[0]-x[0], sectors=y[2]-x[2], read_ms=y[3]-x[3], io_ms=y[9]-x[9])
    steps = r["step_ns"]
    require(len(steps) == 264 and min(steps) > 0 and not r["cold_pages"], "cold NFS steps")
    rpc = r["nfs"]["rpc"]["READ"]
    second = r.get("second")
    return dict(kind=kind, arm=("AA1", "AA2", "REF1", "MD512a", "MD512b", "REF2")[i],
                md_kib=r["md_KiB"], first_ms=steps[0]/1e6,
                peaks=peaks(steps), shorter_peak_ms=max(v for v in steps if v < LONG_NS)/1e6,
                second_ms=second["latency_ns"]/1e6 if second else None,
                rd0=disk("rd0"), rd1=disk("rd1"),
                iowait_ms=10*(drained["cpu"][4]-before["cpu"][4]),
                rpc_read={k: rpc[k] for k in ("operations","major_timeouts","extra_transmissions")})


def private(lab, sources):
    root = lab/"raid1-read-phy/b"
    pins = {}
    def get(f, pin=None):
        data = f.read_bytes()
        digest = sha(data)
        require(not pin or digest == pin, f.name)
        pins[str(f.relative_to(lab))] = digest
        return data
    ref = json.loads(get(root/"raid1-read-phy-local-aa-02/plan.json"))["fixture"]
    new = json.loads(get(lab/"raid1-read-03/b-phy/read03-local-global512-02/plan.json"))["fixture"]
    captures, excluded = [], []
    for kind, phases in (("single", ("aa-02", "aa-03", "aa-05", "final512-01")),
                         ("tandem", ("aa-01", "final512-01"))):
        index = 0
        for phase in phases:
            lot = root/f"named-nfs-{kind}-{phase}"
            valid = phase not in ("aa-02", "aa-03")
            run = "aa" if phase.startswith("aa") else "final512"
            origin = sources[kind]["origin"][run] if valid else {}
            plan = json.loads(get(lot/"plan.json", origin.get("plan.json")))
            require(plan["fixture"] == ref, "same v2 fixture")
            prev = None
            for arm in range(1, (2 if run == "aa" else 4)+1 if valid else 2):
                client = lot/f"client-{arm}"
                first = json.loads(get(client/"plan.json", origin.get(f"arm{arm}-plan.json")))["readers"][0]
                require([first[k] for k in ("size","offset","count")] == [5120*M,1024*M,264*M]
                        and int(first["inode"]) == int(ref["inode"]), "same file and range")
                records = list(map(json.loads, get(client/"client.jsonl",
                                  origin.get(f"arm{arm}-client.jsonl")).splitlines()))
                def event(name):
                    return next(r for r in records if r["event"] == name)
                probe = json.loads(get(lot/f"reader-{arm}-probe.json"))
                require(probe["ok"] and not probe["post_pages"] and not event("cache")["pages"]
                        and not any(event("before")["counters"]["bytes"].values()), "cold caches")
                names = [r["event"] for r in records]
                require(names.index("integrity") > names.index("TRANSFERRED"), "post verification")
                tr = event("transfer")
                edges = [0] + tr["delivery_ns"]
                steps = [b-a for a,b in zip(edges, edges[1:])]
                if not valid:
                    excluded.append(dict(phase=phase, position=arm, peaks=peaks(steps)))
                    continue
                require(sources[kind]["rows"][index]["step_ns"] == steps, "delivery knots")
                index += 1
                bound = event("TRANSFERRED")
                captures.append(dict(kind=kind, phase=phase, position=arm,
                    client_gap_s=(bound["go_ns"]-prev)/1e9 if prev else None))
                prev = bound["end_ns"]
    return dict(source_sha256=pins, same_v2_fixture=True, same_v2_client_264_at_1024_mib=True,
                rc2_same_fixture_digest=ref["fixture_sha256"] == new["fixture_sha256"],
                cold_server_and_client=True, zero_mount_bytes_before=True,
                integrity_after_transfer=True, excluded_partial_single_chronology_only=excluded,
                captures=captures)


def public(sources, traces):
    rows = [nfs_row(kind, i, r) for kind, d in sources.items() for i, r in enumerate(d["rows"])]
    require(len(rows) == 12, "single + tandem")
    return dict(revision=REV, nfs_sha256=PINS, threshold_ns=LONG_NS, nfs_v2=rows,
                local_rc2=cadence(traces), fit_allowed=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--traces", type=Path, default=ROOT)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--lab", type=Path)
    mode.add_argument("--verify", type=Path)
    args = parser.parse_args()
    sources = history()
    result = public(sources, load(args.traces))
    if args.lab:
        result["archive"] = private(args.lab, sources)
        print(json.dumps(result, indent=2, sort_keys=True))
    else:
        actual = json.loads(args.verify.read_bytes())
        actual.pop("archive")
        require(result == actual, "startup mismatch")
        print("PASS 12 NFS + 14 local traces, public metrics")


if __name__ == "__main__":
    main()
