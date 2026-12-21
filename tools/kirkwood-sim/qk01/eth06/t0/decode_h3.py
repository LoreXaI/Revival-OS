"""Decode one frozen t0-h3-v4 bank. No network or physical source by default."""
import argparse
import json
from pathlib import Path
import runpy

HERE=Path(__file__).resolve().parent
legacy=HERE/'historic/docs/evidence/v1.91-rc1/tools/ethernet/eth-t0/decode.py'
V1=runpy.run_path(str(legacy))
check, uint=V1['check'], V1['uint']
TX="xmit busy drop linear tso segments small descriptors map_tso_fail map_head_fail map_frag_fail stops wakes peak"
POLL="polls zero repoll complete denied tx_desc rx_desc refill_ok refill_fail rx_alloc_fail rx_map_fail kicks"
DMA="map_tso_ok map_head_ok map_frag_ok rx_map_ok unmap_single unmap_page unmap_rx coherent_reclaim linear_ok wake_locks reclaim_locks forced"
IE="ie_head ie_frag ie_tso ie_normal ie_forced ie_missing_skb reclaim_owned reclaim_empty"
BITS={"tx_end":1,"tx":2,"rx":4,"link_phy":8}

def causes(hist):
    check(max(hist)<2**32 and sum(hist)<2**32,'counter range')
    flags={name:sum(hist[i] for i in range(1,16) if i&bit) for name,bit in BITS.items()}
    multi=sum(hist[i] for i in range(1,16) if i.bit_count()>1)
    return dict(observations=sum(hist),none=hist[0],summary_only=hist[16],
                multiple=multi,by_class=flags,exclusive_hist=hist)

def cause_index(read):
    main,ext=read['main_masked'],read['ext_raw'] or 0
    check(not main&~0x07f803fe,'main mask')
    if not main:
        return 0
    bits=(1 if main&0x07f80000 else 0)|(2 if ext&255 else 0)
    bits|=(4 if main&0x3fc else 0)|(8 if ext&0x00110000 else 0)
    return bits or 16

BINS=(0,1,16,64,148,256,295,384)

def parse(row,kind,n):
    fields=row.split()
    check(len(fields)==n+1 and fields[0]==kind,'field count or type')
    return list(map(uint,fields[1:]))

