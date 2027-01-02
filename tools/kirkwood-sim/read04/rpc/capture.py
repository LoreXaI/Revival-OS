# SPDX-License-Identifier: GPL-3.0-or-later
"""Read archived files only. No imports from the physical controllers."""
import json
import re
from pathlib import Path
from subprocess import check_output

from ..first import M, require, sha
from .guest import RC2

REV = '6b9db256eefe0e75e19de2f74c36213de58c1291'
HERE = Path(__file__).parent
RAM = 'opt-02-phy/v6/'
DISK = 'grow512-191/services-v1/'
LOCAL = 'raid1-read-phy/local-v1/local.json'


def source(name):
    return json.loads(check_output(['git', 'show', REV+':wiki/docs/testing/evidence/'+name], cwd=HERE))


def diff(a, b):
    return [y-x for x,y in zip(a,b,strict=True)]


def numbers(s):
    return list(map(int, s.split()))


def counters(s):
    def get(label):
        return numbers(re.search(label+r'[ \t]*([0-9 \t]+)', s)[1])
    return dict(events=get('events:'), read=get(r'\bREAD:'), io=get('bytes:'), xprt=get(r'xprt:\s*tcp'))


def rpc(a, b):
    ops, tx, timeout, sent, received, queue, response, execute, errors = diff(a['read'], b['read'])
    require(ops == tx and not (timeout or errors), 'READ')
    x = diff(a['xprt'], b['xprt'])
    io = diff(a['io'], b['io'])
    return dict(ops=ops, response_ms=response, execute_ms=execute, queue_ms=queue,
                sends=x[5], receives=x[6], req_u=x[8], readpages=diff(a['events'], b['events'])[9],
                normal_B=io[0], server_B=io[4], pages=io[6], max_slots=[a['xprt'][10],b['xprt'][10]])


def guest(folder):
    result = {}
    for kind, count in [('cross',22), ('depth',20), ('long',5), ('volume',28)]:
        path = folder/kind/'run'
        start = json.loads((path/'start.json').read_bytes())
        boot = start['boot']
        require(boot['root_md']==RC2 and boot['kernel']=='0d64f053b60d4ec41c6fe751160059cdb4d45d4c94583e50d93570242f4dd5c8', 'guest identity')
        raw = (path/'console').read_bytes()
        end = json.loads((path/'end.json').read_bytes())
        require(end['console']==sha(raw) and end['start.json']==sha((path/'start.json').read_bytes()), kind)
        s = raw.decode().replace('\r','')
        for token in ('rsize=262144','RA-RESTORED 128','VERIFIED LDMIA-U services raid1 2 1.0','FINISH rc=0'):
            require(token in s, token)
        rows = []
        for m in re.finditer(r'^RUN (.+?)\n(.*?)^DONE$', s, re.M | re.S):
            store, op, step, offset = m[1].split()
            x = m[2]
            before, after = re.split(r'^TIME \d+$',x,flags=re.M)
            r = rpc(counters(before), counters(after))
            md = diff(*(numbers(v) for v in re.findall(r'^[ \t]*(\d+(?:[ \t]+\d+){16})[ \t]*$',x,re.M)))
            io = diff(*(numbers(v) for v in re.findall(r'^io ([0-9 ]+)$',x,re.M)))
            require(io == [r['server_B'],0] and r['normal_B']==(264 if kind=='long' else 32)*M, 'payload')
            limit = (re.findall(r'^LIMIT (\d+)',s[:m.start()],re.M) or ['128'])[-1]
            rows.append(dict(store=store, op=op, step_KiB=int(step), offset_MiB=int(offset),
                             limit_KiB=int(limit), time_ns=int(re.search(r'^TIME (\d+)',x,re.M)[1]),
                             md_reads=md[0], md_sectors=md[2], **r))
        require(len(rows)==count, kind)
        result[kind] = dict(rows=rows, boot={k:boot[k] for k in ('cc','dtb','kernel','qemu','root_md')},
                            console=sha(raw), start=end['start.json'],
                            kit={k:start['kit'][k] for k in ('probe','nfs.ko','nfsv3.ko','nfsd.ko','sunrpc.ko')},
                            inputs={k:sha((path.parent/k).read_bytes())
                            for k in ('guest.py','probe.c','services.sh')})
    return result


