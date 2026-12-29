from pathlib import Path
import sys,os,subprocess as sp
from learn import MANUAL, rules
import json
T=Path(__file__).resolve().parent
G=T.parent/"raid1-opt-01/guest"
sys.path.insert(0,str(G))
import run as base
sys.path.pop(0)
sha=base.sha
W=G/"pacing/resume/idle/validate/write"
orig=base.setup
mbr=base.FIX["mbr_disk"]
def disk(path,_size,_parts):
    mbr(path,(size+4)*base.M,[(0,0,0),(0,0,0),(0xfd,2048,size*2048)])

def setup(folder,p,tag,mode,case,work):
    image,_=orig(folder,p,tag,mode,case,work)
    k=folder/"kit"
    for src,dst in ((".ko","raid1.ko"),(".note","note")):
        (k/dst).write_bytes((tmp/(tag+src)).read_bytes())
    (k/"expected").write_text(sha(k/"raid1.ko")+"  raid1.ko\n")
    program=k/"guest.sh"
    program.write_text(program.read_text().replace('mkfs.ext4 -q','mkfs.ext4 -b 4096 -m 0 -J size=4 -i 65536 -q').replace('if test "$mode" = perf;then','. /mnt/phases.sh\nif test "$mode" = perf;then'))
    code=(W/"writer.c").read_text().replace("static int kind;",'static int kind;\n#include "fio.c"')
    code=code.replace("argc==2","argc==4").replace("kind=atoi(argv[1]);",'''kind=atoi(argv[1]);
    int f=open("/tmp/data/arena",O_CREAT|O_RDWR,0600);
    OK(f>=0);
    if(lseek(f,0,SEEK_END)==0)OK(!fallocate(f,0,0,ARENA*MIB));
    close(f);
    for(int i=0;i<2;i++){
        layout("/tmp/data/arena",i,atoi(argv[2+i]));
        fill(i,0);
        layout("/tmp/data/arena",i,atoi(argv[2+i]));
    }
    sync();''').replace('write_mode?"/tmp/data/sink":"/tmp/data/payload"','"/tmp/data/arena"').replace(',n*sizeof(buf)',',pos[reverse]+n*sizeof(buf)').replace('    dump(&a','    fill(0,1);fill(1,1);\n    dump(&a')
    code=code.replace('    snap();','    int bs=open("/sys/module/raid1/parameters/bstats",O_WRONLY);OK(bs>=0 && write(bs,"0",1)==1 && !close(bs)); snap();',1).replace('    fill(0,1);','    printf("GATES %s",get("/sys/module/raid1/parameters/bstats"));fill(0,1);')
    if fold in ("trace","distance"):
        code=code.replace('    dump(&a,start,0);',r'    printf("ORIGIN %llu\n",start);dump(&a,start,0);')
    (folder/"work.c").write_text(code)
    sp.run([p["cc"],"-O2","-I",G,"-I",T,"-D_FILE_OFFSET_BITS=64","-DARENA="+str(size-(30 if size==512 else 22)),"-DINVERT="+str(int(fold!="geometry")),"-Wall","-Wextra","-Werror","-static",folder/"work.c","-o",k/"worker"],check=True)
    (k/"phases.sh").write_bytes(script(fold))
    (k/"plan").write_text("".join(" ".join(map(str,row))+"\n" for row in rows))
    manifest={f.name:sha(f) for f in sorted(k.iterdir()) if f.name!="checks"}
    (k/"checks").write_text("".join(f"{h}  {n}\n" for n,h in manifest.items()))
    image.unlink()
    sp.run(["mkfs.ext4","-qF","-d",k,image,"16M"],check=True,stdout=sp.DEVNULL)
    return image,manifest

def script(fold):
    body=(T/"phases.sh").read_text()
    if fold in ("trace","distance"):
        body=(T/"trace.sh").read_text()+body.replace("done < plan",(T/"events.sh").read_text()+"done < plan")
    if fold=="distance":
        body=body.replace((T/"events.sh").read_text(),(T/"distance.sh").read_text())
        body=body.replace('echo "$mask" > "$ctl/mlmask"', 'case "$mask" in\n      30|31) echo "$mask" > "$ctl/pass08";echo 4261281277 > "$ctl/mlmask";;\n      *) echo 0 > "$ctl/pass08";echo "$mask" > "$ctl/mlmask";;\n    esac')
    return body.encode()


def matrix(fold,size,winner=None):
    panels={
        "geometry": (256,[(3,204,216),(3,40,52),(2,40,52)]),
        "train": (64,[(2,20,32),(3,20,32)]),
        "select": (128,[(2,40,52),(6,40,88)]),
        "test": (512,[(2,460,52),(3,460,472),(3,460,52),(3,40,52),(3,40,472),(5,40,472),(7,40,52),(3,444,52),(1,40,52)]),
        "creative": (192,[(2,140,152),(3,140,152),(5,140,152),(3,40,52)]),
        "distance": (64,[(2,20,32),(3,20,32),(5,20,32)]),
        "trace": (64,[(3,20,32),(5,20,32)]),
        "ref": (64,[(2,20,32),(3,20,32)]),
    }
    expected,cases=panels[fold]
    if expected!=size: raise ValueError("size")
    masks=MANUAL
    if fold in ("train","select"): masks=list(rules())
    if fold=="test":
        if winner not in rules() or winner in MANUAL: raise ValueError("winner")
        masks=(*MANUAL,winner)
    if fold=="ref": masks=[0]
    if fold=="distance": masks=[0,MANUAL[1],30,31]
    if fold=="creative": masks=[0,MANUAL[1],0x55555555,4127061501,0x44444444]
    return [(kind,r,w,m) for kind,r,w in cases for m in masks]

if __name__=="__main__":
    os.umask(0o077)
    lab,tmp,out=map(lambda x:Path(x).resolve(),sys.argv[1:4])
    work=lab/"lab-results/raid1-opt-01/c"
    name,fold,tag,mb,order=sys.argv[4:]
    size=int(mb)
    if order not in ("start","return") or tag!=("REF" if fold=="ref" else "C4"):
        raise ValueError("profile")
    pins={line.split()[1]:line.split()[0] for line in (T/("distance.sha256" if fold=="distance" else "ml.sha256")).read_text().splitlines()}
    for f in (tag+".ko",tag+".note","arch/arm/boot/zImage"):
        base.check(sha((tmp/"linux" if "/" in f else tmp)/f)==pins[f],f)
    winner=json.loads((out/"choice.json").read_text())["winner_mask"] if fold=="test" else None
    rows=matrix(fold,size,winner)
    if order=="return": rows.reverse()
    p=base.inputs(lab,work)
    p["kernel"]=tmp/"linux/arch/arm/boot/zImage"
    base.setup=setup
    base.FIX["mbr_disk"]=disk
    base.check(not any((d/"STOP").exists() for d in (work,work/"pacing",out)),"stop")
    base.boot(p,base.CASES[1],tag,order,out/name,work)
