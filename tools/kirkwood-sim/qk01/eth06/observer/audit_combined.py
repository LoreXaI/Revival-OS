# SPDX-License-Identifier: GPL-3.0-or-later
"""Audit the sealed combined grid from its rows alone, without replay."""
import json
from hashlib import sha256
from pathlib import Path
from statistics import median
import sys
from itertools import product

source=Path(sys.argv[1])
def read(name, pin):
    raw=(source/name).read_bytes()
    if sha256(raw).hexdigest()!=pin: raise ValueError(name)
    return raw
p=json.loads(read("plan.json","77635142fa6c7a4e97419eb41636a6db8957c23b812711946cfe67b50e6c613a"))
raw=read("grid.jsonl","39d712cfc99538723b86bf980431ad3981df02cf584008e714aa998ab3d34c2d")
axes={**p["contexts"],"phase":p["health_phase_16ths"],"arm":p["arms"],"profile":list(p["scenarios"])}
expected=set(product(*axes.values()))
rows={}
for line in raw.splitlines():
    d=json.loads(line)
    k=tuple(d[a] for a in axes)
    expected.remove(k)
    x=d["result"]
    assert sum(x["cpu_ns"].values())==x["busy_ns"]==x["elapsed_ns"]-x["idle_ns"]
    assert x["cpu_ns"]["worker"]==x["worker_ns"]
    if d["profile"]=="central":
        rows[k[:-1]]=x
assert not expected and len(rows)==3072

def stats(values):
    seq=sorted(values)
    def q(i): return round(seq[(i*len(seq)-1)//100],8)
    return [q(i) for i in [10,50,90]]
def collect(rows):
    return {k:stats(e[k] for e in rows) for k in rows[0]}

out=dict(axes=p["bit_order"],units="ms per MiB SMB unless labeled; nearest-rank p10,p50,p90",primary={},marginal={})
central=p["scenarios"]["central"]
base=p["anchors"]
tx=sum(n*base["tx"+b][0] for n,b in [(6,"8"),(1,"1")])
delay=sum(n*(base["tx"+b][1]-base["tx"+b][0]) for n,b in [(6,"8"),(1,"1")])
direct=sum(n*int(median(base["direct_pairs_ns"][b]))*central["direct_pct"]//100 for n,b in [(6,"8"),(1,"1")])
reuse=sum(n*p["multiplicities"]["host_replay_avoided_accept_close_per_READ"][b]*central["reuse_us"]*1000 for n,b in [(6,"8"),(1,"1")])
extra=49*p["assumptions"]["worker_extra_ms_per_8MiB"]*10**6//8
link=49*(1<<20)*8
actors=["worker","stack","health","irq-watch","thermal","web","supervisor","storage","dashboard","nfs"]
N=49*10**6
for arm in ["0000","1111"]:
    prefix=tuple(p["primary"][a] for a in p["contexts"])
    measured=[]
    for phase in p["health_phase_16ths"]:
        x=rows[prefix+(phase,arm)]
        actor={k:x["cpu_ns"].get(k,0) for k in actors}
        assert sum(actor.values())==x["busy_ns"]
        tx_net=tx-direct*int(arm[0])-reuse*int(arm[1])
        assert actor["worker"]==tx_net+extra
        critical=actor["worker"]+actor["stack"]
        other=x["busy_ns"]-critical
        ready=x["elapsed_ns"]-critical-delay-link
        overlap=other-ready
        assert ready>=0 and overlap>=0 and overlap+x["idle_ns"]==delay+link
        d=dict(**actor,worker_tx_before=tx,worker_tx_net=tx_net,worker_extra=extra,
               saved_direct=direct*int(arm[0]),saved_reuse=reuse*int(arm[1]),
               guarded=x["guard_ns"],services=x["services_ns"],busy=x["busy_ns"],
               idle=x["idle_ns"],elapsed=x["elapsed_ns"],cpu_on_chain=critical,
               waits_tx=delay,waits_link=link,ready=ready,overlap=overlap,
               chain_floor=critical+delay+link,
               floor_above_10=critical+delay+link-49*10**8)
        measured.append({k:v/N for k,v in d.items()})
    out["primary"][arm]=dict(bands=collect(measured),phase_ms_per_MiB=measured,
                             ceiling_mib_s=round(1000/measured[0]["chain_floor"],8))
for j,factor in enumerate(p["bit_order"]):
    seq=[]
    for k,x in rows.items():
        before=k[-1]
        if before[j]=="1": continue
        after=before[:j]+"1"+before[j+1:]
        y=rows[k[:-1]+(after,)]
        seq.append(dict(speed_pct=100*(x["elapsed_ns"]/y["elapsed_ns"]-1),
                        saved_busy=(x["busy_ns"]-y["busy_ns"])/N,
                        saved_elapsed=(x["elapsed_ns"]-y["elapsed_ns"])/N,
                        saved_worker=(x["worker_ns"]-y["worker_ns"])/N,
                        maxgap_delta_ms=(y["max_gap_ns"]-x["max_gap_ns"])/10**6,
                        nfs4_delta_MiB=y["nfs_4s_MiB"]-x["nfs_4s_MiB"]))
    assert len(seq)==1536
    out["marginal"][factor]=dict(n=len(seq),bands=collect(seq),
            faster=sum(x["speed_pct"]>0 for x in seq), slower=sum(x["speed_pct"]<0 for x in seq),
            nfs4_less=sum(x["nfs4_delta_MiB"]<0 for x in seq),
            longer_gap=sum(x["maxgap_delta_ms"]>0 for x in seq))
print(json.dumps(out,indent=2,sort_keys=True))
