"""Run the additional controls on copies of the original guest only."""
from pathlib import Path
import subprocess as sp
import sys
import os
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent))
from experiment import base,kit,sha,check,shared

def matrix(order):
    rows=[("native",200000,probe,0,shared,4,post)
          for post in (0,1,2) for probe in (0,1)]
    rows += [(policy,limit,1,0,shared,depth,0)
             for policy,limit,depth in (("native",200000,2),("carry",79872,4),("carry",79872,2))]
    return rows if order=="start" else rows[::-1]

def setup(folder,p,tag,mode,case,work):
    image,_=kit(folder,p,tag,"pilot",case,work)
    k=folder/"kit"
    (k/"phases").write_text("".join(" ".join(map(str,row))+"\n" for row in matrix(mode)))
    sh=k/"phases.sh"
    script=sh.read_text().replace("reader depth;","reader depth post;").replace("    ./timeline",'''    echo "$post" > "$ctl/pass08"
    grep -qx "$post" "$ctl/pass08"
    echo "POST $post"
    ./timeline''').replace("done < phases","done < phases\necho 0 > \"$ctl/pass08\"")
    check(script.count("/pass08")==3,"post")
    sh.write_text(script)
    manifest={f.name:sha(f) for f in sorted(k.iterdir()) if f.name!="checks"}
    (k/"checks").write_text("".join(f"{h}  {name}\n" for name,h in manifest.items()))
    image.unlink()
    sp.run(["mkfs.ext4","-qF","-d",k,image,"16M"],check=True,stdout=sp.DEVNULL)
    return image,manifest

def run(lab,tmp,name,pin,select=("C4","REF")):
    os.umask(0o077)
    work=lab/"lab-results/raid1-opt-01/c"
    out=work/"pacing"
    p=base.inputs(lab,work)
    p["kernel"]=tmp/"linux/arch/arm/boot/zImage"
    check(sha(p["kernel"])==pin,"kernel")
    base.setup=setup
    (out/name).mkdir()
    for mode,tags in (("start",("REF","C4")),("return",("C4","REF"))):
        for tag in tags:
            if tag not in select: continue
            check(not any((d/"STOP").exists() for d in (work,out)),"STOP")
            base.boot(p,base.CASES[1],tag,mode,out/name/(mode+tag),work)

if __name__=="__main__":
    run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),"resume",
        "d2964695c97f75973b74e136945cc41719e9f4cd1a5109c943958a91b74efac5")
