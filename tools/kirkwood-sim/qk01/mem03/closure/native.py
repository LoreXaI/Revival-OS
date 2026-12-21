"""Bounds for a planned comparison, never a measurement of native xor_blocks."""
import csv
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
from statistics import median

from ..model import split
from ..probe.plan import reduced
from .stock import require

ROOT = Path(__file__).resolve().parents[5] / "wiki/docs/testing/evidence/qk01"
HORIZON = 500_000_000
READER = 500_000


def observations():
    raw = (ROOT / "mem03-xor-turn-v1/qd.json").read_bytes()
    require(sha256(raw).hexdigest() == "87422b801f7432a6f114c47c0eea5af48532a1cd2fcfe9252ccb64cb3db68b60", "QD1 input")
    doc = json.loads(raw)
    points = {}
    for case, values in zip(reduced()["cases"], doc["rows"], strict=True):
        r = dict(zip(doc["fields"], values, strict=True))
        if (case["phase"] != "matrix" or r["size_B"] != 4096 or
                r["op"] != "xor3" or r["depth"] != 1):
            continue
        n = r["reps"]
        require(n == r["checked"] == r["completed"] == 2048 and r["verified"]
                and not (r["error"] or r["held"]) and r["pattern"] == "reuse8", "4K work")
        pt = points.setdefault(case["replica"], {})
        require(("scalar_ns" if r["mode"] == "cpu" else "dma") not in pt, "duplicate")
        wall = (r["end_ns"]-r["start_ns"])/n
        if r["mode"] == "cpu":
            pt["scalar_ns"] = round(wall)
        else:
            require(r["mode"] == "dma0" and r["callbacks"] == n, "DMA")
            pt["dma"] = dict(wall_ns=wall, phases_ns={k:r[k]/n for k in
                             ("map_ns", "prep_ns", "submit_to_cb_ns", "unmap_ns")})
    require(sorted(points) == [1, 2, 3], "rotations")
    return [points[i] for i in sorted(points)]


def bounds(pt, native_pct, share_pct, scan_ns, refill_ns, press_pct, spin_pct, n):
    # Share of the device phase charged as polling rather than reader capacity.
    dma = split(pt["dma"], share_pct, pressure=press_pct)
    common = scan_ns + refill_ns
    native = round(pt["scalar_ns"]*100/native_pct) + common
    spinning = round(dma.engine*spin_pct/100)
    cpu = dma.host + spinning + common
    wall = dma.host + dma.engine + common
    require(0 < cpu <= wall and n*max(wall,native) < HORIZON, "horizon")
    a = (HORIZON - n*native) // READER
    b = (HORIZON - n*cpu) // READER
    require(a > 0, "reader baseline")
    return dict(native_ns=native, polling_ns=spinning, dma_charged_ns=cpu, device_overlap_budget_ns=dma.engine-spinning,
                dma_serial_ns=wall, native_units=a, dma_units=b, gain_pct=100*(b-a)/a,
                equal_cost_speedup=pt["scalar_ns"]/(cpu-common))


def historical():
    raw = (ROOT / "mem03-notify-v1/cost-raid.tsv").read_bytes()
    require(sha256(raw).hexdigest() == "c89c29add4b583b22987e0356c61f9908d58932412ab944a7f5c1befd9054433", "MD input")
    rows = list(csv.DictReader(raw.decode().splitlines(), delimiter="\t"))
    out = []
    for mode in ("N", "Y"):
        left, right = [next(x for x in rows if x["flag"] == mode and x["profile"] == profile)
                       for profile in ("X0D", "X1D")]
        require(all(int(r[f"member{i}_sectors"]) == 7808 for r in (left,right) for i in range(3)), "members")
        out.append(dict(diagnostics=mode, check_ns=[int(r["wall_ns"]) for r in (left,right)],
                        delta_ns=int(right["wall_ns"])-int(left["wall_ns"]),
                        busy_ticks=[int(r["busy_ticks"]) for r in (left,right)],
                        submitted=[int(r["multi_check"]) if r["multi_check"] else None for r in (left,right)]))
    return out


def native_check():
    """Reconstruct the last check only. Earlier bypass counts include warmup."""
    raw = (ROOT / "mem03-xor-turn-v1/check.json").read_bytes()
    require(sha256(raw).hexdigest() == "7cd75e761ea7bfc82a1f5eec6d7d54b38b260e703abe7b4ac1830f774c385207", "0011 input")
    rows = json.loads(raw)
    require(len(rows) == 4, "0011 coverage")
    result = []
    for r in rows:
        require(all(r[k] for k in ("digest_ok", "clean", "isolated", "quiet", "teardown"))
                and r["mismatch"] == 0 and r["read_sectors"] == [7808]*3, "0011 check")
        bypass = r["bypass"][-1] - r["bypass"][-2]
        require(bypass == (1024 if r["cpu_selected"] else 0), "selector")
        delta = None
        if r["diagnostic"]:
            before, after = r["multi"][-2:]
            delta = [y-x for x, y in zip(before, after, strict=True)]
            n = 1024 - bypass
            require(delta == [n, n, 4096*n], "check completion")
        else:
            require(r["multi"] is None, "instrumentation")
        result.append(dict(cpu_selected=r["cpu_selected"], diagnostic=r["diagnostic"],
                           multi_delta=delta, bypass=bypass, check_ns=r["check_observed_ns"],
                           busy_ticks=sum(r["ticks"][i] for i in (0, 1, 2, 5, 6)),
                           irq25_26=r["irq25_26"]))
    return result


def evaluate():
    pts = observations()
    axes = dict(native_speed_pct=[100, 125, 150, 200, 300, 400, 800, 1600], share_pct=[10, 40],
                scan_ns=[0, 4000, 10000], refill_ns=[0, 8000, 16000], pressure_pct=[0, 25, 50],
                spin_pct=[0, 50, 100])
    examples, summary = [], []
    for spin in axes["spin_pct"]:
        results = []
        for speed, share, scan, refill, pressure in product(
                axes["native_speed_pct"], axes["share_pct"], axes["scan_ns"],
                axes["refill_ns"], axes["pressure_pct"]):
            values = [bounds(p, speed, share, scan, refill, pressure, spin, 2048) for p in pts]
            gain = median(v["gain_pct"] for v in values)
            results.append(gain)
            if (share, scan, refill, pressure) == (10, 4000, 8000, 0):
                examples.append(dict(native_speed_pct=speed, spin_pct=spin,
                                     median_gain_pct=gain, rows=values))
        summary.append(dict(spin_pct=spin, scenarios=len(results), below_zero=sum(x<0 for x in results),
                            at_least_5pct=sum(x>=5 for x in results), min_pct=min(results), max_pct=max(results)))
    return dict(schema="mem03-native-bound-v1", source_kind="counterfactual", fit_allowed=False,
                promotion=False, page_B=4096, operations=2048, reader_quantum_ns=READER, horizon_ns=HORIZON,
                dimensions=axes, inputs=pts, sensitivity=summary, examples=examples, md_observed=historical(), check_0011=native_check())


if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2))
