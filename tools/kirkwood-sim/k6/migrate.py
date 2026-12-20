"""Lossless K5 snapshot on K6, external to Git. The scientific digests pin the replay."""
import argparse
from collections import Counter
import csv
from pathlib import Path
from .common import blob,code_id,decode,digest,require,stream,write
from .freeze import SIM

CHECKS="tools/kirkwood-sim/examples/k5/scientific.sha256"


def missing(value,key=""):
    if value is None:
        yield key
    elif isinstance(value,dict):
        for k,v in value.items():
            yield from missing(v,key+"/"+k)
    elif isinstance(value,list):
        for n,v in enumerate(value):
            yield from missing(v,key+"/"+str(n))


def checked(folder):
    pins={}
    for line in blob(SIM,CHECKS).decode().splitlines():
        sha,path=line.split()
        if path.startswith("full5/"):
            name=path[6:]
            require(digest((folder/name).read_bytes())==sha,"K5 mismatch "+name)
            pins[name]=sha
    require(len(pins)==13,"expected complete K5 campaign")
    return pins


def migrate(folder,out):
    pins=checked(folder)
    out.mkdir(parents=True,exist_ok=False)
    kinds={}
    counters=Counter()
    tables={}
    def rows(name):
        with (folder/name).open(encoding="utf-8",newline="") as src:
            tsv=name.endswith(".tsv")
            records=csv.DictReader(src,delimiter="\t") if tsv else map(decode,src)
            for i,r in enumerate(records,2 if tsv else 1):
                rid=r.get("run_id")
                if name=="v1/runs.jsonl":
                    require(rid not in kinds,"run collision")
                    kinds[rid]=r["source_kind"]
                    counters[(r["source_kind"],r["status"])]+=1
                if rid is not None:
                    require(rid in kinds,"unresolved run")
                # No recoding of nullable v1 values, splits or inferred decision labels.
                yield dict(line=i,kind=kinds[rid] if rid else "reference",value=r,
                           missing_reason={k:"null in frozen K5, retain native missing_reasons"
                                           for k in missing(r)})
    for name in ["v1/runs.jsonl"]+sorted(set(pins)-{"v1/runs.jsonl"}):
        target=name.replace("/","_").replace(".tsv",".jsonl")
        tables[target]=dict(source="full5/"+name,input_sha256=pins[name],
                           formula="lossless_json_v1" if name.endswith(".jsonl") else "tabular_strings_v1",
                           **stream(out/target,rows(name)))
    result=dict(schema="k6-archive-v1",source_git=SIM,code=code_id("migrate.py","freeze.py"),
                checks=CHECKS,checks_sha256=digest(blob(SIM,CHECKS)),usage="historical_only",
                counts=[dict(kind=k,status=s,n=n) for (k,s),n in sorted(counters.items())],
                tables=tables)
    write(out/"manifest.json",result)
    return result


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder",type=Path)
    cli.add_argument("out",type=Path)
    args=cli.parse_args()
    print(migrate(args.folder,args.out)["counts"])
