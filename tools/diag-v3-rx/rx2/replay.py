"""Private RX2 follow-up transcripts. Validate input, order and state transitions."""
from pathlib import Path
import json
import sys
import hashlib

from pressure import KERNEL, CONTROL, VM, rows, require, group, delta
from reduce import reduce_run


def sha(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()


def read(f):
    return json.loads(f.read_bytes())


def transcript(d):
    seal = read(d/'end.json')
    require(seal=={k:sha(d/k) for k in ('console','start.json')}, 'seal')
    meta = read(d/'start.json')
    require(meta['boot']['kernel']==KERNEL and meta['kit']['control']==CONTROL and
            meta['case']==['raid1',2,'1.0'], 'identity')
    return meta['kit'],seal


def ext(path, tight):
    kit, seal = transcript(path)
    manifest = read(path/'manifest.json')
    require(kit['services.sh']==sha(path/'services.sh'), 'service')
    require(all(kit[key]==v for key,v in manifest['blobs'].items() if key.endswith('.ko')),
            'modules')
    require(manifest['blobs']['native']==KERNEL, 'guest')
    text = (path/'console').read_text()
    lines = [s.strip() for s in text.splitlines() if s.strip()]
    require(not any(x in text for x in ('Oops:', 'Kernel panic', 'WARNING: CPU:', 'BUG:',
                                       'Out of memory:','PROBE-FAIL')), 'guest')
    for s in ('OWNER-DEATH-OK','ADMISSION-NEGATIVE-6','FINISH rc=0','RAM-CLOSED',
              'REASSEMBLED-RO','EXT4-REMOUNTED','VERIFIED LDMIA-U services raid1 2 1.0'):
        require(lines.count(s)==1,s)
    order = ['25'] if tight else ['0','20','25','25','20','0']
    n = 16 if tight else 12
    require(group(lines,'ARMED')==['25','0']+order and group(lines,'DONE')==order and
            lines.count('DISARMED')==1+len(order), 'owner')
    require(text.count('wsize=262144')==len(order) and
            text.count('Pass 5: Checking group summary information')==2,'N256 fsck')
    for phase in ('other','rewrite'):
        size = 262144 if phase=='other' else 16777253
        require(lines.count(f'PROBE verify {phase} {size} OK')==len(order)*3+2, phase)
    require(lines.count('PROBE verify first 16777253 OK')==len(order)*2, 'first')
    states = rows(lines,'STATS')
    require(len(states)==1+4*len(order) and states[0]==[0]*5, 'counts')
    left = lines.index('STATS 0 0 0 0 0')+1
    passes = []
    for j,mode in enumerate(order):
        right = lines.index('DONE '+mode,left)
        part = lines[left:right]
        left = right+1
        require(group(part,'PART')==['other','first','rewrite'] and
                part.index('PART other')<part.index('OVERLAP-EXT-OK')<part.index('PART first'),
                'overlap')
        rounds = rows(part,'ROUND')
        require([i for i,_ in rounds]==list(range(1,n+1)), 'sequence')
        (init,held,after), = rows(part,'RESERVE')
        (release,), = rows(part,'RELEASE')
        require(held==(init-(12288 if tight else 28672))*1024 and release>held//1024, 'release')
        vm = {}
        for key in VM:
            (a,), (b,) = rows(part,key)
            require(b>=a, key)
            vm[key] = b-a
        require(vm['oom_kill']==0, 'oom')
        samples = states[j*4:j*4+5]
        require(rows(part,'STATS')==samples[1:], 'intervals')
        other,over,first,rewrite = [delta(b,a) for a,b in zip(samples,samples[1:])]
        require(other==[0]*5,'other')
        if mode=='25':
            require(over[0]==1536*n and 0<over[1]<=1024*n and over[2:]==[0]*3,'over')
            require(first[0]==4096 and 0<first[1]<=4096 and first[2:]==[0]*3,'first')
            require(rewrite==[4096,0,0,0,0], 'rewrite')
        else:
            require(over==first==rewrite==[0]*5, 'control')
        passes.append(dict(mode=int(mode),rounds=n,held_B=held,available_KiB=[
            init, after,min(v for _,v in rounds),release],vm_delta=vm,
            overlap=over,first=first,rewrite=rewrite))
    return dict(manifest=sha(path/'manifest.json'),seal=seal,probe=kit['probe'],passes=passes)


def main(root):
    p = root/'ext42'
    invalid = (p/'load1/console').read_text()
    require('Device or resource busy' in invalid and 'FINISH rc=1' in invalid, 'excluded')
    report = dict(kernel=KERNEL, control=CONTROL, guest='ARM926 loopback N256 256 MiB',
                  excluded=dict(load1=sha(p/'load1/console'),reason='NFSD busy before load'),
                  stats=['offered','adopted','cache','errors','noslot'],
                  available=['before','after_reserve','min_end_round','after_release'],
                  ext4={k:ext(p/k,k=='load3') for k in ('load2','load3')}, tmpfs={})
    for key,order in dict(pair='0 20 23 23 20 0',short='20 23',mixed='23',
                          errors='23',drain='23 0').items():
        transcript(root/'v2'/key/'run')
        report['tmpfs'][key] = reduce_run(root/'v2',key,order.split())
    return report


if __name__ == '__main__':
    print(json.dumps(main(Path(sys.argv[1])),indent=2,sort_keys=True))
