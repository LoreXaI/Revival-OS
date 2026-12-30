"""Offline integer sensitivity for ASYM-01. The two queue decodings are hypotheses."""
import json
from pathlib import Path
from replay import check, discrete, request, validate

BASE = Path(__file__).resolve().parents[3]/'wiki/docs/testing/evidence'


def signed31(raw):
    check(0 <= raw < 1<<31,'reserved')
    return raw - (1<<31) if raw & (1<<30) else raw


def decode(raw, shift):
    check(shift in (10,16) and 0 <= raw < 1<<32,'word')
    mask = 1023 if shift==10 else 32767
    blocks = (raw >> shift) & 65535
    return dict(token=raw & mask, capacity_B=blocks*256, saturated_count=hex(blocks<<14),
                outside_fields=hex(raw & ~((65535<<shift)|mask)))


def sensitivity(cap, initial, rule, mtu=1536, token=288):
    # Isolate one gate, active port/queue at 900 Mbit/s, the other unlimited.
    # Same 8 MiB workload, phase zero and full-wire accounting as replay.discrete.
    # "retain" honours initial excess while it drains, still accounts for refill.
    limit, threshold = cap*64, mtu*64
    credit = min(initial,limit) if rule=='clamp' else initial
    now = payload = train = peak = 0
    first = None
    for remaining in [252*1024]+[256*1024]*31+[4096]:
        while remaining:
            ticks = now//40
            if credit <= threshold:
                if limit <= threshold:
                    return dict(ineligible=True,bytes_before_stop=payload)
                if first is None:
                    first = payload
                train = 0
                needed=(threshold-credit)//token+1
                now=(ticks+needed)*40
                credit=min(limit,credit+needed*token)
            check(credit>threshold,'credit')
            size=min(1448,remaining)
            cost=size+90
            end=now+cost*8
            ceiling=max(limit,credit) if rule=='retain' else limit
            credit=min(ceiling,credit-cost*64+(end//40-now//40)*token)
            train+=size
            peak=max(peak,train)
            now=end
            remaining-=size
            payload+=size
    check(payload==8388608,'dose')
    return dict(ineligible=False,duration_ns=now,max_train_B=peak,first_pause_after_B=first)


def experiment():
    clocks=json.loads((BASE/'hw-tx-01/v1/clocks.json').read_bytes())
    validate(clocks)
    clk=clocks[0]['t_clk_Hz']
    edge=json.loads((BASE/'opt02phy/v1/preflight.json').read_bytes())
    for i in [0,1]:
        for suffix in ('queues tx-0','mtu 1500','hw_tx_profile unavailable'):
            check('net eth%d %s'%(i,suffix) in edge['selected'],'preflight')
    check(edge['readback'] is None,'readback')
    cases={}
    for mbps in (100,250,500,750,900,1000):
        cfg=request(clk,1500,mbps*10**6,16384 if mbps==900 else 1<<24)
        rate=cfg['rate']
        val=int(cfg['queue_config'],16)
        initial=signed31(int(cfg['queue_initial'],16))
        a,b=decode(val,10),decode(val,16)
        check(a['token']==rate and a['capacity_B']==cfg['capacity_blocks']*256,'roundtrip')
        cases[mbps]=dict(request=cfg,packed10=a,table457=b,initial_B=initial//64,
                         equivalent_ns_at_requested_rate=initial*40//rate)
    check(signed31(0x3fffffff)==(1<<30)-1 and signed31(0x7fffffff)==-1,'debt')
    check(signed31(0x40000000)==-(1<<30),'minimum')
    check(cases[1000]['table457']['token']==32064,'alias')
    check(cases[900]['table457']['capacity_B']==256,'alias')
    check({x['equivalent_ns_at_requested_rate'] for x in cases.values()}=={655360},'time')
    results={}
    for t in (0,1536):
        for cap in (256,16384):
            for rule in ('clamp','retain'):
                results[f'cap{cap}_threshold{t}_{rule}']=sensitivity(cap,288<<14,rule,t)
    ref=results['cap16384_threshold1536_clamp']
    check(discrete(None,0,90)==(ref['duration_ns'],ref['max_train_B']),'prior replay')
    check(results['cap256_threshold1536_clamp']==dict(ineligible=True,bytes_before_stop=0),'veto')
    return dict(tclk_Hz=clk,readback=None,scenarios=cases,sensitivity=results,
                ejp_ipg_6281=dict(queues=[2,3],step_ns=5,field_max_ns=16383*5),
                interpretation='200 MHz, 8 cycles/tick, no PTP. Hypotheses, no register access.')


if __name__=='__main__':
    print(json.dumps(experiment(),sort_keys=True,indent=2))
