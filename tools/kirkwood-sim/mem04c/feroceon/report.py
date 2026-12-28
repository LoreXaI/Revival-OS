# SPDX-License-Identifier: GPL-3.0-or-later
"""Validate a complete RAM1 stdout before paired reductions."""
from pathlib import Path
from statistics import median
import sys
from .. import check, dump, sha

LAYOUT = ((1,16),(1,17),(16,16),(16,17),(16,256),(16,257),(256,256),(256,257))
CLOCKS = ("cpu","wall")


def reduce(rows):
    check(len(rows)==160)
    samples={}
    disturbances=[0]*4
    suspect=[]
    for ix,fields in enumerate(rows):
        p,i,pages,gap,k,wall,cpu,*flags=fields
        check(len(flags)==4 and min(flags)>=0 and min(cpu,wall)>0)
        expected,cell=divmod(ix,40)
        cell = 39-cell if expected%2 else cell
        index,slot=divmod(cell,5)
        check((p,i,k)==(expected,index,(index+2*(expected//2)+slot)%5))
        check((pages,gap)==LAYOUT[i])
        if cpu>wall*1.05 and cpu-wall>100000:
            suspect.append(ix)
        samples[p,i,k]=dict(cpu=cpu,wall=wall)
        disturbances=[x+y for x,y in zip(disturbances,flags)]
    check(not disturbances[1],"major fault")
    times={}
    for clock in CLOCKS:
        def series(i,k):
            return [samples[p,i,k][clock] for p in range(4)]
        def ratios(i,k,j,base):
            return [x/y for x,y in zip(series(i,k),series(j,base),strict=True)]
        def row(i,k):
            pair=ratios(i,k,i,0)
            return dict(ms_MiB=median(series(i,k))/4e6,
                        ratio=median(pair),pairs=[median(pair[:2]),median(pair[2:])],
                        vs_bitmap=median(ratios(i,k,i,3)),
                        bitmap_pairs=[median(ratios(i,k,i,3)[a:a+2]) for a in (0,2)])
        cells=[[row(i,k) for k in range(5)] for i in range(8)]
        prim=cells[2:6]
        distance=[[median(series(i,k))/median(series(i+1,k))
                   for k in range(5)] for i in (4,6)]
        times[clock]=dict(cells=cells,distance=distance,
            distance_pass=all(.5<=r<=2 for group in distance for r in group),
            bitmap_primary=all(r[3]["ratio"]<.75 and max(r[3]["pairs"])<1 for r in prim),
            beats_bitmap=[k for k in (1,2,4) if all(
                r[k]["vs_bitmap"]<=.9 and max(r[k]["bitmap_pairs"])<1 for r in prim)])
    return dict(times=times,suspect_cpu=suspect,disturbances=disturbances)


def report(path):
    header,*body,end=path.read_text("ascii").splitlines()
    check(header=="RAM1 4611 160 1024" and end=="RAM1 DONE")
    rows=[list(map(int,line.split())) for line in body]
    return dict(stdout=sha(path),rows=rows,**reduce(rows))


if __name__=="__main__":
    print(dump(report(Path(sys.argv[1]))),end="")
