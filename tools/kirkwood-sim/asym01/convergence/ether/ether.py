#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""ASYM-01. Public archive replay only. Never invoke a network utility."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess as sp
import sys

SIM = 'cd53b62d03c1c54b84b732d28c77012e9a03a812'
P1 = '809b8018ee4db24978fd29785d406a3a7aa28e249a14ac40bc869cf8461d8e90'
TOOL = '/usr/libexec/revival/chassis/ethtool'
ETH = 'c90a2b974f7d5ae448dfdd7c0dd0d5d92f3926e3ec76e756fb506b06d0f10ca8'
ARM = '186dd830488f4812bb0666483fe34966b1be7115423a042c92bd10c8ac8ca90a'
ORDER = [128,256,160,160,256,128]


def need(value, message):
    if not value:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def unit(v):
    return round(v,6)


def measure(name, f, rows, f5):
    role = name[:2]
    selected = [r for r in rows if r['id'] in f['ids']]
    dose = sum(r['size_B'] for r in selected)/2**20
    cpu = sum(r[role]['cpu_ns'] for r in selected)
    seg = sum(r[role]['tcp'][f['segment_counter']] for r in selected)
    retx = sum(r['tx']['tcp']['total_retrans'] for r in selected)
    ns = max(r['time'][2] for r in selected)-min(r['time'][1] for r in selected)
    need([dose,cpu,seg,retx,ns]==[f[k] for k in ('dose_MiB','endpoint_cpu_ns','segments',
                                              'sender_retrans','body_ns')], name)
    # Use only the global window containing the longest individual body.
    ref = max(selected,key=lambda r:r['time'][2]-r['time'][1])
    ticks = ref['nas_ticks']
    busy = sum(ticks)-ticks[3]-ticks[4]
    check = f5[role]['cpu_windows'][ref['id']]
    need((busy,sum(ticks),ticks[6])==(check['busy'],check['total'],check['softirq']),name)
    out = dict(dose_MiB=dose,body_ns=ns,MiB_s=unit(dose*1e9/ns),
               reference_window=ref['id'],ticks=ticks,span_ns=ref['tick_span_ns'],
               busy_ms_MiB=unit(10*busy/dose),softirq_ms_MiB=unit(10*ticks[6]/dose),
               user_ms_MiB=unit(10*ticks[0]/dose),system_ms_MiB=unit(10*ticks[2]/dose),
               endpoint_ms_MiB=unit(cpu/1e6/dose),segments_MiB=unit(seg/dose),
               sender_retrans_MiB=unit(retx/dose),ns_per_segment_one_point=unit(ns*.01/seg))
    if f['softnet']:
        out['softnet_processed_MiB']=unit(f['softnet']['processed']/dose)
    if name.endswith('dual'):
        out['F5_estimates']=f5[role]['estimates']
    if role=='rx':
        out['ns_check_one_point']=unit(ns*.01/(16*dose))
        out['all_user_ns_per_check']=unit(ticks[0]*1e7/(16*dose))
    return out


