"""Recompute historical ratios from integrity-checked K6 exports only."""
import argparse, json, hashlib, subprocess
from pathlib import Path

POLICY="73a727824138d6410ce479260c6f961c47977ed6"
SIM="ee95a8b1243a0d8f0f71a6054ba265b4a4733552"
SATA="610c292ea8ada622f184970c5bdf1729f4715460"
ETH="389ded37b221669903200be7f369efce8482325c"
SAMBA="9131d2989d3b01e17fb86486ccf0ddc3f273c942"
P0="981d81d1c03a1d9c702c7af6b445fea001053c92"
def blob(commit,path):
    return subprocess.check_output(["git","show",commit+":"+path])
def sha(b):
    return hashlib.sha256(b).hexdigest()

def ratios(folder):
    hist=json.loads(blob(POLICY,"tools/kirkwood-policy/ml03/results/review.json"))
    out={}
    for filename,h in hist["source"].items():
        raw=(folder/filename).read_bytes()
        if sha(raw)!=h:
            raise ValueError(filename)
        for r in map(json.loads,raw.splitlines()):
            if r["visibility"]!="batch" or r["split"]=="train":
                continue
            c=r["arms"]["c2"]
            a=r["arms"]["refill50"]
            if a["reasons"] or c["reasons"]:
                raise ValueError("unqualified history")
            dst=out.setdefault(r["split"],dict(episodes=0,saved=0,reuse={},successful=0))
            dst["episodes"]+=1
            dst["saved"]+=100*(1-a["cpu_ns"]/c["cpu_ns"])
            for life,stats in c["reuse"].items():
                dst["reuse"][life]=dst["reuse"].get(life,0)+stats["reused"]
            dst["successful"]+=c["reuse"]["0"]["reused"]+c["reuse"]["0"]["fresh"]
    for entry in out.values():
        entry["mean_sensitivity_pct"]=entry.pop("saved")/entry["episodes"]
        entry["reuse_pct"]={k:100*v/entry["successful"] for k,v in entry["reuse"].items()}
    assert [round(out["test"]["reuse_pct"][k],2) for k in ("0","5000000")]==[83.16,21.74]
    assert [round(out[s]["mean_sensitivity_pct"],2) for s in ("validation","test")]==[5.78,2.11]
    return out

if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder",type=Path)
    print(json.dumps(ratios(cli.parse_args().folder),sort_keys=True,indent=2))
