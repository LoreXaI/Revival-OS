# SPDX-License-Identifier: GPL-3.0-or-later
"""BUS-01. Public reproduction of the observations without clock epochs or host IDs."""
import argparse
import json
from pathlib import Path
if __package__:
    from . import study, cache_report, sustain
else:
    import study, cache_report, sustain

STUDIES = {"ram": study, "cache": cache_report, "sustain": sustain}
FIELDS = ("start_ns", "wall_ns", "cpu_ns", "minflt", "majflt", "nvcsw", "nivcsw")


def compact(kind, rows):
    """Call only for complete, independently reviewed, same-boot series."""
    module = STUDIES[kind]
    expected = module.reduce(rows)
    origin = rows[0]["start_ns"]
    data = [[r["start_ns"]-origin, *(r[k] for k in FIELDS[1:])] for r in rows]
    obj = dict(kind=kind, source_kind="physical", fit_allowed=False,
               fields=list(FIELDS), samples=data, origin="first sample of this series")
    study.check(reduce(obj) == expected, "reduction changed")
    return obj


def reduce(obj):
    """Synthetic reconstruction of redundant fields only. Validation precedes export."""
    study.check(obj["source_kind"] == "physical" and obj["fit_allowed"] is False
                and obj["fields"] == list(FIELDS) and obj["samples"][0][0] == 0, "metadata")
    module = STUDIES[obj["kind"]]
    rows = []
    for step, values in zip(module.plan()["steps"], obj["samples"], strict=True):
        row = dict(zip(FIELDS, values, strict=True))
        row.update(verified=True, end_ns=row["start_ns"]+row["wall_ns"])
        if module in (study, sustain):
            row.update({k:v for k,v in step.items() if k != "id"})
            row["schema"] = "qk-ram-v1"
            row["logical_B"] = study.MIB*step["total_MiB"]
            row["passes"] = row["logical_B"]//(1024*step["size_KiB"])
        else:
            op, size, *extra = step["argv"]
            rep = int(extra[-1])
            row.update(schema="qk-cache-v1", operation=op, seed=rep, replica=rep,
                       cpu_start_ns=0, cpu_end_ns=row["cpu_ns"])
            if op == "chase":
                row.update(size_B=int(size)*1024, span_B=int(size)*1024, stride_B=32,
                           accesses=study.MIB, logical_B=4*study.MIB, src_offset=0, dst_offset=0)
            else:
                size = int(size)
                n = (8*study.MIB+size-1)//size
                row.update(size_B=size, span_B=4*study.MIB, stride_B=(size+63)//64*64,
                           src_offset=int(extra[0]), dst_offset=int(extra[1]),
                           accesses=n, logical_B=n*size)
            row["ns_per_access"] = row["wall_ns"]/row["accesses"]
        row["traffic_B"] = row["logical_B"]*(2 if row["operation"] == "copy" else 1)
        rows.append(row)
    return module.reduce(rows)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("samples", type=Path)
    opt = cli.parse_args()
    print(json.dumps(reduce(json.loads(opt.samples.read_text(), object_pairs_hook=study.unique)),
                     allow_nan=False, indent=2))
