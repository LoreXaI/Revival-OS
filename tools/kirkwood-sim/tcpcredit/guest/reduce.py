"""Reconcile private TCP/NFSD consoles and PCAP without live interfaces."""
from pathlib import Path
from hashlib import sha256
import json
import re
import sys
if __package__:
    from .wire import streams, window
else:
    from wire import streams, window

ADJUST = 'adjust rtt_pass copied_gt_space buf_grew c1 select inner_cap'.split()
RPC = 'tcp_calls peek advanced_B marker_calls marker_B marker_partial msg_calls msg_B msg_partial marker_nonpositive msg_nonpositive'.split()
TX = 'arms kicks len_divisions after_send tsq_flags update_rate init'.split()
ORDER = ['plain','wire1','rx1','rx2','nf1','nf2','nf3','nf4','tw0','tw1','tx0','tx1','tx2','tx3','pause']


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def stats(v):
    u = sorted(v)
    check(u and u[0]>=0, 'time')
    return dict(n=len(v), us=sum(u), p95=u[(95*len(u)-1)//100], p99=u[(99*len(u)-1)//100],
                maximum=u[-1], over2ms=sum(x>2000 for x in v), excess=sum(max(x-2000,0) for x in v))


def delta(a,b):
    return [y-x for x,y in zip(a,b,strict=True)]


def numbers(s):
    return list(map(int,s.split()))


def counters(s):
    pair = [numbers(x)[:8] for x in re.findall(r'^cpu +(.+)',s,re.M)]
    fields = delta(*pair)
    return dict(frame_ticks=sum(fields)-sum(fields[3:5]),frame_softirq=fields[6],
                **{name:delta(*[numbers(v) for v in re.findall(name+': +(.+)',s)])[0]
                   for name in ('NET_RX','NET_TX')})


def measures(dose,echo=False):
    a=stats(dose[1:])
    if not echo:
        a.update(drain=dose[0],first_MiB=sum(dose[1:17]),MiB_s=round(a['n']*62500/(a['us']+dose[0]),4))
    return a


def phase(acks,lo,hi):
    subset=[(a,w,t) for a,w,t in acks if lo<a<=hi]
    check(subset,'missing phase')
    widths=[w for a,w,t in subset]
    hits=[(a,t) for a,w,t in subset if w==65536]
    return dict(announcements=len(widths),at64=len(hits),max_B=max(widths),last_B=widths[-1],
                zero=widths.count(0),reopen=sum(not x and y>0 for x,y in zip(widths,widths[1:])),
                first64_acked_B=hits[0][0]-lo if hits else None,
                first64_since_first_ack_us=hits[0][1]-subset[0][2] if hits else None)


def nf(d,console):
    modes=[int(x) for x in re.findall(r'^MODE (\d)',console,re.M)]
    traces=[numbers(v) for v in re.findall(r'^TRACE (.+)',console,re.M)]
    writes=[numbers(v) for v in re.findall(r'WRITE: (.+)',console)]
    check(modes in ([0,1,0,2,0],[0,2,0,1,0]) and len(traces)==7 and traces[-1][:2]==[0,0], 'NFS modes')
    check('wsize=262144' in console and all(w[:3]==[17+16*i,17+16*i,0] for i,w in enumerate(writes[:5]))
          and len(writes)==6, 'NFS retries or dose')
    out=dict(writes=80,workers=2)
    if (d/'wire.pcap').exists():
        s,=streams(d/'wire.pcap',2049)
        out['connection'],acks=window(s)
        check(sum(p.src==2 and bool(p.flags&2) for p in s)==1,'more than one SYN')
    out['runs']=[]
    doses=re.findall(r'^DOSE N\d \d (.+)',console,re.M)
    cpu=[numbers(x)[:8] for x in re.findall(r'^cpu +(.+)',console,re.M)]
    for i,mode in enumerate(modes):
        a,b=traces[i],traces[i+1]
        check(b[:2]==[mode,65536 if mode else 0],'mode')
        ticks=delta(*cpu[2*i:2*i+2])
        r=dict(mode=mode, write=measures(numbers(doses[i])),frame_ticks=sum(ticks)-sum(ticks[3:5]))
        if 'connection' in out:
            c=dict(zip(ADJUST+RPC,delta(a[2:],b[2:]),strict=True))
            check(c['tcp_calls']==c['marker_calls']+c['msg_calls'] and not c['peek'] and
                  c['advanced_B']==c['marker_B']+c['msg_B'] and c['msg_B']>=4194304,'RPC accounting')
            r.update(counters=c,window=phase(acks,a[11],b[11]))
            # Aggregate rates over the client write + fsync/close duration.
            elapsed=r['write']['us']+r['write']['drain']
            events={k:c[k] for k in ADJUST}
            events.update({k:r['window'][k] for k in ('announcements','at64')})
            r['per_MiB']={k:v/4 for k,v in events.items()}
            r['per_s']={k:round(v*1000000/elapsed,3) for k,v in events.items()}
        out['runs'].append(r)
    return out


def series(d,console):
    tx=d.name.startswith('t')
    capture=(d/'wire.pcap').exists()
    if capture:
        active=iter(streams(d/'wire.pcap',4227))
        passive=iter(streams(d/'wire.pcap',4226 if tx else 4224))
    result=[]
    for header,s,end in re.findall(r'^BEGIN ([^\n]+)\n(.*?)^END (\S+)',console,re.M|re.S):
        case,n,full,pause,duo=header.split()
        check(case==end,'unpaired console')
        dose={int(p):numbers(v) for p,v in re.findall(r'^DOSE \S+ (\d) (.+)',s,re.M)}
        check(len(dose[1])==int(n)+1 and ('3' if int(duo) else '2')==str(max(dose)), 'dose')
        body=measures(dose[1])
        row=dict(case=case,full=int(full),pause_ms=int(pause),body=body,**counters(s))
        row['frame_ticks_MiB']=round(row['frame_ticks']*16/(int(n)+16+(16 if tx else 32)),3)
        if int(duo):
            check(len(dose[3])==161,'echo')
            row['echo']=measures(dose[3],True)
        if tx:
            spans={int(p):numbers(v) for p,v in re.findall(r'^TXSPAN (\d) (.+)',s,re.M)}
            start,last,stop=spans[1]
            row.update(complete_us=stop-start,bulk_confirmed_us=last-start,
                       resolution_ns=int(re.search(r'^RES (\d+)',s,re.M)[1]))
            if int(duo):
                a,b=numbers(re.search(r'^SPAN 3 (.+)',s,re.M)[1])
                row['echo_overlap_us']=max(0,min(last,b)-max(start,a))
            rate={int(p):numbers(v) for p,v in re.findall(r'^PACE \S+ (-?\d+) (.+)',s,re.M)}
            row.update(initcwnd=rate[-1][2],before=rate[11][:2],released=rate[12][:2],
                       after=rate[2][:2],data_segs=rate[1][5]-rate[11][5],
                       retrans=rate[1][4]-rate[11][4],rwnd_us=rate[1][6]-rate[11][6],busy_us=rate[1][7]-rate[11][7],
                       sndbuf_us=rate[1][8]-rate[11][8],rtt_us=rate[1][3],cwnd_end=rate[1][2])
            if capture:
                cnt=[numbers(v) for v in re.findall(r'TXCNT (.+)',s)]
                check(len(cnt)==7,'TX trace')
                row.update(status=[c[1] for c in cnt],
                           body_counts=dict(zip(TX,delta(cnt[3][4:],cnt[4][4:]),strict=True)),
                           tail_counts=dict(zip(TX,delta(cnt[5][4:],cnt[6][4:]),strict=True)))
        else:
            row['complete_us']=body['us']+body['drain']
            recv={int(p):numbers(v) for p,v in re.findall(r'^RCV \S+ (-?\d+) (.+)',s,re.M)}
            send={int(p):numbers(v) for p,v in re.findall(r'^SEND \S+ (\d+) (.+)',s,re.M)}
            row.update(buffers_B=[recv[i] for i in (-1,0,1,2)],mss=send[1][0],cwnd_end=send[1][1],
                       rtt_us=send[1][2],retrans=send[1][3]-send[0][3],retrans_B=send[1][4]-send[0][4],
                       rwnd_us=send[1][5]-send[0][5],busy_us=send[1][6]-send[0][6],
                       sndbuf_us=send[1][7]-send[0][7],unacked_end=send[1][8],
                       notsent_end_B=send[1][9],snd_wscale=send[1][10],
                       retrans_B_per_GiB=(send[1][4]-send[0][4])*16384/int(n))
            if capture:
                a,b=[numbers(v) for v in re.findall(r'^TRACE (.+)',s,re.M)]
                row.update(counters=dict(zip(ADJUST,delta(a[2:9],b[2:9]),strict=True)))
        if capture:
            packets=next(active if case.startswith('A') else passive)
            h,acks=window(packets,2 if tx else 1)
            lo=1048576
            hi=lo+int(n)*65536
            row.update(connection=h,announced=phase(acks,lo,hi),tail=phase(acks,hi,hi+2*lo))
        if d.name=='pause':
            edges=[(int(t),numbers(x)[2:9]) for t,x in re.findall(r'^PAUSE \w+ (\d+) TRACE (.+)',s,re.M)]
            check(len(edges)==2 and edges[1][0]-edges[0][0]>=100000,'pause')
            row['during_pause']=dict(span_us=edges[1][0]-edges[0][0],
                                     **dict(zip(ADJUST,delta(edges[0][1],edges[1][1]),strict=True)))
        result.append(row)
    check(len(result)=={'plain':3,'wire1':15,'pause':4}.get(d.name,8 if d.name.startswith('tw') else 10),'series')
    return result


def compare(first,second):
    def get(row):
        return dict(p99=row['echo']['p99'], maximum=row['echo']['maximum'], complete=row['complete_us'])
    def diff(a,b):
        x,y=get(a),get(b)
        return {k:x[k]-y[k] for k in x}
    check(all(r['case']=='R' for r in (first[0],first[1],second[4],second[5])), 'missing A/A')
    noise=[diff(first[1],first[0]),diff(second[5],second[4])]
    tol={k:max(abs(x[k]) for x in noise) for k in noise[0]}
    out=dict(aa_us=noise,tolerance_us=tol)
    for i,j in [(2,3),(4,1)]:
        check(first[i]['case']==second[j]['case'] and first[i-1]['case']==second[j+1]['case']=='R','order')
        deltas=[diff(first[i],first[i-1]),diff(second[j],second[j+1])]
        out[first[i]['case']]=dict(delta_us=deltas,
            passes=all(d['p99'] < -tol['p99'] and d['maximum']<=tol['maximum'] and
                       d['complete']<=tol['complete'] for d in deltas))
    return out


def main(root):
    data={"guest_nic":{}}
    hashes={}
    for name in ORDER:
        d=root/name
        text=(d/'console').read_text(errors='replace')
        check('FINISH=0' in text and 'RESTORED' in text and
              not any(v in text for v in ['BUG:','Oops:','WARNING:']),name)
        for f in [d/'console',d/'wire.pcap',d/'kit/bench',d/'kit/ns',d/'kit/run']:
            if f.exists():
                hashes[str(f.relative_to(root))]=sha256(f.read_bytes()).hexdigest()
        data['guest_nic'][name]={}
        for dev, fields in re.findall(r'^ *(eth[01]):(.+)$',text,re.M):
            v=numbers(fields)
            if len(v)==16:
                data['guest_nic'][name][dev]=dict(rx_dropped=v[3],rx_err=v[2],tx_err=v[10],tx_dropped=v[11])
        data[name]=nf(d,text) if name.startswith('nf') else series(d,text)
    for k in ('base','dual','trace','hr','tx','hrtx'):
        for f in sorted((root/k).iterdir()):
            if f.name in ['.config','zImage','sunrpc.ko','nfsd.ko','lockd.ko','grace.ko','nfsv3.ko','nfs.ko']:
                hashes[str(f.relative_to(root))]=sha256(f.read_bytes()).hexdigest()
    data['selection']={k:compare(data[a],data[b]) for k,a,b in
        [('rx','rx1','rx2'),('hz100','tx0','tx3'),('hr','tx1','tx2')]}
    data['sha256']=hashes
    print(json.dumps(data,sort_keys=True,indent=2))


if __name__=='__main__':
    main(Path(sys.argv[1]))
