# SPDX-License-Identifier: GPL-3.0-or-later
"""Validate a MEM-02 S1 net result against its immutable schedule row."""
from pathlib import Path
import json
import subprocess
import sys

LOT = 122880
SIZES = dict(edge=130993, padded=245617, residue=1048576, full=8388608)
VARIANTS = ("stock", "align32", "direct")
MEASURES = set("""blocks_mod64 usable_B start_ns end_ns wall_ns cpu_ns user_us system_us alloc_ns
held_ns free_ns verify_wall_ns verify_cpu_ns minflt majflt nvcsw nivcsw peak_pre_kib peak_post_kib
heap_pre_B heap_post_B used_pre_B used_post_B""".split())


def require(cond, reason):
    if not cond:
        raise ValueError(reason)


def validate(row, j):
    check(row, j, "mv-cbc-aes", "mv-ecb-aes")
    return True


def check(row, j, cbc, ecb):
    variant, stage, offset = row["argv"]
    require(variant in VARIANTS and stage in SIZES and str(int(offset)) == offset
            and 0 <= int(offset) < 64, "unknown variant/geometry")
    m = SIZES[stage] + 80
    padded = (m + 15) // 16 * 16
    a, b = (padded + 64 + LOT - 1) // LOT, (padded + 16 + LOT - 1) // LOT
    gather = m
    if variant == "direct":
        gather = LOT - 64 + ((m + 64) % LOT if m % 16 else 0)
    expected = dict(schema="mem02-s1-net-v1", verified=True, variant=variant, stage=stage,
                    driver_cbc=cbc, driver_ecb=ecb, payload_B=SIZES[stage], payload_mod64=int(offset),
                    workspace_B=LOT+32, gather_B=gather, inplace_B=m, cbc=a, ecb=b, cbc_B=padded+64,
                    ecb_B=padded+16, setup=6, accept=a+b, send=a+b, recv=a+b, close=a+b+2)
    require(type(j) is dict and set(j) == set(expected) | MEASURES, "schema")
    require(all(type(j[k]) is type(v) and j[k] == v for k, v in expected.items()), "accounting")
    require(all(type(j[k]) is int and j[k] >= 0 for k in MEASURES), "negative or missing counter")
    require(j["end_ns"] - j["start_ns"] == j["wall_ns"] > 0 and
            0 < j["held_ns"] <= j["wall_ns"] - j["alloc_ns"] - j["free_ns"] and
            j["verify_wall_ns"] > 0, "wall timing")
    require(j["cpu_ns"] > 0 or stage != "full", "unmeasurable full TX")
    require(j["blocks_mod64"] < 64 and j["usable_B"] >= LOT + 32 and
            (variant != "align32" or j["blocks_mod64"] % 32 == 0), "workspace")
    require(j["peak_post_kib"] >= j["peak_pre_kib"] and j["majflt"] == 0, "memory")
    for pos in ("pre", "post"):
        require(j[f"used_{pos}_B"] <= j[f"heap_{pos}_B"], "heap accounting")


def smoke(binary):
    for stage in SIZES:
        for variant in VARIANTS:
            argv = [variant, stage, "8"]
            j = json.loads(subprocess.check_output([binary, *argv], timeout=15))
            check(dict(argv=argv), j, "cbc-aes-aesni", "ecb-aes-aesni")
            for bad in (j, dict(j, driver_cbc="mv-cbc-aes", driver_ecb="mv-ecb-aes", gather_B=1)):
                try:
                    validate(dict(argv=argv), bad)
                except ValueError:
                    continue
                raise ValueError("accepted host or bad gather as target")
            print(json.dumps(j, sort_keys=True))


if __name__ == "__main__":
    smoke(Path(sys.argv[1]).resolve())
