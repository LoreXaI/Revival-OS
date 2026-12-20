"""From qk01, python3 -B SCRIPT NEW_OUTPUT.json. Uses only public extracts."""
import gzip
from pathlib import Path
import sys

sys.path.insert(0, str(Path.cwd()))
from audit import contention, dma
import core_inputs, shared
from k6.common import canonical, decode, digest, require, write

EVIDENCE = Path("../../../wiki/docs/testing/evidence/qk01")
PINS = {
    "net-v1/geometry.json.gz": contention.GEOMETRY,
    "core-v1/members.json.gz": "3eda9786a4b5d54cb33987d22290ba2ceb6a5927e7793d938d3a5c94fabd684f",
    "core-v1/results.json": "a31d714fa8766d91102cfea37a93bbd4861de3286355458cb5de58037c38eca9",
    "dma-v1/results.json": "a00dc4ffefa62c63f476f9285a7f5c1f8635cb7079be5cd4dfddc5547138e075",
}


def read(name):
    data = (EVIDENCE/name).read_bytes()
    require(digest(data) == PINS[name], "published fixture changed")
    return decode(gzip.decompress(data) if name.endswith(".gz") else data)


def projection():
    base = read("core-v1/members.json.gz")
    require(base["input_sha256"] == contention.PACKET and not base["fit_allowed"], "wrong capture")
    events = [dict(zip(contention.FIELDS, row, strict=True), clock="host", status="ok")
              for row in base["events"]]
    original = [dict(t_us=t, direction=d, length=n, service=s)
                for t,d,n,s in read("net-v1/geometry.json.gz")]
    frames, jobs = [], []
    for job in base["jobs"]:
        window = original[job["source_begin"]:job["source_end"]]
        placement = core_inputs._place(window, job, "center", frames)
        jobs.append(dict(job, placement=placement))
    return dict(base, frames=frames, jobs=jobs, events=events, alignment="center")


def main():
    source = projection()
    selected, rows = {}, {}
    for rate in (256, 128, 512):
        observer = dma.Observer(source["jobs"])
        row, _, selected[rate] = shared.simulate(source, mode="cesa", bandwidth=rate,
                                                quantum=None, observe=observer)
        observer.check(row)
        audit = observer.result()
        if rate == 256:
            require(audit == read("dma-v1/results.json")["alignments"]["center"]["cesa"],
                    "DMA baseline diverged")
            compact = contention.compact(dict(scenarios=dict(cesa=row), differences={}))
            require(compact["scenarios"]["cesa"] ==
                    read("core-v1/results.json")["alignments"]["center"]["scenarios"]["cesa"],
                    "core baseline diverged")
        windows = list(audit["get"].values())
        sums = {field:sum(w[field] for w in windows) for field in
                ("span_ns", "busy_ns", "bytes", "idle_dma_total_ns", "cpu_and_bus_idle_ns",
                 "queued_wall_ns", "other_device_wait_ns", "full_ms", "high_ms")}
        sums["busy_percent"] = 100 * sums["busy_ns"] / sums["span_ns"]
        sums["effective_MiB_s"] = sums["bytes"] * 1e9 / (sums["span_ns"] * (1<<20))
        require(row["storage"]["residual"] == 0 and row["producers"]["complete"] and
                row["nic"]["drops"] == 0 and row["memory"]["bytes"] == 372925010 and
                row["storage"]["completed"] == len(source["events"]) and
                row["get_probes"]["n"] == 453, "work or probe imbalance")
        rows[str(rate)] = dict(matrix_row_sha256=digest(canonical(row)), audit=audit,
                     get_aggregate=sums, get_probes=row["get_probes"],
                     get_wait_delta_vs_256_ns=shared.paired(selected[256], selected[rate]),
                     pending_at_end=row["pending_at_end"], drain_ns=row["drain_ns"],
                     producers_spill_ns={j:{name:v["spill_ns"] for name,v in workers.items()}
                                         for j,workers in row["producers"]["jobs"].items()},
                     drops=row["nic"]["drops"], nbd_completed=row["storage"]["completed"],
                     bytes=row["memory"]["bytes"], observed_ns=row["observed"]["elapsed_ns"],
                     drained_ns=row["total"]["elapsed_ns"], cpu_busy_ns=row["total"]["cpu_busy_ns"])
    write(Path(sys.argv[1]), dict(schema="qk-ram-sensitivity-v1", source_kind="simulated",
        fit_allowed=False, feedback=False, mode="cesa", arbitration="FIFO", alignment="center",
        pins=PINS, projection_sha256=digest(canonical(source)), bandwidth_MiB_s=rows,
        source_commit="3aca4b108fcffc66b323575087a165fd15b4e61e", script_sha256=digest(Path(__file__).read_bytes()),
        limits="Synthetic bandwidth. Partial bus demand. One fixed replay. GET probes measure CPU dispatch."))


if __name__ == "__main__":
    main()
