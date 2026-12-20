"""Falsification at fixed frame bytes. Optional ACK clock and socket charge ceiling."""
from campaign import run
from assess import write
from pathlib import Path
import sys

def panel():
    for frame in (64,1472):
        for life in (0,1,5,20):
            for mode in ("open","ack"):
                for series,cap in (("R0",0),("R1",0),("R2",64),("R3",64)):
                    charge=2016 if series in ("R0","R1") else 1216 if frame<=128 and series=="R3" else 4288
                    releases=[]
                    credits=[]
                    events=[]
                    pending=0
                    # Every ms the sender is offered exactly 2944 frame bytes.
                    # Delayed ACK after 2 ms and finite 256 KiB receiver.
                    for tick in range(40):
                        releases=[d for d in releases if d>tick]
                        credits=[d for d in credits if d>tick]
                        pending+=2944//frame
                        sent=pending
                        if mode=="ack":
                            sent=min(sent,64,128-len(credits),262144//charge-len(releases))
                        pending-=sent
                        releases.extend([tick+life]*sent)
                        credits.extend([tick+2]*sent)
                        events.append((tick*1000000,[(frame,life*1000000,True,False)]*sent))
                    x=run(({},events,[(1400,0,250000)]*len(events),dict(horizon_ns=40000000,budget_pages=4096)),series,cap)
                    assert x["packets"]*frame+pending*frame==40*2944 and not x["errors"]
                    yield dict(frame=frame,life_ms=life,mode=mode,series=series,capacity=cap,
                              bytes=x["bytes"],pending=pending,peak_KiB=x["peak_bytes"]/1024,
                              cpu_ms_MiB=x["middle"]["cpu"]*1.048576/x["bytes"],maps=x["map"])
if __name__=="__main__":
    write(Path(sys.argv[1])/"feedback.tsv",panel())
