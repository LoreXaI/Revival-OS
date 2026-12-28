# SPDX-License-Identifier: GPL-3.0-or-later
"""HTTP over QK-TCP. Only acquire() can launch the two isolated guests."""
import json
from hashlib import sha256
from pathlib import Path
from statistics import median

from mem04 import transfer
from sim07c.delivery import QK, check, digest

HERE = Path(__file__).resolve().parent
PUBLIC = HERE.parents[2] / "wiki/docs/testing/evidence/mem04b/v1/web.json"
MODES = ("pread", "sendfile", "pread_nb", "sendfile_nb")
ORDER = "A AB BA AB BA A".split()
EXTRA = (
    "initial cap restored reads partial waits header_ns drain cpu_ns get_B header_B".split()
    + transfer.CLOCK
    + [f"{i}_{k}" for i in ("start", "end", "final") for k in ("snd", "queued", "notsent")]
    + [f"d{i}" for i in range(64)]
)


def plan():
    return [
        dict(source=1, size=65536, count=64, writes=1, rate=0, wire_mbps=100,
             pause_ms=2*i + int(arm == "B"), rotation=r, arm=arm, method=mode)
        for i, mode in enumerate(MODES)
        for r, group in enumerate(ORDER)
        for arm in group
    ]


def instrument():
    src = transfer.instrument()
    return (
        src[:src.index("static unsigned char expected")]
        + src[src.index("static void clock_row"):src.index("static void transfer(")]
        + (HERE / "web.c").read_text()
        + src[src.index("int main("):]
    )


def capture(case, frames, results):
    from eth06.sequence import analyse

    return analyse(frames)


def acquire(lab, work):
    import os
    import shutil
    from unittest.mock import patch
    from mem04 import lowat
    from sim07c.guest import run

    mask = sorted(os.sched_getaffinity(0))
    check(mask == [5, 9, 13], "host affinity")
    check(shutil.disk_usage(work.parent).free > 500*1024**2, "space")
    cc = digest(Path(os.environ["CC"]))
    check(cc == "ae384bb386a61a51921951ea0b3157d17dfefd1d77f73572c775710af15c5a00", "compiler")
    # run starts the listener first, then side 1 sends GET. Pace side 0 (response).
    link = run.Conditioner
    with (
        patch.multiple(lowat, plan=plan, instrument=instrument, EXTRA=EXTRA),
        patch.object(transfer, "EXTRA", []),
        patch.object(run, "summary", capture),
        patch.object(run, "Conditioner", lambda case: link(dict(case, source=0))),
    ):
        lowat.acquire(lab, work, plan_file=HERE / "web-plan.md")
    p = work / "sources.json"
    d = json.loads(p.read_bytes())
    d.update(cc=cc, affinity=mask, sequence=digest(QK / "eth06/sequence.py"),
             acquisition=acquisition_hash(), transfer=digest(Path(transfer.__file__)))
    p.write_text(json.dumps(d, indent=2, sort_keys=True) + "\n")


def acquisition_hash():
    return sha256(Path(__file__).read_bytes().split(b"\n# Offline replay")[0]).hexdigest()


# Offline replay
def serial(path):
    records = {}
    lines = path.read_text().splitlines()
    # Deferred AMBA notices can interrupt the serial hex stream. Require an
    # unambiguous exact-length continuation within the same result window.
    for i, line in enumerate(lines):
        if line.startswith("WEB ") and "amba " in line:
            prefix = line.split("amba ")[0]
            need = 496 - len(prefix.split()[-1])
            tails = [
                s
                for s in lines[i + 1 : i + 16]
                if len(s) == need and all(c in "0123456789abcdef" for c in s)
            ]
            check(len(tails) == 1, "serial continuation")
            line = prefix + tails[0]
        if line.startswith("WEB "):
            fields = line.split()
            side, port, index, stamp = map(int, fields[1:5])
            check(fields[5] == "MEM" and fields[15] == "TCP", "serial")
            mem = list(map(int, fields[6:15]))
            raw = bytes.fromhex(fields[16])
            check(len(raw) == 248, "TCP_INFO")

            def field(start, size=4, raw=raw):
                return int.from_bytes(raw[start : start + size], "little")

            sample = {
                "ns": stamp,
                "snd": mem[3],
                "queued": mem[5],
                "notsent": field(144),
                "rto_count": field(240, 2),
                "retrans": field(100),
                "retrans_B": field(208, 8),
                "rto_us": field(8),
            }
            key = port, side, index
        elif line.startswith("CLOCK "):
            fields = line.split()
            side, port, start = map(int, fields[1:4])
            nums = list(map(int, fields[4:]))
            check(len(nums) == 16, "clock width")
            sample = (
                start,
                [b - a for a, b in zip(nums[::2], nums[1::2], strict=True)],
            )
            key = port, side, 3
        else:
            continue
        check(key not in records, "duplicate")
        records[key] = sample
    return records


