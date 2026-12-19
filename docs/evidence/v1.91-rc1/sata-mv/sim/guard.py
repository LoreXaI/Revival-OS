"""Offline screening of normalized, paired samples. No transport or device access."""
import argparse
import json
from pathlib import Path

PROFILES = {"A": [0, 0], "B": [2, 50], "C": [2, 100], "D": [4, 100], "E": [4, 250]}
VECTORS = ("sata", "ge0", "ge1", "cesa")


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def number(n):
    return type(n) is int and n >= 0


def screen(document):
    stage, profile = document["stage"], document["profile"]
    require(stage in ("S0", "S1-off", "S1-on", "S2"), "unqualified stage")
    require(profile in PROFILES and ((stage == "S2") == (profile != "A")), "profile")
    ref = document["expected"]
    require(ref["mac_build"] in ("r4-off", "c2-c0-base"), "MAC build")
    for field in ("boot", "kernel", "module", "dtb", "fixture"):
        require(isinstance(ref[field], str) and ref[field].strip(), field)
    require(ref["baseline_dtb"] == ref["dtb"], "SATA-01 must stay separate")
    diag = {"S1-on": "on", "S1-off": "off"}.get(stage, "absent")
    require(ref["diag"] == diag and ref["thresholds"] == PROFILES[profile], "module settings")
    require(ref["controller"] == "11ab:7042" and ref["msi"] == 0 and
            ref["ports"] == [0, 1, 2, 3] and ref["ge1_mpp20_23"] is True, "topology")
    require(ref["test_media_only"] is True and ref["both_lans"] is True, "bench")
    samples = document["samples"]
    require(len(samples) >= 2, "short window")
    gap = document["max_gap_cs"]
    require(number(gap) and gap > 0, "gap")
    prev = None
    for sample in samples:
        require(sample["identity"] == ref, "identity changed")
        require(number(sample["uptime_cs"]), "uptime")
        require(all(sample[k] is True for k in ("links_ok", "ata_ok", "md_ok", "thermal_ok")),
                "health")
        if prev:
            require(0 < sample["uptime_cs"] - prev["uptime_cs"] <= gap, "invalid gap")
        for key in VECTORS:
            state = sample[key]
            require(all(number(state[k]) for k in ("irq", "total", "unhandled", "last_ms")), key)
            if prev:
                old = prev[key]
                require(state["total"] >= old["total"], "counter regression")
                require(all(state[k] == old[k] for k in ("irq", "unhandled", "last_ms")),
                        "vector changed")
        prev = sample
    require(document["sha256_ok"] is True, "integrity")
    first = samples[0]
    return dict(elapsed_cs=prev["uptime_cs"] - first["uptime_cs"],
                deltas={k: prev[k]["total"] - first[k]["total"] for k in VECTORS})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    print(json.dumps(screen(json.loads(parser.parse_args().file.read_text())), indent=2))
