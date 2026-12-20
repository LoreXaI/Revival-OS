"""Pure OFF counter, observer and verified-prefix reductions. No transport."""
import hashlib
import re
from pathlib import Path

from matrix import MIB, P, need

NS = 10**9
TICK = NS // 100
BINS = ("frames_64_octets frames_65_to_127_octets frames_128_to_255_octets "
        "frames_256_to_511_octets frames_512_to_1023_octets frames_1024_to_max_octets").split()
MIB_NAMES = ("good_frames_sent good_frames_received good_octets_received good_octets_sent "
             "rx_discard rx_overrun").split() + BINS
ERRORS = "rx_errors tx_errors rx_dropped tx_dropped".split()
TCP = "bytes_sent bytes_acked bytes_received bytes_retrans total_retrans".split()


def uint(x):
    return type(x) is int and 0 <= x < 2**64


def optional(row, **why):
    row["missing_reason"] = {k:why.get(k, "not_recorded") for k,v in row.items() if v is None}
    return row


def guard_causes(*channels):
    """Classify every cause, including monitor shutdown after a primary failure."""
    out = []
    for channel, events, rc in channels:
        need(channel in ("irq","health"), "observer")
        valid = 0
        for event in events:
            if "failure" not in event:
                need(uint(event["nas_uptime_cs"]) and uint(event["unhandled"])
                     and uint(event["last_unhandled_ms"]) and
                     (uint(event["irq"]) if channel=="irq" else event["irq"] is None), "sample")
                valid += 1
                continue
            reasons = event.get("reasons", [event["failure"]])
            need(reasons and reasons[0]==event["failure"], "missing primary stop")
            for cause in reasons:
                need(re.fullmatch(r"[a-z0-9-]{1,48}", cause), "observer reason")
                if cause.startswith("unhandled-") or cause in ("last-unhandled-changed", "irq-rate-limit"):
                    kind = "irq"
                elif cause in ("remote-storage","remote-thermal-maintenance","remote-listener",
                               "remote-clients","remote-kernel","remote-carrier",
                               "remote-identity","identity-mismatch"):
                    kind = "precondition"
                else:
                    # Includes a missing vector/spurious read and counter regressions.
                    kind = "telemetry"
                out.append((channel, kind, cause))
        if not any(row[0]==channel for row in out):
            if rc != 0:
                out.append((channel, "telemetry", "observer-exit"))
            elif valid < (2 if channel=="irq" else 1):
                out.append((channel, "telemetry", "missing-baseline"))
    for channel in ("irq","health"):
        if not any(x[0]==channel for x in channels):
            out.append((channel,"telemetry","missing-channel"))
    return out


def parse_off(lines):
    """Input is the selected ethtool -S rows including *all* c0_* names."""
    out = {}
    for line in lines:
        match = re.fullmatch(r"\s*([a-z0-9_]+):\s*([0-9]+)\s*", line)
        need(match and match[1] in MIB_NAMES and match[1] not in out
             and uint(int(match[2])), "OFF MIB unexpected, C0 or duplicate")
        out[match[1]] = int(match[2])
    need(out.keys()==set(MIB_NAMES), "OFF MIB incomplete")
    return out


def delta(a,b,fields):
    need(all(uint(a[k]) and uint(b[k]) and b[k]>=a[k] for k in fields), "counter regression")
    return {k:b[k]-a[k] for k in fields}


def endpoint(point, event, vectors):
    """Adapt the private phase.{before,after} and ethernet-endpoint marker."""
    link = point["port_eth0"]
    need(point["coherent"] is True and not point["degraded"] and not point["ext4_errors"]
         and point["clk_tck"]==100 and len(point["cpu"])>=8
         and all(map(uint,point["cpu"][:8])), "endpoint")
    need(not any(k.startswith("c0_") for k in link) and link["irq"]==event["irq"],
         "unexpected C0 or IRQ mismatch")
    need(set(vectors)=={"eth","cesa","storage"} and len(set(vectors.values()))==3
         and all(map(uint,vectors.values())), "IRQ inventory")
    irq = {str(v):point["irq"][name] for name,v in vectors.items()}
    counters = {k:link[k] for k in MIB_NAMES+ERRORS}
    need(all(map(uint, [*counters.values(), *irq.values(), event["nas_uptime_cs"],link["irq"],
                       point["mem_available_kib"]])), "counter")
    start,end,send,reply = [round(NS*x) for x in
                            (point["uptime"],point["uptime_end"],event["host_send_s"],event["client_s"])]
    need(0<=start<=end and 0<=send<=reply, "clock")
    return dict(uptime_ns=start, uptime_end_ns=end, cpu_ticks=point["cpu"][:8], clk_tck=100,
                mem_available_kib=point["mem_available_kib"], irq=irq, ethernet=counters,
                eth_uptime_ns=event["nas_uptime_cs"]*TICK, eth_irq=link["irq"],
                eth_send_ns=send, eth_reply_ns=reply)


