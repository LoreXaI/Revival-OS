"""Emit standalone patches plus optional diagnostic layers. Test round trip."""
from pathlib import Path
import sys,subprocess
from shutil import copyfile
from diagnostic import patch

def export(base,linux,objects,dest):
    dest.mkdir()
    d=Path("drivers/net/ethernet/marvell/mv643xx_eth.c")
    c=d.with_name("Kconfig")
    pp=Path("net/core/page_pool.c")
    for v in ("H","R1","R2","R3"):
        copyfile(objects/("c2-"+v)/"change.patch",dest/(v+".patch"))
    for v in ("R0","R2"):
        root=objects/("t0-"+v)
        cmd=["patch","--batch","--fuzz=0","-s","-p1"]
        def apply(data,undo=False):
            subprocess.run(cmd+(["-R"] if undo else []),input=data,cwd=root,check=True)
        if v=="R2":
            apply((root/"change.patch").read_bytes())
            (root/pp).parent.mkdir(exist_ok=True,parents=True)
            copyfile(linux/pp,root/pp)
        files=[d,c]+([pp] if v=="R2" else [])
        before=[(root/f).read_bytes() for f in files]
        layer="".join(patch(root,v=="R2")).encode()
        (dest/("MEM-T0-"+v+".patch")).write_bytes(layer)
        apply(layer)
        diag=objects.parent/"diagnostic"
        if (root/d).read_bytes()!=(diag/("lcd-"+v+"-1-mem-0.c")).read_bytes():
            raise ValueError("driver source mismatch")
        if v=="R2" and (root/pp).read_bytes()!=(diag/"page_pool.c").read_bytes():
            raise ValueError("core source mismatch")
        apply(layer,True)
        assert before==[(root/f).read_bytes() for f in files]
        if v=="R2":
            apply((root/"change.patch").read_bytes(),True)
        assert (root/d).read_bytes()==(base/"t0.c").read_bytes()
if __name__=="__main__":
    export(*map(Path,sys.argv[1:]))
