# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with -B from tools/kirkwood-sim. No guest launch or transport."""
from hashlib import sha256
from pathlib import Path
import json
import sys

from mem04 import admission, layout, storage


def checked(path, expected):
    data=path.read_bytes()
    if sha256(data).hexdigest()!=expected:
        raise ValueError(path.name)
    return data


def cfg(path,sha):
    flags=checked(path,sha).decode().splitlines()
    names=['HYPERV_NET','WLAN','AX25','MAC80211_MESH','NET_IPIP','NET_IPGRE','IPV6_SIT','IPV6_TUNNEL']
    return [k for k in names if any(f'CONFIG_{k}={v}' in flags for v in ('y','m'))]


def reduce_scan(raw):
    for order,block in raw['series'].items():
        for ram,boot in block['boots'].items():
            rows=storage.run(boot,order=='early',int(ram))['reads']
            for n,s in ((0,1),(7,6)):
                def arm(i):
                    scan=boot['phases'][i*5+(2 if order=='early' else 1)]
                    if scan['file']!=[1,0,128] or len(scan['step_ns'])!=128:
                        raise ValueError('geometry')
                    return {**rows[i]['phases']['scan'],
                            'scan_p95_ns':sorted(scan['step_ns'])[121],
                            'session_p95_ns':rows[i]['incl_probes_p95_ns']}
                a,b=arm(n),arm(s)
                effect={k:round(100*(b[k]/a[k]-1),3) for k in
                        ('read_ops','read_B','cpu_ns','busy_ticks','elapsed_ns',
                         'max_ns','scan_p95_ns','session_p95_ns')}
                yield dict(order=order,ram_MiB=int(ram),normal=n,sequential=s,N=a,S=b,
                           pct_S_over_N_minus_one=effect)


def predict(guest, target):
    # Reprice only the head term in MEM-04's first-call model.
    for mss,split in [(1448,2),(1360,2),(1200,2),(1448,5)]:
        payload,q,first=next(admission.stairs(mss,65160,65536,splits=split))
        heads=split+1
        if q!=payload+heads*guest or first!=2*(q//2+1):
            raise ValueError("guest model")
        new=payload+heads*target
        yield dict(mss_B=mss,head_count=heads,tail_segments=payload//mss-10,
                   payload_B=payload,guest_block_B=q,guest_first_B=first,
                   conditional_96_block_B=new,conditional_96_first_B=2*(new//2+1))


if __name__=="__main__":
    result,config96,config_guest=map(Path,sys.argv[1:])
    evidence=Path('../../wiki/docs/testing/evidence/mem04/v1')
    guest=json.loads(checked(evidence/'layout.json','478f8718a3d0f6c4f1991f2f129b356c45143984d138420e4801ad4746873cca'))
    baseline=layout.report(guest)
    run=json.loads(checked(result,'80f008ad753c874c655bde77e9d7ee1b91993178804bf36026c17cf7b5fcccb2'))
    target=run['result']['bytes']
    checked(Path('mem04/storage.py'),'ff33063ea83ce7a22a35aefb3982002239b4e99eff9634988b42ca9360cb29d4')
    checked(Path('mem04/admission.py'),'4f2e77468309e5360125366760102546fd47938a648380ca1ca4494fd14ea060')
    storage_hash='3046a701c83f8468adac5874ad67738adf0556a6a785d6651dcce01b3c16b876'
    record={'selected_96':cfg(config96,run['inputs']['.config']),
            'selected_guest':cfg(config_guest,guest['inputs']['.config']),
            'static_size_B':{'guest':baseline,'candidate96':target},
            'conditions':{'window_B':65160,'send_B':65536,'cwnd_MSS':10,
                          'memory_gate_only':True,'interleaved_acks':False},
            'predictions':list(predict(baseline['tcp_truesize'],target['tcp_truesize'])),
            'storage_input_sha256':storage_hash,
            'guest_storage':list(reduce_scan(json.loads(checked(evidence/'storage.json',storage_hash))))}
    print(json.dumps(record,indent=2,sort_keys=True))
