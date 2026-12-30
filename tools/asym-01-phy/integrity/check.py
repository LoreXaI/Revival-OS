"""Synthetic host-only test. No network, root operation, guest or service."""
import hashlib
import json
import os
import subprocess as sp
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
def require(value,label):
    if not value:
        raise ValueError(label)

M=1<<20
P=4096
N=16*M+37
def host():
    os.umask(0o077)
    results={'scope':'host regular file only','doses':N,'groups':{},'rejections':{}}
    with tempfile.TemporaryDirectory() as name:
        d=Path(name)
        (d/'guest.sh').touch()
        (d/'payload').write_bytes(b''.join(i.to_bytes(4,'little')*1024 for i in range(2048)))
        path=d/'out'
        path.touch()
        def execute(args):
            return sp.run(args,cwd=d,env={'PATH':'/usr/bin:/bin','TMPDIR':str(d),'LC_ALL':'C'},
                          text=True,capture_output=True,timeout=10)
        def ok(args):
            run=execute(args)
            require(run.returncode==0,(args,run.stderr))
            return run.stdout
        def veto(key,args,code=2,offset=None):
            run=execute(args)
            require(run.returncode==code,(key,code,run.returncode,run.stderr))
            row={'rc':code}
            if code==2:
                at=int(run.stderr.strip().split('PATTERN_MISMATCH offset=')[1])
                row['offset']=at
                if offset is not None:
                    require(at==offset,key)
            results['rejections'][key]=row
        def build(src,exe):
            # Two literal guest locations changed only inside this temporary copy.
            (d/'source.c').write_text(src.replace('"/mnt/guest.sh"','"guest.sh"').replace('"/mnt/payload"','"payload"'))
            ok(['cc','-std=gnu11','-O2','-Wall','-Wextra','-Werror','source.c','-o',exe])
        original=(HERE/'probe-v1.c').read_bytes()
        require(hashlib.sha256(original).hexdigest()=='217b27ab2a86686d5c4351bca3d48203b9b2f63586c3fc987f5745e9ee42eb8d','input')
        old=original.decode()
        build(old,'old')
        source=old[:old.index('static unsigned char ref')] + (HERE/'integrity.inc').read_text()
        for file_id in (1,2,3):
            build(source.replace('@FILE_ID@',str(file_id)),'p'+str(file_id))
        def swap(a,b):
            with path.open('r+b') as f:
                f.seek(a)
                left=f.read(P)
                f.seek(b)
                right=f.read(P)
                require(len(left)==len(right)==P,'short')
                f.seek(a); f.write(right)
                f.seek(b); f.write(left)
                return left==right
        first=11*P
        second=first+8*M
        ok(['./old','send','first'])
        ok(['./old','verify','first'])
        require(not swap(first,first+P),'unexpected adjacent alias')
        veto('legacy_adjacent_control',['./old','verify','first'],1)
        swap(first,first+P)
        require(swap(first,second),'expected alias')
        ok(['./old','verify','first'])
        results['legacy_alias']={'offsets':[first,second],'equal':True,'verify_after_exchange':0}
        path.write_bytes(b'')
        def check_new(round_id,kind):
            ok(['./p1','send',kind,str(round_id)])
            ok(['./p1','verify',kind,str(round_id)])
            # Independent LE oracle at both ends of all pages and every tail byte.
            # Uniqueness of full aligned words follows from the 32-bit bijection.
            def word(offset):
                identity=((8+(round_id-1)*2+(kind=='rewrite'))*(2**23))+offset//4
                x=(identity*2654435761)%(2**32)
                return (x^(x//65536)).to_bytes(4,'little')
            content=path.read_bytes()
            require(len(content)==N,'size')
            tags=set()
            for off in range(0,N-37,P):
                for i in [off,off+P-4]:
                    require(content[i:i+4]==word(i),i)
                tags.add(content[off:off+4])
            require(len(tags)==4096,'alias')
            require(content[-37:]==b''.join(word(z) for z in range(N-37,N,4))[:37],'tail')
            results['groups'][str(round_id)+'.'+kind]={'hash':hashlib.sha256(content).hexdigest(),'unique_tags':len(tags)}
            return content[first:first+P]
        stale=check_new(1,'first')
        verify=['./p1','verify','first','1']
        require(not swap(first,second),'unexpected alias')
        veto('swap_8MiB',verify)
        swap(first,second)
        ok(verify)
        veto('wrong_file',['./p3',*verify[1:]])
        veto('wrong_round',[*verify[:-1],'2'])
        veto('wrong_phase',['./p1','verify','rewrite','1'])
        veto('round_zero',[*verify[:-1],'0'],1)
        veto('round_five',[*verify[:-1],'5'],1)
        veto('append_to_first',['./p1','send','first','1'],1)
        check_new(1,'rewrite')
        path.write_bytes(b'')
        check_new(2,'first')
        verify[-1]='2'
        def replace(offset,buf):
            with path.open('r+b') as f:
                f.seek(offset)
                old=f.read(len(buf))
                f.seek(offset)
                f.write(buf)
                return old
        original=replace(first,stale)
        veto('stale_page',verify)
        replace(first,original)
        end=path.read_bytes()[-1]
        replace(N-1,bytes([end^1]))
        veto('tail_bit',verify,offset=N-1)
        replace(N-1,bytes([end]))
        replace(N,b'!')
        veto('long',verify,1)
        with path.open('r+b') as f:
            f.truncate(N-1)
        veto('short',verify,1)
        replace(N-1,bytes([end]))
        ok(verify)
        check_new(2,'rewrite')
        path.write_bytes(b'')
        check_new(3,'first')
        check_new(3,'rewrite')
        path.write_bytes(b'')
        check_new(4,'first')
        check_new(4,'rewrite')
    return results
if __name__=='__main__':
    print(json.dumps(host(),sort_keys=True,indent=2))
