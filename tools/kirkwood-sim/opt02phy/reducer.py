"""Public HTTP controls for OPT-02-PHY. Never launch processes or use a network."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
RUNS = {item.split(':')[0]:item.split(':')[1:] for item in
        (HERE/'schedule').read_text().split()}
M = 1 << 20
KERNELS = {
    'native':'c646275046a2d25ce0dc8ced7fd4b296bf4aec557ccf00db4633c2ddf12ff67e',
    'p64':'2ad5ed01700daf8742c452cf508d930ad27f27bdd394fddb3a2b0aaf1e292ad6',
    'd16':'b7a4069fda2257623e4f05b489c4d8b863f2f068f79072c48935c15487490da6',
    'dp64':'e34a42db97aac172df4e198bd6ea165128b9d6166030ee2b42897c58605ec07b'
}
EXPECTED = dict(stream=(0,264*M,M), cold=(63*M+3843,8*M+253,M),
                hot=(63*M+3843,8*M+253,M), paced=(70*M+253,8*M,65536),
                one=(96*M,32*M,M),two=(112*M+253,32*M,131072),
                abort=(0,65536,65536),tail=(264*M-3843,3843,3843))


def need(condition, reason):
    if not condition:
        raise ValueError(reason)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def extract(folder):
    pins = json.loads((folder/'end.json').read_bytes())
    need(pins == {n:sha(folder/n) for n in ('console','start.json')}, 'hash')
    boot = json.loads((folder/'start.json').read_bytes())
    text = (folder/'console').read_text().replace('\r','')
    need('FINISH rc=0' in text and 'VERIFIED LDMIA-U services raid1 2 1.0' in text,'teardown')
    need('RA-INITIAL 128' in text and 'RA-RESTORED 128' in text,'readahead')
    raw = []
    for line in text.splitlines():
        if line.startswith(('PROFILE ','MODE ','GET ','CPU cpu ','MD ','B ','C ',
                            'MEM MemAvailable: ','GAPS ','sendfile ','class ',
                            'Tcp: ','MEDIA ','END-GET','END-MODE','END-PROFILE')):
            need(re.fullmatch(r'[A-Za-z0-9 :=_-]+',line),'unexpected character')
            raw.append(line.split())
        elif line.endswith('sym53c8xx'):
            raw.append(['irq'+line.split()[0].rstrip(':'),line.split()[1]])
    return dict(pins=pins, kit=boot['kit'], boot=boot['boot'], rows=raw,
                fast='ORACLE-OK' in text)


def sections(rows, begin, end):
    section = None
    for row in rows:
        if row[0]==begin:
            need(section is None,'nested '+begin)
            section = []
        if section is not None:
            section.append(row)
        if row[0]==end:
            need(section is not None,'unexpected '+end)
            yield section
            section = None
    need(section is None,'truncated '+begin)


def fields(rows, key, skip=1):
    return [v[skip:] for v in rows if v[0]==key]


def subtract(first,last):
    return [int(b)-int(a) for a,b in zip(first,last,strict=True)]


def get(rows):
    _,name,offset,size,hdr,ns,check = rows[0]
    offset,size,hdr,ns,check = map(int,(offset,size,hdr,ns,check))
    gaps = sorted(map(int,fields(rows,'GAPS')[0]))
    start, wanted, step = EXPECTED[name]
    need((offset,size)==(start,wanted) and 0<hdr<4096,'geometry')
    need(len(gaps)==math.ceil(size/step) and sum(gaps)==ns and min(gaps)>0 and
         0<=check<=ns,'timestamps')
    t = subtract(*fields(rows,'CPU',2))
    busy = sum(t[:8])-sum(t[3:5])
    disks = [subtract(*fields(rows,k))[:3] for k in ('MD','B','C')]
    need(all(min(v)>=0 for v in disks) and busy>=0,'counters')
    return dict(name=name,offset_B=offset,bytes=size,header_B=hdr,elapsed_ns=ns,
                verify_ns=check,MiB_s=round(size*1e9/ns/M,4),
                cpu_ticks=busy,system_ticks=t[2],softirq_ticks=t[6],
                cpu_ms_MiB=round(busy*10*M/size,4),
                md=disks[0],members=disks[1:],
                member_reads=sum(x[0] for x in disks[1:]),
                member_sectors=sum(x[2] for x in disks[1:]),
                available_KiB=[int(z[0]) for z in fields(rows,'MEM',2)],
                n=len(gaps),gap_ms=[gaps[math.ceil(q*len(gaps)/100)-1]/1e6
                                     for q in (50,95,99,100)])


def mode(rows, diag):
    name = rows[0][1]
    obs = [get(g) for g in sections(rows,'GET','END-GET')]
    need([o['name'] for o in obs]==(['one','two'] if name=='pair' else [name]),'client')
    heads,a,cols,z = fields(rows,'Tcp:')
    need(cols==heads,'TCP counters')
    tcp = dict(zip(heads,subtract(a,z),strict=True))
    out = dict(mode=name,clients=obs,irq67=subtract(*fields(rows,'irq67'))[0],
               irq66=subtract(*fields(rows,'irq66'))[0],
               tcp={k:tcp[k] for k in ('InSegs','OutSegs','RetransSegs','OutRsts')})
    need(bool(fields(rows,'sendfile'))==diag,'counter build')
    if diag:
        events = subtract(*fields(rows,'sendfile'))
        d = dict(zip(fields(rows,'class')[0],[x%2**32 for x in events],strict=True))
        need(d['socket_B']<=d['read_B'],'impossible send')
        if name=='stream':
            need(d['socket_B']==264*M and d['direct']>0,'stream bypassed sendfile')
        out['diag'] = d
    return out


def media(rows):
    all_events = {}
    for entry in fields(rows,'MEDIA'):
        if entry[0]=='READY':
            continue
        ev = dict((k,int(v)) for k,v in (s.split('=') for s in entry[1:]))
        calls = all_events.setdefault(ev.pop('id'),{})
        calls.setdefault(entry[0],[]).append(ev)
    need(sorted(all_events)==list(range(1,9)),'media connections')
    for num,x in all_events.items():
        req, = x['GET']
        end, = x['DONE']
        need(req['status']==(200 if num in (1,7) else 206),'status')
        need(x['SF'][0]['ask']==req['size'],'initial request')
        if num!=7:
            need(end['complete'] and end['sent']==req['size'],'incomplete')
    return all_events


def decode(name,data):
    kernel,order = RUNS[name]
    need(data['boot']['kernel']==KERNELS[kernel], 'kernel')
    for line in (HERE/'pins.txt').read_text().splitlines():
        pin,key = line.split()
        need(data['kit'][key]==pin,'server')
    diag = kernel.startswith('d')
    need(data['fast'] != diag,'oracle')
    modes = []
    for profile in sections(data['rows'],'PROFILE','END-PROFILE'):
        _,app,ra = profile[0]
        m = [mode(v,diag) for v in sections(profile,'MODE','END-MODE')]
        need([v['mode'] for v in m]==['stream','cold','hot','paced','pair','abort','tail'],'matrix')
        r = dict(app=app,ra_KiB=int(ra),pipe_KiB=256 if 'p' in kernel else 64,
                 cases=m)
        if app=='media':
            r['events'] = media(profile)
        modes.append(r)
    layout = [(ra,app) for ra in (128,256) for app in ('dist','media','ref','alt')]
    need([(m['ra_KiB'],m['app']) for m in modes]==(layout if order=='ac' else layout[::-1]), 'order')
    return modes


def render(x):
    return json.dumps(x,sort_keys=True,separators=(',',':'))+'\n'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--extract',type=Path)
    parser.add_argument('--out',type=Path)
    args = parser.parse_args()
    if args.extract:
        need(args.out and not args.out.exists(),'fresh destination')
        raw = {n:extract(args.extract/n) for n in RUNS}
        args.out.mkdir(parents=True)
        (args.out/'http.json').write_text(render(raw))
    else:
        folder = HERE.parents[2]/'wiki/docs/testing/evidence/opt02phy/v1'
        raw = json.loads((folder/'http.json').read_bytes())
    need(set(raw)==set(RUNS),'runs')
    results = {n:decode(n,v) for n,v in raw.items()}
    if args.extract:
        (args.out/'http-results.json').write_text(render(results))
    else:
        need(render(results)==(folder/'http-results.json').read_text(),'results')
        print(len(results),'ARM926 boots,',sum(len(r) for r in results.values()),'profiles')

if __name__=='__main__':
    main()
