"""Cross-build the supplementary variants, check reversible overlays and host R1B."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import csv, subprocess, sys, difflib, json
from arm import driver,path,compile_one,load
from side.fragments import generate,once,VARIANTS,baseline

def hoist(src):
    # This region never sleeps or changes context with a successful return.
    guard="NET_IP_ALIGN == 2 && in_serving_softirq() &&\n\t    !irqs_disabled() && !in_hardirq()"
    src=once(src,"if ("+guard+")","if (use_napi)")
    src=once(src,"dma_addr_t *dma, int *size)","dma_addr_t *dma, int *size, bool use_napi)")
    src=once(src,"int refilled = 0;","const bool use_napi = "+guard+";\n\tint refilled = 0;")
    return once(src,"mem01_get_skb(mp, &dma, &size);","mem01_get_skb(mp, &dma, &size, use_napi);")

def render(tree,v):
    if v!="R1B":
        yield from generate(tree,v)
        return
    for p,s,t in baseline(tree,"R1"):
        yield p,s,hoist(t)

def main(base,arm,stock,dest):
    import verify
    from tempfile import TemporaryDirectory
    dest.mkdir()
    with TemporaryDirectory() as work:
        orig=verify.generate
        def replacement(tree,v):
            return render(tree,"R1B") if v=="R1" else orig(tree,v)
        verify.generate=replacement
        host=verify.check(base,Path(work),"R1",False)
        ref=json.loads((Path(__file__).parent/"driver/host.json").read_bytes())["results"]["R1"]
        assert {k:v for k,v in host.items() if k!="extract_sha256"}=={k:v for k,v in ref.items() if k!="extract_sha256"}
        (dest/"R1B.json").write_text(json.dumps(host,sort_keys=True,indent=2)+"\n")
    compiler=load(base)
    jobs=[]
    for v in ("R1B",*VARIANTS):
        for src in ("c2","c0"):
            root=dest/(src+"-"+v)
            (root/path).mkdir(parents=True)
            (root/driver).write_bytes((base/(src+".c")).read_bytes())
            (root/path/"Kconfig").write_bytes((base/path/"Kconfig").read_bytes())
            targets=list(render(root,v))
            patch="".join(line for p,s,t in targets for line in
                difflib.unified_diff(s.splitlines(True),t.splitlines(True),"a/"+str(p),"b/"+str(p)))
            if src=="c2":
                (dest/(v+".patch")).write_text(patch)
            for opts,idx in (([],2),(["-R"],1)):
                subprocess.run(["patch","-p1","-s","--batch","--fuzz=0"]+opts,input=patch,
                               text=True,cwd=root,check=True)
                for target in targets:
                    assert (root/target[0]).read_text()==target[idx]
            body=targets[0][2]
            for mode in ("lcd","netpoll"):
                objdir=stock if mode=="lcd" and v=="R1B" else arm/mode
                thresholds=(64,96,128,192,256,384,512) if v.endswith("C") and src=="c2" and mode=="lcd" else (128,)
                for n in thresholds:
                    code=("#define MEM01_COPYBREAK "+str(n)+"\n" if v.endswith("C") else "")+body
                    variant=v+str(n) if v.endswith("C") else v
                    jobs.append((mode,variant,src!="c2","off",False,code.encode(),compiler,objdir,dest))
    with ThreadPoolExecutor(max_workers=3) as executor:
        rows=list(executor.map(compile_one,jobs))
    with (dest/"side.tsv").open("w",newline="") as out:
        w=csv.DictWriter(out,fieldnames=rows[0],delimiter="\t",lineterminator="\n")
        w.writeheader()
        w.writerows(rows)

if __name__=="__main__":
    main(*map(Path,sys.argv[1:]))
