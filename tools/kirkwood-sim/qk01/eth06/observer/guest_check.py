# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify the guest captures without booting another ARM machine."""
from collections import Counter
import hashlib
import json
from pathlib import Path
from statistics import median
import sys

HERE=Path(__file__).parent
ORDER=("ash","local","relay","relay","local","ash")


def check(ok):
    if not ok:
        raise ValueError("observer guest contract")


def summary(data,phase,block,legacy=True):
    service=data["service"]
    sizes=[block]*6+[block//8]
    check(service["reads"]==sizes and service["encrypted"] is True and not service["aes_marvell"])
    check(service["payload_sha256"]==hashlib.sha256(hashlib.shake_256(b"ETH06-sampler-v1").digest(sum(sizes))).hexdigest())
    check(data["cpu"]=="arm926" and data["closed"] is True and not data["fit_allowed"]
          and not data["equivalent_to_live"] and not data["physical"])
    check(data["added_files"]["smbd"]==service["guest_userspace"]["smbd"]==
          "320d0384a177378d55b8ea92d7e2d2c347fcb43033153ddf467ae0119146c5c6")
    check(data["added_files"]["tx.so"]=="8e979efb867a6430eae6d8446d8d56a198b241b48f587e336779e18721b49bbb")
    sample=HERE/("sample-v1.sh" if legacy else "sample.sh")
    check(data["added_files"]["sample.sh"]==hashlib.sha256(sample.read_bytes()).hexdigest())
    check(data["added_files"]["sample"]=="3a78d932163e9a7a6f5e34f074a5940ff9f4285eafefa6e2abe8a648718ce2be")
    check(data["images"]=={k:v for k,v in json.loads((HERE.parents[1]/"inputs.json").read_bytes())
                            ["sha256"].items() if k in ("dtb","dtc","kernel","qemu","root")})
    first=list(zip(ORDER,(1,4,1,4,1,4)))
    order=first+first[::-1] if phase else [(k,None) for k in ORDER]
    groups={}
    extra=Counter()
    for r,(arm,trigger) in zip(data["cases"],order,strict=True):
        check((r["arm"],r.get("after_read"))==(arm,trigger))
        ends=r["host_completion_ns"]
        check(len(ends)==7 and all(0<=a<b for a,b in zip([0]+ends,ends)))
        prev=0
        h=[]
        for key,a,b in r["samples"]:
            check(key in ("I","H") and prev<=a<b and a<ends[-1])
            prev=b
            if key=="H":
                h.append((a,b))
        if phase:
            check(len(h)==1 and ends[trigger-1]<=h[0][0]<ends[trigger])
        else:
            check(h and r["samples"][0][0]=="H")
        if "encrypted_interim_B" in r:
            check(len(r["encrypted_interim_B"])==7)
            for record in r["encrypted_interim_B"]:
                check(record in ([],[125]))
                extra[str(len(record))]+=1
        g=groups.setdefault(arm+("-"+str(trigger) if trigger else ""),[])
        g.append(dict(elapsed_ns=ends[-1],gap45_ns=ends[4]-ends[3],
                      health_overlap45_ns=sum(max(0,min(b,ends[4])-max(a,ends[3])) for a,b in h),
                      rate_MiB_s=round(sum(sizes)*1e9/ends[-1]/2**20,6)))
    result={name:{k:median(r[k] for r in rows) for k in rows[0]} for name,rows in groups.items()}
    return dict(medians=result,interim_count_per_read=extra or None)


def report(d,legacy=True):
    guests=[json.loads((d/f"guest-0{n}.json").read_bytes()) for n in (2,4,5,6)]
    if not legacy:
        guests=[json.loads((d/f"guest-0{n}.json").read_bytes()) for n in (7,8)]
    for g in guests:
        check(g["added_files"]==guests[0]["added_files"])
    for g in guests[-2:]:
        check(all("encrypted_interim_B" in r for r in g["cases"]))
    extras={}
    if legacy:
        extras=dict(pilot=summary(guests[0],False,131072),discovery=summary(guests[1],False,8388608))
    c=summary(guests[-2],False,8388608,legacy)
    p=summary(guests[-1],True,8388608,legacy)
    delta={}
    for arm in ORDER[:3]:
        rows=p["medians"]
        delta[arm]={k:rows[arm+"-4"][k]-rows[arm+"-1"][k] for k in ("elapsed_ns","gap45_ns")}
    return dict(schema="eth06-observer-guest-check-v1",fit_allowed=False,physical=False,
                **extras,strict=c,phase=p,phase_delta_ns=delta,
                admission=False,transfer_to_hardware=False)


if __name__=="__main__":
    print(json.dumps(report(Path(sys.argv[1]),legacy="--explicit" not in sys.argv[2:]),indent=2,sort_keys=True))
