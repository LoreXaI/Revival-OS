# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional offline projection of the two historical outer sample brackets."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from . import combined as m
from .reconcile import NET24
from .verify_combined import require

RAW = {"net-01":"96088e9755c60b7f1f736eb8b84dc4549d4a8f8bd311346492375cd68da7b2a9",
       "net24-01":"48cb1be2f588793fe88c791082c5017a88a443c0c8d3b87d1b2f15668adbf3b9"}


def project(root):
    records = []
    for name,pin in RAW.items():
        first = name == "net-01"
        data = m.sweep.checked("qk01/mem-v1/net.json" if first else "qk01/mem-v1/net24.json",
                               m.sweep.NET if first else NET24)
        rows = data["rows"][9:] if first else data["rows"]
        raw = (root/name/"full"/"raw.txt").read_bytes()
        require(sha256(raw).hexdigest()==pin, "unverified archive")
        lines = raw.decode().splitlines()
        probes = [json.loads(x) for x in lines if x.startswith("{")]
        cpus = [list(map(int,x.split()[1:9])) for x in lines if x.startswith("cpu ")]
        require(len(cpus)==2*len(rows)==2*len(probes), "outer intervals")
        for i,(r,p) in enumerate(zip(rows,probes)):
            require(all(r[k]==p[k] for k in r if k not in ("start_ns","end_ns")), "probe join")
            delta = [y-x for x,y in zip(cpus[2*i],cpus[2*i+1])]
            entry = dict(dst=r["blocks_mod64"], variant=r["variant"], order=i+1,
                         tx_wall_minus_cpu_ns=r["wall_ns"]-r["cpu_ns"],
                         verify_wall_minus_cpu_ns=r["verify_wall_ns"]-r["verify_cpu_ns"],
                         outer_ticks=sum(delta), outer_busy_ticks=sum(delta)-delta[3]-delta[4],
                         outer_softirq_ticks=delta[6])
            for label, marker in (("crypto_irq","f1030000.crypto"), ("eth_irq","eth0"),
                                  ("sata_irq","sata_mv")):
                counts = [int(x.split()[1]) for x in lines if marker in x and x.split()[0].endswith(":")]
                require(len(counts)==2*len(rows), marker)
                entry[label] = counts[2*i+1]-counts[2*i]
            records.append(entry)
    return dict(raw_sha256=RAW, scope="outer bracket includes setup, TX, verification and teardown",
                fit_allowed=False, records=records)


if __name__ == "__main__":
    print(json.dumps(project(Path(sys.argv[1])),indent=2,sort_keys=True))
