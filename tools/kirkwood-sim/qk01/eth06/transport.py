# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent TCP body and cost accounting. Never exports IPs, cookies or UTC."""
from .analysis import MIB, checked, differences, flow, require

NS = 10**9
BLOCK = 65536
TX = ("submitted_frames", "inferred_maps", "descriptors", "map_ok", "map_fail", "unmap", "linear_attempt", "linear_ok",
      "tx_skb", "tso_skb", "tso_segments", "ring_peak", "stops", "wakes")


def tx_work(mac=None, probe=None, payload_B=None):
    """Report only coextensive device observations supplied by the caller.

    Probe values are deltas, except ring_peak which requires a window-local
    maximum. These totals may include management packets. Do not divide by
    tx_packets: that field can count a whole TSO SKB as one.
    """
    mac = mac or {}
    fields = {k:checked((probe or {}).get(k)) for k in TX}
    count = checked(mac.get('good_frames_sent'))
    fields["mac_frames"] = count
    require(payload_B is None or checked(payload_B), "payload")
    for key in ("descriptors", "map_ok", "unmap", "linear_attempt", "linear_ok",
                "map_fail", "inferred_maps"):
        n = fields[key]
        fields[key+"_per_mac_frame"] = n/count if n is not None and count else None
        fields[key+"_per_MiB"] = n*MIB/payload_B if n is not None and payload_B else None
    return fields


def bracket(detail, boot):
    a,b=detail['before'],detail['after']
    require(a['tcp']['inode'] == b['tcp']['inode'] > 0
            and a['nic']['ifindex'] == b['nic']['ifindex'] > 0
            and all(s['tcp'][key] == 0 for s in (a, b)
                    for key in ('rqueue', 'wqueue', 'notsent_bytes')),
            'endpoint drift')
    # Both sides must be on the same local clock, never a cross-host subtraction.
    require(a['begin_ns'] <= a['tcp']['sample_ns'] <= a['tcp']['reply_ns'] <= a['end_ns']
            <= detail['start_ns'] <= detail['first_io_ns'] <= detail['first_block_ns']
            < detail['end_ns'] <= detail['drained_ns'] <= b['begin_ns'] <= b['tcp']['sample_ns']
            <= b['tcp']['reply_ns'] <= b['end_ns'], 'local times')
    def snap(r):
        g=r["global"]
        return dict(boot=boot, cookie=r["tcp"]["cookie"], monotonic_ns=r["tcp"]["sample_ns"],
                    info=r["tcp"], window_id=detail["id"], flow_id="one",
                    **{"global":dict(g, TcpInCsumErrors=g.get("InCsumErrors"))})
    return snap(a),snap(b)


def service(d):
    """Use process CPU only for endpoint load. Global busy includes this process."""
    a,b=d['before'],d['after']
    hz=d['hz']
    require(type(hz) is int and hz>0 and d['verified'] is True, 'endpoint')
    dif=[y-x for x,y in zip(a['ticks'],b['ticks'],strict=True)]
    require(len(dif)==8 and all(v>=0 for v in dif),'regressed ticks')
    active=sum(dif[k] for k in (0,1,2,5,6))
    first,end=d['first_block_ns'],d['end_ns']
    steps=d['progress_ns']
    require(len(steps)==d['MiB'] and steps[-1]==end and first<steps[0]
            and steps==sorted(steps), 'progress')
    rate=(d['MiB']*MIB-BLOCK)*NS/(end-first)
    # At RX the start also includes the wait for GO at the transmitter.
    cpu_span=end-d['start_ns']
    require(checked(d['cpu_ns']) is not None and d['cpu_ns'] <= cpu_span+2*((NS+hz-1)//hz),
            'CPU interval')
    return dict(body_MiB_s=rate/MIB,body_Mbit_s=rate*8/1e6,
                progress_ns=[p-first for p in steps],
                start_to_first_block_ns=first-d['start_ns'],
                drain_ns=d['drained_ns']-end,max_gap_ns=d['gap_ns'],max_lag_ns=d['lag_ns'],
                process_cpu_fraction=d['cpu_ns']/cpu_span,
                process_cpu_ns_per_MiB=d['cpu_ns']/d['MiB'],
                host_busy_ns_per_MiB=active*NS/hz/d['MiB'],ticks=dif,tick_ns=NS/hz,
                pre_upper_ns=d['start_ns']-a['begin_ns'],post_upper_ns=b['end_ns']-end,
                netdev=differences(a['nic'],b['nic'],sorted(set(a['nic'])-{'ifindex'})))


def reduce_pair(receipt, boots):
    """Reduce an already verified two-host acquisition. No cross-host timing fit."""
    require(receipt['status']=='complete' and not receipt['unconfirmed'], 'incomplete pair')
    spec=receipt['spec']
    require(checked(spec['MiB']) and checked(spec['rate_MiB_s']) is not None, 'amount')
    tx,rx=(receipt['details'][k] for k in ('tx','rx'))
    require(tx['peer_port']==rx['peer_port']!=0 and spec['source']!=spec['target'],'wrong flow')
    for role,detail in [('tx',tx),('rx',rx)]:
        require(detail['role']==role and detail['schema']=='eth06-v1'
                and all(detail[k]==spec[k] for k in ('id','MiB','port','rate_MiB_s')), 'session')
    obs=flow(bracket(tx,boots['tx']),bracket(rx,boots['rx']))
    n=spec['MiB']*MIB
    require(obs['sender']['delta']['bytes_acked']==n==obs['receiver']['delta']['bytes_received']
            and obs['sender']['delta']['bytes_received']==0==obs['receiver']['delta']['bytes_acked'],
            'incomplete payload')
    t,r=service(tx),service(rx)
    target=spec['rate_MiB_s']
    matched=all(abs(m['body_MiB_s']/target-1)<=.05 for m in (t,r)) and t['max_lag_ns']<=100_000_000 if target else None
    return dict(id=spec['id'],source=spec['source'],target=spec['target'],MiB=spec['MiB'],
                rate_MiB_s=target,rate_match=matched, tx=t, rx=r, transport=obs,
                headroom=all(m['process_cpu_fraction']<.85 for m in (t,r)), fit_allowed=False)


def burst_tail(row, block_B=BLOCK):
    """Evaluate the last-segment hypothesis without matching individual packets.

    A loss probe count is host-wide. Only DSACK duplicates reported through
    TCP_INFO have connection scope. Keep zero-count cases uninformative.
    """
    s = row['transport']['sender']
    d = s['delta']
    count, repeated = d['total_retrans'], d['bytes_retrans']
    a, b = [v['snd_mss'] for v in s['ends']]
    require(checked(block_B) and row['MiB'] * MIB % block_B == 0, 'write geometry')
    remainder = block_B % a if checked(a) and a == b else None
    predicted = count * remainder if count and remainder else None
    return dict(block_B=block_B, stable_endpoint_mss=a if a and a == b else None,
                remainder_B=remainder, retrans=count, retrans_B=repeated,
                mean_retrans_B=repeated/count if count and repeated is not None else None,
                tail_residual_B=(repeated-predicted
                                 if predicted is not None and repeated is not None else None),
                dsack_dups=d['dsack_dups'], rto_count=d['total_rto'],
                host_loss_probes=s['host_global']['TCPLossProbes'],
                fit_allowed=False)
