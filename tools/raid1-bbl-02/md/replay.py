"""Revalidate synthetic images and guest logs. Never read or hash a sparse hole."""
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import sys
from sparse import extents, require, csum, START, SECTOR, SHORT, FULL

HERE = Path(__file__).resolve().parent
P1 = '2dbe2c52c5c21eb3ade86d76ad8b437a37fbd554ca72ee1824c2f8e4efd19a40'
NATIVE = 'c646275046a2d25ce0dc8ced7fd4b296bf4aec557ccf00db4633c2ddf12ff67e'
TRACE = '0617104b59e22ef2e085a6d7f631ed4fceb9ba8482be71a6f1a545481d435b52'
PAYLOAD = '13075fc05c7ca998f5bae152157908855ed28ce2ad29928af69e78b57ed02f38'
PAGE = 4096
ZERO = bytes(PAGE)
CLI = {
    'meta1':'07bdc6a1d291294cb917987c96fcd93f171b6a181bb619a0cb202a8838600eca',
    'reconcile':'b10c598a2311743c649e114a6951838d44585fee731d59f8a0187753216eae1d',
    'rw1':'e5c4f1ae1c019752069620680f84f046c4d70eda5b89dbc0fd66b46cc6229ec2',
}


def sha(f):
    require(f.is_file() and not f.is_symlink() and f.stat().st_size < 8<<20, f.name)
    return hashlib.sha256(f.read_bytes()).hexdigest()


def read(f):
    return json.loads(f.read_text())


def digest(path, super_pos):
    """Hash file length plus nonzero 4K pages and their positions, omitting SB."""
    h = hashlib.sha256(struct.pack('<Q', path.stat().st_size))
    with path.open('rb', buffering=0) as f:
        for pos, buf in extents(f):
            require(not (pos%PAGE or len(buf)%PAGE), 'unaligned extent')
            for i in range(0,len(buf),PAGE):
                page = buf[i:i+PAGE]
                if pos+i != super_pos and page != ZERO:
                    h.update(struct.pack('<Q',pos+i))
                    h.update(page)
    return h.hexdigest()


def member(path, role, length, avail, ready):
    require(path.is_file() and not path.is_symlink(), 'synthetic image')
    offset=(length-16)&~7
    pos=(START+offset)*SECTOR
    with path.open('rb') as f:
        require(struct.unpack_from('<II',f.read(512),486)==(START,length), 'partition')
        sb=os.pread(f.fileno(),PAGE,pos)
        require(len(sb)==PAGE and os.pread(f.fileno(),PAGE,pos-PAGE)==ZERO,'blank BBL')
        fs=os.pread(f.fileno(),1024,START*SECTOR+1024)
    require(fs[56:58]==b'\x53\xef' and any(fs[104:120]), 'ext4')
    require(struct.unpack_from('<III',sb)==(0xa92b4efc,1,0),'feature')
    require(struct.unpack_from('<I',sb,216)[0]==csum(sb),'MD checksum')
    require(struct.unpack_from('<Q',sb,80)[0]==offset-256,'used')
    require(struct.unpack_from('<QQQ',sb,128)==(0,avail,offset),'geometry')
    require(struct.unpack_from('<I',sb,160)[0]==role and sb[256:260]==bytes([0,0,1,0]),'roles')
    require(struct.unpack_from('<BHi',sb,185)==((0,8,-8) if ready else (0,0,0)),'BBL fields')
    return sb, digest(path,pos), fs[104:120]


def difference(before, after):
    x,h,u=before
    y,k,v=after
    require(h==k and u==v, 'data or filesystem UUID changed')
    changed=[i for i,(a,b) in enumerate(zip(x,y)) if a!=b]
    require(set(changed)<=set(range(186,192))|set(range(216,220)), 'unexpected superblock delta')
    return changed