def demand(arrivals, short, pairs):
    # One descriptor per modeled event. No refills missed or carried over.
    width = 96 if short else 1536
    base = pairs['1536']/17
    completion = pairs['72']/17 if short else base
    return dict(descriptors=unit(arrivals),alloc_skb_calls=unit(arrivals),refill=unit(arrivals),
                map=unit(arrivals),unmap=unit(arrivals),
                optional_sync_cpu=unit(arrivals if short else 0),
                mapped_B=unit(arrivals*1536),completion_REF_B=unit(arrivals*1536),
                completion_SYNC_B=unit(arrivals*width),
                l2_ranges_REF=unit(arrivals*2*base),
                l2_ranges_SYNC=unit(arrivals*(base+completion)),
                saved_ms_if_net_250ns_per_short_frame=unit(arrivals*.00025 if short else 0))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('--p1',type=Path)
    parser.add_argument('--driver',type=Path)
    parser.add_argument('--rx84-arm',type=Path)
    a=parser.parse_args()
    kit=a.root.resolve()/'tools/kirkwood-sim/asym01'
    ev=a.root.resolve()/'wiki/docs/testing/evidence'
    pins={}
    def read(path,expected):
        data=path.read_bytes()
        need(sha(data)==expected,path.name)
        pins[path.name]=expected
        return data
    def replay(script,path,pin,*args):
        data=read(path,pin)
        need(sp.check_output([sys.executable,'-B',kit/script,*args])==data,script)
        return json.loads(data)
    if a.p1:
        need(sha(a.p1.read_bytes())==P1,'p1')
        tool=sp.check_output(['debugfs','-R','cat '+TOOL,a.p1],stderr=sp.PIPE)
        need(sha(tool)==ETH and all(s in tool for s in
             (b'ethtool version 6.14',b'-g|--show-ring',b'-G|--set-ring')),'ethtool')
    if a.rx84_arm:
        need(sha(a.rx84_arm.read_bytes())==ARM,'ARM')
    rx=ev/'asym01-rx/v1'
    h=replay('rx84/history.py',rx/'history.json','7799baae2d5b2cd05691393fd31dda187a938ee91c8dcdcef763ec7103acbeb5')
    rings=replay('rings.py',rx/'rings.json','903d4f3461c129304467d8ce5b08d7c7e427a79511f1c5b7fa9228b8f84e558d')
    sync=replay('rxsync/test.py',kit/'rxsync/expected.json',
                '67e7f4af8c696ef001280f8551eefbd0db53c58fbe00cc40acffe4d446add283',
                *([a.driver.resolve()] if a.driver else []))
    read(kit/'rx84/rx84.c','537a6ff62f76a2d69cb787219a6028a2ed47132a97b59a5acf0947a726ae1081')
    loops=json.loads(read(rx/'loop.json','091b22e2344accaa559e195fdea3099dd4c34b2bca857b8be7e66c237b16c453'))
    diagnostic={}
    for profile in loops:
        rows=profile['rows']
        need([r['mode'] for r in rows]=='full copy trunc splice splice trunc copy full base scan scan base'.split(),'order')
        need(all(not r['majflt'] and not r['changed_B'] and r['mib']==16
                 and r['verified']==(r['mode']=='full') for r in rows),'controls')
        if profile['platform']=='qemu-user-arm926':
            need(profile['elf']==ARM,'probe')
        diagnostic[profile['platform']]={key:[unit(rows[i]['cpu_ms_MiB']-rows[j]['cpu_ms_MiB'])
                for i,j in order] for key,order in {
                    'full-copy':[(0,1),(7,6)],'scan-base':[(9,8),(10,11)],
                    'copy-trunc':[(1,2),(6,5)],'splice-trunc':[(3,2),(4,5)]}.items()}
    def source(name):
        return json.loads(read(ev/'eth06'/(name+'.json'),h['pins'][name]))
    trace=source('turn84-v1/plateau-84a')
    f5=source('f5-84-v1/core')['free_84a']
    f6=source('f6-86-v1/cross')
    need(f6['conditional_rx_per_frame']['map_B']==1536,'DMA')
    physical={name:measure(name,f,trace['rows'],f5) for name,f in f6['physical_84a']['windows'].items()}
    conditional={}
    for name,w in physical.items():
        conditional[name]={}
        for k in ((1,) if name.startswith('rx') else (2,16)):
            count=f6['physical_84a']['windows'][name]['segments']/w['dose_MiB']/k
            conditional[name][k]=demand(count,k!=1,sync['l2_pairs_17_slots'])
    # 85 / t0-f25 window 7 is a distinct, rate-limited diagnostic.
    base85=ev/'eth06/t0-85-v1'
    poll=json.loads(read(base85/'poll.json','82a14fc7b0b87c3c12f8cd8aa975606808e943a7e9a399d812d0dad8a42c1393'))
    w=json.loads(read(base85/'observed.json','59f4a832bb27a9042e57762107e0333028024cae797bb4a1f919b8b8b47d75d1'))['windows'][6]
    need((w['index'],w['case'],w['phase'],w['status'])==(7,'rx-single','t0-f25','complete'),'85')
    hist=poll['rx_data_packets_by_size_B']
    short,large=hist['376'],hist['1448']
    dose=32
    need(len(hist)==2 and 376*short+1448*large==dose*2**20+w['metrics']['bytes_retrans'],'payload')
    brief=dict(histogram_B=hist, dose_MiB=dose, sender_retrans_B=w['metrics']['bytes_retrans'],
               observed_payload_events_MiB=(short+large)/dose, candidate_short_MiB=short/dose,
               candidate_short_pct=unit(100*short/(short+large)),
               assumed_byte_cnt=376+72, saved_completion_line_B_MiB=short*(1536-448)/dose,
               break_even_full_ns_if_short_net_250ns=unit(250*short/large),
               saved_us_MiB_if_short_net_250ns_no_full_cost=unit(short*.25/dose))
    choices={}
    for n in sorted(set(ORDER)):
        size=rings['sizes'][str(n)]
        choices[n]=dict(nominal_extra_B=size['delta_B'],table_B=size['desc_B'],
                        native={p:size['experiments'][f'native+{p}']['complete']
                                for p in (0,250,500,1000) if f'native+{p}' in size['experiments']},
                        free_min_completed=size['experiments']['native+0']['min_free'])
    result=dict(baseline=SIM,pins=pins,physical=physical,conditional_85_7=brief,conditional_per_MiB=conditional,
                endpoint_control_local_ms_MiB=diagnostic,verifier=h['user_ceiling'],
                dma=sync['controls']['rxsync'],ring_scenarios_30=choices,
                preflight=dict(p1=P1,utility=TOOL,ethtool_6_14=ETH,rx84_arm=ARM,order=ORDER),
                fit=False,promotion=False)
    print(json.dumps(result,sort_keys=True,indent=2,allow_nan=False))


if __name__=='__main__':
    main()
