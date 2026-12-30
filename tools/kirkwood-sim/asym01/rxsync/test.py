"""Contract checks for the two independent H3 prototypes. No DMA access."""
import hashlib
import itertools
import json
from pathlib import Path
import subprocess
import sys
import tempfile

base = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(base/'dma'))
from dma import ranges, need


def lifecycle():
    # Normalized FIFO, H ordinary consumed, P copied waiting to rearm.
    slots = ['D']*4
    active, parked, maps, unmaps = 4,0,4,0
    for new in 'HPHP':
        need(slots.pop(0)=='D')
        active -= 1
        slots.append(new)
        if new=='P':
            parked += 1
        else:
            unmaps += 1
    for budget, oom in ((0,False),(1,True),(1,False),(1,False)):
        for _ in range(budget):
            if slots[active]=='H':
                if oom:
                    break
                maps += 1
            else:
                parked -= 1
            slots[active]='D'
            active += 1
        need(active == slots.count('D') and parked == slots.count('P'))
    need(slots == list("DDHP") and active+parked == maps-unmaps == 3)
    # Force quiescence. Every non-hole still owns the original full mapping.
    need(unmaps+sum(x!='H' for x in slots)==maps)


def check_patches(src=None):
    results = {}
    for folder in ('rxsync','copybreak'):
        work = base/folder
        patch = next(work.glob('*.patch'))
        pins = (work/'arm.txt').read_text().splitlines()
        if src:
            with tempfile.TemporaryDirectory() as tmp:
                args = ['patch','--batch','--fuzz=0','-s','-o','-']
                data = subprocess.check_output(args+['--forward',str(src),str(patch)],cwd=tmp)
                dest = Path(tmp)/'driver.c'
                dest.write_bytes(data)
                need(subprocess.check_output(args+['-R',str(dest),str(patch)],cwd=tmp)==src.read_bytes())
                for i,b in enumerate((src.read_bytes(),data)):
                    need(hashlib.sha256(b).hexdigest()==pins[i].split()[1])
        results[folder] = dict(patch=hashlib.sha256(patch.read_bytes()).hexdigest(), pins=pins)
    return results


def main():
    lifecycle()
    fast = total = 0
    for n, ok, aligned, size in itertools.product(range(65536),(True,False),(True,False),(1536,1504)):
        use = 20 <= n <= 1024 and ok and aligned and size == 1536
        length = (n+31)&~31 if use else size
        if use:
            need(n <= length <= size and length%32 == 0 and n-6 <= length-2)
            fast += 1
        else:
            need(length==size)
        total += 1
    need(fast==1005)
    print(json.dumps(dict(cases=total, fast=fast,
        controls=check_patches(Path(sys.argv[1]).resolve() if len(sys.argv)>1 else None),
        l2_pairs_17_slots={n:sum(ranges(32768-i*1824+32,(n+31)&~31)
            for i in range(1,18)) for n in (72,128,256,512,1024,1536)}),
        sort_keys=True,indent=2))


if __name__ == '__main__':
    main()
