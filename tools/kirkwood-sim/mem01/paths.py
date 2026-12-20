"""Count instruction words in manually reviewed basic blocks for this exact build."""
from pathlib import Path
import json,sys
from assembly import decode,write

# Closed ranges of object offsets. Scope: normal softirq, successful allocation,
# map success, remaining descriptors, exact budget, no IRQ interruption.
blocks={
 "R0":("2708-2734","2738-2750 276c-2780 2798-281c","2738-2740 278c-2794"),
 "H":("2708-2730","2734-2748 2768-27b8 27e4-282c","2734-2738 2760-2764"),
 "R1":("270c-2744","2748-275c 2780-27c0 2810-2838 284c-2894","2748-274c 2774-277c"),
 "R1B":("2708-2748 2794-27b0 2750-2758","275c-2770 27b4-2804 285c-28a4","275c-2760 2788-2790")
}
alloc={
 "__netdev_alloc_skb":"4c30-4c64 4c84-4cb8 4d00-4d30 4cd8-4cf0 4d34-4d6c",
 "napi_alloc_skb":"30ac-30c8 30ec-310c 31b0-31d8 3188-31a0 31dc-3218"
}

def slots(rows,spec):
    by_pc={pc:op for pc,op,_,_ in rows}
    return sum(1 for pair in spec.split() for start,end in [map(lambda n:int(n,16),pair.split("-"))]
               for pc in range(start,end+4,4) if by_pc[pc])

def report(objects,side,build,cross):
    tool=cross.read_text().strip()
    kernel=decode(tool,build/"net/core/skbuff.o")
    for v,(prefix,loop,end) in blocks.items():
        binary=(side if v=="R1B" else objects)/("lcd-"+v+"-0-off-0.o")
        code=decode(tool,binary)["rxq_refill"]
        allocator="napi_alloc_skb" if v in ("R1","R1B") else "__netdev_alloc_skb"
        fixed=slots(code,prefix)+slots(code,end)
        per=slots(code,loop)
        other=slots(kernel[allocator],alloc[allocator])
        yield dict(series=v,once=fixed,loop=per,allocator_body=other,one=fixed+per+other,
                   sixteen=fixed+16*(per+other))

if __name__=="__main__":
    write(Path(sys.argv[5]),report(*map(Path,sys.argv[1:5])))
