"""Public replay from the archived counters. No device or guest access."""
from pathlib import Path
import hashlib
import json
import re
import sys

HERE = Path(__file__).resolve().parent
KERNEL = 'e67262690f8a45eb222f84c2600a158170cb49f14ee7afc6d79a71a1da324b2d'
PREFIX = 16*1024**2+37
PREFIX_SHA = '73f1fffb063e4a2213832bc3540eeb2916560287c1e1a32839863a7474905d5c'
STALE = ['Free blocks count wrong', 'Free inodes count wrong']


def check(ok,reason):
    if not ok:
        raise ValueError(reason)


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def read(path):
    return json.loads(path.read_text())


def record(root):
    start=read(root/'start.json')
    end=read(root/'end.json')
    replay=read(root/'replay/end.json')
    source=(root/'console').read_text()
    after=(root/'replay/console').read_text()
    for path, digest in start['scripts'].items():
        check(sha(HERE/path)==digest,path)
    check(start['kit']['services.sh']==sha(root/'services.sh'),'services')
    check(end['signal']==9 and end['console']==sha(root/'console') and
          replay['console']==sha(root/'replay/console') and
          replay['original_members']==end['original_members'],'input or signal')
    check('BLOCK4096 OK' in source and 'data=ordered' in source and
          'wsize=262144' in source and 'proto=tcp' in source and
          'vers=3' in source and 'CUT-BASE 1000 1000 600 0' in source,'start')
    for phrase in [f'PROBE prefix {PREFIX} OK',f'PROBE verify {PREFIX} OK',
                   f'CUT-READY prefix={PREFIX} tail=262161']:
        check(source.count(phrase)==1,phrase)
    check('FINISH' not in source and 'System halted' not in source,'expected cut')
    for phrase in ['EXT4-fs (md0): recovery complete','[2/2] [UU]',
                   'Pass 5: Checking group summary information',
                   'FSCK-CLEAN','REPLAY-PASS','System halted instead']:
        check(phrase in after,phrase)
    check('Fix?' not in after and after.split('EXT4-fs (md0): recovery complete')[-1].count('payload: OK')==2,'guest check')
    check(not re.search('BUG:|WARNING: CPU:|Kernel panic|Oops:|Call trace:|PROBE-FAIL',source+after),'kernel')
    match,=re.findall(r'^STATS (\d+) (\d+) (\d+) (\d+) (\d+)$',source,re.M)
    counters=dict(zip(('eligible','adopted','cache','error','noslot'),map(int,match)))
    nfs={}
    for verb in ['WRITE','COMMIT']:
        row,=re.findall(r'^[ \t]*'+verb+r': ([0-9 ]+)$',source,re.M)
        nfs[verb]=list(map(int,row.split()[:3]))
    kit=start['kit']
    manifest=read(root/'audit/manifest.json')
    for name,pin in manifest.items():
        check(sha(root/'audit'/name)==pin,'audit '+name)
    members=read(root/'audit/members.json')
    for i,member in members.items():
        check(member['journal_only']['member_sha256']==end['original_members'][int(i)],'member')
        for phase,label in [('crash','journal_only'),('reboot','kernel')]:
            fsck=(root/f'audit/{i}-{phase}-check.log').read_text()
            check([x for x in STALE if x in fsck]==member[label]['fsck_discrepancies'],'check log')
    profile,total=map(int,re.findall(r'^ARM 2 (\d) (\d+)$',source,re.M)[0])
    check(start['mode']==20+profile and total==256,'profile')
    return dict(profile=start['mode'],counters=counters,write_commit_calls_transmissions_timeouts=nfs,
                boot=start['boot'],kit={k:v for k,v in kit.items() if k.endswith('.ko') and k!='bad.ko'
                                        or k in ('guest.sh','probe','payload','replay.sh','services.sh')},
                guest_recovered_bytes=list(map(int,re.findall(r'^PROBE recovered (\d+) OK$',after,re.M))),
                guest_resync_seen='resync =' in after,cut_signal=end['signal'],
                member_views=members,
                receipts={name:sha(root/name) for name in ('start.json','end.json','console','replay/console',
                   'replay/end.json','audit/manifest.json','images.tar.zst')})


def verify(data):
    check(data['confirmed_prefix_bytes']==PREFIX and data['unconfirmed_tail_bytes']==262161,'sizes')
    for name,pin in data['scripts'].items():
        check(sha(HERE/name)==pin,name)
    check([x['profile'] for x in data['runs']]==[25,20],'order')
    for run in data['runs']:
        check(run['boot']['kernel']==KERNEL and run['cut_signal']==9,'kernel or stop')
        check(run['write_commit_calls_transmissions_timeouts']=={'WRITE':[65,65,0],'COMMIT':[1,1,0]},'RPC')
        c=run['counters']
        check(c['noslot']==c['error']==0 and (0<c['adopted']<=c['eligible']==4096 if run['profile']==25
                                              else not any(c.values())),'donation')
        check(run['guest_recovered_bytes']==[PREFIX,PREFIX],'kernel replay')
        views=run['member_views']
        check(set(views)=={'0','1'},'pair')
        for name in ('before','journal_only','kernel'):
            check(views['0'][name]['image_sha256']==views['1'][name]['image_sha256'],'unequal RAID data')
        for v in views.values():
            before=v['before']
            check(before['needs_recovery'] and before['journal_start']>0 and before['size']==0,'journal')
            for name in ['journal_only','kernel']:
                obs=v[name]
                check(obs['fsck_rc']==0 and obs['fsck_discrepancies']==(STALE if name=='journal_only' else []),
                      'counter status')
                check(obs['size']==PREFIX and obs['data_sha256']==obs['prefix_sha256']==PREFIX_SHA and
                      not obs['needs_recovery'] and obs['journal_start']==0 and obs['payload_match'],'contents')
    return data


def reduce(root):
    return verify(dict(scope='QEMU ARM926 256 MiB, Linux 6.12.119-opt01, loopback only, RAID1 1.0, ext4 ordered 4096 B',
                       fit_allowed=False,physical_power_loss=False,confirmed_prefix_bytes=PREFIX,
                       unconfirmed_tail_bytes=262161,
                       scripts={p:sha(HERE/p) for p in ['run.py','cut.inc','probe.c','recover.sh','audit.py','reduce.py']},
                       runs=[record(root/k) for k in ('g1','c1')]))


if __name__=='__main__':
    if sys.argv[1]=='--verify':
        verify(read(Path(sys.argv[2])))
        print('PASS supervised guest cut, journal and member evidence, 25 and 20')
    else:
        print(json.dumps(reduce(Path(sys.argv[1])),indent=2,sort_keys=True))
