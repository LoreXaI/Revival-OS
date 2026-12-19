"""Pair only matching workloads with the original 0/0 policy. No weighted score."""
import argparse
import csv
from pathlib import Path
import sys

KEY = ("model", "route", "workload", "ports", "ncq_limit", "lag_us", "propagation_us",
       "service_base_us", "mixed", "input_span_us", "ios", "bytes_io")
PROFILES = dict(A=(0, 0), B=(2, 50), C=(2, 100), D=(4, 100), E=(4, 250))


def require(value, label):
    if not value:
        raise ValueError(label)


def compare(records):
    groups = {}
    for item in records:
        key = tuple(item[k] for k in KEY)
        group = groups.setdefault(key, {})
        name = item["profile"]
        require(name not in group and PROFILES[name] == (int(item["count"]), int(item["usecs"])),
                "duplicate or unexpected profile")
        n = int(item["ios"])
        require(int(item["good"]) == n and int(item["failed"]) == 0 and item["anomaly"] == "none",
                "incomplete run")
        require(int(item["active_peak"]) <= int(item["ncq_limit"]) <= 31, "depth")
        counts = list(map(int, item["per_port"].split("/")))
        require(len(counts) == int(item["ports"]) and min(counts) > 0 and sum(counts) == n,
                "starvation")
        require(int(item["edma_stops"]) == int(item["edma_restarts"]), "mode transition")
        require(int(item["arrival_p50_us"]) <= int(item["arrival_p95_us"]) <=
                int(item["arrival_p99_us"]) <= int(item["end_us"]), "latency")
        group[name] = item
    require(groups, "empty")
    for group in groups.values():
        require(group.keys() == PROFILES.keys(), "missing profile")
        ref = group["A"]
        for name in "BCDE":
            item = group[name]
            delta = {k: int(item[k]) - int(ref[k]) for k in
                     ("irq_actions", "cpu_entries", "mmio_r", "mmio_w", "arrival_p99_us",
                      "end_us", "peak_batch", "irqoff_proxy_max_ns")}
            yield dict(route=item["route"], workload=item["workload"], ncq_limit=item["ncq_limit"],
                       lag_us=item["lag_us"], profile=name, **{"delta_"+k: v for k,v in delta.items()},
                       p99_worse=int(delta["arrival_p99_us"] > 0),
                       fewer_actions=int(delta["irq_actions"] < 0))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    with parser.parse_args().file.open() as f:
        rows = list(compare(csv.DictReader(f, delimiter="\t")))
    writer = csv.DictWriter(sys.stdout, fieldnames=rows[0], delimiter="\t", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
