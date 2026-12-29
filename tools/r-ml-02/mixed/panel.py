"""Re-use the R-ML-01 fixture, checking the light transfer kit before each boot."""
from pathlib import Path
import os
import subprocess
import sys

HERE = Path(__file__).resolve().parent
OLD = HERE.parents[1] / "r-ml-01"
sys.path.insert(0, str(OLD))
import boot

R = 0xfdfdfdfd
PROFILES = {"A": (0,0), "B": (0,R), "C": (2,0), "D": (2,R)}
PINS = {name: h for h, name in (line.split() for line in
        (HERE.parent/"transfer.sha256").read_text().splitlines())}
BOOTS = ["C4-start", "LDMIA-start", "LDMIA-return", "C4-return"]


def matrix(order):
    cases = [(k,140,152) for k in (2,1,3,5,6,7)] + [(k,40,52) for k in (3,5)]
    rows = [(*c,mask,pool) for c in cases for pool,mask in PROFILES.values()]
    return rows if order == "start" else rows[::-1]


def replace(text, old, new):
    if text.count(old) != 1:
        raise ValueError(old)
    return text.replace(old, new)


def phases():
    body = boot.script("creative").decode()
    body = replace(body, "kind r w mask;", "kind r w mask pool;")
    body = replace(body, '    echo CELL', '''    p=/sys/module/raid1/parameters
    echo "$pool" > "$p/labpool"
    echo 0 > "$p/folmode"
    grep -qx "$pool" "$p/labpool"
    grep -qx 0 "$p/folmode"
    echo CELL''')
    body = replace(body, 'echo $((size-130944))', '''grep -qx "$mask" "$ctl/mlmask"
    grep -qx 4 "$ctl/depth08"
    echo $((size-130944))''')
    body = replace(body,'done < plan','''    echo COUNTS "$pool" $(cat "$p/poolcounts")
done < plan
echo 0 > "$p/labpool"''')
    return body


def lcg():
    # 2^23 iterations by composing the affine map 23 times by squaring.
    a,b = 1664525,1013904223
    for _ in range(23):
        a,b = a*a % 2**32, (a+1)*b % 2**32
    return (a+b) % 2**32


def setup(folder, p, tag, mode, case, work):
    image,_ = boot.setup(folder,p,tag,mode,case,work)
    kit = folder/"kit"
    (kit/"phases.sh").write_text(phases())
    # Corrupt vermagic on the actual candidate, not on the predecessor.
    raw = (kit/"raid1.ko").read_bytes()
    boot.base.check(raw.count(b"6.12.119-opt01")==1,"ABI")
    (kit/"bad.ko").write_bytes(raw.replace(b"6.12.119-opt01",b"6.12.119-wrong"))
    src = folder/"work.c"
    code = replace(src.read_text(), "if(kind>=2){", "if(kind>=1){")
    code = replace(code, "a=run(0,kind==1,0)", "a=run(0,0,0)")
    code = replace(code, "    int fd=open(", '''    if(kind==1 && reverse){
        unsigned x=1;
        for(unsigned i=0;i<64;i++){
            number begin=now();
            for(unsigned j=0;j<131072;j++)x=x*1664525u+1013904223u;
            d.end=now();
            d.t[i]=d.end-begin;
            if(!idle())d.overlap++;
        }
        OK(x==LCG_EXPECTED);
        return d;
    }
    int fd=open(''')
    code = replace(code, "    number t=now();", "")
    code = replace(code, "        unsigned n=reverse", "        number t=now();\n        unsigned n=reverse")
    code = replace(code, "        t=d.end;", "")
    code = replace(code, "    unsigned n=0;", '''    char progress[80];
    OK(snprintf(progress,sizeof(progress),"%s",get(DIR "sync_completed")) < (int)sizeof(progress));
    unsigned n=0;''')
    code = replace(code, '    printf("GATES', '    printf("PROGRESS %s",progress);\n    printf("GATES')
    src.write_text(code)
    subprocess.run([p["cc"],"-O2","-I",boot.G,"-I",OLD,"-D_FILE_OFFSET_BITS=64",
                    "-DARENA=170","-DINVERT=1","-DLCG_EXPECTED="+str(lcg())+"u",
                    "-Wall","-Wextra","-Werror","-static",src,"-o",kit/"worker"],check=True)
    pins = {f.name:boot.sha(f) for f in sorted(kit.iterdir()) if f.name!="checks"}
    (kit/"checks").write_text("".join(f"{h}  {n}\n" for n,h in pins.items()))
    image.unlink()
    subprocess.run(["mkfs.ext4","-qF","-d",kit,image,"16M"],check=True)
    return image,pins


def main():
    os.umask(0o077)
    lab,tree,out = map(lambda x:Path(x).resolve(),sys.argv[1:4])
    work = lab/"lab-results/raid1-opt-01/c"
    p = boot.base.inputs(lab,work)
    p["kernel"] = tree/"linux/arch/arm/boot/zImage"
    boot.base.setup = setup
    boot.base.FIX["mbr_disk"] = boot.disk
    boot.fold,boot.tmp,boot.size = "creative",tree,192
    for name in sys.argv[4:]:
        boot.base.check(name in BOOTS,"session")
        tag,order = name.split("-")
        boot.rows = matrix(order)
        for key in ["arch/arm/boot/zImage",tag+".ko",tag+".note"]:
            path = p["kernel"] if "/" in key else tree/key
            boot.base.check(boot.sha(path)==PINS[key],key)
        boot.base.check(not any((d/"STOP").exists() for d in
                        (work,work/"pacing",out,out.parent)),"stop")
        boot.base.boot(p,boot.base.CASES[1],tag,order,out/name,work)


if __name__=="__main__":
    main()
