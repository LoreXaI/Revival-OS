from pathlib import Path
import sys,subprocess
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from trial import launch
def matrix(order):
    r=[("native",200000,probe,0,launch.shared,4,post) for post in (0,18,4) for probe in (0,1)]
    return r if order=="start" else r[::-1]
original=launch.setup
def setup(*args):
    image,m=original(*args)
    k=args[0]/"kit"
    p=k/"phases.sh"
    p.write_text(p.read_text().replace('idx=0',"""idx=0
/bin/sh -c 'printf third >/proc/self/comm; while :; do :; done' &
other=$!
sleep 0.05
grep -qx third /proc/$other/comm
""").replace("done < phases","done < phases\nkill $other\nwait $other || :"))
    m["phases.sh"]=launch.sha(p)
    (k/"checks").write_text("".join(f"{h}  {name}\n" for name,h in m.items()))
    image.unlink()
    subprocess.run(["mkfs.ext4","-qF","-d",k,image,"16M"],check=True,stdout=subprocess.DEVNULL)
    return image,m
if __name__=="__main__":
    launch.matrix=matrix
    launch.setup=setup
    tmp=Path(sys.argv[2])
    pin=(Path(__file__).with_name("third.sha256")).read_text().splitlines()[-1].split()[0]
    launch.run(Path(sys.argv[1]),tmp,"peer",pin,("C4",))
