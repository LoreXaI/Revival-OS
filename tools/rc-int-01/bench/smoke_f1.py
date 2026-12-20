"""Loopback-only test of the actual C receiver and OFF parser with synthetic counters."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace

import f1_off
import matrix as m
import offline as o


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def fixture(root,load):
    source = m.HERE.parent/"f1/rx-sink.c"
    raw = source.read_bytes() if source.exists() else subprocess.check_output(
        ["git","show","e5ec8e0:tools/rc-int-01/f1/rx-sink.c"],cwd=m.HERE)
    m.need(m.sha(raw)=="51d4a27d5da88151eeefa0a2048757059310211460d5e4903c9af71bd069ef38","sink drift")
    (root/"sink.c").write_bytes(raw)
    subprocess.run(["cc","-Wall","-Wextra","-Werror","-O2",root/"sink.c","-o",root/"sink"],check=True)
    guard_path = root/"ethernet_guard.py"
    source = m.P["guard"]
    guard_path.write_bytes(subprocess.check_output(["git","show",source["commit"]+
         ":docs/evidence/v1.91-rc1/tools/ethernet/guard/ethernet_guard.py"],cwd=m.HERE))
    m.need(sha(guard_path)==source["ethernet_guard.py"],"guard drift")
    spec = importlib.util.spec_from_file_location("ethernet_guard",guard_path)
    g = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = g
    spec.loader.exec_module(g)
    row = next(r for r in m.schedule("common") if r["load"]==load and r["phase"]=="F1")
    amount = row["fixture_rx_B"]
    payload = root/"payload"
    with payload.open("xb") as f:
        for i in range(amount//m.MIB):
            f.write(bytes([i])*m.MIB)
    events = []
    def save(path,obj):
        path.write_bytes(m.encode(obj))
    def poll(api,stop,points):
        while not stop.is_set():
            points.append(dict(start_s=time.monotonic(),ms=10))
            stop.wait(3)
    def sample():
        sec = time.monotonic_ns()//o.TICK/100
        return dict(sync_action="idle",mismatch_cnt=0,coherent=True,degraded=0,ext4_errors=0,
                    clk_tck=100,mem_available_kib=160000,cpu=[0,0,0,round(sec*100),0,0,0,0],
                    uptime=sec,uptime_end=sec,irq=dict(eth=1,storage=2,cesa=3))
    def local(cmd):
        # No shell or transport. Verify that every wanted counter appears in the filter.
        m.need(all(name in cmd for name in o.MIB_NAMES+o.ERRORS) and "^c0_" in cmd,"filter")
        before = not events
        stamp = time.monotonic_ns()//o.TICK
        count = 0 if before else amount//64
        fields = dict.fromkeys(o.MIB_NAMES,0)
        fields.update(good_frames_received=count,good_octets_received=0 if before else amount,
                      good_frames_sent=count//2)
        fields[o.BINS[1 if load=="rx-tcp-small" else -1]]=count
        lines = [f"{stamp//100}.{stamp%100:02d},{count},0,0,0","20 30","0","0","0","0"]
        return "\n".join(lines+[f"{k}: {v}" for k,v in fields.items()])
    rx = SimpleNamespace(guard=g,d=SimpleNamespace(ssh=local,CANCEL=threading.Event(),
                         append=lambda path,file,row:events.append(row)),
                         lab=SimpleNamespace(save=save),digest=sha,base=SimpleNamespace(poll=poll))
    point = f1_off.acquire(rx,"0"*64,dict(eth=30,storage=35,cesa=37),sample,root,g.Sample(0,0,0,0,0))
    with tempfile.TemporaryDirectory(dir="/dev/shm") as memory:
        loop = "127.0.0.1"
        with socket.socket() as test:
            test.bind((loop,0))
            port = test.getsockname()[1]
        with subprocess.Popen([root/"sink",loop,loop,str(port),str(amount)],cwd=memory,
                              stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,bufsize=0) as process:
            try:
                def check():
                    m.need(len(events)==2,"hash before endpoints")
                    return sha(Path(memory)/"received.bin")
                result = f1_off.run_tcp(rx,row,root,None,process,
                    lambda:socket.create_connection((loop,port),timeout=2),payload,point,check)
            finally:
                if process.poll() is None:
                    process.terminate()
                    process.wait(timeout=5)
        m.need(result["status"]=="observed" and result["integrity"] and len(events)==2,
               "loopback incomplete")
        print(json.dumps(dict(source_kind="synthetic",load=load,rx_bytes=result["rx_bytes"],
              writes=result["transfer"]["writes"],observations=len(result["dashboard"]),
              endpoints=len(events),verified=True,fit_allowed=False)))


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("load",choices=m.EXTRA)
    with tempfile.TemporaryDirectory() as work:
        fixture(Path(work),cli.parse_args().load)