def counters(a,b,rx_bytes,tx_bytes):
    need(a["irq"].keys()==b["irq"].keys() and uint(rx_bytes) and uint(tx_bytes), "endpoints")
    for point in (a,b):
        need(point["clk_tck"]==100 and len(point["cpu_ticks"])==8 and
             all(map(uint,point["cpu_ticks"])) and len(point["irq"])==3 and
             all(k.isdecimal() for k in point["irq"]) and
             all(uint(point[k]) for k in ("uptime_ns","uptime_end_ns","mem_available_kib",
                 "eth_send_ns","eth_reply_ns","eth_irq","eth_uptime_ns")) and
             point["uptime_ns"]<=point["uptime_end_ns"] and point["eth_send_ns"]<=point["eth_reply_ns"]
             and point["ethernet"].keys()==set(MIB_NAMES+ERRORS),"invalid OFF point")
    t = [y-x for x,y in zip(a["cpu_ticks"],b["cpu_ticks"],strict=True)]
    start,end = [(p["uptime_ns"]+p["uptime_end_ns"])//2 for p in (a,b)]
    eth_ns = b["eth_uptime_ns"]-a["eth_uptime_ns"]
    need(min(t)>=0 and sum(t)>0 and start<end and eth_ns>0 and b["eth_irq"]>=a["eth_irq"]
         and a["eth_reply_ns"]<=b["eth_send_ns"], "endpoint regression")
    # One timestamp is quantised to centiseconds. Include one tick and the
    # allowed frequency discipline of the two independent monotonic clocks.
    lo = b["eth_send_ns"]-a["eth_reply_ns"]
    hi = b["eth_reply_ns"]-a["eth_send_ns"]
    tol = TICK+(hi+999)//1000  # +/-500 ppm per clock
    need(lo-tol<=eth_ns<=hi+tol, "Ethernet host/uptime span mismatch")
    left = b["uptime_ns"]-a["uptime_end_ns"]
    right = b["uptime_end_ns"]-a["uptime_ns"]
    need(left>=0 and left-8*TICK<=sum(t)*TICK<=right+8*TICK,"CPU tick coverage")
    for point in (a,b):
        if "counter_send_ns" in point or "counter_reply_ns" in point:
            need(uint(point["counter_send_ns"]) and uint(point["counter_reply_ns"])
                 and point["counter_send_ns"]<=point["counter_reply_ns"]<=point["eth_send_ns"],
                 "counter host bounds")
    if "counter_send_ns" in a and "counter_send_ns" in b:
        low = b["counter_send_ns"]-a["counter_reply_ns"]
        high = b["counter_reply_ns"]-a["counter_send_ns"]
        error = TICK+(high+999)//1000
        need(low-error<=left and right<=high+error,"counter host/uptime mismatch")
    busy = sum(t[i] for i in (0,1,2,5,6))*TICK
    e = delta(a["ethernet"],b["ethernet"],MIB_NAMES+ERRORS)
    # Mixed MAC discard count. The guard covers errors, drops and overrun.
    loss = [k for k in ERRORS+["rx_overrun"] if e[k]]
    rx = e["good_frames_received"]
    valid_cpu = busy<=end-start
    vectors = delta(a["irq"],b["irq"],a["irq"])
    return optional(dict(irq=vectors, eth_delta=e, rx_discard=e["rx_discard"], loss=loss,
                irq_per_rx_mib={k:v*MIB/rx_bytes for k,v in vectors.items()} if rx_bytes else None,
                irq_per_tx_mib={k:v*MIB/tx_bytes for k,v in vectors.items()} if tx_bytes else None,
                eth_irq=b["eth_irq"]-a["eth_irq"], eth_span_ns=eth_ns,
                counter_start_ns=start, counter_end_ns=end,
                counter_first_span_ns=a["uptime_end_ns"]-a["uptime_ns"],
                counter_last_span_ns=b["uptime_end_ns"]-b["uptime_ns"],
                counter_busy_ns=busy, cpu_ns=busy if valid_cpu else None,
                idle_ns=t[3]*TICK, softirq_ns=t[6]*TICK, iowait_ns=t[4]*TICK,
                cpu_ns_per_rx_frame=busy//rx if rx and valid_cpu else None,
                cpu_ns_per_rx_mib=busy*MIB//rx_bytes if rx_bytes and valid_cpu else None,
                cpu_ns_per_tx_mib=busy*MIB//tx_bytes if tx_bytes and valid_cpu else None,
                tx_frames_per_s=e["good_frames_sent"]*NS//eth_ns,
                polls=None,refill_success=None,refill_failed=None,rx_descriptors=None),
                irq_per_rx_mib="zero_denominator",irq_per_tx_mib="zero_denominator",
                cpu_ns="tick_span_mismatch", polls="off",refill_success="off",
                refill_failed="off",rx_descriptors="off",
                **{k:"tick_span_mismatch" if not valid_cpu else "zero_denominator"
                   for k in ("cpu_ns_per_rx_frame","cpu_ns_per_rx_mib","cpu_ns_per_tx_mib")})


def tcp(before,after,protocol,aliases,first_ns,last_ns):
    """aliases privately maps the stable per-socket identity to smb1, smb2, nfs1."""
    need(protocol in ("smb","nfs","ssh","tcp") and uint(first_ns) and uint(last_ns)
         and first_ns<last_ns and len(set(aliases.values()))==len(aliases), "flows")
    out = []
    for identity,alias in sorted(aliases.items(),key=lambda kv:kv[1]):
        need(re.fullmatch(protocol+r"[12]",alias), "flow alias")
        a,b = before.get(identity),after.get(identity)
        reason = "missing_first" if a is None else "missing_last_or_replaced"
        values = None
        if a is not None and b is not None:
            try:
                values = delta(a,b,TCP)
            except (KeyError,ValueError):
                reason = "counter_regression_or_missing"
        kept = values is not None
        out.append(optional(dict(flow_id=alias,protocol=protocol,continuous=kept,
            first_ns=first_ns,last_ns=last_ns,delta=values,
            before={k:a[k] for k in TCP} if kept else None,
            after={k:b[k] for k in TCP} if kept else None),
            before=reason,after=reason,delta=reason))
    return out


def prefix(path,fixture,points,start_ns,cutoff_ns):
    """Verify both the in-window prefix and all local bytes after the process stops."""
    need(uint(start_ns) and uint(cutoff_ns) and cutoff_ns>start_ns, "time bounds")
    prior_t,prior_b = start_ns,0
    selected = []
    for time_ns,size in points:
        need(uint(time_ns) and uint(size) and time_ns>=prior_t and size>prior_b, "progress")
        if time_ns<=cutoff_ns:
            selected.append([time_ns-start_ns,size])
        prior_t,prior_b = time_ns,size
    n = selected[-1][1] if selected else 0
    size = Path(path).stat().st_size
    need(prior_b<=size<=Path(fixture).stat().st_size, "prefix length")
    need(not Path(path).samefile(fixture), "fixture alias")
    hashes = [hashlib.sha256(),hashlib.sha256()]
    with Path(path).open("rb") as dst, Path(fixture).open("rb") as src:
        for index,length in enumerate((n,size-n)):
            while length:
                count = min(MIB,length)
                for stream,h in zip((dst,src),hashes):
                    piece = stream.read(count)
                    need(len(piece)==count, "short read")
                    h.update(piece)
                length -= count
            if index == 0:
                pair = [h.hexdigest() for h in hashes]
    times = [0]+[v[0] for v in selected]+[cutoff_ns-start_ns]
    gaps = [y-x for x,y in zip(times,times[1:])]
    full = [h.hexdigest() for h in hashes]
    return optional(dict(smb_progress=selected,smb_bytes=n,smb_post_cutoff_bytes=size-n,
              digest_expected=pair[1],digest_observed=pair[0],local_sha256=full[0],
              local_expected_sha256=full[1],integrity=(pair[0]==pair[1] and full[0]==full[1]) if size else None,
              smb_verified_bytes=n if n and pair[0]==pair[1] else None,
              smb_first_progress_ns=gaps[0] if n else None,
              between_progress_ns=max(gaps[1:-1],default=None), terminal_ns=gaps[-1],
              smb_max_pause_ns=max(gaps)), integrity="empty",smb_first_progress_ns="no_progress",
              between_progress_ns="fewer_than_two_samples",
              smb_verified_bytes="mismatch" if n else "no_progress")