def compact(d):
    tx, rx = d["results"]
    (conn,) = d.pop("trace")["connections"]
    answer, get = conn["directions"]
    for flow, endpoint in ((answer, tx), (get, rx)):
        check(
            flow["origin"] == "syn" and flow["repeated_B"] == endpoint["retrans_B"],
            "trace",
        )
        check(not any(e["flags"] & 4 for e in flow["events"]), "reset")
    last = next(e for e in reversed(answer["events"]) if e["payload_B"])
    fin = next(e for e in answer["events"] if e["flags"] & 1)
    ack = next(e for e in get["events"] if (e["ack"] or 0) >= answer["unique_B"])
    d["wire"] = {
        "response_B": answer["unique_B"],
        "get_B": get["unique_B"],
        "repeated_B": answer["repeated_B"],
        "fin_ns": fin["ns"],
        "fin_seq": fin["seq"],
        "fin_body_B": fin["payload_B"],
        "last_ns": last["ns"],
        "last_end": last["end"],
        "last_flags": last["flags"],
        "ack_ns": ack["ns"],
        "ack": ack["ack"],
    }


def extract(root):
    data = {}
    for name in ("web", "web-fin"):
        work = Path(root) / name
        pins = json.loads((work / "sources.json").read_bytes())
        for key in (
            "eth06/qk_tcp/endpoint.c",
            "disk/root/init",
            "disk/seed.dtb",
            "disk/disk.ext4",
        ):
            check(digest(work / key) == pins[key], key)
        states = serial(work / "guest.log")
        rows = []
        with (work / "guest.jsonl").open() as f:
            for port, line in enumerate(f, 10001):
                row = json.loads(line)
                compact(row)
                for side, endpoint in enumerate(row["results"]):
                    start, ticks = states.pop((port, side, 3))
                    check(ticks == [endpoint[k] for k in transfer.CLOCK], "clock")
                    for i, stage in enumerate(("start", "end", "final")):
                        x = states.pop((port, side, i))
                        for k in ("snd", "queued", "notsent"):
                            check(x[k] == endpoint[stage + "_" + k], "snapshot")
                        endpoint[stage + "_relative_ns"] = x["ns"] - start
                        endpoint[stage + "_rto_count"] = x["rto_count"]
                        endpoint[stage + "_retrans"] = x["retrans"]
                    for k in ("retrans", "retrans_B", "rto_us"):
                        check(x[k] == endpoint[k], "TCP_INFO")
                    endpoint["marks"] = [endpoint.pop(f"d{i}") for i in range(64)]
                rows.append(row)
        check(not states, "serial rows")
        raw = {
            f: digest(work / f) for f in ("guest.jsonl", "guest.log", "sources.json")
        }
        data[name] = {"rows": rows, "sources": pins, "raw": raw}
    return data


