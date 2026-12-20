"""Adapter for B0's existing K5 RX harness. No target, login, setup or physical CLI."""
import os
import re
import select
import socket
import threading
import time

from matrix import P, need, schedule
from offline import NS, MIB_NAMES, ERRORS, endpoint, parse_off, counters, uint


def command(guard, kernel_sha, vectors):
    """Single Kirkwood CPU. The historical endpoints.sh IRQ *groups* may pool vectors."""
    need(re.fullmatch("[a-f0-9]{64}",kernel_sha) and
         vectors.keys()=={"eth","storage","cesa"} and len(set(vectors.values()))==3
         and all(map(uint,vectors.values())), "preflight identity")
    select_rows = "|".join(MIB_NAMES)
    return f"""set -eu
test "$(sha256sum /sys/kernel/notes | cut -d' ' -f1)" = {kernel_sha}
test "$(cat /sys/class/net/eth0/carrier)" = 1
{guard.proc_sample(vectors['eth'])}
echo "$obs"
awk -v s={vectors['storage']}: -v c={vectors['cesa']}: '
    NR==1 {{if (NF!=1 || $1!="CPU0") exit 1}}
    $1==s && /sata_mv/ {{storage=$2; a++}}
    $1==c && /(cesa|f1030000[.]crypto)/ {{cesa=$2; b++}}
    END {{if (a!=1 || b!=1) exit 1; print storage,cesa}}' /proc/interrupts
for f in {' '.join(ERRORS)}; do cat /sys/class/net/eth0/statistics/"$f"; done
/usr/libexec/revival/chassis/ethtool -S eth0 | awk '$1 ~ /^({select_rows}):$/ || $1 ~ /^c0_/ {{print}}'
"""


def acquire(rx, kernel_sha, vectors, sampler, folder, baseline):
    """Call inside both watchers. sampler() returns a protected endpoints.sh point."""
    cmd = command(rx.guard,kernel_sha,vectors)
    def collect():
        counter_sent = time.monotonic_ns()
        point = sampler()
        counter_reply = time.monotonic_ns()
        need(point["sync_action"]=="idle" and point["mismatch_cnt"]==0, "storage")
        sent = time.monotonic()
        lines = rx.d.ssh(cmd).splitlines()
        reply = time.monotonic()
        need(len(lines)==2+len(ERRORS)+len(MIB_NAMES),"incomplete OFF")
        sample = rx.guard.Sample.parse(lines[0],"irq")
        marker = sample.compare(None,baseline)
        marker.update(marker="ethernet-endpoint",host_send_s=sent,client_s=reply)
        rx.d.append(folder,"events.jsonl",marker)
        need("failure" not in marker and not rx.d.CANCEL.is_set(),"watcher interrupted")
        need(re.fullmatch("[0-9]+ [0-9]+",lines[1]),"IRQ vectors")
        storage,cesa = map(int,lines[1].split())
        link = parse_off(lines[2+len(ERRORS):])
        for name,value in zip(ERRORS,lines[2:2+len(ERRORS)],strict=True):
            need(re.fullmatch("[0-9]+",value), "sysfs")
            link[name] = int(value)
        link.update(irq=sample.irq,unhandled=sample.unhandled)
        point.update(irq_group=point["irq"],irq=dict(eth=sample.irq,storage=storage,cesa=cesa),
                     port_eth0=link)
        rx.lab.save(folder/("endpoint-%d.private.json"%time.monotonic_ns()),point)
        return dict(endpoint(point,marker,vectors),counter_send_ns=counter_sent,
                    counter_reply_ns=counter_reply)
    return collect


def sink_line(process,cancel,deadline):
    buf = bytearray()
    while len(buf)<64:
        need(not cancel.is_set() and time.monotonic_ns()<deadline,"sink deadline or cancellation")
        if not select.select([process.stdout],[],[],.05)[0]:
            continue
        data = os.read(process.stdout.fileno(),1)
        need(data,"sink EOF")
        if data==b"\n":
            return bytes(buf)
        buf.extend(data)
    raise ValueError("unexpected sink output")


