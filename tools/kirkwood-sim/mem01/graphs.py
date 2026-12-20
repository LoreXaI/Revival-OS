"""Deterministic vector charts. No browser or external modules."""
from html import escape
import csv,sys
from pathlib import Path
from statistics import mean

def chart(out,name,title,subtitle,xlabels,lines,unit):
    body=[]
    def label(x,y,s,size=14,color="#17364c",align="middle"):
        body.append(f'<text x="{x}" y="{y}" text-anchor="{align}" font-family="DejaVu Sans,sans-serif" font-size="{size}" fill="{color}">{escape(str(s))}</text>')
    body.append('<rect width="100%" height="100%" fill="#f6fafb"/>')
    label(26,35,title,23,align="start")
    label(26,62,subtitle,14,align="start")
    data=[0]+[v for _,vs in lines for v in vs]
    lo,hi=min(data),max(data)
    if lo==hi:
        hi=lo+1
    x=lambda i:92+720*i/(len(xlabels)-1)
    y=lambda v:340-212*(v-lo)/(hi-lo)
    for i in range(5):
        v=lo+i*(hi-lo)/4
        body.append(f'<path d="M92 {y(v)}h720" stroke="#bfd3da"/>')
        label(82,y(v)+5,f"{v:.1f}",13,align="end")
    if lo<0<hi:
        body.append(f'<path d="M92 {y(0)}h720" stroke="#38506a" stroke-dasharray="4 3"/>')
    for i,v in enumerate(xlabels):
        label(x(i),370,v)
    for p,(series,values) in enumerate(lines):
        color=("#026e70","#af4914","#654097","#135e9c")[p]
        label(94+p*190,100,series,15,color,"start")
        pairs=" ".join(f"{x(i):.2f},{y(v):.2f}" for i,v in enumerate(values))
        body.append(f'<polyline points="{pairs}" fill="none" stroke="{color}" stroke-width="2.7"/>')
        for i,v in enumerate(values):
            body.append(f'<circle cx="{x(i):.2f}" cy="{y(v):.2f}" r="4" fill="{color}"><title>{v:.3f}</title></circle>')
    label(450,403,unit,14)
    out.joinpath(name+".svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 428">\n'+'\n'.join(body)+'\n</svg>\n')

if __name__=="__main__":
    root=Path(sys.argv[1])
    def rows(name):
        with (root/name).open() as f:
            return list(csv.DictReader(f,delimiter="\t"))
    data=rows("lives.tsv")
    def curve(v,n,key,mode="together"):
        return [float(r[key]) for r in data if r["series"]==v and int(r["capacity"])==n
                and r["size"]=="1514" and r["release"]==mode]
    labels=["0","0,1","0,5","1","2","5","10","20","50"]
    axis="Vita nominale in ms · passi discreti · 32 frame da 1.514 B per ms"
    chart(root,"life","Quota di riuso (%)","16 poll sintetici · valore durante la finestra, escluso il primo riempimento",labels,
        [("R2 / 32",curve("R2",32,"reused_pct")),("R2 / 128",curve("R2",128,"reused_pct")),
         ("128 dispersi",curve("R2",128,"reused_pct","spread"))],axis)
    chart(root,"uncertainty","Risparmio di CPU su C2 (%)","R2 / 128 · scenari di costo ipotetici, anche fuori dai limiti di RAM",labels,
        [(lab,curve("R2",128,k)) for lab,k in zip(("Basso","Centrale","Alto"),("cheap","middle","expensive"))],axis)
    panel=[r for r in rows("marginal.tsv") if r["family"]=="all" and r["scale"]=="middle"]
    for field,name,title in [("gain_pct","saturation","Variazione favorevole di CPU su C2 (%)"),
                              ("delta_KiB","memory","Picco aggiuntivo medio su C2 (KiB)")]:
        chart(root,name,title,"M1 sintetica · lavoro completato per coppia, prima dei limiti su RAM e latenza",
              [r["capacity"] for r in panel if r["series"]=="R2"],
              [(v,[float(r[field]) for r in panel if r["series"]==v]) for v in ("R2","R2T","R3")],
              "Capacità del ptr_ring in elementi · passi discreti · denominatori in marginal.tsv")
