"""Generate the offline reader fixture and reduce an ordered series. Never launch it."""
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
import sys

from .native_plan import plan
from .parity import M, UNIT, require, segment


def command(trial):
    mode = "cpu" if trial["arm"] == "xor_blocks" else "dma0"
    return f"{mode} checkp 4096 2048 00 reuse8 1\n"


def source():
    reader = Path(__file__).with_name("reader.c").read_bytes()
    require(sha256(reader).hexdigest() == "9854d73e1fdc7c861c0e06cf13965ca0c728b5abb65c224449c4129b3e427bf5",
            "audited reader changed")
    entries = [f'    {{"{t["id"]}",{json.dumps(command(t))}}},' for t in plan()["primary"]["trials"]]
    table = "static const struct { const char *id,*command; } cases[]={\n" + "\n".join(entries) + "\n};"
    return (reader.decode().replace('/proc/xor_lab_v3_count', '/proc/xor_p_native')
            .replace("X0D v3-count", "X0D native parity")
            .replace('#include "commands.h"', table))


def measure(record, trial, seq):
    """Keep absolute CLOCK_MONOTONIC endpoints local. Return relative aggregates."""
    x, r = record["xor"], record["reader"]
    dma = trial["arm"] == "dma0_qd1"
    n = 2048 if dma else 0
    require(record["id"] == trial["id"] and x["seq"] == seq, "trial order")
    require(x["schema"] == "xor-p-native-v1" and x["op"] == "checkp"
            and x["mode"] == ("dma0" if dma else "cpu")
            and x["channel"] == ("dma0chan0" if dma else "none")
            and x["owner"] == ("f1060800.xor" if dma else "none"), "provider")
    require(x["size_B"] == 4096 and x["slots"] == 8 and x["pattern"] == "reuse8"
            and x["depth"] == 1 and x["src_offset"] == x["dst_offset"] == 0
            and x["stride_B"] == 4288 and x["mapped_B"] == 4*n*4288, "geometry")
    require(x["verified"] is True and x["held"] is False and x["sealed"] is False
            and x["error"] == x["bad_reqs"] == x["bad_bytes"] == x["first_req"] == 0
            and x["first_byte"] == -1
            and x["completed"] == x["reps"] == x["checked"] == 2048
            and x["restored_B"] == x["scanned_B"] == x["logical_B"] == 8388608
            and x["issued"] == x["callbacks"] == n
            and x["maps"] == x["unmaps"] == 4*n, "parity integrity")
    pending = x["cb_after_return"]
    require(type(pending) is int and 0 <= pending <= n, "callbacks")
    begin, end = x["start_ns"], x["end_ns"]
    require(r["event"] == "mem03-reader-v1" and r["kind"] == "physical"
            and r["verified"] is True and r["code"] == r["status"] == r["write_errno"] == 0
            and r["write_rc"] == len(command(trial)) and r["majflt"] == 0
            and r["request_B"] == UNIT and r["resident_B"] == 8388608, "reader")
    times = [r["begin_ns"], *r["completed_ns"]]
    require(len(times) == r["units"]+1 and all(a < b for a,b in zip(times,times[1:]))
            and times[-1] == r["end_ns"] and times[-1]-times[0] >= 2200*M
            and times[0]+150*M <= r["sample_start_ns"] <= r["issue_ns"] <= begin < end
            <= r["stopped_ns"] <= r["sample_end_ns"] <= times[-1]-150*M, "clock order")
    require(r["issue_ns"] + x["setup_ns"] <= begin and end + x["verify_ns"] <= r["stopped_ns"]
            and min(x["setup_ns"], x["verify_ns"]) > 0, "external times")
    ticks, irq = record["ticks"], record["irq"]
    require(len(ticks) >= 8 and len(irq) == 2 and
            all(type(v) is int and v >= 0 for v in ticks[:8]+irq), "system counters")
    spans = {ms: segment(times, begin, begin+ms*M) for ms in (50, 500, 1000)}
    before, after = r["sample_start_ns"], r["sample_end_ns"]
    spans["pre"] = segment(times, before-150*M, before)
    spans["post"] = segment(times, after, after+150*M)
    during = segment(times, begin, end)
    require(spans[500]["n"] >= 20 and during["inside"] > 0, "reader coverage")
    phases = {key: x[key] for key in ("restore_ns", "stamp_ns", "scan_ns", "cpu_xor_ns",
              "map_ns", "prep_ns", "submit_ns", "drain_ns", "unmap_ns")}
    # submit_to_cb overlaps submit and drain. Never add it to active time.
    require(all(type(v) is int and v >= 0 for v in phases.values())
            and sum(phases.values()) <= end-begin and x["scan_ns"] > 0 and x["restore_ns"] > 0
            and 0 <= x["submit_to_cb_ns"] <= end-begin
            and (x["cpu_xor_ns"] > 0) != dma
            and all((x[k] > 0) == dma for k in ("map_ns", "prep_ns", "submit_ns", "drain_ns",
                                                  "unmap_ns", "submit_to_cb_ns")), "accounting")
    return dict(id=record["id"], arm=trial["arm"], wall_ns=end-begin, spans=spans,
                irq25_26=irq, busy_ticks=sum(ticks[j] for j in (0,1,2,5,6)), idle_ticks=ticks[3],
                writer_voluntary=x["nvcsw"], writer_involuntary=x["nivcsw"],
                reader_whole_cpu_ns=r["reader_cpu_ns"],
                during=during, phases_ns=phases, writer_ns=x["writer_ns"],
                submit_to_cb_ns=x["submit_to_cb_ns"], pending=pending,
                setup_ns=x["setup_ns"], verify_ns=x["verify_ns"],
                tail_ns=r["stopped_ns"]-end, external_ns=r["stopped_ns"]-r["issue_ns"])


