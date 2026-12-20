"""B1 attribution only. Dry plan by default. Physical use requires the private K5 harness."""
import argparse
import base64
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import patch

MIB = 1 << 20
CAP = 120 * 1024
SEC = 10**9
PLANS = {
    # (GETs, MiB/GET). Idle retains the 16 MiB preparation but submits nothing.
    "pilot": [(3, 16), (0, 16)],
    "historical": [(3, 16)] * 3,
    "idle": [(0, 16)],
    "shape": [(1, 48), (12, 4), (3, 16)],
    "fixed": [(3, 4), (3, 16)],
    "fresh": [(1, 16)] * 3,
    "geometry": [(1, 48), (3, 16), (3, 4), (1, 16), (12, 4)],
}
MATCHED_SHA = "44cbe4802c9ebb608999417b5ed33da7257fdc1faa08df00eb1fbddaa68d5758"
STATUS = ("VmRSS", "VmHWM", "RssAnon", "RssFile", "RssShmem", "VmSwap", "VmData")
VM = ("pswpin", "pswpout", "pgscan_direct", "pgsteal_direct",
      "workingset_refault_anon", "workingset_refault_file", "pgmajfault", "oom_kill")
MEM = ("MemAvailable", "SwapFree", "SwapTotal")
PSI = ("some", "full")


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def plan(name):
    result = []
    for pair, (n, mib) in enumerate(PLANS[name], 1):
        for arm in (("software", "afalg") if pair % 2 else ("afalg", "software")):
            result.append(dict(replica=pair, provider=arm, cap=CAP, offer=8, seconds=60,
                               get_offsets_s=[2 + i * (60 // n) for i in range(n)],
                               get_bytes=mib * MIB, planned_bytes=n * mib * MIB,
                               max_dispatch_delay_ns=SEC // 4, load="scheduled-whole-get" if n else "idle-tree"))
    if name == "geometry":
        # The pilot post-GET SSH took up to 5.32 s. Keep only the two
        # window endpoints in every arm of this 5-second-cadence contrast.
        for row in result:
            row["sample_after_get"] = False
    return result


# Stat fields 10,12,14,15 include all threads. The child columns stay separate.
PROC = r"""
read first rest </proc/uptime
point=$(awk -v master="$master" '{pid=$1; sub(/^.*\) /,"");
 if ($2!=master || $3!=master || $4!=master || NF<20) exit 1;
 print pid,$20,$12,$13,$8,$10,$9,$11,$14,$15,$18}' /proc/$worker/stat)
echo "point $first $point"
awk '$1~/^(VmRSS|VmHWM|RssAnon|RssFile|RssShmem|VmSwap|VmData|MemAvailable|SwapFree|SwapTotal):$/ && $3=="kB" {
 sub(/:$/, "", $1); print $1,$2
}' /proc/$worker/status /proc/meminfo
awk '$1~/^(pswpin|pswpout|pgscan_direct|pgsteal_direct|workingset_refault_anon|workingset_refault_file|pgmajfault|oom_kill)$/ {
 print $1,$2
}' /proc/vmstat
if test -r /proc/pressure/memory; then
 awk '$1~/^(some|full)$/ && $NF~/^total=[0-9]+$/ {sub(/^total=/, "", $NF); print $1,$NF}' /proc/pressure/memory
fi
again=$(awk '{pid=$1; sub(/^.*\) /,""); print pid,$20}' /proc/$worker/stat)
read last rest </proc/uptime
echo "end $last $again"
"""


def parse_point(text, master, hz, sent, received):
    rows = [line.split() for line in text.splitlines()]
    check(len(rows) >= 2 and len(rows[0]) == 13 and rows[0][0] == "point"
          and len(rows[-1]) == 4 and rows[-1][0] == "end"
          and rows[0][2:4] == rows[-1][2:4], "worker vanished or replaced")
    start, end = [round(float(r[1]) * SEC) for r in (rows[0], rows[-1])]
    keys = ("pid", "start", "user", "system", "minflt", "majflt",
            "cminflt", "cmajflt", "cutime", "cstime", "threads")
    counters = dict(zip(keys, map(int, rows[0][2:])))
    check(min(counters.values()) >= 0 and counters["threads"] and counters["start"] > 0
          and counters["pid"] > 1 and counters["pid"] != master and hz > 0
          and 0 < start <= end and sent < received, "invalid worker counters")
    extra = {}
    for pair in rows[1:-1]:
        check(len(pair) == 2 and pair[0] in STATUS + VM + MEM + PSI
              and pair[0] not in extra and pair[1].isdecimal(), "invalid memory point")
        extra[pair[0]] = int(pair[1])
    check("MemAvailable" in extra and "VmRSS" in extra, "memory telemetry unavailable")
    return dict(**counters, clk_tck=hz, master=master, uptime_ns=start, uptime_end_ns=end,
                send_ns=sent, reply_ns=received, rss_kib=extra["VmRSS"],
                status_kib={k: extra.get(k) for k in STATUS}, memory_kib={k: extra.get(k) for k in MEM},
                vmstat={k: extra.get(k) for k in VM}, pressure_total_us={k: extra.get(k) for k in PSI},
                missing_reason={k: "unavailable" for k in STATUS + VM + MEM + PSI if k not in extra})


def worker_point(m, state, hz):
    master = int(state["master"])
    remote = state["remote"]
    script = m.isolate.QUIET + m.isolate.guard(state) + fr"""
master={master}
rows=$(/usr/bin/smbstatus -s {remote}/samba/smb.conf -n -S 2>/dev/null)
worker=$(printf '%s\n' "$rows" | awk -v share={state['share']} '$1==share && $2~/^[0-9]+$/ {{print $2; n++}} END {{exit n!=1}}')
case "$worker" in ''|*[!0-9]*) exit 1 ;; esac
test "$worker" != "$master"
test "$(readlink /proc/$worker/exe)" = {remote}/samba/{m.isolate.ALIAS}
"""
    sent = time.monotonic_ns()
    text = m.d.ssh(script + PROC)
    return parse_point(text, master, hz, sent, time.monotonic_ns())


def delta(a, b):
    check(all(a[k] == b[k] for k in ("master", "pid", "start", "clk_tck"))
          and a["reply_ns"] < b["send_ns"] and a["uptime_end_ns"] <= b["uptime_ns"],
          "worker identity or interval changed")
    x, y = a["vmstat"]["oom_kill"], b["vmstat"]["oom_kill"]
    check(x == y, "OOM or OOM telemetry changed")
    values = {k: b[k] - a[k] for k in ("minflt", "majflt", "user", "system")}
    check(min(values.values()) >= 0, "counter regression")
    return dict(**values, elapsed_midpoint_ns=(b["uptime_ns"] + b["uptime_end_ns"]
                                             - a["uptime_ns"] - a["uptime_end_ns"]) // 2,
                clk_tck=a["clk_tck"])


def check_trace(events, arm, size, gets):
    check(size in (4 * MIB, 16 * MIB, 48 * MIB), "unsupported fixture size")
    full, tail = divmod(size, CAP)
    expected = Counter({CAP + 80: full * gets, tail + 80: gets}) if gets else Counter()
    seen = Counter({length: n for (event, length), n in events.items()
                    if event == "encrypt" and length >= 16384})
    check((arm == "software" and not events) or
          (arm == "afalg" and seen == expected and not any(
              event in ("missing-driver", "auth-rejected") or ("fallback" in event and length >= 16384)
              for event, length in events)), "unexpected data, fallback or provider failure")


def window(m, case, state, row, endpoint, proc, target):
    points = []
    idle = not row["get_offsets_s"]
    per_get = row.get("sample_after_get", True)
    check(type(per_get) is bool, "invalid worker sampling mode")
    original_get = m.validate_get
    original_result = m.worker_result

    def capture(label, hz):
        p = worker_point(m, state, hz)
        p["label"] = label
        m.d.append(case, "worker-points.private.jsonl", p)
        if points:
            segment = delta(points[-1], p)
            m.d.append(case, "segments.jsonl", dict(segment, through=label))
        points.append(p)
        return p

    def boundary(s, hz):
        return capture("window_end" if points else "window_start", hz)

    def validate(part, sent, deadline):
        metrics, recv, sinks = original_get(part, sent, deadline)
        timeline = m.k5.reduce_read(part, sent, deadline)
        metrics.update(out_of_order_count=len(timeline["out_of_order"]),
                       max_read_gap_ns=max(b - a for a, b in zip(recv, recv[1:])),
                       first_read_ns=recv[0] - sent, first_contiguous_ns=sinks[0] - sent,
                       max_contiguous_gap_ns=max(b - a for a, b in zip([sent] + sinks, sinks)))
        check(points[-1]["reply_ns"] <= sent, "sampling overlaps GET")
        if per_get:
            capture(part.stem, points[0]["clk_tck"])
        return metrics, recv, sinks

    def no_get(folder, program, client, dest, start, deadline):
        for i, offset in enumerate((2, 22, 42), 1):
            m.wait_until(client, start + offset * SEC)
            if per_get:
                capture(f"idle-{i:02d}", points[0]["clk_tck"])
        m.wait_until(client, deadline)
        with (folder / "read-timeline.csv").open("rb") as stream:
            check(stream.readline().startswith(b"start_ns,end_ns,event,") and not stream.read()
                  and not dest.exists(), "unexpected GET")
        return [], [], []

    def result(a, b):
        diff = delta(a, b)
        if idle:
            return dict(same_tree_worker=True, minor_faults=diff["minflt"], major_faults=diff["majflt"],
                        worker_cpu_ns=round((diff["user"] + diff["system"]) * SEC / a["clk_tck"]),
                        clk_tck=a["clk_tck"], scope="idle-tree")
        return original_result(a, b)

    def empty(*args):
        return dict(status="idle", delivered_bytes=0, completed_gets=0)

    with patch.object(m, "worker_point", boundary), patch.object(m, "worker_result", result), \
         patch.object(m, "validate_get", validate), patch.object(m, "bursts", no_get if idle else m.bursts), \
         patch.object(m, "summarize", empty if idle else m.summarize):
        phase = m.window(case, state, row, endpoint, proc, target)
    first, last = (phase[k]["nfs-data"]["page_bytes"] for k in ("cache_before", "cache_after"))
    check(first == last and first > 0 and first & (first - 1) == 0, "page size")
    return phase


def source(size):
    return "wire-size" if size == 16 * MIB else f"wire-{size // MIB}"


def measure(m, batch, index, row, state, api, vector, sample, peer, proofs):
    arm = row["provider"]
    case = batch / f"case-{index:02d}"
    case.mkdir(mode=0o700)
    m.lab.save(case / "case.json", dict(sequence=index, read_max_bytes=CAP, nfs_offer=row["offer"],
               pair=row["replica"], replica=row["replica"], mode="mixed", seconds=m.SECONDS,
               kernel_notes_sha256=m.k5.KERNEL, rx_usec=250, tx_usec=0, provider_arm=arm,
               comparison="b1-faults", program=row))
    try:
        m.k5.set_cap(state, m.isolate.config, peer, CAP)
        state["launcher"] = f"serve-{arm}"
        endpoint = m.base.make_endpoint(m.k5.KERNEL, vector, m.d.endpoint, case, sample, True)
        os.link(batch / "smb.auth", case / "smb.auth")
        print(case.name, arm, row["load"], row["get_offsets_s"], row["get_bytes"] // MIB, flush=True)
        with m.isolate.serve(batch, state), m.base.health_guard(case, state, vector, sample, m.k5.KERNEL), \
             m.base.irq_guard(case, state, vector, sample):
            m.k5.probe_cap(case, CAP)
            m.pre.master_environment(state, arm)
            with m.pre.observe_trace(state, case) as checked, tempfile.TemporaryDirectory(dir=case) as tmp:
                target = Path(tmp) / "download"
                with m.interactive(case, state, arm, target) as proc:
                    def run_window(*unused):
                        return window(m, case, state, row, endpoint, proc, target)
                    with m.base.latency_during_window(case, api, 1):
                        phase = m.k5.tcp["observe"](run_window, 1, peer, case, state, "D", m.SECONDS, {})
                    closing = time.monotonic_ns()
                m.lab.save(case / "close.json", dict(first_ns=closing, last_ns=time.monotonic_ns(),
                           scope="tree recheck, quit, client exit", worker_delta=None,
                           missing_reason="no worker endpoint after tree close"))
                wire = m.d.ssh(m.isolate.QUIET + m.isolate.guard(state) + checked +
                               f'test "$(wc -c < {m.pre.TRACE})" -le 262144\nbase64 {m.pre.TRACE}')
                raw = base64.b64decode("".join(wire.splitlines()), validate=True)
                events = m.free.parse_trace(raw)
                (case / "trace.txt").write_bytes(raw)
            gets = phase["smb"]["completed_gets"]
            if gets:
                m.free.timed_provider(case, raw, proofs[arm == "afalg"], arm, CAP)
            else:
                m.lab.save(case / "provider.json", dict(provider_actual=None, missing_reason="no READ"))
            check_trace(events, arm, row["get_bytes"], gets)
        check(not m.d.CANCEL.is_set() and phase["schedule_met"] and gets == len(row["get_offsets_s"]),
              "interrupted or missed schedule")
        result = dict(status="observed", eligible=True, verified_bytes=phase["smb_bytes"],
                      nfs_verified_bytes=phase["nfs_bytes"], worker=phase["worker"],
                      page_bytes=phase["cache_before"]["nfs-data"]["page_bytes"],
                      validated_tree_before_and_after=True)
        m.lab.save(case / "attempt.json", result)
        print(case.name, "MiB", phase["smb_bytes"] // MIB, "minflt", phase["worker"]["minor_faults"], flush=True)
    except BaseException as error:
        m.lab.save(case / "attempt.json", dict(status="interrupted", eligible=False, exception=type(error).__name__))
        raise
    finally:
        (case / "smb.auth").unlink(missing_ok=True)


def run(m, rows, block):
    create = m.isolate.create

    def create_scope(batch):
        m.d.FILES.clear()
        for row in rows:
            m.d.FILES[source(row["get_bytes"])] = row["get_bytes"] // MIB
        m.d.FILES["nfs-data"] = 768
        m.d.NFS_OFFER = 8
        m.lab.save(batch / "b1-program.json", dict(plan=rows, source_sha256=m.provenance(),
                   runner_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                   files_mib=m.d.FILES, clock="client monotonic", worker_clock="NAS CLK_TCK",
                   scope="attribution with trace in AF_ALG only, separate from performance"))
        return create(batch)

    def dispatch(batch, index, row, *args):
        size = row["get_bytes"]
        with patch.object(m, "SOURCE", source(size)), patch.object(m, "SIZE", size):
            measure(m, batch, index, row, *args)

    with patch.object(m.isolate, "create", create_scope), patch.object(m.free, "measure", dispatch):
        m.free.run(rows, block)


def harness(folder):
    check(hashlib.sha256((folder / "matched.py").read_bytes()).hexdigest() == MATCHED_SHA,
          "unexpected private matched harness revision")
    sys.path.insert(0, str(folder.resolve()))
    import matched
    check(matched.CAP == CAP and matched.SECONDS == 60 and matched.LATE_NS == SEC // 4
          and matched.d.FILES is matched.isolate.FILES, "incompatible runner")
    return matched


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider-dir", type=Path)
    parser.add_argument("--plan", choices=PLANS, default="pilot")
    parser.add_argument("--run", action="store_true")
    args = parser.parse_args()
    rows = plan(args.plan)
    if args.run:
        if not args.provider_dir:
            parser.error("--run requires --provider-dir")
        run(harness(args.provider_dir), rows, "b1-" + args.plan)
    else:
        print(json.dumps(dict(dry_run=True, plan=rows), indent=2))
