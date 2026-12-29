"""External rate sensitivity only. This file is not imported during selection."""
import hashlib
import json
from pathlib import Path
import sys


def accounting(t):
    dose=t["dose_MiB"]
    n=sum(d["read_ops"] for d in t["members"])
    merged=sum(d["merged"] for d in t["members"])
    if n!=t["reads"] or abs(t["busy_ms"]/dose-t["cpu_ms_MiB"])>1e-8:
        raise ValueError("totals")
    return dict(logical_MiB=dose,read_completed=n,read_merged=merged,
        reads_s=n/t["span_s"],logical_inputs_per_MiB=(n+merged)/dose,
        irq_read=t["irq"]["storage"]/n,irq_s=t["irq"]["storage"]/t["span_s"],
        reads_per_MiB=n/dose,cpu_ms_MiB=t["busy_ms"]/dose,
        rate_MiB_s=dose/t["span_s"])


def report(rows):
    a,b=[accounting(row["total"]) for row in rows]
    saved=a["cpu_ms_MiB"]-b["cpu_ms_MiB"]
    extra=saved-(11.557-2.136)
    return dict(REF=a,C4=b,saved=saved,unexplained=extra,
        us_per_read_missing=1000*extra/(a["reads_per_MiB"]-b["reads_per_MiB"]),
        conditional_points={s:s*saved/10 for s in (8,16,24,32,35.98)})


if __name__=="__main__":
    path=Path(sys.argv[1])
    if path.is_dir():
        rows=[]
        for name in ("REF","C4"):
            raw=(path/(name+".json")).read_bytes()
            rows.append(dict(name=name,sha256=hashlib.sha256(raw).hexdigest(),
                             total=json.loads(raw)["total"]))
    else:
        rows=json.loads(path.read_text())["inputs"]
    print(json.dumps(dict(inputs=rows,derived=report(rows)),sort_keys=True,indent=2))
