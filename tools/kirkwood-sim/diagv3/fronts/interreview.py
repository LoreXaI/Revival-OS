"""Replay actual MD decisions and SCSI dispatches for identical demand."""
from pathlib import Path
import json
import sys
import review as v
from review import check, locate
import interguest

NAMES=['whole','linear','interleaved','interleaved_plug','linear_plug']

def percentiles(xs):
    a=sorted(xs)
    return [a[(len(a)*p+99)//100-1] for p in (50,95,99,100)]

def growth(run,ext,span=256):
    grants,start=run['growth']
    first=(start+32)*8
    groups=[]
    for i in range(grants):
        lo=first+8*span*i
        window={}
        for kind,name in [(1,'md'),(4,'scsi')]:
            events=[]
            for e in run['events']:
                if e[1]!=kind:
                    continue
                pos,_=locate(ext,e[2],e[3])
                if pos is None or not lo<=pos<lo+8*span:
                    continue
                events.append([(pos-lo)//8,e[3]//8,e[4]])
            check(sum(r[1] for r in events)==span,'grant length')
            window[name]=events
        groups.append(window)
    return groups

def evaluate(data,label):
    ext=data['ext']
    cut=label=='cut'
    arms=interguest.CUT if cut else interguest.MATRIX
    size=33280 if cut else 65536
    check([r['id'] for r in data['runs']]==list(range(len(arms)))[::-1 if label in ('reverse','frag') else 1],'arm order')
    result=[]
    for r in data['runs']:
        check((r['md'],r['region'],r['mode'],r['policy'])==arms[r['id']],'config')
        arm=v.reduce_arm(r,ext,size)
        check(arm['clean'] and not arm['outside_sectors'],'initial positions or foreign I/O')
        check(not arm['after_choice_mismatch'],'selector state')
        lat=r['read_us']
        check(len(lat)==size//128 and r['duration_ns']>0 and r['ticks']>0,'duration')
        if r['growth']:
            check(r['growth']==[1 if cut else 16,4128],'grant sequence')
            series=growth(r,ext)
            if r['policy']:
                order=[0,128,64,192] if r['policy'] in (2,3) else [0,64,128,192]
                for w in series:
                    check([x[0] for x in w['md'] if x[0] in order]==order,'MD order')
            arm.update(first_grant=series[0],
                       grants_both=sum(len({e[2] for e in w['md']})==2 for w in series),
                       grants_scsi=sum(len(w['scsi']) for w in series),
                       grants_md=sum(len(w['md']) for w in series))
        delta=size/2048
        arm.update(label=label,policy_name=NAMES[r['policy']],
            MiB_s=round(delta*1e9/r['duration_ns'],3),
            cpu_ms_MiB=round(r['cpu_ns']/1e6/delta,3),
            busy_ms_MiB=round(r['ticks']*10/delta,3),
            pread_us=percentiles(lat),after_16_us=percentiles(lat[256:]),
            md_to_scsi_count_delta=sum(arm['reasons'].values())-sum(x[0] for x in r['counts']))
        result.append(arm)
    return result

def reduce(data):
    rows=[]
    for label in ('direct','reverse','cut','frag'):
        arm=data[label]
        check(arm['pins']['zImage']==data['build']['kernel'],'image')
        if label in ('direct','reverse','cut'):
            check(arm['ext']==data['direct']['ext'],'layout')
        else:
            check(len(arm['ext'])>len(data['direct']['ext']),'fragmentation')
        rows.extend(evaluate(arm,label))
    return dict(rows=rows,fit=False,scope='ARM926 UP, timestamps with instrumentation, CPU includes verifier',
        latency='64 KiB pread only, us p50/p95/p99/max',grant='logical page, pages, member',clock_hz=100)

def main(path,args):
    raw=path/'sequence.json'
    dst=path/'interleaved.json'
    if args:
        check(len(args)==5,'guest logs')
        data=dict(build=json.loads(Path(args[0]).read_text()))
        for name,folder in zip(['direct','reverse','cut','frag'],args[1:]):
            data[name]=v.extract(Path(folder))
        report=reduce(data)
        raw.write_text(json.dumps(data,separators=(',',':'),sort_keys=True)+'\n')
        dst.write_text(v.dump(report))
    else:
        check(v.dump(reduce(json.loads(raw.read_text())))==dst.read_text(),'result')

if __name__=='__main__':
    main(Path(sys.argv[1]),sys.argv[2:])
