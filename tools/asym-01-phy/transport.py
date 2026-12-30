"""Little-endian tcp_info snapshots. Truncated tails are unavailable."""
COUNTERS=dict(total_retrans=(100,4),bytes_acked=(120,8),bytes_received=(128,8),
              data_segs_in=(152,4),data_segs_out=(156,4),busy_time_us=(168,8),
              rwnd_limited_us=(176,8),sndbuf_limited_us=(184,8),
              bytes_sent=(200,8),bytes_retrans=(208,8),dsack_dups=(216,4),
              reord_seen=(220,4),rcv_ooopack=(224,4),total_rto=(240,2),
              total_rto_recoveries=(242,2),total_rto_time_ms=(244,4))
GAUGES=dict(snd_mss=(16,4),rto_us=(8,4),unacked=(24,4),rtt_us=(68,4),notsent_bytes=(144,4),
            snd_wnd=(228,4),rcv_wnd=(232,4))

def fields(snapshot):
    if not snapshot or snapshot.get('status','ok')!='ok' or snapshot.get('byteorder','little')!='little':
        return {}
    raw=bytes.fromhex(snapshot.get('raw_hex',''))
    if len(raw)<104 or not 1<=raw[0]<=13:
        return {}
    return {k:int.from_bytes(raw[o:o+n],'little') for k,(o,n) in (COUNTERS|GAUGES).items()
            if o+n<=len(raw)}

def pair(start,end,dose=2**28,sender=False):
    a,b=fields(start),fields(end)
    if not a or not b:
        return None
    d={k:b[k]-a[k] for k in COUNTERS if k in a and k in b and b[k]>=a[k]}
    r=dict(delta=d,gauges={k:[a.get(k),b.get(k)] for k in GAUGES})
    if sender:
        r['drained']=b.get('unacked')==b.get('notsent_bytes')==0 and d.get('bytes_acked',0)>=dose
        if 'total_retrans' in d:
            r['retrans_per_GiB']=d['total_retrans']*(2**30/dose)
    return r

def segments(tx,rx):
    a,b,c=(tx.get('tcp_info_'+k) for k in ('before','after','after_receiver'))
    out=dict(sender=pair(a,c,sender=True),enqueue=pair(a,b,sender=True),
             receiver=pair(rx.get('before'),rx.get('after')))
    u=tx.get('pc_tcp_global_before',tx.get('global_before',{}))
    v=tx.get('pc_tcp_global_after',tx.get('global_after_receiver',{}))
    for k in ('Tcp','TcpExt','interface'):
        left,right=[side.get(k,{}).get('counters',{}) for side in (u,v)]
        if left and right:
            out['peer_'+k]={n:right[n]-left[n] for n in left if n in right and right[n]>=left[n]}
    return out
