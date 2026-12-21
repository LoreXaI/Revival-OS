# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline ETH-06 reduction. Never poll an endpoint or combine clocks.

TCP_INFO names omit tcpi_. Counters are bytes, segments or events. busy_time,
rwnd_limited, sndbuf_limited, rtt and rto are microseconds, total_rto_time is
milliseconds. cwnd is in segments, socket queues in bytes. Global counters are
host-wide events, including **avoided** attempts in TCPSpuriousRtxHostQueues.
"""
import argparse
import hashlib
import json
from pathlib import Path

from mem03.closure.stock import require
from mem03.closure.transport import normalise

MIB = 1 << 20
MEM03 = Path(__file__).resolve().parents[4] / "wiki/docs/testing/evidence/mem03-close/v1"
PINS = {
    "aa.json": "169ad361a3b6ef87d7b3bf4cd0c277e89bc53684018ba4319c89894ba6fd1681",
    "exposure.json": "ad6d37f9913c88ae86e5c147b1ae4f357ed7bf2a9b66382d5637f2d573e17d2f",
}
P0_REF = ("138d4fc84636ec1a53ae347e3f36a475d4835ae0:"
          "tools/smb-datapath/qualification-8m/sim06/p0-reference-01/tcp.jsonl")
P0_SHA = "5f2d590d4e79ed14330ddfa99e9af9523496238d4ab99940c3a000f2a0ffcda7"

TOTALS = ("total_retrans", "bytes_acked", "bytes_retrans", "bytes_sent", "data_segs_out")
COUNTERS = TOTALS + ("bytes_received", "data_segs_in", "busy_time", "rwnd_limited",
                     "sndbuf_limited", "dsack_dups", "rcv_ooopack", "reord_seen",
                     "total_rto", "total_rto_recoveries", "total_rto_time")
GAUGES = ("rtt", "rto", "snd_cwnd", "snd_mss", "wqueue", "rqueue", "unacked", "notsent_bytes")
GLOBAL = ("TCPSpuriousRtxHostQueues", "TCPSpuriousRTOs", "TCPFastRetrans", "TCPTimeouts",
          "TCPLossProbes", "TCPDSACKRecv", "TCPBacklogDrop", "TcpInCsumErrors")


def proc_tcp(text):
    """Parse saved /proc/net/{netstat,snmp} text. Absent fields stay unknown."""
    values = {}
    lines = [line.split() for line in text.splitlines() if line.strip()]
    require(len(lines) % 2 == 0, "truncated proc rows")
    for header, data in zip(lines[::2], lines[1::2]):
        require(header[0] == data[0] and len(header) == len(data), "proc columns")
        if header[0] not in ("Tcp:", "TcpExt:"):
            continue
        for key, raw in zip(header[1:], data[1:]):
            name = "Tcp" + key if header[0] == "Tcp:" else key
            if name in GLOBAL:
                require(name not in values and raw.isdecimal(), "duplicate or invalid counter")
                values[name] = int(raw)
    return {key: values.get(key) for key in GLOBAL}


def checked(value):
    require(value is None or (type(value) is int and value >= 0), "invalid observation")
    return value


def differences(before, after, keys):
    result = {}
    for key in keys:
        a, b = checked(before.get(key)), checked(after.get(key))
        # Unknown number of wraps, reconnects and resets are never imputed.
        require(a is None or b is None or b >= a, f"regression: {key}")
        result[key] = None if a is None or b is None else b-a
    return result


def endpoint(before, after):
    """One local bracket, boot and socket cookie checked before subtraction.

    Each snapshot has boot, cookie, monotonic_ns, info and optional global.
    Use separate endpoint calls for sender and receiver. Identifiers are local
    and not exported. Never sum global deltas across simultaneous sockets.
    """
    for key in ("boot", "cookie"):
        require(before.get(key) and before[key] == after.get(key), f"changed or missing {key}")
    start, stop = checked(before["monotonic_ns"]), checked(after["monotonic_ns"])
    require(start is not None and stop is not None and start < stop, "clock")
    ends = [before["info"], after["info"]]
    return dict(span_ns=stop-start, delta=differences(*ends, COUNTERS),
                ends=[{k: checked(info.get(k)) for k in GAUGES} for info in ends],
                host_global=differences(before.get("global", {}), after.get("global", {}), GLOBAL))


def ratios(delta):
    """Retransmission indicators at the transmitter, never wire loss estimates."""
    n, ack, repeated, sent, data = (checked(delta.get(k)) for k in TOTALS)
    return {
        "retrans_per_acked_MiB": n*MIB/ack if ack and n is not None else None,
        "retrans_B_per_sent_B": repeated/sent if sent and repeated is not None else None,
        "retrans_per_data_seg_out": n/data if data and n is not None else None,
    }


def flow(sender, receiver):
    """Match two local brackets by common window and connection labels.

    Each argument is (before, after) in the endpoint format extended with
    window_id and flow_id. The caller assigns a distinct flow_id per lifetime
    within the window, using the transport tuple and roles. Only the sender
    supplies the denominators. A receiver may close its bracket earlier.
    """
    s0, s1 = sender
    r0, r1 = receiver
    for key in ("window_id", "flow_id"):
        require(s0.get(key) and all(x.get(key) == s0[key] for x in (s1, r0, r1)), key)
    tx, rx = endpoint(s0, s1), endpoint(r0, r1)
    return dict(window_id=s0["window_id"], flow_id=s0["flow_id"], sender=tx, receiver=rx,
                ratios=ratios(tx["delta"]))


def sender_summary(windows):
    """Sequence of (unique window/flow ID, TX delta) within one profile.

    Null in any constituent makes the affected total unknown. Never change
    the population of a ratio silently. No pooling of per-window ratios.
    """
    windows = list(windows)
    require(windows and len({k for k, _ in windows}) == len(windows), "empty or duplicate flow")
    rows = []
    for key, delta in windows:
        values = {k: checked(delta.get(k)) for k in TOTALS}
        rows.append(dict(id=key, delta=values, ratios=ratios(values)))
    counts = {k: sum(row["delta"][k] is not None for row in rows) for k in TOTALS}
    totals = {k: sum(row["delta"][k] for row in rows) if counts[k] == len(rows) else None
              for k in TOTALS}
    return dict(windows=rows, observed=counts, totals=totals, ratios=ratios(totals))


def verified(path, digest):
    data = path.read_bytes()
    require(hashlib.sha256(data).hexdigest() == digest, f"source changed: {path.name}")
    return data


def p0(path):
    """Eight *common* windows, two concurrent services, no isolated NFS."""
    rows = [json.loads(line) for line in verified(path, P0_SHA).splitlines()]
    reference = normalise(rows)  # Existing MEM-03 checks on identity, continuity and deltas.
    services = {}
    for proto in ("smb", "nfs"):
        sample = [(row["run_id"], row["delta"]) for row in rows if row["protocol"] == proto]
        require(sorted(k for k, _ in sample) == [f"r{i}" for i in range(1, 9)], "P0 coverage")
        summary = sender_summary(sample)
        require(summary["ratios"]["retrans_per_acked_MiB"] == reference[proto]["per_ack_MiB"],
                "P0 disagreement")
        services[proto] = summary
    return dict(source=P0_REF, sha256=P0_SHA, concurrent=services)


def gaps(row):
    """Disjoint sink intervals, including initial latency and final tail."""
    sink, frames = row["sink"], row["frames"]
    require(len(sink) == 7 and [frame[0] for frame in frames] == [8*MIB]*6+[MIB], "READ sizes")
    require(all(0 <= start < end <= t for (_, start, end), t in zip(frames, sink)), "READ order")
    intervals = [b-a for a, b in zip([0]+sink, sink+[row["elapsed_ns"]])]
    require(min(intervals) >= 0, "sink order")
    return intervals


def sample(row, exposure):
    """Reconstruct directly from aa and exposure, without reading derived decisions."""
    busy = sum(row["ticks"][i] for i in (0, 1, 2, 5, 6))
    ticks = dict(zip(("user", "nice", "system", "idle", "iowait", "irq", "softirq", "steal"),
                     row["ticks"], strict=True))
    worker = exposure["worker_delta"]
    wt = worker["user"] + worker["system"]
    require(wt == row["worker_ticks"], "worker mismatch")
    ticks.update(busy=busy, worker=wt, worker_system=worker["system"], worker_user=worker["user"],
                 other_busy_est=busy-wt, other_system_est=ticks["system"]-worker["system"])
    sink4 = row["sink"][3]
    during = [n for n, (_, start, end) in enumerate(row["frames"], 1) if start <= sink4 < end]
    return dict(id=row["id"], elapsed_ns=row["elapsed_ns"], sink_gaps_ns=gaps(row),
                pending_at_sink4=during, submit_minus_sink4_ns={
                    str(n): row["frames"][n-1][1]-sink4 for n in (5, 6)},
                ticks=ticks, worker_ends_shift_ns=exposure["worker_ends_shift_ns"],
                worker_span_ns=exposure["worker_span_ns"], coverage_ppm=row["coverage_ppm"],
                dashboard_ns=row["dashboard_ns"], dashboard_max_ns=max(row["dashboard_ns"]),
                nas_tcp_busy_us=row["nas"]["delta"]["busy_time"],
                client_ooo=row["pc"]["delta"]["rcv_ooopack"])


def paired(first, second):
    elapsed = second["elapsed_ns"] - first["elapsed_ns"]
    delta = [b-a for a, b in zip(first["sink_gaps_ns"], second["sink_gaps_ns"])]
    require(sum(delta) == elapsed, "time balance")
    return dict(ids=[first["id"], second["id"]], elapsed_ns=elapsed, sink_gaps_ns=delta,
                gap45_fraction=delta[4]/elapsed if elapsed else None,
                ticks={k: second["ticks"][k]-v for k, v in first["ticks"].items()})


def history(directory=MEM03):
    inputs = {k: json.loads(verified(directory/k, sha)) for k, sha in PINS.items()}
    ids = [f"m03c-solo-aa-{n:02}-{j}" for n in range(1, 7) for j in (1, 2)]
    indexed = {}
    for key, rows in inputs.items():
        indexed[key] = {r["id"]: r for r in rows}
        require(len(rows) == len(ids) and set(indexed[key]) == set(ids), "missing or duplicate GET")
    aa = indexed["aa.json"]
    data = [sample(aa[i], indexed["exposure.json"][i]) for i in ids]
    return dict(sources=PINS, ticks_per_second=100, sign="second minus first",
                slots="start to sink1, adjacent sinks, sink7 to end",
                windows=data, pairs=[paired(a, b) for a, b in zip(data[::2], data[1::2])],
                sender=sender_summary((i, aa[i]["nas"]["delta"]) for i in ids),
                simultaneous_host_global=None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mem03", type=Path, default=MEM03)
    parser.add_argument("--p0", type=Path, help=f"optional tcp.jsonl from {P0_REF}")
    args = parser.parse_args()
    print(json.dumps(dict(schema="eth06-analysis-v1", fit_allowed=False, causal=False,
                          mem03=history(args.mem03), p0=p0(args.p0) if args.p0 else None),
                     indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
