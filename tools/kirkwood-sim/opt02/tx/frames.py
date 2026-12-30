"""Frame-level, ideal FIFO sensitivity. No fitted parameters, no actual device I/O."""
import hashlib
import json
import sys
from pathlib import Path
from statistics import median

MSS, NS, SIZE = 1448, 10**9, 8 << 20
MTU = 6 * 256
SCALE = 512 * NS  # byte units for 1/64 bit per clock, time in ns
PRIVATE = "0d6fb60eab82e6cdf35dc6a83ec66e0e99b822eec68c9696fb8e4bb99652f620"


def require(x):
    if not x:
        raise ValueError("evidence or invariant failed")


def pinned(path, digest):
    b = path.read_bytes()
    require(hashlib.sha256(b).hexdigest() == digest)
    return b


def observations(base, raw=None):
    ack = json.loads(pinned(base/"phy01/v3/clock.json",
        "ab35db211c96bc0ae7c236924eb7986fb6e282b8eb033c8a4634e71f445ef150"))
    trace = json.loads(pinned(base/"eth06/physical-94-v1/igb.json",
        "1d6078c34372a316a8518cdf15fe6ec0ed127a357fdd3626c2422f06855e22d4"))
    require(not ack["fit_allowed"] and not trace["fit_allowed"])
    a = ack["fixed"]
    seq = trace["observer"]["sequence"]
    jumps = [r for r in seq if r["forward_jump_B"]]
    require([r["forward_jump_B"] for r in jumps] == [9*MSS, 9*MSS, 12*MSS])
    ctrl = json.loads(Path(__file__).with_name("ctrl64.json").read_text())
    require(ctrl["console_sha256"] == PRIVATE)
    if raw:
        lines = pinned(Path(raw), PRIVATE).decode(errors="replace").splitlines()
        cols = next(l.split() for l in lines if l.startswith("class direct "))
        counters = [l.split() for l in lines if l.startswith("sendfile ")]
        require(all(ctrl[k] == {n:int(v) for n,v in zip(cols[1:], row[1:])}
                    for k,row in zip(("before","after"),counters[-2:])))
    diff = {k: v-ctrl["before"][k] for k,v in ctrl["after"].items()}
    require((diff["socket_B"],diff["socket_calls"],diff["reads"],diff["msg_more"]) ==
            (SIZE,129,33,96))
    return dict(ctrl64=diff, phy01_full16_ns=a["full_16_median_ns"],
                ack16=[a["exact_ack"]["16"],a["size"]["16"]],
                line16_ns=16*1538*8, gap94_mss=[r["forward_jump_B"]//MSS for r in jumps],
                gap94_spacing_ns=[b["t_ns"]-a["t_ns"] for a,b in zip(jumps,jumps[1:])],
                gap94_closure_ns=seq[-1]["gaps_closed_ns"])


def bucket(spec, clock):
    mbps, kib = spec
    token = min(1023, (mbps*1000*64)//(clock//1000))
    cap = min(65535,(kib*1024+255)//256)*256
    require(cap > MTU and token > 0)
    return cap*SCALE, token*clock


def run(kib, offer, port, queue, tso=22, clock=200000000):
    (pc,pr),(qc,qr) = bucket(port,clock), bucket(queue,clock)
    p,q = pc,qc
    # Size and release times, no wait for ACK. The aligned 256 case
    # reconstructs the page-aligned first HTTP call and final remainder.
    chunks = [kib*1024]*(8192//kib)
    if kib == 256:
        chunks[0] -= 4096
        chunks.append(4096)
    require(sum(chunks)==SIZE)
    starts, completions = [], []
    now = payload = n = train = peak = gate = calls = more = 0
    for chunk in chunks:
        calls += (chunk+65535)//65536
        more += (chunk-1)//65536
        ready = payload*NS//(offer<<20) if offer else 0
        payload += chunk
        while chunk:
            # Strictly more than one rounded MTU on both levels.
            wp = max(0,(MTU*SCALE-p)//pr+1)
            wq = max(0,(MTU*SCALE-q)//qr+1)
            idle = max(0,ready-now)
            delay = max(wp,wq,idle)
            gate += delay-idle
            if delay:
                train = 0
            now += delay
            p,q = min(pc,p+delay*pr),min(qc,q+delay*qr)
            require(min(p,q)>MTU*SCALE)
            size = min(chunk,MSS)
            chunk -= size
            wire = size+90  # IP+TCP 52, Ethernet 14, FCS 4, preamble 8, IFG 12
            duration = wire*8
            starts.append(now)
            train += size
            peak = max(peak,train)
            now += duration
            p = min(pc,p-wire*SCALE+duration*pr)
            q = min(qc,q-wire*SCALE+duration*qr)
            n += 1
            if n==tso or not chunk:
                completions.append(now)
                n=0
    return dict(batch_KiB=kib, offer_MiB_s=offer or None, port=port, queue=queue,
                TSO_max=tso, frames=len(starts), simulated_groups=len(completions),
                socket_calls=calls, more_if_full=more, duration_ns=now,
                max_train_B=peak, additional_gate_ns=gate, tclk_Hz=clock,
                median_stride16_ns=median(b-a for a,b in zip(starts,starts[16:])),
                max_group_spacing_ns=max(b-a for a,b in zip([0]+completions,completions)))


if __name__ == "__main__":
    obs = observations(Path(sys.argv[1]), *sys.argv[2:])
    default, slow, small = (1000,16384), (900,16), (950,32)
    rows = [run(k, offer, port, q) for k in (64,128,256,512) for offer in (0,90)
            for port,q in ((default,default), ((1000,16),default), (slow,default),
                           (default,slow), (small,slow), (slow,small))]
    for clock in (166666667,200000000):
        tests = [run(256,0,slow,default,tso,clock) for tso in (1,16,22)]
        require(len({t["duration_ns"] for t in tests})==1)
        require(len({t["simulated_groups"] for t in tests})==3)
        rows.extend(tests)
    for i in range(0,48,6):
        group=rows[i:i+6]
        require(group[0]["duration_ns"] == group[1]["duration_ns"])
        require(group[2]["duration_ns"] == group[3]["duration_ns"])
        require(group[4]["duration_ns"] == group[5]["duration_ns"])
    require(rows[24]["socket_calls"]==129 and rows[24]["more_if_full"]==96)
    print(json.dumps(dict(observed_and_checks=obs, simulated=rows), sort_keys=True, indent=2))