def reduce_series(records, first_seq):
    """Screen only. External safety, boot provenance and MD gates remain separate."""
    spec = plan()
    gates = spec["gates"]
    require(type(first_seq) is int and first_seq > 0, "sequence")
    rows = [measure(x, t, first_seq+i)
            for i,(x,t) in enumerate(zip(records, spec["primary"]["trials"], strict=True))]
    pairs = []
    for i in range(0, len(rows), 2):
        arms = {r["arm"]: r for r in rows[i:i+2]}
        cpu, dev = arms["xor_blocks"], arms["dma0_qd1"]
        a, b = cpu["spans"][500], dev["spans"][500]
        issues = []
        if max(cpu["wall_ns"], dev["wall_ns"]) > 500*M:
            issues.append("horizon")
        if b["n"] <= a["n"]:
            issues.append("progress")
        if dev["wall_ns"]*100 > cpu["wall_ns"]*(100+gates["max_slowdown_pct"]):
            issues.append("parity")
        if (b["p95"]-a["p95"])*100 > max(100*gates["p95_margin_ns_floor"], a["p95"]*gates["p95_margin_pct"]):
            issues.append("latency")
        pairs.append(dict(pair=i//2+1, issues=issues, gain_pct=100*(b["n"]-a["n"])/a["n"],
                          p95_delta_ns=b["p95"]-a["p95"], parity_delta_ns=dev["wall_ns"]-cpu["wall_ns"]))
    gain = median(p["gain_pct"] for p in pairs)
    return dict(rows=rows, pairs=pairs, median_pct=gain, promotion=False, fit_allowed=False,
                screen_passed=gain >= gates["min_median_paired_reader_pct"] and not any(p["issues"] for p in pairs))


if __name__ == "__main__":
    if sys.argv[1:] == ["--source"]:
        print(source(), end="")
    else:
        data = json.load(sys.stdin)
        print(json.dumps(reduce_series(data["records"], data["first_seq"]), indent=2))
