# SPDX-License-Identifier: GPL-3.0-or-later
"""Reduce complete sealed acquisitions. Never invoke the private transport."""
import json
from hashlib import sha256
from pathlib import Path
from .tx import project, score, require
from .transfer import PRIOR, PUBLIC


def verify(group):
    require(group["fit_allowed"] is False and group["forecast"]==PRIOR,"freeze")
    require(sorted(r["peer"] for r in group["rows"])==["i3","ryzen"],"pair")
    for row in group['rows']:
        require(score(row)==row["score"],"score")
        require(row["guard"]["irq"]==row["irq"] and not row["guard"]["loss"],"port coverage")
        require(all(x["in_flight"]==[0,0] and x["read_sectors"]==x["written_sectors"]==0
                    for x in row['guard']['blocks']),"disk I/O")
        require(row["tx"]["tcp"]["segs_in"]==row["rx"]["tcp"]["segs_out"],"reverse disagreement")


def extract(folder, digest):
    def raw(path):
        f=folder/path
        require(f.resolve().is_relative_to(folder) and not f.is_symlink(),"scope")
        return f.read_bytes()
    sealed=raw("manifest.json")
    require(sha256(sealed).hexdigest()==digest,"parent seal")
    manifest=json.loads(sealed)
    for k,h in manifest.items():
        require(sha256(raw(k)).hexdigest()==h,"child seal")
    def get(path):
        data=raw(path)
        require(sha256(data).hexdigest()==manifest[path],"unsealed")
        return data

    report=json.loads(get('result.json'))
    gate=json.loads(get("gate.json"))
    require(sha256(get("gate.json")).hexdigest()==report["gate_sha256"],"gate")
    identity=json.loads((PUBLIC/"identity.json").read_bytes())
    require(gate["authorization"] and gate["forecast_sha256"]==PRIOR and gate["p1_sha256"]==identity["p1_image_sha256"]
            and not gate["probes"] and not gate["storage_io_allowed"] and not gate["fit_allowed"],"contract")
    require(report["id"]==gate["id"] and report["status"]=="complete" and
            report["attempted"]==report["completed"]==[x['id'] for x in gate["order"]],"incomplete")
    rows=[]
    for spec in gate["order"]:
        peer=spec["target"]
        require(peer in ("i3","ryzen"),"unexpected endpoint")
        def obj(name):
            return json.loads(get(peer+'/'+name+'.json'))
        g=obj('guardian/review')
        tr=obj('transport')
        require(all(g[k] is True for k in ("guard_verified","cleanup_verified","postflight_verified","integrity"))
                and tr['ok'] and tr['cleanup_verified'] and tr['postflight_verified'] and not tr["unconfirmed"],"closure")
        require(obj("result")["status"]=="complete" and obj("pair")["spec"]==spec,"case")
        d=g['delta']
        row=project(get(peer+"/pair.json"),peer,d["irq"])
        row.update(guard={k:d[k] for k in ("blocks","context_switches","cpu_ticks","irq","loss","mac","softirq_events","tcp_global")},
                   guard_span_cs=d['end_cs']-d['start_cs'],score=score(row))
        rows.append(row)
    result=dict(id=report['id'],manifest_sha256=digest,files=len(manifest),gate_sha256=report["gate_sha256"],
                forecast=PRIOR,fit_allowed=False,rows=rows)
    verify(result)
    return result


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('digest')
    args=parser.parse_args()
    print(json.dumps(extract(args.folder.resolve(),args.digest),indent=2,sort_keys=True))
