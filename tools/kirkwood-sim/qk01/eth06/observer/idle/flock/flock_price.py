#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Separate ARM flock calls and clock diagnostics for healthy fixtures."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess as sp
import sys
import tempfile

if not __debug__ or os.geteuid()==0 or len(os.sched_getaffinity(0))!=1:
    raise RuntimeError("Run as ordinary user pinned to one CPU with assertions")
source,qemu,root,baseline,candidate,tmp=map(lambda p:Path(p).resolve(),sys.argv[1:])
Lab=runpy.run_path(str(source))["Lab"]
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def prepare(folder):
    f=Lab(folder,[])
    f.policy(False)
    f.write("sys/class/block/md72/md/degraded","0\n")
    return f

def stamp(f,t):
    f.at(t)
    return (str(t)+"\n"+f.disk(t,temp="31")+"\n"+f.disk(t,temp="31",index=1)+"\n").encode()

def parse(blob, kind, busy):
    ops={"A":[6], "B":[2,6,8,2], "C":[6,2,6,8,2], "D":[6,6,8,2]}[kind]
    if busy:
        ops={"A":[6], "C":[6,2,6]}[kind]
    lines=blob.decode("ascii").splitlines()
    assert len(lines)==len(ops)+1 and lines[-1]==f"END {len(ops)} 0"
    calls=[]
    for i,op in enumerate(ops):
        prefix,*data=lines[i].split()
        index,observed,rc,err,bad,pre,span,post=map(int,data)
        assert prefix=="FW" and index==i and op==observed
        assert (rc,err)==((-1,11) if busy and i==len(ops)-1 else (0,0))
        assert not bad and min(pre,span,post)>=0
        calls.append(dict(mode=op,rc=rc,error=err,before_ns=pre,elapsed_ns=span,after_ns=post))
    return calls

def invoke(f,kind,t,busy=False):
    legacy=kind=="A"
    op={"A":"evaluate","B":"evaluate","C":"submit","D":"drain"}[kind]
    frame=stamp(f,t)
    if op=="evaluate":
        f.write("run/revival-storage-health/protection-input",frame.decode(),0o600)
    cmd=[qemu,"-cpu","arm926","-L",root]
    cmd+=[baseline if legacy else candidate,op,"--fixture",f.path]
    with (f.h/"sample.lock").open("a") as sample:
        assert sample.fileno()!=8
        os.dup2(sample.fileno(),8)
        fcntl.flock(sample,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if op!="submit":
            fcntl.flock(sample,fcntl.LOCK_UN)
        try:
            child=sp.run(cmd,input=frame if op=="submit" else b"",capture_output=True,timeout=5,
                         pass_fds=(8,) if op=="submit" else (),umask=0o077)
        finally:
            os.close(8)
    assert child.returncode==(75 if busy and not legacy else 0),(kind,child.returncode)
    if busy:
        assert not (f.r/"history").exists() and not (f.r/"status.json").exists()
        assert (f.r/"pending").exists()==(not legacy)
        if not legacy:assert len(f.read("pending"))==1
    else:
        status=f.read("status.json")
        assert status["mode"]=="normal" and not status["shutdown_armed"]
        assert len(status["arrays"])==2 and len(status["volumes"])==2
        assert status["sample_uptime"]==t
        assert (f.r/"gate").read_text().split()==["v1",str(t),"0","0","0","0","0"]
        assert not (f.r/"pending").exists()
        if not legacy:
            h=f.read("history")
            row=h["receipts"][-1]
            assert h["evaluated_id"]==row["id"]==status.pop("evaluated_generation")
            assert row["input_uptime"]==t and row["current"] and not row["expired"] and row["disks"]==2
            assert row["policy_match"] and row["mode"]=="normal"
        if op!="drain":
            prior.setdefault(t,status)
            assert prior[t]==status
    r=dict(rc=child.returncode)
    r["calls"]=parse(child.stderr,kind,busy)
    if (f.r/"history").exists():
        r["history_B"]=(f.r/"history").stat().st_size
        r["receipts"]=len(f.read("history").get("receipts",[]))
    return r

def diagnostic():
    result={}
    for k in "AC":
        with tempfile.TemporaryDirectory(dir=tmp) as path:
            f=prepare(path)
            with (f.r/"evaluate.lock").open("a") as lock:
                fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                result["busy_"+k]=invoke(f,k,100,True)
            if k=="C":result["drain"]=invoke(f,"D",100)
    return result

prior={}
orders=("ABC","BCA","CAB","CBA","ACB","BAC")*2
raw={"profile":"ARM926 user-mode, two disks, healthy","fit_allowed":False,
     "inputs":{k:sha(p) for k,p in dict(A=baseline,BC=candidate,qemu=qemu,
         loader=root/"lib/ld-linux.so.3",libc=root/"lib/libc.so.6",lab=source,
         fixture=source.with_name("test-storage-protection.py")).items()}}
raw["contention"]=[diagnostic() for _ in range(12)]
for profile in ("empty","rolling"):
    batch=[]
    with tempfile.TemporaryDirectory(dir=tmp) as d:
        if profile=="rolling":
            roots={k:prepare(Path(d)/k) for k in "ABC"}
            for t in range(100,132):
                for k in "ABC":invoke(roots[k],k,t)
        for i,order in enumerate(orders):
            seq=[]
            for k in order:
                f=roots[k] if profile=="rolling" else prepare(Path(d)/(k+str(i)))
                entry=invoke(f,k,200+i)
                assert entry["receipts"]==(0 if k=="A" else 32 if profile=="rolling" else 1)
                seq.append(dict(arm=k,**entry))
            batch.append(seq)
    raw[profile]=batch
print(json.dumps(raw,indent=2,sort_keys=True))
