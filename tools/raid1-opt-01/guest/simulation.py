"""Forward scenarios from the frozen MEM-04C envelope, independent of guest times."""
import hashlib
import json
from pathlib import Path
import sys


def simulate(sim):
    for rel, digest in (
        ("sim08/governor.py","1e136490736eb7220421cf45465b73bc27651d35545f0e0fd9d410aa0a32b95a"),
        ("sim08/release/pacing.py","78a73287d6739bd1a3259024a958145561acb057cf593f62a58ddf4c0026cee1"),
        ("sim08/release/carry.py","52be15769824a1d720c6ad6be0f44330ad56b06589c565e97a8436aa4b06af5e"),
    ):
        if hashlib.sha256((sim/rel).read_bytes()).hexdigest()!=digest:
            raise ValueError(rel)
    sys.path.insert(0,str(sim))
    from mem04c.feroceon.budget import scenarios
    from sim08.release.carry import Carry
    from sim08.release.pacing import compact
    data=(sim.parents[1]/"wiki/docs/testing/evidence/mem04c/ram1/budget.json").read_bytes()
    if (hashlib.sha256(data).hexdigest()!="e5b8813484523b568d9cf9866579a09857ba6fc94ee8fb78e301a4cf086e92ac"
            or json.loads(data)!=scenarios()):
        raise ValueError("RAM1 envelope")
    rows=[]
    for p in scenarios()[:6]:
        for disk in (28,96):
            capacity=int(min(disk,p["cpu_ceiling_MiB_s"])*1024)/1024
            for cap in (16,32,None):
                for policy in ("native","carry"):
                    metrics=compact("native" if policy=="native" else Carry(),
                                    capacity=capacity, cap=cap, depth=4)
                    rows.append(dict(saved=p["net_fraction"],disk_MiB_s=disk,
                        capacity_MiB_s=capacity,limit_MiB_s=cap,policy=policy,
                        rate_MiB_s=metrics[0],waits=metrics[1],same_progress=metrics[2],
                        peak_KiB_10_20_100ms=metrics[3:6],end_us=metrics[6]))
    return dict(envelope=scenarios(),logical_KiB=8191*64,depth=4,rows=rows)


if __name__=="__main__":
    print(json.dumps(simulate(Path(sys.argv[1]).resolve()),indent=2,sort_keys=True))
