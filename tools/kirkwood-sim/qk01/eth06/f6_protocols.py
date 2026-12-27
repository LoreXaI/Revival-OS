# SPDX-License-Identifier: GPL-3.0-or-later
"""ETH-06. Join existing application evidence and matched network controls."""
import csv
from hashlib import sha256
from itertools import product
import json
import sys

from . import f6_napi, f6_paths
from .f5_84 import services
from .f5_84.freeze import pack
from .f6_service import ROOT
from .sustained import MIB, NS, measure, require, review83

OUT = ROOT/'paths-88-v1'
PINS = {
    'balance84-v1/obiettivi.csv': '890209463bba50b569cae526071c716f921369a142b27f2349cd352e0a370202',
    'operational-v1/http.json': 'e82c14e54c15c0eab671e5a56f5703948fe94aa6ee61a05105cc5b6a2e2b7508',
    'operational-v1/https.json': '9cd383b17baecd699e445031166bb0dc742f8a35ec3713bc89be96493f27aa38',
    'turn83-v1/dual.json': 'bb7037f9b597ad09cac4d0e6b7abfc1883a28f02b980494ed5391f2519d5b17a',
    'turn83-v1/sign.json': 'b61ac4dac368563eccd0b8db39327fe261cfdf4f656574e3ca82bbb29750f673',
    'turn83-v1/protocol.json': 'b02e7f60358a51091c91921d9a9ef6545b886f62fc600b7f16c542a95d12e396',
    'turn83-v1/decode.json': '27adb1c363e73f2b81fddd7bf0b58a60f8c1eef67064425e17955f26de117342',
    'turn83-v1/rtorrent.json': '39ec6662f6295226b654fad2d6ef02bd6d0af02d4520a658fa8be76cca595614',
    'turn83-v1/amule.json': '3a31449d8c019c42f124e5d7295f12695844b124bc456e0c8c84ecd45e423c8c',
    'mixed84-v1/mixed.json': '6ca63bad6e633b9505535f49888e79b75a6e7c6f5e11e5e294dd875aa215e0be',
    'f6-86-v1/napi.json': 'e204d3bc84c3f65cf7cc29d6297c3d8c1cadcae5a8ec6ca2ab49e6991122d1b9',
    's1-87-v1/layouts.json': '1be8de714c88462aeda5298e789718ca9d25201abb8286bf6172533f61a01e4c',
    'paths-88-v1/paths.json': 'a6b5860d13668d0b38983d959ac6648e651e2dbefaa40e348f71a8a867d6d94b',
}

# Directions at the NAS, payload only. No PUT invented for a static GET.
SERVICES = {
    'F3.2a': ('HTTP', 'tx', 'sendfile64', 'guest-file'),
    'F3.2b': ('HTTPS', 'tx', 'preadv+TLS', 'guest-file'),
    'F3.3': ('NFSv3', 'both', 'nfsd splice or iter / stable write', 'kernel-conditional'),
    'F3.4': ('SMB3-S1', 'both', 'protected buffers / S1 read only', 'H3-tx'),
    'F3.5': ('SMB3-clear', 'both', 'signed buffers / unsigned control only', 'isolated-only'),
    'F3.6': ('SFTP', 'both', 'read/write', 'guest-pipes'),
    'F3.7': ('DLNA', 'tx', 'sendfile64 Range', 'historical-guest'),
    'F3.8a': ('rTorrent', 'both', 'mmap+socket', 'source'),
    'F3.8b': ('aMule', 'both', 'Asio+socket', 'source'),
}


RX = {
    'F3.3': ('nfsd iter_write + stability', 'kernel-conditional'),
    'F3.4': ('SMB encrypted PUT + storage', 'verify-separately'),
    'F3.5': ('SMB signed PUT + storage', 'isolated-only'),
    'F3.6': ('write', 'guest-pipes'),
    'F3.8a': ('recv + mapped piece + hash', 'source'),
    'F3.8b': ('Asio receive + verification + publish', 'source'),
}


def inputs():
    data = {}
    for name,pin in PINS.items():
        raw = (ROOT/name).read_bytes()
        require(sha256(raw).hexdigest()==pin, 'historical input '+name)
        if name.endswith('.json'):
            data[name[:-5]] = json.loads(raw)
        else:
            ids = [r['id'] for r in csv.DictReader(raw.decode().splitlines())]
            require(len(ids)==len(set(ids))==38 and set(SERVICES)<=set(ids),'rev14')
            data['ids'] = ids
    return data


