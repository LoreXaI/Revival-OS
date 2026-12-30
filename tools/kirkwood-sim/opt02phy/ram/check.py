"""Reconcile NFSD lifecycle in the disposable loopback guest."""
import json, hashlib, re, sys
from pathlib import Path
here = Path(__file__).resolve().parent
sample = here/'sample.json'


def require(x):
    if not x:
        raise ValueError('incomplete RAM control')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def extract(root):
    folder = root/'ram2'
    pins = json.loads((folder/'end.json').read_bytes())
    require(pins == {f:sha(folder/f) for f in ('start.json','console')})
    lines = (folder/'console').read_text().splitlines()
    keep = ('tmpfs /tmp/owner/root ', '/tmp/owner/root ', '127.0.0.1:/tmp/owner/root ',
            'BASE ','RAM ', 'PROBE ', 'RETURN ', 'VETO-BUSY', 'VERIFIED-RAM ', 'RAM-CLOSED',
            'VERIFIED LDMIA-U services ', 'FINISH rc=', 'READ:', 'WRITE:', 'COMMIT:', 'CREATE:', 'FSINFO:')
    return dict(pins=pins,excluded={f:sha(root/'ram1'/f) for f in pins},
                input=json.loads((folder/'start.json').read_bytes())['boot'],
                sources={f:sha(here/f) for f in ['probe.c','services.sh','guest.py']},
                events=[s.strip() for s in lines if s.strip().startswith(keep)])


def replay(x):
    require(all(sha(here/k)==v for k,v in x['sources'].items()))
    lines=x['events']
    require(lines[0].startswith('tmpfs /tmp/owner/root tmpfs rw,nosuid,nodev,noexec,'))
    require('size=49152k,nr_inodes=16,mode=550,gid=1000' in lines[0])
    require(lines[1]=='PROBE prepare 33554569 OK')
    require(lines[2].split('(')[1][:-1].split(',')==
            'sync,wdelay,hide,no_subtree_check,fsid=43,mountpoint,anonuid=1000,anongid=1000,sec=sys,rw,secure,root_squash,all_squash'.split(','))
    require(lines[3]=='BASE 32768')
    for size in (64,256,512):
        seq=lines[lines.index('RAM '+str(size))+1:lines.index('VERIFIED-RAM '+str(size))]
        require('vers=3,rsize={0},wsize={0},'.format(size*1024) in seq[0] and
                'proto=tcp,' in seq[0] and 'sec=sys,' in seq[0])
        require([v for v in seq if v.startswith('PROBE ')]==
                ['PROBE read 33554569 OK','PROBE send 2097289 OK']+['PROBE verify 2097289 OK']*2)
        for key,count in dict(READ=32768//size+1,WRITE=2048//size+1,CREATE=1,FSINFO=2,COMMIT=1).items():
            stats,=[s.split()[1:] for s in seq if s.startswith(key+':')]
            require(list(map(int,stats[:3]))==[count,count,0] and int(stats[-1])==int(key=='CREATE'))
    require(lines[-6:]==['RETURN 32768','VETO-BUSY','RETURN 32768','RAM-CLOSED',
                         'VERIFIED LDMIA-U services raid1 2 1.0','FINISH rc=0'])


if __name__=='__main__':
    if len(sys.argv)==2:
        data=extract(Path(sys.argv[1]))
        replay(data)
        print(json.dumps(data,sort_keys=True,indent=2))
    else:
        replay(json.loads(sample.read_bytes()))
        print('RAM N64 N256 N512 + busy veto + restoration OK')
