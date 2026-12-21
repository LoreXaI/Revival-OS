#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Separate child timings and QEMU guest syscall diagnostics for healthy fixtures."""
from collections import Counter
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import resource
import shutil
import runpy
import subprocess as sp
import sys
import tempfile
import time

if not __debug__ or os.geteuid()==0 or len(os.sched_getaffinity(0))!=1:
    raise RuntimeError("Run as ordinary user pinned to one CPU with assertions")
extra=sys.argv[-1]=="--extra"
if extra:sys.argv.pop()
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

def diag(text):
    counters=Counter()
    file_by_fd={}
    byname={}
    for line in text.splitlines():
        m=re.fullmatch(r"\d+ (\w+)\((.*)\) = (-?\d+).*",line)
        if not m:continue
        call,args,res=m[1],m[2],int(m[3])
        counters[call]+=1
        if call=="openat" and res>=0:
            name=args.split('"')[1].split("/")[-1]
            file_by_fd[res]=re.sub(r"\.[a-zA-Z0-9]{6}$","",name)
        if call=="flock":
            counters["flock_mode_"+args.split(",")[1]]+=1
            if res<0:counters["flock_failed"]+=1
        if call in ("write","read") and res>0:
            name=file_by_fd.get(int(args.split(",")[0]),"stdin")
            if name in ("gate","history","status.json","pending","recovery-gate","protection-input","storage-protection","stdin"):
                row=byname.setdefault(name,Counter())
                row[call+"_B"]+=res
                row[call+"_calls"]+=1
    return dict(counts={k:counters[k] for k in ("openat","flock","flock_mode_2","flock_mode_6","flock_mode_8","flock_failed","read","write","rename","unlink","close","getdents64")},files=byname)

def cpu():
    u=resource.getrusage(resource.RUSAGE_CHILDREN)
    return round((u.ru_utime+u.ru_stime)*1000000)

def invoke(f,kind,t,trace=False,busy=False):
    legacy=kind=="A"
    op={"A":"evaluate","B":"evaluate","C":"submit","D":"drain"}[kind]
    frame=stamp(f,t)
    if op=="evaluate":
        f.write("run/revival-storage-health/protection-input",frame.decode(),0o600)
    cmd=[qemu,"-cpu","arm926","-L",root]+(["-strace"] if trace else [])
    cmd+=[baseline if legacy else candidate,op,"--fixture",f.path]
    with (f.h/"sample.lock").open("a") as sample:
        assert sample.fileno()!=8
        os.dup2(sample.fileno(),8)
        fcntl.flock(sample,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if op!="submit":
            fcntl.flock(sample,fcntl.LOCK_UN)
        start=cpu()
        origin=time.monotonic_ns()
        try:
            child=sp.run(cmd,input=frame if op=="submit" else b"",capture_output=True,timeout=5,
                         pass_fds=(8,) if op=="submit" else (),umask=0o077)
        finally:
            os.close(8)
        wall=time.monotonic_ns()-origin
        spent=cpu()-start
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
    if trace:r.update(diag(child.stderr.decode()))
    else:r.update(wall_ns=wall,child_cpu_us=spent)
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
                result["busy_"+k]=invoke(f,k,100,True,True)
            if k=="C":result["drain"]=invoke(f,"D",100,True)
    return result

prior={}
orders=("ABC","BCA","CAB","CBA","ACB","BAC")*2
raw={"profile":"ARM926 user-mode, two disks, healthy","fit_allowed":False,
     "inputs":{k:sha(p) for k,p in dict(A=baseline,BC=candidate,qemu=qemu,
         loader=root/"lib/ld-linux.so.3",libc=root/"lib/libc.so.6",lab=source,
         fixture=source.with_name("test-storage-protection.py")).items()}}
if extra:
    raw["busy"]=[]
    for i,order in enumerate(("AC","CA")*6):
        group={}
        for k in order:
            with tempfile.TemporaryDirectory(dir=tmp) as path:
                f=prepare(path)
                with (f.r/"evaluate.lock").open("a") as lock:
                    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                    group[k]=invoke(f,k,100,busy=True)
                if k=="C":group["D"]=invoke(f,"D",100)
        raw["busy"].append(dict(order=order,steps=group))
    raw["retention"]=[]
    with tempfile.TemporaryDirectory(dir=tmp) as d:
        f=prepare(Path(d)/"seed")
        for t in range(100,132):
            invoke(f,"B",t)
        path=f.r/"history"
        initial=path.read_bytes()
        h=json.loads(initial)
        assert len(h["receipts"])==32
        h["receipts"]=h["receipts"][-1:]
        marker=b'"receipts":['
        left=initial.index(marker)+len(marker)
        right=initial.index(b']',left)
        shorter=initial[:left]+initial[initial.rindex(b'{',left,right):]
        assert json.loads(shorter)==h
        for i,order in enumerate(("SL","LS")*6+("SL",)):
            seq=[]
            for j in order:
                x=initial if j=="L" else shorter
                copy=Path(d)/(j+str(i))
                shutil.copytree(Path(d)/"seed",copy,symlinks=True)
                f.path=copy
                f.r=copy/"run/revival-storage-protection"
                f.h=copy/"run/revival-storage-health"
                (f.r/"history").write_bytes(x)
                e=invoke(f,"B",200,trace=i==12)
                assert e["receipts"]==(32 if j=="L" else 2)
                assert f.read("history")["evaluated_id"]>h["evaluated_id"]
                seq.append(dict(arm=j,previous_B=len(x),**e))
            if i==12:raw["retention_trace"]=seq
            else:raw["retention"].append(seq)
    print(json.dumps(raw,indent=2,sort_keys=True))
    raise SystemExit(0)

raw["contention"]=diagnostic()
for profile in ("empty","rolling"):
    batch=[]
    with tempfile.TemporaryDirectory(dir=tmp) as d:
        if profile=="rolling":
            roots={k:prepare(Path(d)/k) for k in "ABC"}
            for t in range(100,132):
                for k in "ABC":invoke(roots[k],k,t)
        for i,order in enumerate(orders+("ABC",)):
            seq=[]
            for k in order:
                f=roots[k] if profile=="rolling" else prepare(Path(d)/(k+str(i)))
                entry=invoke(f,k,200+i,i==len(orders))
                assert entry["receipts"]==(0 if k=="A" else 32 if profile=="rolling" else 1)
                seq.append(dict(arm=k,**entry))
            if i==len(orders): raw[profile+"_trace"]=seq
            else: batch.append(seq)
    raw[profile]=batch
print(json.dumps(raw,indent=2,sort_keys=True))