def plan():
    rows = []
    for key,(service,directions,path,level) in SERVICES.items():
        for side in ('tx','rx') if directions=='both' else ('tx',):
            for medium,port,secondary,pace in product(
                    ('tmpfs','RAID1'),('GE0','GE1'),('none','solo-half','GE0','GE1'),('paced','free')):
                count = 2 if secondary.startswith('GE') else 1
                divisor = 1 if secondary=='none' else 2
                contrast = 'aggregate' if divisor==1 else ('individual' if count==1 else 'concurrent')
                mechanism,scope = (path,level) if side=='tx' else RX[key]
                rows.append(dict(objective=key,service=service,side=side,medium=medium,
                                 primary=port,secondary=secondary if count==2 else None,
                                 contrast=contrast,profile=pace,
                                 streams=count,MiB_per_stream=32//divisor,
                                 MiB_s_per_stream=4//divisor if pace=='paced' else None,
                                 mechanism=mechanism,scope=scope,
                                 status='design-only',eligible_live=False))
    return rows


def check_trace(x):
    require(x['checked_bytes'] and x['size_B']==4*MIB and x['p1_sha256']==f6_paths.P4
            and x['elf_sha256']==f6_paths.PINS and not x['fit_allowed']
            and x['sha256']==sha256(f6_paths.DATA).hexdigest(), 'trace identity')
    expected = dict(http='sendfile64',https='preadv')
    expected.update({'http-writev':'preadv','sftp-get':'read','sftp-put':'write'})
    require(x['cases'].keys()==expected.keys(),'trace set')
    summary = {}
    for key,op in expected.items():
        row = x['cases'][key]
        positive = [b for name,b in row['file_io'] if b>0 and name==op]
        require(sum(positive)==4*MIB and row['syscall']==op and row['positive']==len(positive)
                and sum(max(b,0) for _,b in row['file_io'])==4*MIB,'file I/O')
        require(set(row['unknown_arm'])==({392} if op=='preadv' else set()),'emulation')
        summary[key] = dict(file_calls=len(positive),max_B=max(positive),
                            socket_calls=sum(b>0 for _,b in row['socket_writes_after_open']))
    require(x['cases']['https']['tls']=='TLSv1.3' and
            len(x['dlna_history']['success_B'])==18 and sum(x['dlna_history']['success_B'])==171619,
            'TLS and media')
    def calls(k):
        return summary[k]['file_calls']+summary[k]['socket_calls']
    delta = calls('http-writev')-calls('http')
    require(delta>0,'writev contrast')
    return dict(observed=summary,extra_successes_4MiB=delta,
                one_point_ns_per_extra_call_at_4MiB_s=NS/(100*delta),
                one_point_ns_per_byte_at_4MiB_s=NS/(100*4*MIB))


