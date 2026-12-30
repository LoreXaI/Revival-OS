"""Turn private guest transcripts into a public summary, excluding the stopped lot."""
from pathlib import Path
import json
import hashlib
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from guest.reduce import delta, group, require

INITIAL = '0bbbc2cbdba070ebfd5f8c033876e169e29ebccd3f420f1d4bcd9a2da4487beb'
FINAL = '4b8516a9fd0d488a5e24e904acef08341be01c567954c9db40c8b806c631c104'
ENOSPC = '6f10d56853d6f4e622afdefbec8482937372b46dd6bdb9ae5190df025a0e1e1d'
EIO = '27e920338def43a8fbe54cca0487eb2d3fa29f8129a645d204816a547c0ce5b0'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def verify(run, case, kernel):
    end = read(run/'end.json')
    start = read(run/'start.json')
    manifest = read(run/'manifest.json')
    require(end == {name:sha(run/name) for name in ('console','start.json')}, 'receipt')
    require(start['boot']['kernel'] == kernel and manifest['case'] == case, 'case')
    require(manifest['blobs']['native'] == kernel, 'image')
    require(all(start['kit'][k] == h for k,h in manifest['blobs'].items() if k != 'native'), 'modules')
    require(start['kit']['services.sh'] == sha(run/'services.sh'), 'service')
    for f,h in manifest['inputs'].items():
        require(sha(run.parent/'control-v1.c' if f=='control.c' else HERE/f) == h, f)
    text = (run/'console').read_text()
    lines = [s.strip() for s in text.splitlines() if s.strip()]
    require(not re.search('BUG:|WARNING: CPU:|Kernel panic|Oops:|Call trace:|PROBE-FAIL|bad DSA',text), 'guest')
    for marker in ('NEGATIVE-SHA','NEGATIVE-ABI','IDENTITY LDMIA-U','BLOCK4096 OK',
                   'ADMISSION-NEGATIVE-6','OWNER-DEATH-OK','BASE 32768','VETO-BUSY',
                   'EXT4-REMOUNTED','RAM-CLOSED','REASSEMBLED-RO','FINISH rc=0',
                   'VERIFIED LDMIA-U services raid1 2 1.0'):
        require(lines.count(marker)==1, marker)
    require(lines.count('RETURN 32768') == 2 and lines.count('payload: OK') == 5, 'restored')
    require(text.count('Pass 5: Checking group summary information') == 2, 'fsck')
    require(len(group(lines,'REJECT')) == 6 and 'System halted instead' in text, 'shutdown')
    order = ['0','20','25','25','20','0'] if case == 'pair' else ['25']
    require(group(lines,'ARMED') == ['25','0']+order and group(lines,'DONE') == order, 'arms')
    require(lines.count('DISARMED') == 1+len(order), 'disarms')
    require(text.count('wsize=262144') == len(order), 'N256')
    phases = ['other']+({'eio':['eio'],'enospc':['first']}.get(case,['first','rewrite']))
    require(group(lines,'PART') == phases*len(order), 'parts')
    states = [list(map(int,s.split())) for s in group(lines,'STATS')]
    require(len(states) == len(order)*len(phases)+1 and states[0] == [0]*5, 'counter snapshots')
    lengths = dict(other=262144,first=16777253,rewrite=16777253,eio=4096)
    for part in phases:
        n = lengths[part]
        sent = 262144 if part == 'eio' else n
        count = (1 if part == 'eio' else 2)*len(order)
        if part in ('other', phases[-1]):
            count += len(order)+2
        require(lines.count(f'PROBE send {part} {sent} OK') == len(order), 'sent')
        require(lines.count(f'PROBE verify {part} {n} OK') == count, 'integrity '+part)
    rows = []
    for i,phase in enumerate(phases*len(order)):
        mode = int(order[i//len(phases)])
        stats = delta(states[i+1], states[i])
        if mode != 25 or phase == 'other':
            require(stats == [0]*5, 'outside scope')
        elif phase == 'rewrite':
            require(stats == [4096,0,0,0,0], 'rewrite')
        elif phase == 'eio':
            require(stats == [64,1,0,1,0], 'one EIO')
        else:
            require(stats[0] == 4096 and 0 < stats[1] <= 4096, 'adoption')
            require(stats[2:] == [0,int(case=='enospc'),0], 'error accounting')
        rows.append(dict(mode=mode, phase=phase, counters=stats))
    if case == 'degraded':
        require(lines.index('DEGRADED-AFTER-ARM') < lines.index('PART first') <
                lines.index('MD-RECOVERED') and '[U_]' in text, 'degraded')
    if case == 'enospc':
        require(text.count('RXTEST zero=1 restored=1 private=1') == 1 and
                text.count('RXTEST retry=1') == 1, 'ENOSPC rollback')
    if case == 'eio':
        require(text.count('RX2TEST EIO after write_end pos=0') == 1 and
                'DIRECT rc=-1 errno=5' in lines, 'EIO delivered')
    return dict(case=case, rows=rows, kernel=kernel, transcript=end,
                manifest_sha256=sha(run/'manifest.json'), verified_bytes={p:lengths[p] for p in phases})


def journal(path):
    start=read(path/'start.json')
    cut, replay=read(path/'end.json'), read(path/'replay/end.json')
    require(start['boot']['kernel'] == FINAL and start['mode'] == 25, 'cut gate')
    require(start['kit']['services.sh'] == sha(path/'services.sh'), 'cut service')
    require(cut['signal'] == 9 and replay['signal'] is None, 'signals')
    require(cut['original_members'] == replay['original_members'], 'untouched originals')
    require(cut['console'] == sha(path/'console') and replay['console'] == sha(path/'replay/console'), 'transcripts')
    for name,h in start['scripts'].items():
        source = {'control.c':path.parent/'control-v1.c','fixture.in':HERE.parent/'guest/fixture.in',
                  'crash.py':HERE/'crash.py'}.get(name,HERE.parent/'ext4'/name)
        require(sha(source)==h, 'source '+name)
    before, after = (path/'console').read_text(), (path/'replay/console').read_text()
    require('ARMED 25' in before and 'CUT-READY prefix=16777253 tail=262161' in before, 'cut')
    require('PROBE prefix 16777253 OK' in before and 'PROBE verify 16777253 OK' in before, 'prefix')
    require(re.search(r'WRITE:\s+65 65 0 ',before) and re.search(r'COMMIT:\s+1 1 0 ',before),'RPC counts')
    matches = re.findall(r'STATS (\d+) (\d+) (\d+) (\d+) (\d+)',before)
    require(len(matches)==1,'one observation')
    counters = list(map(int,matches[0]))
    require(counters[0]==4096 and 0<counters[1]<=4096 and counters[2:]==[0]*3, 'cut adoption')
    require('EXT4-fs (md0): recovery complete' in after and 'FSCK-CLEAN' in after and
            'REPLAY-PASS' in after and 'System halted instead' in after, 'journal')
    lengths = [int(x) for x in re.findall(r'PROBE recovered (\d+) OK',after)]
    require(len(lengths)==2 and lengths[0]==lengths[1] and 16777253<=lengths[0]<=17039414,'length')
    require(after.count('payload: OK')==3, 'unrelated payload')
    require(not re.search('BUG:|WARNING: CPU:|Kernel panic|Oops:|Call trace:|PROBE-FAIL|bad DSA',before+after),'crash')
    return dict(kernel=FINAL, cut_console=cut['console'], replay_console=replay['console'],
                start=sha(path/'start.json'), counters=counters, prefix_B=16777253,
                unsynced_B=262161, recovered_B=lengths, signal=9, writes=65, commits=1)


def report(root):
    cases = [('g1','degraded',INITIAL), ('g3','pair',FINAL),
             ('g4','enospc',ENOSPC), ('g5','eio',EIO), ('g6','degraded',FINAL)]
    boots = {label:verify(root/label,case,kernel) for label,case,kernel in cases}
    base = read(root/'g3/start.json')
    controller = read(root/'g3/manifest.json')['inputs']['control.c']
    for label in [*boots,'g8']:
        r=read(root/label/'start.json')
        require(r['case']==['raid1',2,'1.0'] if label!='g8' else r['mode']==25,'condition')
        for k,v in base['kit'].items():
            if k.endswith('.ko') or k=='control':
                require(v==r['kit'][k], 'module or controller changed')
        for k,v in base['boot'].items():
            if k!='kernel':
                require(v==r['boot'][k], 'boot changed')
    require(not (root/'g2/end.json').exists() and not (root/'g7/console').exists(), 'exclusions')
    twins = (root/'twins-final.log').read_text()
    for ident in (sha(HERE/'eio.patch'),ENOSPC,EIO,'89f10ebc60e3b46bf7f9f5c5df56f8aafa4bcb5b6d81d893defcd0e5cd03bb7c'):
        require(ident in twins, 'fault source or image')
    require(twins.count('src/fs/ext4/inode.c: OK')==4 and twins.count('src/mm/filemap.c: OK')==4, 'restored source')
    return dict(scope='ARM926 VersatilePB 256 MiB, loopback TCP NFSv3 N256 2 threads, ext4 ordered delalloc 4096 B, MD RAID1 1.0 LDMIA-U',
                boot=base['boot'], controller_sha256=controller,
                modules={k:v for k,v in base['kit'].items() if k.endswith('.ko') and k!='bad.ko'},
                fields=['eligible_pages','adopted_pages','cache','error','noslot'],
                cases=boots, g8=journal(root/'g8'),
                excluded=dict(g2=dict(reason='STOP before drain',console=sha(root/'g2/console')),
                              g7='Python import before launch'),
                patches=dict(enospc='89f10ebc60e3b46bf7f9f5c5df56f8aafa4bcb5b6d81d893defcd0e5cd03bb7c',
                             eio=sha(HERE/'eio.patch')), twin_log=sha(root/'twins-final.log'))


if __name__ == '__main__':
    print(json.dumps(report(Path(sys.argv[1])), indent=2, sort_keys=True))