def measure(row):
    t, c = row["results"]
    wire = row["wire"]
    cfg = row["case"]
    check(t["initial"] == t["restored"] == 180224 and t["cap"] == 1048576, "restore")
    check(t["start_snd"] == (44800 if cfg["arm"] == "A" else 2097152), "sndbuf")
    if cfg["arm"] == "B":
        check(t["end_snd"] == t["final_snd"] == 2097152, "lock")
    check(t["reads"] == (64 if cfg["method"].startswith("pread") else 0), "reads")
    check(cfg["method"].endswith("_nb") or t["waits"] == 0, "blocking")
    check(wire["response_B"] == wire["last_end"] == 4194407, "response")
    check(wire["get_B"] == 71 and wire["repeated_B"] == t["retrans_B"], "request")
    check(wire["fin_seq"] + wire["fin_body_B"] == wire["last_end"], "FIN")
    check(wire["ack"] in (4194407, 4194408), "ack")
    check(bool(wire["fin_body_B"]) == bool(wire["last_flags"] & 1), "FIN sequence")
    check(
        wire["fin_ns"] >= wire["last_ns"] and wire["ack_ns"] >= wire["last_ns"],
        "link clock",
    )
    if "close" in cfg:
        check(t["tso"] == int(cfg["close"] != "off") and t["back"] == 1, "TSO")
        check(bool(t["loops"]) == (cfg["close"] == "drain"), "drain")
    clean = not row["link"]["dropped_frames"]
    for r in (t, c):
        check(r["header_B"] == 103 and r["get_B"] == 71, "HTTP")
        check(r["syscalls"] == 64 + r["partial"] + r["waits"], "short returns")
        check(r["mss_start"] == r["mss_end"] == 1448, "mss")
        check(len(r["marks"]) == 64 and r["marks"] == sorted(r["marks"]), "marks")
        check(
            r["start_relative_ns"]
            <= 0
            <= r["header_ns"]
            <= r["marks"][0]
            <= r["marks"][-1]
            <= r["elapsed_ns"]
            <= r["end_relative_ns"]
            <= r["drain"]
            <= r["final_relative_ns"],
            "timeline",
        )
        check(r["elapsed_ns"] - r["marks"][0] == r["body_ns"] > 0, "body")
        check(
            r["retrans"]
            == r["final_retrans"]
            >= r["end_retrans"]
            >= r["start_retrans"],
            "TCP",
        )
        clean &= not any(
            r[k] for k in ("rx_dropped", "rx_errors", "rx_fifo", "rx_missed")
        )
    check(not t["final_queued"] and not t["final_notsent"], "server drain")

    def busy(r):
        return 10 * sum(r[k] for k in ("user", "nice", "system", "irq", "softirq"))

    gaps = [b - a for a, b in zip([0] + c["marks"][:-1], c["marks"], strict=True)]
    return {
        "clean": clean,
        "waits": t["waits"],
        "attempts": t["syscalls"],
        "partial": t["partial"],
        "server_ms": t["elapsed_ns"] / 1e6,
        "out_B": t["end_queued"],
        "notsent_B": t["end_notsent"],
        "drain_ms": t["drain"] / 1e6,
        "client_ms": c["elapsed_ns"] / 1e6,
        "first_ms": c["marks"][0] / 1e6,
        "p95_ms": sorted(gaps)[60] / 1e6,
        "maximum_ms": max(gaps) / 1e6,
        "eof_ms": (c["drain"] - c["elapsed_ns"]) / 1e6,
        "total_ms": c["drain"] / 1e6,
        "MiB_s": 4e9 / c["elapsed_ns"],
        "body_MiB_s": (63 / 16) * 1e9 / c["body_ns"],
        "tx_task_ms": t["cpu_ns"] / 1e6,
        "rx_task_ms": c["cpu_ns"] / 1e6,
        "tx_busy_ms": busy(t),
        "rx_busy_ms": busy(c),
        "rto": t["final_rto_count"],
        "retrans": t["retrans"],
        "after_body": t["retrans"] - t["end_retrans"],
        "probes": t["global_loss_probes"],
        "repeat_B": wire["repeated_B"],
        "piggyback": int(bool(wire["fin_body_B"])),
        "fin_minus_ack_ms": (wire["fin_ns"] - wire["ack_ns"]) / 1e6,
    }