def historical(d):
    dual = d['turn83-v1/dual']
    review83.dual(dual)
    contrasts = []
    for b in dual:
        for mode in ('free','limited'):
            case = {r['case']:r for r in b['runs'] if r['mode']==mode}
            both = case['mixed']
            ratios = {service:both[field]/case[service][field]
                      for service,field in [('nfs','nfs_read_ns'),('smb','smb_ns')]}
            contrasts.append(dict(smb=b['smb'],nfs=b['nfs'],mode=mode,duration_ratio=ratios,
                overlap_lower_ns=both['overlap_lower_bound_after_first_smb_MiB_ns']))
    decode = d['turn83-v1/decode']
    require([r['phase'] for r in decode]==['alone','rename','copy','return']
            and len({r['decoded_sha256'] for r in decode})==1,'media phases')
    media = []
    for r in decode:
        require(len(r['requests'])==39 and [t['frames'] for t in r['streams']]==[1125,1938],
                'media completeness')
        report = measure([tuple(t) for t in r['requests']],9963103)
        media.append(dict(phase=r['phase'],max_delivery_gap_ns=report['longest_gap_ns'],
                          ffmpeg_gaps_ns=[v['max_gap_ns'] for v in r['streams']]))
    signs = d['turn83-v1/sign']
    review83.sizes(signs['results'],(8,)*4)
    require(signs['release'] and signs['depth']==1,'isolated client')
    rt,ed = d['turn83-v1/rtorrent'],d['turn83-v1/amule']
    require(rt['payload_bytes']==8*MIB and rt['pieces']==256 and ed['sha256_verified'],'peers')
    for k in ('http','https'):
        require(d['operational-v1/'+k]['payload_B']==32*MIB,'guest GET')
    sftp = [r for r in d['turn83-v1/protocol']['records'] if r['protocol']=='sftp']
    require(sorted(r['method'] for r in sftp)==['GET','GET','PUT','PUT']
            and all(r['bytes']==4*MIB for r in sftp),'guest SSH')
    mix = d['mixed84-v1/mixed']
    mixed,_ = services._mixed(mix, {'cases':[]})
    s1 = [r for r in d['s1-87-v1/layouts']['cases'] if r['size_MiB']==49 and
          r['read_KiB']==1024 and (r['mode'],r['batch_B']) in
          {('direct',122880),('iov',122880),('iov',135168)}]
    require(len(s1)==3 and len({r['af_alg_input_B'] for r in s1})==1,'S1 kernel copies')
    return dict(guest_dual=contrasts,guest_media=media,physical_84c_pc_span_ns=mixed['https_envelope_pc_ns'],
                s1_49_MiB=[{k:r[k] for k in ('mode','batch_B','calls','gather_B','af_alg_input_B')}
                           for r in s1],sftp_guest_transfers=len(sftp),rtorrent_pieces=rt['pieces'],
                amule_duration_ns=ed['duration_ns'],per_pdu_security_observed=None)


def simulation(previous):
    # Same driver, dose, geometry as F6-86. Only add bounded non-preemptible work.
    require(previous['fit_allowed'] is False and previous['dose_B']==MIB//2,'development')
    rows = []
    for direction,layout,rate in product(('tx','rx'),('single','pair','dual'),(4,64)):
        arg = dict(direction=direction,layout=layout,rate=rate)
        base, = [r['results']['H3'] for r in previous['cases'] if r['case']==arg]
        for hold in (0,250000,1000000):
            r = f6_napi.trial(**arg,masked_ns=hold)
            if not hold:
                require(r==base,'baseline drift')
            # Accounting with drain included. Negative margin is reported, not clamped.
            slack = r['horizon_ns']-r['cpu_busy_ns']
            rows.append(dict(**arg,hold_ns=hold,slack_ns=slack,network_ns=r['network_ns'],
                        budget_ms_per_MiB=slack*2/1e6,drain_ns=r['drain_ns'],valid=r['valid'],
                        irq=sum(p['irq'] for p in r['ports']),polls=sum(p['polls'] for p in r['ports']),
                        drops=sum(p['drops'] for p in r['ports']),
                        worst_p95_ns=max(p['latency_p95_ns'] for p in r['ports'])))
    return rows


def design_csv():
    import io
    buf = io.StringIO()
    cases = plan()
    w = csv.DictWriter(buf,fieldnames=list(cases[0]),lineterminator='\n')
    w.writeheader()
    w.writerows(cases)
    return buf.getvalue().encode()


def replay():
    data = inputs()
    return dict(schema='eth06-apps-v1',fit_allowed=False,promotion=False,
                sources=PINS,objectives=data['ids'],arm=check_trace(data['paths-88-v1/paths']),
                evidence=historical(data),network=simulation(data['f6-86-v1/napi']),
                scope=['Cases are matched designs, not measurements or authorization.',
                       'H3 simulated 512 KiB at 4/64 MiB/s, 64 KiB writes. No fit or free-rate proxy.',
                       'Core slack is an accounting ceiling, not runnable time or a disk prediction.',
                       'One initial hold per run. Per-port p95 maximum, not pooled p95.',
                       'No repetition of 85. No timing transfer from QEMU.'])


if __name__ == '__main__':
    require(sys.argv[1:] in ([],['--create']),'arguments')
    for name,raw in [('study.json',pack(replay())),('matrix.csv',design_csv())]:
        p = OUT/name
        if sys.argv[1:]:
            with p.open('xb') as f:
                f.write(raw)
        else:
            require(p.read_bytes()==raw,'replay '+name)
        print(name,sha256(raw).hexdigest())
