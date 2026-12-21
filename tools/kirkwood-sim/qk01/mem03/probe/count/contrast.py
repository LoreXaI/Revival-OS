# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare the relative X0D observations to the frozen v1 sensitivity."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from statistics import median

from mem03.probe.count.review import check, review

FORECAST = "885ffc678b779e20adabdfad849ad2f74fda051231c6845e3f17425c04d89a2c"


def contrast(table, forecast):
    check(table["schema"]=="mem03-count-relative-v1" and table["fit_allowed"] is False, "scope")
    fields = table["fields"]
    check(len(fields)==len(set(fields)) and len(table["rows"])==48, "incomplete")
    rows = [dict(zip(fields, r, strict=True)) for r in table["rows"]]
    report = review(rows)
    check(sha256(forecast).hexdigest()==FORECAST, "forecast drift")
    results = []
    for summary, cell in zip(report["summary"], json.loads(forecast)["cells"], strict=True):
        def match(x):
            return (x["op"],x["size_B"]) == (cell["op"],cell["size_B"])
        check(match(summary), "geometry")
        data = [x for x in report["comparisons"] if match(x)]
        observed = [r for r in rows[12:] if match(r)]
        devices = {}
        for mode,depth in (("cpu",1),("dma0",1),("dma0",2)):
            arm = [r for r in observed if r["mode"]==mode and r["depth"]==depth]
            check(len(arm)==3 and all(type(r[k]) is int and r[k]>=0 for r in arm
                                     for k in ("irq25","irq26","tasklet_softirq")), "IRQ")
            devices[mode if mode=="cpu" else "qd"+str(depth)] = {
                k:sum(r[k] for r in arm) for k in ("irq25","irq26","tasklet_softirq","nvcsw")}
        where = {}
        for ref, ratio in summary["qd2_wall_ratio"].items():
            bounds = cell["qd2_wall_ratio"][ref]
            where[ref] = "below" if ratio<bounds["low"] else "above" if ratio>bounds["high"] else "within"
        def difference(r, kind):
            times = r["wall_ns"] if kind=="total" else {
                a:t["drain_ns"] for a,t in r["stages_ns"].items()}
            return (times["qd1"]-times["qd2"])/r["reps"]
        results.append(dict(**summary, relation_to_v1=where, outer_counts=devices,
                         median_qd1_minus_qd2_ns_per_request={
                             k:median(difference(r,k) for r in data) for k in ("total","drain")}))
    return dict(cells=results, fit_allowed=False, application_progress=None,
                physical_parallelism=None, service_cpu_saved_ns=None)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    folder = cli.parse_args().folder
    print(json.dumps(contrast(json.loads((folder/"qd.json").read_bytes()),
                              (folder/"forecast.json").read_bytes()), indent=2))