def frame(buf):
    rows = {line.split()[1]: numbers(' '.join(line.split()[2:]))
            for line in buf.decode().splitlines() if line.startswith(('BLOCK ', 'CPU '))}
    rows['uptime'] = [round(100*float(re.search(rb'FRAME \S+ (\S+)',buf)[1]))]
    return rows


def physical(lab):
    result = {}
    manifest = source(RAM+'manifest.json')['private']['opt02phy-nfs-04']['sha256']
    for i in [2,5]:
        f = f'opt02phy-nfs-04/arm-{i}/client.jsonl'
        raw = (lab/'opt-02-phy/b'/f).read_bytes()
        require(sha(raw)==manifest[f], f)
        records = [json.loads(v) for v in raw.splitlines()]
        snapshots = [next(x for x in records if x['event']==e) for e in ['before','after']]
        require(all(x['geometry']['rsize']==262144 for x in snapshots), 'RAM rsize')
        result[f'ram-{i}'] = dict(client=rpc(*(counters(x['counters']['raw']) for x in snapshots)),
                                  source=sha(raw))

    prev = last = None
    for r in source(DISK+'nfs.json'):
        if not r.get('verified'):
            continue
        path = lab/'grow512-191/b/qual'/r['test']
        def get(f):
            data = (path/f).read_bytes()
            require(sha(data)==r['hashes'][f],f)
            return data
        d = json.loads(get('nfs.json'))
        require(d['transfers'][0]['delivery_ns']==r['delivery_ns'] and
                'rsize=262144' in d['nfs_options'].split(','), 'disk geometry')
        a,b = [counters(d['client_'+s]['counters']['raw']) for s in ('before','after')]
        p,q = [frame(get('nas-'+s+'.stdout')) for s in ('before','post')]
        delta = {k:diff(p[k],q[k]) for k in p}
        require(all(delta[k][:7]==v for k,v in r['members'].items()),'members')
        result[r['test']] = dict(client=rpc(a,b), server=delta, span_ns=d['end_ns']-d['start_ns'],
            prior_tail=None if not prev else rpc(prev,a),
            rd1_between=None if not last else diff(last['rd1'],p['rd1'])[:7])
        prev,last = b,q
    return result


def independent(lab):
    """Subsequent series from B, no changes to thresholds or simulator coefficients."""
    path = lab/'nfs-read-01/b'
    summary = (path/'summary.json').read_bytes()
    sig = sha(summary)
    require(sig=='4176c189aad5429726191d32212b1b45109f29da7598943336cc587b589f3028','NFS-READ-01')
    src = json.loads(summary)
    out = dict(summary=sig, kernel=src['kernel'], limit_KiB=src['read_ahead_kib'],
               rsize_B=src['rsize_B'], rows={})
    for sample in src['samples']:
        key = sample['sample']
        files = {}
        def get(f):
            v = (path/key/f).read_bytes()
            files[f] = sha(v)
            return v
        raw = get('dose.json')
        require(sha(raw)==sample['source_sha256'],key)
        d = json.loads(raw)
        require(d['comparable'] and d['integrity_verified'] and
                d['offset_B']==1024*M and d['dose_B']==264*M and
                d['metrics']==sample['metrics'],key)
        c = rpc(*(counters(d['client_'+s]['counters']['raw']) for s in ('before','after')))
        a,b = [frame(get('nas-'+s+'.stdout')) for s in ('before','post')]
        out['rows'][key] = dict(client=c, hashes=files,
            blocks={k:diff(a[k],b[k]) for k in ('rd0','rd1','md0')},
            span_ns=d['end_ns']-d['start_ns'], delivery_ns=d['delivery_ns'])
    return out
