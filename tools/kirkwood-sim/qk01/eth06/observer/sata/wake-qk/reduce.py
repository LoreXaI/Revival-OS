#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Summarise exclusively synthetic QK-01 events without machine identifiers."""
from pathlib import Path
import hashlib,json,sys
def sha(data):
    return hashlib.sha256(data).hexdigest()

def observation(chunk):
    lines=[x for x in chunk.strip().splitlines() if x.strip()]
    _,case,stamp,*fan=lines.pop(0).split()
    t=int(stamp)
    calls=[x.split()[1:] for x in lines if x.startswith('CALL ')]
    rows=[x[4:] for x in lines if x.startswith('ROW ')]
    other=[x.split() for x in lines if not x.startswith(('CALL ','ROW '))]
    assert len(rows)==4 and len(other)==8
    health,status,history=map(json.loads,rows[:3])
    gate=rows[3].split()
    rec=history['receipts'][-1]
    assert int(other[0][0])==int(other[3][0])==t==health['uptime_seconds']
    assert history['evaluated_id']==rec['id']==status['evaluated_generation']>0
    assert status['sample_uptime']==t==rec['evaluated']==rec['input_uptime']
    assert rec['current'] and not rec['expired'] and rec['policy_match']
    assert rec['disks']==2 and rec['capacity_rc']==0
    assert health['timer_policy']=='60' and health['raid']['state']=='healthy'
    assert status['mode']==rec['mode']=='normal'
    assert gate==['v1',stamp,'0','0','0','0','0']
    members=[]
    for i,disk in enumerate(health['disks']):
        name=('sdx','sdy')[i]
        inp=other[1+i]
        heat=other[4+i]
        power=other[6+i]
        assert len(power)==15 and len(inp)==9 and len(heat)==7
        assert disk['name']==name==inp[1]==heat[1]
        assert disk['power_state']==power[2]==inp[2]==heat[3]
        assert disk['timer_state']=='applied'
        e=disk['energy']
        assert e['mode']=='ata-native'
        assert e['smart_acquisitions']==int(power[9])
        assert e['observed_wakes']==int(power[11])
        assert e['power_probes']==int(power[13])
        assert e['smart_attempts']==int(power[14])
        assert e['last_activity_uptime_seconds']==json.loads(power[7])
        assert e['last_wake_cause']==(None if power[12]=='null' else power[12])
        if inp[2]!='spinning':
            assert inp[3:5]==['-','-']
        assert inp[5:7]==['passed','good']
        member=dict(power=inp[2],reads=int(power[1].split(':')[0]),wakes=int(power[11]),
            cause=e['last_wake_cause'],activity=e['last_activity_uptime_seconds'],
            acquired=e['smart_acquisitions'],attempts=e['smart_attempts'],refresh=e['smart_refresh'],
            smart=next((True for d,p,n in calls if d==name and n=='7'),False),
            attr=None if inp[3]=='-' else int(inp[3]),temperature=None if inp[4]=='-' else int(inp[4]),
            thermal_at=heat[5],thermal_C=heat[4],probes=e['power_probes'])
        actual=[p for d,mode,p in calls if d==name]
        assert actual==(["1","7"] if member["smart"] else ["1"])
        assert all(mode==inp[2] for d,mode,p in calls if d==name)
        assert member["attempts"]==member["acquired"]
        if member["smart"]:assert member["attr"]==t
        if inp[2]=="spinning":
            assert member["temperature"]==31 and member["attr"]==int(heat[5])
        members.append(member)
    assert len(members)==2 and len(calls)==2+sum(r["smart"] for r in members)
    return case,stamp,dict(fan=fan,roles=members,evaluated=True)

def reduce(folder):
    data=Path(folder,'events').read_bytes()
    chunks=data.decode().split('END\n')
    assert not chunks.pop()
    result={}
    for chunk in chunks:
        case,t,row=observation(chunk)
        assert t not in result.setdefault(case,{})
        result[case][t]=row
    return dict(source_sha256=sha(data),fit_allowed=False,scenarios=result,count=len(chunks))

if __name__=='__main__':
    if not __debug__:raise SystemExit('assertions required')
    print(json.dumps(reduce(sys.argv[1]),sort_keys=True,indent=2))
