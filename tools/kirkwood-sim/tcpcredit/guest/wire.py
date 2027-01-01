"""Private QEMU filter-dump, headers only. Sequence space per connection."""
from collections import defaultdict, namedtuple
from pathlib import Path
import struct
import sys

Segment = namedtuple('Segment', 'us src sport dport seq ack flags win options size')

def segments(path):
    with path.open('rb') as f:
        hdr=f.read(24)
        if hdr[:4]!=bytes.fromhex('d4c3b2a1') or struct.unpack('<I',hdr[20:])[0]!=1:
            raise ValueError('PCAP framing')
        while h:=f.read(16):
            s,us,n,total=struct.unpack('<4I',h)
            data=f.read(n)
            if n>128 or len(data)!=n:
                raise ValueError('truncated header')
            if data[12:14]!=b'\x08\x00' or data[23]!=6:
                continue
            ip=data[14:]
            if {ip[12:16],ip[16:20]}!={bytes([198,18,0,i]) for i in [1,2]}:
                raise ValueError('unexpected TCP peer')
            ihl=(ip[0]&15)*4
            tcp=ip[ihl:]
            sport,dport,seq,ack,off,flags,win=struct.unpack_from('!HHIIBBH',tcp)
            thl=(off>>4)*4
            if len(tcp)<thl:
                raise ValueError('truncated TCP')
            length=int.from_bytes(ip[2:4],'big')
            if length+14>total or length<ihl+thl:
                raise ValueError('bad IP length')
            yield Segment(s*1000000+us,ip[15],sport,dport,seq,ack,flags,win,tcp[20:thl],length-ihl-thl)

def options(raw):
    out={}
    while raw and raw[0]:
        op=raw[0]
        if op==1:
            raw=raw[1:]
        else:
            n=raw[1]
            if n<2 or n>len(raw):
                raise ValueError('option')
            out[op]=int.from_bytes(raw[2:n],'big')
            raw=raw[n:]
    return out

def streams(path,port,host=1):
    by_peer=defaultdict(list)
    for p in segments(path):
        if (p.sport if p.src==host else p.dport)==port:
            by_peer[p.dport if p.src==host else p.sport].append(p)
    return list(by_peer.values())

def window(rows,rx=1):
    syn=next(p for p in rows if p.src==rx and p.flags&2)
    tx=next(p for p in rows if p.src!=rx and p.flags&2)
    opt=options(syn.options)
    scale=opt.get(3,0) if 3 in options(tx.options) else 0
    flight=0
    first=None
    acks=[]
    edge=0
    back=0
    for p in rows:
        if p.src!=rx and p.size and not acks:
            flight=max(flight,((p.seq-tx.seq-1)&0xffffffff)+p.size)
        if p.src==rx and p.flags&16 and not p.flags&7:
            ack=(p.ack-tx.seq-1)&0xffffffff
            if not ack:
                continue
            if first is None:
                first=p.us
            win=p.win<<scale
            right=ack+win
            back=max(back,edge-right)
            edge=max(right,edge)
            acks.append((ack,win,p.us-first))
    return dict(syn=syn.win,mss=opt.get(2),timestamps=8 in opt and 8 in options(tx.options),
                scale=scale,first_flight_B=flight,backward_B=back),acks

if __name__=='__main__':
    for s in streams(Path(sys.argv[1]),int(sys.argv[2])):
        h,a=window(s)
        print(h['syn'],h['scale'],h['first_flight_B'],h['backward_B'],len(a),
              sum(not w for _,w,t in a), max(w for _,w,t in a),a[-1])
