"""Use only regular synthetic partition files, never a block device."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from check import check, checksum, location, member, put, stage, SMALL

def boundary(root):
    paths = [root/"a",root/"b"]
    def observe(action, expected, target="-"):
        proc = subprocess.run([*sys.argv[1:],action,*paths,target],capture_output=True,text=True,timeout=10)
        check((proc.returncode==1 and not proc.stdout) if expected=="refused" else
              proc.returncode==0 and proc.stdout.split()[0]==expected, (action,expected,proc))
    def make(gap,ready=False):
        for i,path in enumerate(paths):
            sb=member(i,ready=ready)
            for pos in (80,136):
                put(sb,pos,"Q",location(SMALL,10)-gap)
            checksum(sb)
            stage(path,SMALL,sb)
    make(6)
    observe("plan","unsupported")
    make(8)
    observe("plan","legacy")
    archive=root/"record"
    archive.mkdir(mode=0o700)
    observe("save","legacy",archive)
    with paths[0].open("rb") as f:
        f.seek(location(SMALL,10)*512)
        before=f.read(4096)
    make(8,True)
    observe("verify","ready",archive)
    off=location(SMALL,10)*512
    with paths[0].open("r+b") as f:
        f.seek(off)
        after=f.read(4096)
        for pos in (187,189,190,191,192,216):
            f.seek(off)
            f.write(after[:pos]+before[pos:])
            f.flush()
            observe("verify","refused",archive)
            observe("reconcile","refused",archive)
    print(json.dumps({"gap_6":"unsupported","gap_8":"legacy","verify":"ready",
                      "torn_super_prefix_bytes":[187,189,190,191,192,216],"refusals":12}))

with tempfile.TemporaryDirectory() as d:
    boundary(Path(d))
