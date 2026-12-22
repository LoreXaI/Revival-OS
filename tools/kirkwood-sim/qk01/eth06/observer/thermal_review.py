# SPDX-License-Identifier: GPL-3.0-or-later
"""QK-01 offline review, fixed SYS-01 checkout. Requires host BusyBox and Git."""
from hashlib import sha256
from pathlib import Path
import json, sys, subprocess


if __name__ == "__main__":
    if not __debug__ or len(sys.argv)!=2:
        raise SystemExit('python3 -B -m eth06.observer.thermal_review SYS01')
    root=Path(sys.argv[1]).resolve()
    sys.path.insert(0,str(root/'tools/sys-01'))
    import thermal_equivalence as te

    ref='5344b79185b401789551d58f9d736167f8036b97'
    tip='f4f1d65c42e7f3d81e6fda787e8acd41bd773411'
    fan='2e84a54a19c7f8151d5ceb4d1f4e59cdde273a80'
    web='1a70772b8034ef3527b9cd42ceed09d818c1f13e'
    def git(*args):
        return subprocess.check_output(['git','-C',root,*args])
    def blob(commit, path):
        return git('show',commit+':'+path)
    def digest(b):
        return sha256(b).hexdigest()
    files={}
    def data(path):
        name='wiki/docs/testing/evidence/sys-01/'+path+'.json'
        raw=blob(tip,name)
        assert raw==(root/name).read_bytes()
        files[path]=digest(raw)
        return json.loads(raw)
    q=data('operational-v1/integrated')
    p=data('operational-v1/parity')
    l=data('operational-v1/lifetimes-report')['cases']
    t=data('thermal-v1/thermal')
    for name in ['revival-supervise','revival-storage-health']:
        raw=blob(ref,'buildroot/full-system/'+name)
        assert digest(raw)==p['/usr/sbin/'+name]['firmware']
        if name=='revival-supervise':
            assert b'/pending' in raw and b'storage-protection drain' in raw
            assert p['/usr/sbin/'+name]['guest']==digest(raw)
            assert raw!=blob(tip,'buildroot/full-system/'+name)
    for key,commit,name in [('fan',fan,'buildroot/thermal-autonomy/stable/fan-sensors.sh'),
                            ('web',web,'buildroot/package/revival-lan-observer/web-access-policy.sh')]:
        before=blob(ref,name)
        after=blob(commit,name)
        assert before==blob(commit+'^',name)==blob(te.BASE,name)
        assert after==blob(tip,name)==(root/name).read_bytes()
        for arm,pins in q['arm_pins'].items():
            assert pins[key]==digest(after if arm in (key,'both') else before)
        files[key+'_diff']=digest(git('diff','--no-ext-diff','--binary',commit+'^',commit))
    for path in ('buildroot/thermal-autonomy/stable/fan-policy.sh',
                 'buildroot/thermal-autonomy/stable/thermal-checkpoint.sh'):
        assert blob(ref,path)==blob(tip,path)==(root/path).read_bytes()

    # Move each single-role disturbance to role 1, then apply it to both members.
    source=te.RUN
    piece=r'0 sdb 20 %s %s %s %s\n1 sdc 21 spinning 24 999 -\n'
    assert source.count(piece)==1 and te.decisions()==t['decisions']
    for replacement in [r'0 sdb 20 spinning 24 999 -\n1 sdc 21 %s %s %s %s\n',
                        r'0 sdb 20 %s %s %s %s\n1 sdc 21 %s %s %s %s\n']:
        te.RUN=source.replace(piece,replacement)
        if replacement.count('%s')==8:
            args='"$power" "$temp" "$attr" "$quiet"'
            assert te.RUN.count(args)==1
            te.RUN=te.RUN.replace(args,args+' '+args)
        assert te.decisions()==t['decisions']
    te.RUN=source

    rows={}
    for name,b in t['boots'].items():
        phase,arm=name.split('-')
        r=q['cases'][name]
        assert b['markers_ns']==r['bounds_ns'] and b['source_sha256']==r['console_trace_sha256']
        assert all(r['pins'][k]==v['guest'] for k,v in p.items())
        lo,hi=b['markers_ns']
        pic=[lo,*b['pic_actions_ns'],hi]
        gaps=[y-x for x,y in zip(pic,pic[1:])]
        assert min(gaps)>0 and max(gaps)==b['max_pic_gap_with_edges_ns']
        assert b['max_completed_pic_process_ns']<6*10**9
        for now,pub,p0,s0,p1,s1 in b['lookups']:
            assert lo<now*10**9<=hi and 0<=now-pub<=75
            for power,stamp in [(p0,s0),(p1,s1)]:
                if phase=='standby':
                    assert (power,stamp)==('standby','null')
                else:
                    assert power=='spinning' and 0<=now-int(stamp)<=300
        c=r['counts']
        assert not c.get('fan_fallback') and len(b['lookups'])==c['fan_ok']
        wc=r['web']['cycles']
        assert r['web']['patterns']==[[30,6,1,2,wc] if arm in ('web','both') else [36,8,1,2,wc]]
        keys=('12','22') if arm in ('fan','both') else ('15','31')
        cache,check=[r['thermal_tasks'].get(k,0) for k in keys]
        assert cache+check==b['complete_cycles']==r['pic_cycles']
        busy=sum(v for k,v in c.items() if '_busy_' in k)
        cut=sum(v for k,v in c.items() if k.startswith('incomplete_'))
        ok=c['matching_input_stamp']
        assert busy+cut+ok==c['attempt_thermal']+c['attempt_sample']
        assert l[name]['expired']==l[name]['policy_mismatch']==0
        rows[name]=dict(tasks=r['tasks'],cache=cache,check=check,web=wc,delivered=ok,busy=busy,
            cut=cut,lookups=c['fan_ok'],pic_max_process_ns=b['max_completed_pic_process_ns'],
            max_gap_ns=max(gaps),max_pub_s=r['max_publication_age_s'],max_spin_s=r['max_sample_age_spinning_s'],
            events_receipts_full_trace=l[name]['counts'].get('events.receipt.rc0',0))
    assert len(rows)==12
    diff={}
    for left,right,metric in [('ref','fan','fan'),('web','both','fan'),('ref','web','web'),('fan','both','web')]:
        pairs={}
        for phase in ('near','offset','standby'):
            a,b=[rows[phase+'-'+arm] for arm in (left,right)]
            common=lambda key:min(a[key],b[key])
            work=3*common('cache')+9*common('check') if metric=='fan' else 6*common('web')
            observed=a['tasks']-b['tasks']
            pairs[phase]=dict(common_saved=work,window_delta=observed,residual=observed-work)
        pairs['total']={k:sum(v[k] for v in pairs.values()) for k in pairs['near']}
        diff[left+'-'+right]=pairs
    print(json.dumps(dict(candidate=ref,sys01=tip,fan=fan,web=web,fit_allowed=False,
        input_sha256=files,decisions_per_version=[20,20,20],boots=rows,pairs=diff),sort_keys=True,indent=2))
