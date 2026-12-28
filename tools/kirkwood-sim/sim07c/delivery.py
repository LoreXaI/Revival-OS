# SPDX-License-Identifier: GPL-3.0-or-later
"""G2 guest reader times. Public report is offline. Acquisition is an explicit action."""

import json
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).resolve().parent
QK = HERE.parent / "qk01"
BLOCKS = 12
SIZE = 65536
SCENARIOS = [
    "start",
    "drop",
    "short",
    "late",
    "hold",
    "split",
    "shifted",
    "shared",
    "end",
]
EXTRA = ["rto_count"] + [
    f"{k}{i}" for i in range(BLOCKS) for k in ("first_ns", "first_B", "end_ns")
]
ORIGIN = "fa80dea7b3aaea498262bcd93b710d57aed8aa8a71bbf585a72e92c44b595297"
BUILD = "c3e2a8b937addcaa3d7622a2ede6a7a4d709da9c05a508663c6b27507bfcb000"


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def instrument():
    path = QK / "eth06/qk_tcp/endpoint.c"
    check(digest(path) == ORIGIN, "endpoint changed")
    src = path.read_text()
    edits = [
        (
            "uint64_t start=ns(),lag=0,first=0;",
            """CHECK(count==12 && writes==1 && size==65536);
    uint64_t begins[12]={0}, ends[12]={0};
    unsigned chunks[12]={0};
    uint64_t start=ns(),lag=0,first=0;""",
        ),
        (
            "CHECK(k>0);",
            """CHECK(k>0);
                if (!tx && (!off || (size_t)k==left)) {
                    uint64_t stamp=ns()-start;
                    if (!off) { begins[i]=stamp; chunks[i]=(unsigned)k; }
                    if ((size_t)k==left) ends[i]=stamp;
                }""",
        ),
        (
            '    puts("");',
            """    /* Linux 6.12.119 tcp_info, tcpi_total_rto after tcpi_rehash. */
    uint16_t rto_count;
    CHECK(len>=242);
    memcpy(&rto_count,u.data+240,2);
    printf(" %u",(unsigned)rto_count);
    for (unsigned i=0;i<12;i++)
        printf(" %llu %u %llu",(unsigned long long)begins[i],
            chunks[i],(unsigned long long)ends[i]);
    puts("");""",
        ),
    ]
    for old, new in edits:
        check(src.count(old) == 1, "anchor")
        src = src.replace(old, new)
    return src


def build(lab, work):
    import os
    import subprocess

    work.mkdir(mode=0o700)
    src = work / "eth06/qk_tcp/endpoint.c"
    src.parent.mkdir(parents=True)
    src.write_text(instrument())
    script = QK / "eth06/qk_tcp/build.sh"
    check(digest(script) == BUILD, "builder changed")
    (work / "inputs.json").write_bytes((QK / "inputs.json").read_bytes())
    env = dict(os.environ, LAB=str(lab), PYTHONPATH=str(QK))
    with (work / "build.log").open("xb") as log:
        subprocess.run(
            ["sh", str(script), str(work / "disk")],
            cwd=work,
            env=env,
            stdout=log,
            stderr=subprocess.STDOUT,
            check=True,
        )
    import inputs

    pins = json.loads((QK / "inputs.json").read_bytes())["sha256"]
    sources = {
        k: digest(lab / inputs.LAB[k])
        for k in ("kernel", "dtb", "dtc", "kconfig", "qemu", "system_arm")
    }
    check(all(pins[k] == v for k, v in sources.items()), "input mismatch")
    sources.update(
        {
            name: digest(work / name)
            for name in (
                "eth06/qk_tcp/endpoint.c",
                "disk/seed.dtb",
                "disk/disk.ext4",
                "disk/root/init",
            )
        }
    )
    sources.update(
        endpoint=ORIGIN,
        build=BUILD,
        guest=digest(HERE / "guest.py"),
        run=digest(QK / "eth06/qk_tcp/run.py"),
        plan=digest(HERE / "DELIVERY.md"),
    )
    (work / "sources.json").write_text(
        json.dumps(sources, indent=2, sort_keys=True) + "\n"
    )


def acquire(lab, work):
    import asyncio
    from contextlib import redirect_stderr, redirect_stdout
    from unittest.mock import patch

    from . import guest

    run = guest.run
    plan = guest.plan()
    check(
        [(c["source"], c["scenario"]) for c in plan]
        == [(i, s) for i in (0, 1) for s in SCENARIOS],
        "order",
    )
    sources = json.loads((work / "sources.json").read_bytes())
    for name in ("disk/seed.dtb", "disk/disk.ext4", "disk/root/init"):
        check(digest(work / name) == sources[name], "modified fixture")
    with (work / "guest.jsonl").open("x") as out, (work / "guest.log").open("x") as log:
        with (
            redirect_stdout(out),
            redirect_stderr(log),
            patch.multiple(
                run,
                Conditioner=guest.Bridge,
                relay=guest.relay,
                forward=guest.forward,
                FIELDS=run.FIELDS + EXTRA,
            ),
        ):
            asyncio.run(run.run(lab, work / "disk", plan))


