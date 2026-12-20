"""Count static ARM instruction sites and trace selected paths in disassembly."""
from pathlib import Path
from collections import Counter
import subprocess,sys,re,difflib
from assess import write

def decode(tool,obj):
    data=subprocess.check_output([tool+"objdump","-dr",obj],text=True)
    symbols={}
    for part in re.split(r"(?m)^[0-9a-f]+ <",data):
        if ">:" not in part:
            continue
        name,code=part.split(">:",1)
        if name.startswith("$") or "\n" in name:
            continue
        rows=[]
        for line in code.splitlines():
            match=re.match(r"\s*([0-9a-f]+):\s+([0-9a-f]{8})\s+([a-z][.a-z0-9]*)\s*(.*?)$",line)
            if match:
                pc,word,op,args=match.groups()
                rows.append([int(pc,16),op,args.split(";")[0].strip(),""])
            rel=re.search(r"R_ARM_(CALL|JUMP24|PC24)\s+(\S+)",line)
            if rel and rows:
                rows[-1][-1]=rel.group(2)
        if rows:
            symbols[name]=rows
    return symbols

def selected(obj,func):
    return [r for f,l in obj.items() if f.split(".")[0] in func for r in l]

def compare(objects):
    for a,b in (("R0","H"),("H","R1"),("R0","R1"),("R1","R1B")):
        for label,names in (("refill",["rxq_refill","mem01_get_skb"]),("receive",["rxq_process"]),
                           ("poll",["mv643xx_eth_poll"]),("open",["mv643xx_eth_open"]),
                           ("close",["rxq_deinit"]),("driver",None)):
            def ops(o):
                return [(m,s) for _,m,_,s in selected(o,names or [x.split(".")[0] for x in o])]
            left,right=ops(objects[a]),ops(objects[b])
            same=sum(n for i,j,n in difflib.SequenceMatcher(None,left,right,autojunk=False).get_matching_blocks())
            yield dict(before=a,after=b,region=label,old=len(left),new=len(right),net=len(right)-len(left),
                       removed=len(left)-same,added=len(right)-same)

def main(objects,side,build,cross,dest):
    tool=cross.read_text().strip()
    decoded={v:decode(tool,(side if v=="R1B" else objects)/("lcd-"+v+"-0-off-0.o"))
             for v in ("R0","H","R1","R1B")}
    write(dest/"assembly.tsv",compare(decoded))
    decoded["linux"]=decode(tool,build/"net/core/skbuff.o")
    with (dest/"review.txt").open("w") as f:
        for v,obj in decoded.items():
            for name,rows in obj.items():
                if name.split(".")[0] in ("rxq_refill","mem01_get_skb","__netdev_alloc_skb","napi_alloc_skb","napi_skb_cache_get","__build_skb"):
                    print(v,name,len(rows),file=f)
                    for pc,m,args,s in rows:
                        print(f"{pc:x} {m} {s or args}",file=f)

if __name__=="__main__":
    main(*map(Path,sys.argv[1:]))
