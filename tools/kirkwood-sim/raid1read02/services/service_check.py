# SPDX-License-Identifier: GPL-2.0-only
"""Replay di READ-01 e lettura offline di due estratti filecache già raccolti."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import os
import subprocess

SOURCE = ("c48b8be3833044170469a6a97f72a5aece0d8b64:"
          "wiki/docs/testing/evidence/raid1-read-01/v1/results.json")
PIN = "cee58d44536e88c63ee9c3f3d46ad28624eb93d761c9f79649f85a454124dcb1"
GAUGES = ("total inodes", "hash buckets", "lru entries")
COUNTERS = ("cache hits", "acquisitions", "allocations", "releases", "evictions")


def require(ok, label):
    if not ok:
        raise ValueError(label)


def frame(raw):
    """fs/nfsd/filecache.c nfsd_file_cache_stats_show, Linux 6.12.119."""
    if raw.startswith("CACHE "):
        require(all(l.startswith("CACHE ") for l in raw.splitlines()), "prefisso misto")
        raw = "\n".join(l[6:] for l in raw.splitlines())
    values = {}
    for line in raw.splitlines():
        key, sep, val = line.partition(":")
        require(sep and key not in values, "riga duplicata o malformata")
        text = val.strip()
        if key == "mean age (ms)" and text == "-":
            values[key] = None
        else:
            require(re.fullmatch(r"[0-9]+", text), "valore non valido")
            values[key] = int(text)
    require(set(values) == set(GAUGES + COUNTERS + ("mean age (ms)",)), "schema filecache")
    require(values["hash buckets"] > 0, "cache non attiva")
    return values


def contrast(before, after, reads):
    """Indizio aggregato. Esige isolamento ed errori nulli, da provare a parte."""
    require(isinstance(reads, int) and reads > 0, "READ servite mancanti")
    a, b = frame(before), frame(after)
    delta = {k: b[k] - a[k] for k in COUNTERS}
    require(min(delta.values()) >= 0, "reset, riavvio o avvolgimento")
    empty = a["total inodes"] == 0 and a["lru entries"] == 0
    misses = delta["acquisitions"] - delta["cache hits"]
    # Acquisitions conta i successi. Il contatore hit precede break_lease.
    # Le allocazioni comprendono tentativi concorrenti scartati al ricontrollo.
    if reads != delta["acquisitions"] or not 0 <= misses <= delta["allocations"]:
        label = "non_attribuibile"
    elif empty and misses == 1:
        label = "compatibile_con_apertura_fresca_e_riuso" if reads > 1 else "compatibile_con_apertura_fresca"
    elif not empty and misses == 0:
        label = "compatibile_con_solo_riuso"
    else:
        label = "non_attribuibile"
    return dict(esito=label, vuota_prima=empty, delta=delta,
                read_servite=reads, dimostra_f_ra=False)


def replay():
    os.environ["GIT_NO_LAZY_FETCH"] = "1"
    raw = subprocess.check_output(["git", "--no-replace-objects", "show", SOURCE])
    require(hashlib.sha256(raw).hexdigest() == PIN, "identità READ-01")
    r = json.loads(raw)
    order = [128, 512, 1024]
    samples = [v for v in r["train"] if v["setting"].startswith("short:")]
    require([v["setting"] for v in samples] ==
            [f"short:{k}:0:64:16" for k in order + order[::-1]], "ordine")
    pairs = []
    for direction, short in (("base", samples[:3]), ("reverse", samples[3:][::-1])):
        nfs = {v["setting"]: v["stream"] for v in r[direction]}
        rows = {}
        for ra, local in zip(order, short):
            run = nfs[f"{ra}:128:0"]
            require(local["fd_pages"] == ra//4 and local["present"] == 0, "apertura")
            require(run["bytes_nfs"] == 264*2**20 and run["reads_nfs"] >= 1056, "dose N256")
            require(run["B"]["sectors"] + run["C"]["sectors"] == run["MD"]["sectors"]
                    == 540674, "volume letto")
            sectors = local["d0"]["sectors"] + local["d1"]["sectors"]
            reads = run["B"]["reads"] + run["C"]["reads"]
            require(reads == run["member_reads"], "letture membri")
            rows[ra] = dict(reads_nfs=run["reads_nfs"], short_overhead_KiB=sectors/2-16*1024,
                            nfs_member_reads=reads, nfs_member_reads_MiB=round(reads/264, 4))
        ref = rows[128]
        for k in (512, 1024):
            row = rows[k]
            row["short_extra_vs_REF_KiB"] = row["short_overhead_KiB"] - ref["short_overhead_KiB"]
            # Ipotesi di regime uniforme solo per una stima del costo del prefisso.
            estimate = (16*ref["nfs_member_reads"] + 248*row["nfs_member_reads"])/264
            row["if_switch_after_16_MiB_estimated_reads"] = round(estimate, 2)
        pairs.append(dict(series=direction, ra_KiB=rows))
    return dict(source=SOURCE, sha256=PIN, guest_pairs=pairs,
                milestones_MiB=[16, 264],
                assumed_share_after_switch_pct=round(100*248/264, 4),
                physical_forecast=False)


def test():
    def fixture(ino=0, hits=0, acq=0, alloc=0, buckets=256):
        counts = (ino, buckets, ino, hits, acq, alloc, 0, 0)
        return "".join(f"{k}: {v}\n" for k, v in zip(GAUGES + COUNTERS, counts)) + "mean age (ms): -\n"
    a, b, c = fixture(), fixture(1, 63, 64, 2), fixture(1, 127, 128, 2)
    require(contrast(a, b, 64)["esito"] == "compatibile_con_apertura_fresca_e_riuso", "nuovo")
    require(contrast(b, c, 64)["esito"] == "compatibile_con_solo_riuso", "riuso")
    prefixed = "\n".join("CACHE " + l for l in b.splitlines())
    require(frame(prefixed) == frame(b), "prefisso guest")
    for x, y, reads in [(a, b, 63), (a, fixture(1, 60, 64, 4), 64), (a, fixture(1, 64, 64), 64)]:
        require(contrast(x, y, reads)["esito"] == "non_attribuibile", "ambiguità")
    for x, y in [(c, b), (a, fixture(buckets=0)), (a, a*2), (a, "")]:
        try:
            contrast(x, y, 64)
        except ValueError:
            continue
        raise AssertionError("controllo negativo")
    return "PASS"


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--test", action="store_true")
    mode.add_argument("--filecache", nargs=3, metavar=("PRIMA", "DOPO", "READ_SERVITE"))
    arg = cli.parse_args()
    if arg.filecache:
        pre, post, reads = arg.filecache
        result = contrast(Path(pre).read_text(), Path(post).read_text(), int(reads))
    elif arg.test:
        result = test()
    else:
        result = replay()
    print(json.dumps(result, indent=2, ensure_ascii=False))