def compare(rows):
    a, b = rows[0], rows[-1]
    controls = {
        key: a["clean"]
        and b["clean"]
        and abs(b[key] - a[key]) <= max(floor, a[key] * frac)
        for key, floor, frac in (
            ("client_ms", 0, 0.05),
            ("tx_busy_ms", 20, 0.1),
            ("rx_busy_ms", 20, 0.1),
        )
    }
    pairs = []
    for i, arms in enumerate(ORDER[1:-1]):
        block = dict(zip(arms, rows[1 + 2 * i : 3 + 2 * i], strict=True))
        if all(r["clean"] for r in block.values()):
            pairs.append((block["A"], block["B"]))
    out = {"n": len(pairs), "controls": controls, "service": False}
    if not pairs:
        return out
    for j, arm in enumerate(("A", "B")):
        out[arm] = {k: median(p[j][k] for p in pairs) for k in a if k != "clean"}
    keys = (
        "client_ms",
        "MiB_s",
        "body_MiB_s",
        "server_ms",
        "drain_ms",
        "total_ms",
        "tx_busy_ms",
        "rx_busy_ms",
        "tx_task_ms",
        "rx_task_ms",
        "attempts",
        "waits",
    )
    delta = {
        k: median(100 * (y[k] / x[k] - 1) for x, y in pairs)
        for k in keys
        if all(x[k] for x, y in pairs)
    }
    p95 = median(y["p95_ms"] - x["p95_ms"] for x, y in pairs)
    wins = sum(
        y["MiB_s"] > x["MiB_s"] and y["tx_busy_ms"] < x["tx_busy_ms"] for x, y in pairs
    )
    fewer = sum(y["attempts"] < x["attempts"] for x, y in pairs)
    service = (
        all(controls.values())
        and wins >= 3
        and delta["MiB_s"] >= 5
        and delta.get("tx_busy_ms", 0) <= -5
        and p95 <= max(1, 0.1 * out["A"]["p95_ms"])
    )
    out.update(
        change_pct=delta,
        p95_delta_ms=p95,
        joint_wins=wins,
        fewer_attempts=fewer,
        half_waits=delta.get("waits", 0) <= -50 and fewer >= 3,
        service=service,
    )
    return out


def fin(rows):
    delta = [r["fin_minus_ack_ms"] for r in rows if r["after_body"]]
    return dict(
        n=len(rows),
        clean=sum(r["clean"] for r in rows),
        **{
            k: sum(r[k] for r in rows)
            for k in ("piggyback", "rto", "retrans", "after_body", "probes", "repeat_B")
        },
        late_fin_ms=[min(delta), median(delta), max(delta)] if delta else [],
        eof_ms=median(r["eof_ms"] for r in rows),
        client_ms=median(r["client_ms"] for r in rows),
        total_ms=median(r["total_ms"] for r in rows),
        with_pending=sum(r["notsent_B"] > 0 for r in rows),
    )


def report(data):
    from . import web_fin

    pins = json.loads((QK / "inputs.json").read_bytes())["sha256"]
    source = {
        "affinity": [5, 9, 13],
        "cc": "ae384bb386a61a51921951ea0b3157d17dfefd1d77f73572c775710af15c5a00",
        "endpoint": digest(QK / "eth06/qk_tcp/endpoint.c"),
        "build": digest(QK / "eth06/qk_tcp/build.sh"),
        "plan": digest(HERE / "web-plan.md"),
        "acquisition": acquisition_hash(),
        "transfer": digest(Path(transfer.__file__)),
        "sequence": digest(QK / "eth06/sequence.py"),
        "run": digest(QK / "eth06/qk_tcp/run.py"),
        "link": digest(QK / "eth06/qk_tcp/link.py"),
        **{
            k: pins[k]
            for k in ("kernel", "kconfig", "qemu", "system_arm", "dtb", "dtc")
        },
    }
    check(set(data) == {"web", "web-fin"}, "lots")
    groups = {k: [] for k in ("immediate", "drain", "on", "off")}
    for name in ("web", "web-fin"):
        d = data[name]
        if name == "web":
            expected, code = plan(), instrument()
        else:
            expected, code = web_fin.plan(), web_fin.instrument()
            source.update(
                followup=digest(Path(web_fin.__file__)),
                fin_plan=digest(HERE / "web-fin-plan.md"),
            )
        source["eth06/qk_tcp/endpoint.c"] = sha256(code.encode()).hexdigest()
        check(all(d["sources"][k] == v for k, v in source.items()), "sources")
        for cfg, row in zip(expected, d["rows"], strict=True):
            check(cfg == row["case"], "order")
            groups[cfg.get("close", "immediate")].append(measure(row))
    return {
        "closure": {k: fin(v) for k, v in groups.items()},
        "service": {
            close: {
                mode: compare(groups[close][10 * i : 10 * i + 10])
                for i, mode in enumerate(MODES)
            }
            for close in ("immediate", "drain")
        },
    }


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, help="directory with web and web-fin")
    args = parser.parse_args()
    saved = json.loads(PUBLIC.read_bytes())
    if args.archive:
        check(saved == extract(args.archive), "private replay")
    print(json.dumps(report(saved), indent=2, sort_keys=True))