def receipt(path,script,inject=''):
    start=read(path/'start.json')
    proof=read(path/'end.json')
    require(proof=={n:sha(path/n) for n in ('console','start.json')},'receipt')
    require(start['boot']['root_md']==P1 and start['boot']['kernel']==(TRACE if inject else NATIVE),'kernel or p1')
    require(start['kit']['payload']==PAYLOAD and start['case']==['raid1',2,'1.0'],'fixture')
    require(start['kit']['guest.sh']==sha(path/'guest.sh'),'generated script')
    source=(HERE/script).read_text().replace('@INJECTION@',inject)
    # The standalone guard duplicates the check already in the archived launcher.
    source=source.removeprefix('# Fragment only for the synthetic ARM926 guest.\ngrep -qw opt01.synthetic=1 /proc/cmdline || exit 99\n')
    captured=(path/'guest.sh').read_text()
    require('grep -c \'opt01.synthetic=1\'' in captured and source in captured, 'script drift '+script)
    text='\n'.join(x.strip() for x in (path/'console').read_text().splitlines() if x.strip())
    for line in ('VERIFIED LDMIA-U bbl raid1 2 1.0','FINISH rc=0','mdadm - v4.3 - 2024-02-15'):
        require(text.splitlines().count(line)==1,line)
    require('System halted instead' in text and not re.search('Oops:|BUG:|WARNING: CPU:|Kernel panic|bad DSA',text),'guest exit')
    if not inject:
        require('NEGATIVE-ABI' in text and 'NEGATIVE-SHA' in text and 'IDENTITY LDMIA-U' in text,'module')
    if script not in ('rw.sh','seed.sh','meta-fault.sh'):
        require('Pass 5: Checking group summary information' in text and text.splitlines().count('payload: OK')==2,'fsck + payload')
        if not inject:
            require('test readonly' in text and 'mdadm --assemble /dev/md0 /dev/sdb3 /dev/sdc3' in text,'return')
            require('{"status":"clear","affected":0' in text, 'health')
    if script in ('meta.sh','rw.sh','reconcile.sh','meta-fault.sh'):
        cli=CLI.get(path.name,CLI['reconcile'])
        require(start['kit']['storage-bbl-meta']==cli, 'CLI')
        states=re.findall(r'^(ready|legacy|mixed) ([0-9a-f]{64} [0-9a-f:]{35})$',text,re.M)
        require(len({x[1] for x in states})==1,'token or UUID')
        expected={'meta.sh':('legacy ready',3),'reconcile.sh':('mixed ready',2),
                  'rw.sh':('legacy',1),'meta-fault.sh':('legacy mixed',1)}
        seq,count=expected[script]
        require(list(dict.fromkeys(x[0] for x in states))==seq.split(),'states')
        require(text.count('BBL metadata: refused or incomplete')==count,'veto')
    if inject:
        proof['trace']=sha(path/'trace')
        proof['rule']=sha(path/'write.conf')
        sector=133104 if inject.startswith('sb') else 34816
        side={'sb0':'sdb','sb1':'sdc','direct':'sdb','recover':'sdd'}[inject]
        require(f'I/O error, dev {side}, sector {sector} op 0x1:(WRITE)' in text,'error delivery')
    return proof,text


def data_fault(path,recovery,migrated):
    kind='recover' if recovery else 'direct'
    proof,t=receipt(path,'fault.sh',kind)
    trace=(path/'trace').read_text()
    expected=1920 if recovery else 1 if migrated else 0
    require('Write (sector 34816, count 8)' in trace,'initial write')
    if recovery:
        require('Write (sector 34816, count 1920)' in trace and 'MD last_sync_action recover' in t,'rebuild')
    elif migrated:
        for i in range(8):
            require(f'Write (sector {34816+i}, count 1)' in trace,'narrow retry')
    require('DIRECT-READ-OK' in t and 'REOPEN-OK' in t,'MD content')
    hashes=re.findall(r'^([0-9a-f]{64})  /tmp/(?:reference|peer|failed)$',t,re.M)
    require(len(hashes)==3 and hashes[0]==hashes[1]!=hashes[2],'raw comparison')
    rows=[]
    for phase in ('before','latent','reassembled'):
        body=t.split('STATE '+phase+'\n',1)[1].split('STATE-END '+phase,1)[0]
        matched=re.search(r'^HEALTH '+phase+r' (\d+) (.+)$',body,re.M)
        health=json.loads(matched[2])
        rc=int(matched[1])
        bad=expected if phase!='before' else 0
        degraded=int(phase!='before' and not bad)
        status='unknown' if degraded else 'risk' if bad else 'clear'
        require(f'MD degraded {degraded}\n' in body and health['status']==status and
                rc=={'unknown':4,'risk':3,'clear':0}[status],'health')
        require(health['sectors']==[bad,0] and health['pending']==[0,0] and
                health['flags']==[3 if bad and phase=='latent' else 0,0], 'status flags')
        ranges=[(int(a),int(b)) for a,b in re.findall(r'^(\d+) (\d+)$',body,re.M)]
        spans=[128]*15 if bad==1920 and phase=='latent' else [512,512,512,384] if bad==1920 else [1] if bad else []
        require(ranges==[(32768+sum(spans[:i]),n) for i,n in enumerate(spans)],'ranges')
        if bad:
            require('[UU]' in body and 'MD sync_action idle' in body,'latent risk')
        rows.append(dict(phase=phase,degraded=degraded,rc=rc,status=status,
                         sectors=bad,flags=health['flags'][0],ranges=len(ranges)))
    return proof,rows


