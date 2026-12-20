"""Cross-geometry oracle and copybreak curves for the frozen hybrid data."""
from pathlib import Path
from statistics import mean
import sys,json,csv
from assess import write
from campaign import digest,enc
from graphs import chart

def winners(folder):
    meta=json.loads((folder/"manifest.json").read_bytes())
    for name,pin in zip(meta["profiles"],meta["sha256"],strict=True):
        rows=json.loads((folder/(name+".json")).read_bytes())["rows"]
        if digest(enc(rows))!=pin:
            raise ValueError("unapproved input")
        for r in rows:
            a=r["arms"]
            for k in ("middle","optimistic","expensive"):
                usable=not a[0]["exclude"][k] and not a[1]["exclude"][k]
                row=dict(profile=name,seed=r["seed"],parent=r["parent"],life=r["life"],
                         budget=r["params"]["budget_pages"],scale=k,valid=usable)
                if not usable:
                    yield row
                    continue
                choices=[i for i in range(len(a)) if not a[i]["exclude"][k]]
                i=min(choices,key=lambda idx:a[idx][k]["cpu"])
                v,n,b=meta["arms"][i]
                ties=sum(a[z][k]["cpu"]==a[i][k]["cpu"] for z in choices)
                yield dict(**row,series=v,capacity=n,cut=b,ties=ties,
                           gain=100*(1-a[i][k]["cpu"]/a[1][k]["cpu"]),
                           packets=a[i]["packets"],copied=a[i]["copies"])

def main(folder):
    write(folder/"joint.tsv",winners(folder))
    with (folder/"matrix.tsv").open() as f:
        grid=list(csv.DictReader(f,delimiter="\t"))
    def series(v):
        return [int(r["eligible"]) for r in grid if r["group"]=="all" and r["mode"]=="middle"
                and r["cap"]=="64" and r["geometry"]==v]
    chart(folder,"accept","Casi entro i limiti su 71 confrontabili","Capacità 64 · costo centrale sintetico · inclusi i vincoli di servizio, RAM e latenza",
          ["senza","64","96","128","192","256","384","512"],
          [("Pagina intera",series("full")),("Due metà",series("half"))],
          "Soglia di copia in byte L2 · passi discreti · ammissibilità, indipendente dal risparmio CPU")
if __name__=="__main__":
    main(Path(sys.argv[1]))
