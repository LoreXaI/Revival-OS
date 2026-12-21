"""Verify retained anonymous QK-01 observations. No guest or network required."""
from pathlib import Path
from hashlib import sha256, shake_256
from collections import Counter
import argparse
import json

def check(ok, label):
    if not ok:
        raise ValueError(label)

def verify(folder, runner):
    r=json.loads((folder/"result.json").read_bytes())
    frames=json.loads((folder/"geometry.json").read_bytes())
    return verify_data(r, frames, runner)

def verify_data(r, frames, runner, window=65535):
    # The published source names the guest-only fixture variable explicitly.
    source = runner.read_bytes()
    archived = source.replace(b"fixture_auth", b"token")
    check(r["runner"] in {sha256(x).hexdigest() for x in (source, archived)}, "runner digest")
    raw=json.dumps(frames,sort_keys=True,separators=(",",":")).encode()
    check(sha256(raw).hexdigest()==r["frames_sha256"] and len(frames)==r["frame_count"],"geometry")
    check(all(r[k] for k in ("base_verified","closed","released")),"cleanup")
    service=r["service"]
    check(service["encrypted"] and service["cap_B"]==8388608 and service["dialect"]=="SMB3.1.1","session")
    check(r["source_kind"]=="emulated" and not r["fit_allowed"],"classification")
    mtu=r["mtu_B"]
    check(mtu in (1488,1500),"MTU")
    sizes=[122880,122944,120032,120048,120064]
    plan=sizes+sizes[::-1]+[4096]
    data=shake_256(b"ETH-06/QK-SMB/01").digest(sum(plan[:-1])+16)
    check(sha256(data).hexdigest()==service["sha256"] and service["fixture_B"]==len(data),"fixture")
    pos=prior=0
    inner=[]
    for n,row in zip(plan,r["reads"],strict=True):
        part=data[pos:pos+n]
        check((row["request_B"],row["offset_B"],row["payload_B"])==(n,pos,len(part)),"geometry")
        check(row["sha256"]==sha256(part).hexdigest(),"payload")
        pos+=len(part)
        for key,extra in (("original_B",80),("transform_B",132),("direct_tcp_B",136)):
            check(row[key]==len(part)+extra,key)
        a,b=row["capture_index"]
        check(prior<=a<b<=len(frames),"index")
        prior=b
        for direction in ("rx","tx"):
            subset=[x for x in frames[a:b] if x["direction"]==direction and x["service"]=="smb"]
            check(row["frame_B"][direction]==dict(Counter(str(x["length"]) for x in subset)),"histogram")
        payload=row["tcp_payload_B"]
        check(sum(payload)==row["direct_tcp_B"] and max(payload)<=mtu-40,"tcp sum")
        check([x["length"]-54 for x in subset]==payload,"TCP segments vs L2")
        shorts=[i for i,v in enumerate(payload) if v<mtu-40]
        for j,s in zip(shorts,row["short_segments"],strict=True):
            check(s["ordinal"]==j and payload[j]==s["size_B"] and
                  sum(payload[:j+1])==s["end_B"],"short offset")
            check(s["frame_index"]==subset[j]["seq"] and
                  s["space_after_B"]+s["size_B"]==s["space_before_B"],"window space")
            check(s["last_ack_index"]<s["frame_index"] and
                  frames[s["last_ack_index"]]["direction"]=="rx","prior ACK index")
            if j<len(payload)-1:
                inner.append((s["end_B"],s["size_B"],s["space_after_B"]))
    shape=r["shape"]
    check(shape["all_contiguous"] and not any(shape["sequence_audit"].values()),"sequence summary")
    check(shape["client_windows_B"]=={str(window):shape["client_acks"]},"advertised window summary")
    print("PASS",mtu,len(plan),"READs",len(frames),"frames","internal short segments",dict(Counter(inner)))

if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folders",nargs="+",type=Path)
    cli.add_argument("--runner",type=Path,default=Path(__file__).with_name("probe_window.py"))
    arg=cli.parse_args()
    for folder in arg.folders:
        verify(folder,arg.runner)
