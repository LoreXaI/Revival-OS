"""Compile lab driver objects for matched Kbuild contexts, with isolated patches."""
import argparse, csv, difflib, hashlib, subprocess, sys
from pathlib import Path
from layout import load
from shutil import copyfile
from concurrent.futures import ThreadPoolExecutor

path=Path("drivers/net/ethernet/marvell")
driver=path/"mv643xx_eth.c"
here=Path(__file__).resolve().parent

def run(argv,**opts):
    return subprocess.check_output(argv,**opts)

def apply(base,src,variant,root):
    tmp=root/(src+"-"+variant)
    (tmp/path).mkdir(parents=True)
    copyfile(base/(src+".c"),tmp/driver)
    copyfile(base/path/"Kconfig",tmp/path/"Kconfig")
    before={f:(tmp/f).read_bytes() for f in [driver,path/"Kconfig"]}
    if variant!="R0":
        patch=run([sys.executable,"-B",here/"driver/render.py",tmp,variant])
        (tmp/"change.patch").write_bytes(patch)
        cmd=["patch","--batch","--fuzz=0","-s","-p1"]
        run(cmd,cwd=tmp,input=patch)
    text=(tmp/driver).read_bytes()
    if variant!="R0":
        run(cmd+["-R"],cwd=tmp,input=patch)
        if any((tmp/f).read_bytes()!=before[f] for f in before):
            raise ValueError("reverse mismatch")
    return text

def compile_one(job):
    mode,variant,c0,diag,transient,body,compiler,objdir,dest=job
    name=f"{mode}-{variant}-{int(c0)}-{diag}-{int(transient)}"
    source=dest/(name+".c")
    source.write_bytes(body)
    obj=source.with_suffix(".o")
    cmd=compiler(objdir,source,obj,enabled=c0)
    opts=["-fmacro-prefix-map="+str(source)+"=mv643xx_eth.c"]
    if transient:
        opts.append("-DMEM01_TRANSIENT")
    if diag in ("eth","mem"):
        opts.append("-DCONFIG_MV643XX_ETH_T0")
    if diag=="mem":
        opts.append("-DCONFIG_MV643XX_ETH_MEM_T0")
    cmd[-4:-4]=opts
    subprocess.run(cmd,cwd=objdir,check=True)
    tool=cmd[0].removesuffix("gcc")
    symbols=run([tool+"nm",obj]).decode()
    for symbol,expected in [("mv643xx_c0_names",c0),("t0_slots",diag!="off"),
                            ("mt_slots",diag=="mem"),("page_pool_create",variant.startswith(("R2","R3","R4")))]:
        if (symbol in symbols)!=expected:
            raise ValueError(f"{name} {symbol} mismatch")
    text,data,bss=map(int,run([tool+"size",obj]).decode().splitlines()[-1].split()[:3])
    return dict(name=name,text=text,data=data,bss=bss,source_sha256=hashlib.sha256(body).hexdigest(),
                object_sha256=hashlib.sha256(obj.read_bytes()).hexdigest())

def join(base,arm,dest):
    """Compile both sides of the built-in pool hook and check their partial link."""
    import shlex
    from diagnostic import core
    build=arm/"lcd"
    component=Path("net/core/page_pool.c")
    source=(arm/"tree"/component).read_text()
    modified=core(source)
    obj=dest/"page_pool.o"
    command=shlex.split((build/"net/core/.page_pool.o.cmd").read_text().splitlines()[0].split(" := ",1)[1])
    if command[-4:-1]!=["-c","-o","net/core/page_pool.o"]:
        raise ValueError("unexpected page_pool command")
    cmd=[x for x in command[:-4] if not x.startswith("-Wp,-MMD,")]
    (dest/"page_pool.c").write_text(modified)
    subprocess.run([*cmd,"-DCONFIG_MV643XX_ETH_MEM_T0","-Werror","-c","-o",obj,dest/"page_pool.c"],
                   cwd=build,check=True)
    prefix=cmd[0].removesuffix("gcc")
    merged=dest/"partial.o"
    subprocess.run([prefix+"ld","-r",obj,dest/"lcd-R2-1-mem-0.o","-o",merged],check=True)
    symbols=run([prefix+"nm",merged]).decode()
    if " T mv_mem01_return" not in symbols or " U mv_mem01_return" in symbols:
        raise ValueError("unresolved hook")

def matrix(base,arm,stock,dest,mem=False):
    dest.mkdir(parents=True,exist_ok=False)
    compiler=load(base)
    jobs=[]
    for variant in ["R0","H","R1","R2","R3"]:
        pp=variant in ("R2","R3")
        if mem:
            if variant not in ("R0","R2"):
                continue
            from diagnostic import instrument
            body=instrument(apply(base,"t0",variant,dest).decode(),pp).encode()
            jobs.append(("lcd",variant,True,"mem",False,body,compiler,arm/"lcd" if pp else stock,dest))
            continue
        for src in ("c2","c0","t0"):
            body=apply(base,src,variant,dest)
            for mode in ("lcd","netpoll"):
                if src=="t0" and mode=="netpoll":
                    continue
                for transient in ([False,True] if pp and src=="c2" else [False]):
                    objdir=stock if mode=="lcd" and not pp else arm/mode
                    jobs.append((mode,variant,src!="c2","eth" if src=="t0" else "off",
                                 transient,body,compiler,objdir,dest))
    with ThreadPoolExecutor(max_workers=3) as executor:
        rows=list(executor.map(compile_one,jobs))
    with (dest/"arm.tsv").open("x",newline="") as out:
        writer=csv.DictWriter(out,fieldnames=rows[0],delimiter="\t",lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    if mem:
        join(base,arm,dest)

if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    for name in ("base","arm","stock","dest"):
        cli.add_argument(name,type=Path)
    cli.add_argument("--mem",action="store_true")
    args=cli.parse_args()
    matrix(args.base,args.arm,args.stock,args.dest,args.mem)
