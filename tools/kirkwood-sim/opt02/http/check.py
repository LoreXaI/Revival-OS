# SPDX-License-Identifier: GPL-3.0-or-later
"""Loopback HTTP, ARM user. Observer on, never a service timing benchmark."""
import hashlib, http.client, json, os, re, socket, subprocess as sp, sys, time
from pathlib import Path
if not __debug__: raise RuntimeError("Run without -O to retain all checks")
root, qemu, build, out = map(Path, sys.argv[1:])
out.mkdir(mode=0o700)
www=out/"www"
www.mkdir()
M=1<<20
data=bytes((i ^ (i>>12) ^ (i>>20))&255 for i in range(4*M+193))
for name,size in [("standard",4*M),("odd",4*M+193),("short",2067),("edge",4*M-1024)]:
    (www/(name+".bin")).write_bytes(data[:size])
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
original=root/'usr/sbin/lighttpd'
assert sha(original)=='4cfff76c5b639a36b73c002f2215ddd9ec814dfecb983293c7bfb8b8bd75cbf3'
def run(variant,case):
    fault=case in ('fallback','shortsend','eagain','intr')
    elf=original if variant=='p1' else build/(('wrapped.' if fault else 'light.')+variant)
    bind="127.0.0.1"
    with socket.socket() as test:
        test.bind((bind,0))
        port=test.getsockname()[1]
    conf=out/"light.conf"
    trace=out/(variant+'-'+case+'.trace')
    conf.write_text(f'''server.modules = ("mod_access")
server.bind = "{bind}"
server.port = {port}
server.document-root = "{www}"
server.max-connections = 4
server.max-request-size = 4
server.max-read-idle = 4
server.max-write-idle = 4
server.max-keep-alive-requests = 4
mimetype.assign = (".bin" => "application/octet-stream")
$HTTP["request-method"] != "GET" {{ url.access-deny = ("") }}
''')
    cmd=[str(qemu),'-cpu','arm926','-L',str(root),'-strace']
    if fault:
        cmd+=['-E','PROBE_HTTP='+case]
    cmd+=[str(elf),'-m',str(root/'usr/lib/lighttpd'),'-D','-f',str(conf)]
    with trace.open("xb") as err:
        proc=sp.Popen(cmd,stderr=err,stdout=sp.DEVNULL,
            env=dict(os.environ,LD_LIBRARY_PATH=str(qemu.parent.parent/'lib/x86_64-linux-gnu')))
        client=http.client.HTTPConnection(bind,port,timeout=6)
        try:
            for _ in range(200):
                assert proc.poll() is None,trace
                try:
                    client.connect()
                    break
                except ConnectionRefusedError:
                    time.sleep(.01)
            else:
                raise TimeoutError(trace)
            fname=case if case in ('short','odd','edge') else 'standard'
            headers={'Accept-Encoding':'identity','Connection':'keep-alive' if case=='keep' else 'close'}
            want=(www/(fname+'.bin')).read_bytes()
            if case=='range':
                headers['Range']='bytes=123-3800123'
                want=want[123:3800124]
            client.request('GET','/'+fname+'.bin',headers=headers)
            r=client.getresponse()
            assert r.status==(206 if case=='range' else 200) and r.getheader('Content-Length')==str(len(want))
            if case=='range': assert r.getheader('Content-Range')=='bytes 123-3800123/4194304'
            if case=='abort':
                assert r.read(4096)==want[:4096]
                client.close()
                time.sleep(.01)
            else:
                if case=='slow':
                    time.sleep(.04)
                assert r.read(len(want)+1)==want and not r.read(1)
            if case in ('keep','abort'):
                if case=='keep': assert client.sock is not None
                client.request('GET','/short.bin',headers={'Connection':'close'})
                r=client.getresponse()
                assert r.status==200 and r.read()==data[:2067]
        finally:
            client.close()
            proc.terminate()
            try: proc.wait(timeout=4)
            except sp.TimeoutExpired:
                proc.kill();proc.wait();raise
    log=trace.read_text(errors='replace')
    sf=list(map(int,re.findall(r' sendfile64\([^\n]*?\) = (\d+)',log)))
    hdr=list(map(int,re.findall(r' writev\([^\n]*?\) = (\d+)',log)))
    assert not fault or 'HTTPFAULT' in log,trace
    if case not in ('abort','short'):
        assert sf or case=='fallback',(trace,hdr)
        if case!='fallback': assert sum(sf)==len(want)
    return dict(case=case,variant=variant,elf=sha(elf),trace=sha(trace),sendfile_B=sf,writev_B=hdr,
                between_sends_epoll=log[log.find(' sendfile64('):log.rfind(' sendfile64(')].count(' epoll_wait('), waits=log.count(' epoll_wait('),calls=log.count(' sendfile64('),verified=True)
results=[]
for variant in ('p1','ref','alt'):
    for case in ('standard','odd','short','edge','range','keep','slow','abort','fallback','shortsend','eagain','intr'):
        if variant=='p1' and case=='fallback': break
        d=run(variant,case)
        print(variant,case,d['calls'],d['waits'],d['sendfile_B'][:2],d['sendfile_B'][-1:],d['writev_B'][:2],flush=True)
        results.append(d)
(out/'report.json').write_text(json.dumps(results,sort_keys=True,indent=2)+'\n')