def send_paced(spec,payload,client,cancel,deadline,stats):
    amount = spec["fixture_rx_B"]
    small = spec["load"]=="rx-tcp-small"
    chunk = 64 if small else 65536
    rate = spec["rate_per_direction_Bps"]
    need(amount==32*rate and amount%chunk==0, "paced geometry")
    if small:
        client.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
        need(client.getsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY)==1,"nodelay")
    client.settimeout(.5)
    period = chunk*NS//rate
    due = started = time.monotonic_ns()
    slots = []
    stats.update(writes=0,chunk_bytes=chunk,max_lag_ns=0,send_start_ns=started,offered=slots)
    with payload.open("rb") as stream:
        for i in range(amount//chunk):
            block = stream.read(chunk)
            need(len(block)==chunk,"short source")
            now = time.monotonic_ns()
            if now<due:
                cancel.wait((due-now)/NS)
            now = time.monotonic_ns()
            need(now<deadline and not cancel.is_set(),"TX cancelled or expired")
            client.sendall(block)
            stats["writes"] += 1
            stats["max_lag_ns"] = max(stats["max_lag_ns"],now-due)
            if (i+1)*chunk%(rate//4)==0:
                slots.append([time.monotonic_ns()-started,(i+1)*chunk])
            # Use absolute deadlines, but do not burst to make up missed slots.
            due = max(started+(i+1)*chunk*NS//rate,now+period//2)
        need(not stream.read(1),"source grew")
    client.shutdown(socket.SHUT_WR)
    stats["send_end_ns"] = time.monotonic_ns()
    need(stats["send_end_ns"]-started>=30*NS, "short load")


def run_tcp(rx,spec,folder,api,process,connect,payload,endpoint,remote_sha):
    """One bounded interval. B0 owns lock, watchers, process, cleanup and closure."""
    cancel = rx.d.CANCEL
    deadline = time.monotonic_ns()+P["guard"]["supervisor_s"]*NS
    result = dict(status="interrupted",start_ns=None,end_ns=None,before=None,after=None,
                  transfer={},dashboard=[],integrity=None)
    stop,observations = threading.Event(),[]
    watcher = threading.Thread(target=rx.base.poll,args=(api,stop,observations))
    try:
        need(spec in schedule("common") and spec["phase"] in ("AA","F1") and
             spec["load"] in ("rx-tcp-small","rx-tcp-large"),"frozen RX TCP row")
        amount = spec["fixture_rx_B"]
        need(payload.is_file() and not payload.is_symlink() and payload.stat().st_size==amount,
             "source size")
        need(sink_line(process,cancel,deadline)==b"READY","missing READY")
        result["before"] = endpoint()
        need(not cancel.is_set(),"cancelled before connect")
        with connect() as client:
            start = result["start_ns"] = time.monotonic_ns()
            watcher.start()
            send_paced(spec,payload,client,cancel,deadline,result["transfer"])
        need(sink_line(process,cancel,deadline)==f"COMPLETE {amount}".encode(),"length mismatch")
        need(process.wait(timeout=3)==0 and not os.read(process.stdout.fileno(),1),"sink exit")
        left = start+spec["window_s"]*NS-time.monotonic_ns()
        need(not cancel.wait(max(0,left/NS)) and time.monotonic_ns()<deadline,"observer or deadline")
        result["end_ns"] = time.monotonic_ns()
        stop.set()
        result["after"] = endpoint()
        # The hash of either file is strictly outside both counter endpoints.
        result.update(digest_expected=rx.digest(payload),digest_observed=remote_sha(),
                      rx_bytes=amount,tx_bytes=0)
        result["integrity"] = result["digest_observed"]==result["digest_expected"]
        need(result["integrity"],"digest mismatch")
        values = counters(result["before"],result["after"],amount,0)
        need(not values["loss"] and values["cpu_ns"] is not None, "counter failure")
        watcher.join(timeout=15)
        need(not watcher.is_alive() and not cancel.is_set() and time.monotonic_ns()<deadline,
             "observer did not close")
        need(observations and all("error" not in p for p in observations),"dashboard")
        result.update(status="observed")
        return result
    except BaseException as exc:
        result.update(error=type(exc).__name__)
        cancel.set()
        raise
    finally:
        stop.set()
        if watcher.ident is not None and watcher.is_alive():
            watcher.join(timeout=15)
        result["dashboard"] = [dict(start_ns=round(o["start_s"]*NS),
                                latency_ns=round(o["ms"]*10**6) if "ms" in o else None)
                               for o in observations]
        result["closed_ns"] = time.monotonic_ns()
        rx.lab.save(folder/"f1.private.json",result)
