# SPDX-License-Identifier: GPL-3.0-or-later
"""Move one health fragment between two READ edges, no change to the forecast."""
from pathlib import Path
import json
import sys
import time
import guest_probe as p

# This wrapper reuses the QK run. Each GET gets exactly one targeted H
# fragment (after READ 1 or 4). IRQ fragment at 1 Hz with no intentional
# delay for H except a previous unfinished exchange on the serial console.
def run(ctx, pool, task, arm, slot, completions, t0):
    work=pool.submit(task)
    target=slot[1]
    samples=[]
    sent=False
    due=t0
    while not work.done():
        if not sent and len(completions)>=target:
            sent=True
            msg="H"
        elif p.now()>=due:
            msg="I"
            due=p.now()+10**9
        else:
            time.sleep(.001)
            continue
        a=p.now()-t0
        p.require(p.request(ctx,arm,msg),"active")
        samples.append([msg,a,p.now()-t0])
    completed=work.result()
    h=[s for s in samples if s[0]=="H"]
    p.require(len(h)==1 and completed[target-1]<=h[0][1]<completed[target],"missed edge")
    return completed,samples


if __name__=="__main__":
    import os
    import signal
    os.umask(0o077)
    signal.signal(signal.SIGALRM,lambda *_:sys.exit("guest timeout"))
    signal.alarm(360)
    dst=Path(sys.argv[1]).resolve()
    dst.mkdir(mode=0o700)
    os.environ["QK_TMPDIR"]=str(dst)
    paths, checked=p.inputs.check(p.LAB)
    p.require(p.sha(p.P1)=="6a9f0aadd4c1ed30c0a9de9a3bcce8a3084ac2e90ab296bca440abb377db8b1e","p1")
    p.net_guest.options=p.attach
    p.net_guest.finalize=lambda ctx, rows: {"scope":"restricted loopback"}
    first=list(zip(p.ARMS,(1,4,1,4,1,4),strict=True))
    slots=first+first[::-1]
    p.exercise.block=8388608
    p.exercise.slots=slots
    p.exercise.schedule=run
    result=p.guest.acquire(paths,p.PLAN,p.exercise)
    g=result["guest"]
    p.require(checked==p.inputs.check(p.LAB)[1] and g["closed"] and g["inputs_unchanged"]
              and result["storage"]["released"],"cleanup")
    summary=dict(schema="eth06-observer-phase-v1",fit_allowed=False,physical=False,
                 equivalent_to_live=False,closed=True,images=g["sha256"],cpu=g["cpu"],
                 added_files=p.attach.hashes,service=p.exercise.info,cases=result["services"])
    (dst/"summary.json").write_text(json.dumps(summary,indent=2,sort_keys=True)+"\n")
