# SPDX-License-Identifier: GPL-2.0-only
from pathlib import Path
import http.client,socket,subprocess,os,time,struct,tempfile,sys,json
if not __debug__: raise RuntimeError('use normal assertions')
q=Path(os.environ['QEMU'])
with tempfile.TemporaryDirectory(dir=Path.cwd()) as root:
    path=Path(root)/'tmp/data/big'
    path.parent.mkdir(parents=True)
    data=bytes((i^(i>>12))&255 for i in range(1<<20))
    n=264*len(data)
    with path.open('wb') as f:
        for i in range(264):f.write(data)
    path.chmod(0o644)
    env=dict(os.environ,LD_LIBRARY_PATH=str(q.parent.parent/'lib/x86_64-linux-gnu'))
    with (Path(root)/'trial').open('wb') as stream:
        p=subprocess.Popen([q,'-cpu','arm926','-L',root,'./media'],env=env,stdout=stream)
        try:
            for _ in range(100):
                if (Path(root)/'trial').read_text()=='MEDIA READY\n': break
                assert p.poll() is None
                time.sleep(.01)
            else: raise ValueError('startup')
            for arg,offset,count in [(None,0,n),('123-4999',123,4877),('-1024',n-1024,1024),(str(n-32)+'-',n-32,32),(str(n)+'-',0,0),('1-2,4-5',0,0),('abort',0,4096),('10-10',10,1)]:
                c=http.client.HTTPConnection('127.0.0.1',8099,timeout=12)
                if arg=='abort':
                    c.connect(); c.sock.setsockopt(socket.SOL_SOCKET,socket.SO_LINGER,struct.pack('ii',1,0))
                c.request('GET','/big',headers={} if arg in (None,'abort') else {'Range':'bytes='+arg})
                r=c.getresponse()
                assert r.status==(416 if not count else 200 if arg in (None,'abort') else 206),r.status
                if r.status==206: assert r.getheader('Content-Range')==f'bytes {offset}-{offset+count-1}/{n}'
                if arg!='abort': assert int(r.getheader('Content-Length'))==count
                while count:
                    take=min(count,len(data))
                    assert r.read(take)==(data*2)[offset%len(data):offset%len(data)+take]
                    offset+=take
                    count-=take
                r.close()
                c.close()
                time.sleep(.025)
            log=(Path(root)/'trial').read_text()
            print(log,end='')
            assert log.count('complete=1')==5 and log.count('complete=0')==1 and log.count('status=416')==2
        finally:
            p.terminate();p.wait(timeout=5)
