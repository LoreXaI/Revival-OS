"""Falsification outside M1. Long flows, delayed retirement, shared page upper bounds."""
from campaign import run,qualify,COSTS
from assess import write
from model import simulate
from pathlib import Path
import sys

def flows():
    for length in (16,256):
        for count in (32,64):
            for us in (0,100,2000,5000,20000):
                events=[(i*1000000,[(1514,us*1000,True,False)]*count) for i in range(length)]
                case=({},events,[(1400,0,250000)]*len(events),dict(horizon_ns=length*1000000,budget_pages=4096))
                base=run(case,"R0",0)
                simple=run(case,"R1",0)
                for n in (31,32,48,63,64,78,79,80,96,128,160):
                    a=run(case,"R2",n)
                    errors=qualify(a,base,"middle")
                    assert not a["errors"]
                    yield dict(turns=length,group=count,life_us=us,cap=n,
                               eligible=not errors,exclusions=",".join(errors) or "ok",
                               peak_delta_KiB=(a["peak_bytes"]-base["peak_bytes"])/1024,
                               rest_delta_KiB=(a["rest_bytes"]-base["rest_bytes"])/1024,
                               maps=a["map"],reused=a["reused"]/a["packets"],
                               max_poll_us=a["middle"]["maximum"]/1000,
                               r0_max_us=base["middle"]["maximum"]/1000,
                               **{k:100*(1-a[k]["cpu"]/simple[k]["cpu"]) for k in COSTS})

def projected():
    # 128 descriptors consumed in complete pairs. At the time any pair is
    # consumed, its allocation-side fragment bias has already been retired.
    # No odd batch sizes, no GRO/clone, no pressure. This is a geometric
    # bound, not an implementation of page_pool_alloc_frag().
    for life in (0,1,5,20):
        for alignment in ("paired","alternating"):
            delayed=([life]*16+[0]*16 if alignment=="paired" else [life,0]*16)
            def seq(holds):
                return [(i*1000000,[(1514,ms*1000000,True,False) for ms in holds])
                        for i in range(64)]
            full=seq(delayed)
            double=seq([max(delayed[i:i+2]) for i in range(0,len(delayed),2)])
            total=64*32
            assert len(double[0][1])*128==total
            for kind,slots,events,cap in (("R0",128,full,0),("R2",128,full,64),("pair",64,double,64)):
                r=simulate(events,"R0" if kind=="R0" else "R2",cap,ring=slots,horizon_ns=64000000)
                assert r["drained"] and not r["counts"]["drops"]
                # Conservative, uncorrelated upper bound on the extra SKB heads.
                extra=0 if kind!="pair" else 64*4+128*4+192*16*(1+life)
                sync=sum(r[key]["sync_dev"] for key in ("counts","after"))
                yield dict(life_ms=life,order=alignment,kind=kind,descriptors=128,frames=total,
                           peak_data_pages=r["peak_pages"],rest_data_pages=r["rest_pages"],
                           peak_upper_KiB=(r["peak_bytes"]+extra)/1024,
                           sync_device_B=sync*(4096 if kind=="pair" else 1536) if cap else total*1536,
                           sync_cpu_B=total*1536,charged_B={"R0":2016,"R2":4288,"pair":2240}[kind],
                           maps=r["counts"]["map"],pool_hold_ms=r["little"]["pool_hold_ns"]/1e6)

if __name__=="__main__":
    root=Path(sys.argv[1])
    write(root/"long.tsv",flows())
    write(root/"paired.tsv",projected())