def extract(work):
    path = work / "guest.jsonl"
    sources = json.loads((work / "sources.json").read_bytes())
    check(
        sha256(instrument().encode()).hexdigest() == sources["eth06/qk_tcp/endpoint.c"],
        "source",
    )
    cases = []
    for line in path.read_bytes().splitlines():
        raw = json.loads(line)
        c, results, link = raw["case"], raw["results"], raw["link"]
        check(
            c["size"] == SIZE
            and c["count"] == BLOCKS
            and c["writes"] == 1
            and c["rate"] == 4
            and c["wire_mbps"] == 100
            and c["pause_ms"] == 100
            and c["mode"] == ("hold" if c["scenario"] == "hold" else "native"),
            "geometry",
        )
        src = c["source"]
        tx, rx = results[src], results[1 - src]
        check(not any(tx[k] for k in EXTRA[1:]), "sender timing fields")
        check(
            tx["mss_start"] == tx["mss_end"] == 1448
            and raw["trace"]["unique_B"] == BLOCKS * SIZE,
            "TCP dose",
        )
        check(
            rx["end_ns11"] <= rx["elapsed_ns"]
            and rx["end_ns0"] <= rx["elapsed_ns"] - rx["body_ns"],
            "bracket",
        )
        repeated = raw["trace"]["repeated_hist"]
        check(
            sum(repeated.values()) == tx["retrans"]
            and sum(int(n) * count for n, count in repeated.items()) == tx["retrans_B"],
            "TCP and bridge disagree",
        )
        points = [
            [rx[f"{name}{i}"] for name in ("first_ns", "first_B", "end_ns")]
            for i in range(BLOCKS)
        ]
        cases.append(
            {
                "source": src,
                "scenario": c["scenario"],
                "points": points,
                "repeated_B": tx["retrans_B"],
                "retx": tx["retrans"],
                "dsack": tx["dsack_dups"],
                "probes": tx["global_loss_probes"],
                "ooo": rx["ooo"],
                "rto": [a["rto_count"] for a in results],
                "rx_errors": [
                    [a[k] for k in ("rx_dropped", "rx_errors", "rx_missed", "rx_fifo")]
                    for a in results
                ],
                "drops": link["dropped_frames"],
                "cross_served": link["cross_served"],
                "cross_drop": link["cross_drop"],
                "late_ns": link["max_release_late_ns"],
            }
        )
    return {
        "schema": "sim07c-delivery-witness-v1",
        "origin": digest(path),
        "sources": sources,
        "fields": ["first_recv_ns", "first_recv_B", "last_recv_ns"],
        "cases": cases,
    }


def report(data):
    check(
        data["schema"] == "sim07c-delivery-witness-v1"
        and data["fields"] == ["first_recv_ns", "first_recv_B", "last_recv_ns"],
        "witness",
    )
    cases = data["cases"]
    check(
        [(c["source"], c["scenario"]) for c in cases]
        == [(i, s) for i in (0, 1) for s in SCENARIOS],
        "order",
    )
    rows = []
    for c in cases:
        p = c["points"]
        check(len(p) == BLOCKS, "block count")
        last = 0
        gaps = []
        for first, size, end in p:
            check(
                last <= first <= end
                and 0 < size <= SIZE
                and (size < SIZE or first == end),
                "reader times",
            )
            gaps.append(end - last)
            last = end
        check(
            len(c["rto"]) == len(c["rx_errors"]) == 2
            and all(len(v) == 4 for v in c["rx_errors"]),
            "counters",
        )
        clean = not any(c["rto"]) and not any(any(errors) for errors in c["rx_errors"])
        rows.append(
            {
                "source": c["source"],
                "scenario": c["scenario"],
                "clean": clean,
                "retx": c["retx"],
                "first_ns": p[0][0],
                "first_complete_ns": p[0][2],
                "before4_ns": p[3][0] - p[2][2],
                "inside4_ns": p[3][2] - p[3][0],
                "gap34_ns": gaps[3],
                "gap45_ns": gaps[4],
                "gap35_ns": gaps[3] + gaps[4],
                "max_gap_ns": max(gaps),
                "max_at_block": gaps.index(max(gaps)) + 1,
                "pauses_ge500ms": sum(v >= 500000000 for v in gaps),
                "last_ns": last,
            }
        )
    for src in (0, 1):
        subset = [r for r in rows if r["source"] == src]
        for r in subset:
            r["above_both_references"] = {
                k: r[k] > max(subset[0][k], subset[-1][k])
                for k in ("gap34_ns", "inside4_ns", "gap35_ns")
            }
    return {
        "schema": "sim07c-delivery-v1",
        "origin": data["origin"],
        "guest": True,
        "fit_allowed": False,
        "clean": sum(r["clean"] for r in rows),
        "blocks": len(cases) * BLOCKS,
        "max_at_5": sum(r["max_at_block"] == 5 for r in rows),
        "pauses_ge500ms": sum(r["pauses_ge500ms"] for r in rows),
        "rows": rows,
    }