def capture(text, *, physical=False):
    check(text.startswith('t0-h3-v4 '),'missing header')
    check(text.endswith('\n'),'incomplete final line')
    ls=text.splitlines()
    port,idx,stride,seen,saved,lost,pending,offset,irq=parse(ls[0],'t0-h3-v4',9)
    check(port<2 and 0<idx<2**31 and 0<stride<2**32 and irq<2**32 and
          not offset and not pending and saved<=256,'invalid bank header')
    check(len(ls)>=9,'totals missing')
    stats={}
    for i,(tag,names) in enumerate([('tx',TX),('poll',POLL),('dma',DMA)],1):
        keys=names.split()
        stats.update(zip(keys,parse(ls[i],tag,len(keys)),strict=True))
    fill=parse(ls[4],'fill',8)
    drain=parse(ls[5],'drain',8)
    stats.update(zip(IE.split(),parse(ls[6],'ie',8),strict=True))
    irq_hist=parse(ls[7],'irq',17)
    napi_hist=parse(ls[8],'napi',17)
    demux=dict(bits=BITS,irq=causes(irq_hist),napi=causes(napi_hist))
    rows=[]
    shadow=[f't0-v1 {stride} {seen} {saved} {lost} 0']
    k=0
    for pos in range(0,max(saved,1),2):
        check(ls[k:k+9]==[f't0-h3-v4 {port} {idx} {stride} {seen} {saved} {lost} 0 {pos} {irq}',*ls[1:9]],'mixed or missing page')
        k+=9
        for _ in range(min(2,saved-pos)):
            check(k<len(ls),'missing row')
            parts=ls[k].split()
            check(len(parts)>=21,'short record')
            shadow.append(' '.join(parts[:-5]))
            aux=list(map(uint,parts[-5:]))
            check(max(aux[:4])<2**32,'poll extension range')
            rows.append(aux)
            k+=1
    check(k==len(ls),'trailing rows')
    data=list(V1['decode']('\n'.join(shadow),source='physical' if physical else 'ring_source'))
    prev=0
    for item,(irq0,irq1,locks,work,returned) in zip(data,rows,strict=True):
        check(prev<=item['entry_ns']<=item['tail_ns']<=returned,'poll overlap or clock reversal')
        prev=returned
        item.update(bank=port,irq_entries=[irq0,irq1],queue_lock_calls=locks,
                    work_rx=work&255,work_tx=(work>>8)&255,
                    work_refill=(work>>16)&255,work_tx_end=work>>24,
                    body_return_ns=returned,body_elapsed_ns=returned-item['entry_ns'],
                    refill_attempts=item['refill']+item['failed'])
    s=stats
    check(sum(irq_hist)==irq and napi_hist[0]==s['complete'],'cause totals')
    known=[0]*17
    for sample in data:
        for read in sample['reads']:
            known[cause_index(read)]+=1
    check(all(a<=b for a,b in zip(known,napi_hist,strict=True)),'poll cause omitted')
    if stride==1 and not lost:
        check(sum(napi_hist)-sum(known)==sum(p['omitted_reads'] for p in data),'poll read count')
    check(s['ie_normal']<=s['tx_desc'] and s['ie_forced']<=s['forced'] and
          s['ie_missing_skb']<=s['ie_normal']+s['ie_forced'],'reclaim enables')
    check(max(s['reclaim_owned'],s['reclaim_empty'])<=s['reclaim_locks'],'reclaim stops')
    check(seen==s['polls']==s['zero']+s['repoll']+s['complete'] and s['denied']<=s['complete'],'poll totals')
    check(s['wakes']<=s['wake_locks'] and sum(drain)==s['reclaim_locks'],'lock totals')
    check(s['rx_map_ok']==s['refill_ok'] and s['rx_desc']==s['unmap_rx'] and
          s['refill_fail']==s['rx_map_fail']+s['rx_alloc_fail'],'RX DMA')
    check(s['unmap_single']+s['unmap_page']+s['coherent_reclaim']==s['tx_desc']+s['forced'],'TX release')
    accepted=s['xmit']-s['busy']-s['drop']
    check(s['linear']==s['linear_ok']+s['busy'] and s['linear']<=s['xmit'] and
          sum(fill)==accepted==s['tso']+s['map_head_ok']+s['map_head_fail'],'TX outcomes')
    check(s['ie_tso']==s['tso'] and s['ie_head']+s['ie_frag']+s['ie_tso']==accepted and
          s['ie_frag']<=s['map_frag_ok']+s['map_frag_fail'],'submit enables')
    check(s['tso']<=s['segments'] and s['stops']<=accepted,'TX submit')
    if not s['map_tso_fail']:
        check(s['descriptors']==s['segments']+s['map_tso_ok']+s['small']+
              s['map_head_ok']+s['map_head_fail']+s['map_frag_ok']+s['map_frag_fail'],'TX descriptors')
    for key,field in [('tx_desc','tx_desc'),('rx_desc','rx_desc'),('refill_ok','refill'),('refill_fail','failed')]:
        total=sum(i[field] for i in data)
        check(total<=s[key] and (stride!=1 or lost or total==s[key]),'sample totals')
    if stride==1 and not lost:
        check(sum(i['complete_done'] is False for i in data)==s['denied'],'denial totals')
        if not s['forced'] and not any(i['links'] for i in data):
            check(sum(i['queue_lock_calls'] for i in data)==s['kicks']+s['reclaim_locks']+s['wake_locks'],'sample lock totals')
    return dict(schema='t0-h3-v4',source='physical' if physical else 'ring_source',
                bank=port,ifindex=idx,stride=stride,seen=seen,saved=saved,lost=lost,irq_entries=irq,
                totals=stats,causes=demux,occupancy=dict(edges=BINS,post_submit=fill,post_reclaim=drain),
                polls=data,fit_allowed=False)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('bank',type=Path)
    p.add_argument('--physical',action='store_true',help='only externally attested captures')
    args=p.parse_args()
    print(json.dumps(capture(args.bank.read_text(),physical=args.physical),separators=(',',':')))
