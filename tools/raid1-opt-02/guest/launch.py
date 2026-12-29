"""Reuse frozen RAID1-OPT-01 scripts and controls. Synthetic media only."""
import os,sys,subprocess,re,json
from pathlib import Path
from types import SimpleNamespace
HERE=Path(__file__).resolve().parent
OLD=HERE.parents[1]/"raid1-opt-01/guest"
sys.path.insert(0,str(OLD))
import run as base
import reduce as prev
from run import sha,check,CASES
PINS={k:h for h,k in (r.split() for r in (HERE/"pins.sha256").read_text().splitlines())}
PROFILES=("REF","C4","LDMIA","LDMIA-R","LDMIA-U","LDMIA-R-U","C4-R")
orig=base.setup
spawn=base.pexpect.spawn

def exact(*args,**kw):
    obj=spawn(*args,**kw)
    expect=obj.expect
    def complete(pattern,*a,**kw):
        if isinstance(pattern,list) and "System halted" in pattern:
            pattern=["System halted instead" if x=="System halted" else x for x in pattern]
        return expect(pattern,*a,**kw)
    obj.expect=complete
    return obj

def parts(tag):
    check(tag in PROFILES or tag=="AUDIT","profile")
    bits=tag.split("-")
    return ("R" if "R" in bits or tag=="AUDIT" else "native",
            "U" if "U" in bits else bits[0])

def matrix(group):
    if group=="compat":return [("LDMIA-R-U","compat",c) for c in CASES]
    if group=="perf":return [(t,group,CASES[1]) for t in PROFILES+PROFILES[::-1]]
    if group=="audit":return [("AUDIT","functional",CASES[1])]
    check(group in ("fault0","fault1","functional","writer","services"),"group")
    return [(t,group,CASES[1]) for t in (PROFILES if group=="functional" else PROFILES[3:])]

def setup(folder,p,tag,mode,case,work):
    kernel,module=parts(tag)
    image,_=orig(folder,p,"LDMIA" if module in ("U","AUDIT") else module,mode,case,work)
    kit=folder/"kit"
    if case[0]=="raid1":
        for ext,name in ((".ko","raid1.ko"),(".note","note")):
            f=module+ext
            check(sha(src/f)==PINS[f],"input")
            (kit/name).write_bytes((src/f).read_bytes())
        (kit/"expected").write_text(PINS[module+".ko"]+"  raid1.ko\n")
        raw=(kit/"raid1.ko").read_bytes()
        check(raw.count(b"6.12.119-opt01")==1,"ABI")
        (kit/"bad.ko").write_bytes(raw.replace(b"6.12.119-opt01",b"6.12.119-wrong"))
    if mode=="functional":
        with (kit/"functional.sh").open("a") as f:
            f.write("\n"+(HERE/"tail.sh").read_text())
            if tag=="AUDIT":f.write("\n"+(HERE/"audit.sh").read_text())
    manifest={f.name:sha(f) for f in sorted(kit.iterdir()) if f.name!="checks"}
    (kit/"checks").write_text("".join(f"{h}  {n}\n" for n,h in manifest.items()))
    image.unlink()
    subprocess.run(["mkfs.ext4","-qF","-d",kit,image,"16M"],check=True,stdout=subprocess.DEVNULL)
    return image,manifest

def validate(dest,tag,mode,case):
    kernel,module=parts(tag)
    prev.PINS.update({tag+e:PINS[module+e] for e in (".ko",".note") if case[0]=="raid1"})
    boot,info=prev.receipt(dest,mode,tag,case)
    check(boot["kernel"]==PINS[kernel],"kernel")
    log=(dest/"console").read_text()
    if mode=="functional":check(log.count("TAIL-PASS 8 8")==1,"tail")
    return dict(boot=boot,**info)

if __name__=="__main__":
    os.umask(0o077)
    lab,src,dest=map(lambda x:Path(x).resolve(),sys.argv[1:4])
    work=lab/"lab-results/raid1-opt-01/c"
    p=base.inputs(lab,work)
    base.setup=setup
    base.pexpect=SimpleNamespace(spawn=exact,EOF=base.pexpect.EOF)
    for group in sys.argv[4:]:
        if group=="audit":
            PINS.update({k:h for h,k in (r.split() for r in (HERE/"audit.sha256").read_text().splitlines())})
        (dest/group).mkdir(exist_ok=True)
        for j,(tag,mode,case) in enumerate(matrix(group)):
            directory=dest/group/f"{j:02}-{tag}"
            if (directory/"end.json").is_file():
                validate(directory,tag,mode,case)
                continue
            check(not any((x/"STOP").exists() for x in (dest,dest.parent,work,work/"pacing",lab/"lab-results/raid1-opt-02/c")),"PC reserved")
            name=parts(tag)[0]
            p["kernel"]=src/name
            check(sha(p["kernel"])==PINS[name],"kernel")
            base.boot(p,case,tag,mode,directory,work)
            validate(directory,tag,mode,case)