def metadata_failure(t,trace):
    require('Could not re-write superblock' in t and 'UPDATE-RC 0' in t and 'META-EIO-END' in t and
                'started with 2 drives' in t and trace.count('Write (sector 133104, count 1)')==2,'failed metadata')


def report(root):
    receipts={}
    def take(name,script,inject=''):
        receipts[name],text=receipt(root/name,script+'.sh',inject)
        return text
    require('update=no-bbl' in take('seed1','seed'),'legacy')
    layouts={'seed1':('m1',SHORT,131040),'exact':('exact-migrate',SHORT,130800),
             'wide':('wide-migrate',FULL,FULL-272)}
    shapes={}
    inputs={}
    for seed,(post,length,avail) in layouts.items():
        t=take(post,'migrate')
        require(t.count('after=256 sectors')==2 and t.count('after=248 sectors')==4 and
                t.count('512 entries available at offset -8 sectors')==4,'geometry')
        rows=[]
        for i in (0,1):
            a=inputs[seed,i]=member(root/seed/f'member{i}',i,length,avail,False)
            b=inputs[post,i]=member(root/post/f'member{i}',i,length,avail,True)
            rows.append(dict(role=i,changed_bytes=difference(a,b),
                             before=hashlib.sha256(a[0]).hexdigest(),after=hashlib.sha256(b[0]).hexdigest(),
                             sparse_except_super=a[1]))
        left,right=(inputs[seed,i] for i in (0,1))
        require(left[0][16:32]==right[0][16:32] and left[0][168:184]!=right[0][168:184] and
                left[2]==right[2], 'pair identities')
        shapes[seed]=dict(partition=length, super_offset=length-16, array=length-272,
                          data_size=avail, remaining=length-16-avail, members=rows)
    def same(name,i,source):
        layout='wide' if source.startswith('wide') else 'exact' if source.startswith('exact') else 'seed1'
        _,length,avail=layouts[layout]
        require(member(root/name/f'member{i}',i,length,avail,source!=layout)==inputs[source,i], 'disk '+name)
    require('/proc/self/fd/6 /proc/self/fd/7' in take('fd1','fd'),'file descriptors')
    take('again','migrate')
    require('META-PASS' in take('meta1','meta'),'wide meta')
    for i in (0,1):
        same('fd1',i,'m1')
        same('again',i,'m1')
        same('meta1',i,'wide-migrate')
        take(f'resume{i}','migrate')
        require('RECONCILE-PASS' in take(f'reconcile{i}','reconcile'),'transition')
        t=take(f'sb{i}','meta-fault',f'sb{i}')
        trace=(root/f'sb{i}'/'trace').read_text()
        metadata_failure(t,trace)
        for role in (0,1):
            same(f'mixed{i}',role,'m1' if i==role else 'seed1')
            same(f'resume{i}',role,'m1')
            same(f'reconcile{i}',role,'m1')
            same(f'sb{i}',role,'exact' if role==i else 'exact-migrate')
    t=take('rw1','rw')
    require('RW-PLAN-PASS' in t and t.count('00 00 00 00 00 00 00 00')==2 and
            t.count('State : active')==2,'RW plan')
    failures={}
    for recovery,prefix in enumerate(('d','r')):
        for migrated,source in enumerate(('exact','exact-migrate')):
            name=prefix+'-'+source
            receipts[name],failures[name]=data_fault(root/name,recovery,migrated)
    return dict(scope='QEMU ARM926 256 MiB / MD 1.0 RAID1 / ext4 65400 KiB / synthetic only',
                mdadm='4.3',boot=read(root/'m1/start.json')['boot'],fault_kernel=TRACE,
                payload_sha256=PAYLOAD,cli_sha256=CLI,units='512 B sectors except changed_bytes relative to superblock',
                profiles=shapes,receipts=receipts,data_faults=failures,
                metadata_fault=dict(failed_roles=[0,1],sector=133104,rc=0,assembled=2,
                                    reconcile='mixed',verify='rejected',failed_role_unchanged=True),
                controlled_replays=['fd1','again','resume0','resume1','reconcile0','reconcile1','meta1'],
                excluded={'direct-exact':'Python import collision before boot'},
                rw_plan=dict(resync_offset=[0,0],plan='legacy',save_mounted='rejected',save_stopped='legacy'))


if __name__=='__main__':
    print(json.dumps(report(Path(sys.argv[1])),indent=2,sort_keys=True))
