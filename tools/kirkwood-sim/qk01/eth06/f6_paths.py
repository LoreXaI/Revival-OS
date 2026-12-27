# SPDX-License-Identifier: GPL-3.0-or-later
"""P4 ELF control in ARM926 user mode. No NAS, SSH daemon or external client."""
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import shlex
import socket
import ssl
import subprocess as sp
import sys
import tempfile
import time

from .sustained import require, MIB

SIZE = 4*MIB
DATA = bytes(range(256))*(SIZE//256)
LIGHT = 'usr/sbin/lighttpd'
SFTP = 'usr/libexec/sftp-server'
P4 = 'a9cf1df48ca2af6a825d6978c428bae9782f5e3a16b74cbb183eabb4be098b21'
PINS = {
    'usr/lib/libssl.so.3':'827aca9f3a0d860be2366c4548c5d622f4349142621e6c081af34f14d6697d91',
    'usr/lib/libcrypto.so.3':'8e2f9112134c98bcca5d78d51e522307f4848178f5248dc6d4cc0c94f4241446',
    LIGHT:'4cfff76c5b639a36b73c002f2215ddd9ec814dfecb983293c7bfb8b8bd75cbf3',
    SFTP:'a7846c661a9a283e52d13fa9b7cf0d647ed85125571f4a887fdc7b33d2c1b6b4',
    'usr/lib/lighttpd/mod_openssl.so':'019b122816ea0099b17c995ac750e79931dd216efa5d4ee7a98597616b65dcaf',
}


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def verify(root, img):
    require(digest(img)==P4,'P4')
    for name,pin in PINS.items():
        src = sp.run(['debugfs','-R','cat /'+name,img],capture_output=True,check=True,timeout=10)
        require(hashlib.sha256(src.stdout).hexdigest()==digest(root/name)==pin,name)


def arm(root, exe):
    q = Path(os.environ['QEMU']).resolve(strict=True)
    lib = q.parent.parent/'lib/x86_64-linux-gnu'
    return ['env','LD_LIBRARY_PATH='+str(lib),str(q),'-cpu','arm926','-L',str(root),
            '-strace',str(root/exe)]


def web(root, folder, trace, tls, writev=False):
    # Same static control as mixed84c, ephemeral key and explicit loopback only.
    host = '127.0.0.1'
    with socket.socket() as test:
        test.bind((host,0))
        port = test.getsockname()[1]
    conf = folder/'light.conf'
    crt,key = folder/'one.crt',folder/'one.key'
    settings = 'server.network-backend = "writev"' if writev else ''
    if tls:
        sp.run(['openssl','req','-new','-newkey','rsa:2048','-x509','-days','1',
                '-nodes','-subj','/CN=localhost','-addext','subjectAltName=IP:'+host,
                '-keyout',key,'-out',crt],timeout=10,capture_output=True,check=True)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.load_verify_locations(cafile=crt)
        conn = http.client.HTTPSConnection(host,port,timeout=10,context=ctx)
        settings = f'''ssl.engine = "enable"
ssl.pemfile = "{crt}"
ssl.privkey = "{key}"
ssl.openssl.ssl-conf-cmd = ("MinProtocol" => "TLSv1.2")
'''
    else:
        conn = http.client.HTTPConnection(host,port,timeout=10)
    modules = '"mod_openssl", ' if tls else ''
    conf.write_text(f'''server.modules = ({modules}"mod_access")
server.bind = "{host}"
server.port = {port}
server.document-root = "{folder}/www"
server.max-connections = 2
server.max-request-size = 4
server.max-read-idle = 4
server.max-write-idle = 4
server.max-keep-alive-requests = 0
mimetype.assign = (".bin" => "application/octet-stream")
{settings}
$HTTP["request-method"] != "GET" {{ url.access-deny = ("") }}
$HTTP["url"] != "/fixture.bin" {{ url.access-deny = ("") }}
''')
    cmd = arm(root,LIGHT)+['-m',root/'usr/lib/lighttpd','-D','-f',conf]
    with trace.open('xb') as err:
        proc = sp.Popen(cmd,stderr=err,stdout=sp.DEVNULL)
        try:
            for _ in range(100):
                require(proc.poll() is None,'lighttpd exited')
                try:
                    conn.connect()
                    break
                except ConnectionRefusedError:
                    time.sleep(.025)
            else:
                raise TimeoutError('listen')
            result = dict(tls=conn.sock.version() if tls else None,
                          cipher=conn.sock.cipher()[0] if tls else None)
            conn.request('GET','/fixture.bin',headers={'Connection':'close','Accept-Encoding':'identity'})
            reply = conn.getresponse()
            require(reply.status==200 and reply.getheaders() and
                    reply.headers.get_all('Content-Length')==[str(SIZE)] and
                    reply.read(SIZE+1)==DATA and not reply.read(1),'GET integrity')
            return result
        finally:
            conn.close()
            proc.terminate()
            try:
                proc.wait(timeout=4)
            except sp.TimeoutExpired:
                proc.kill()
                proc.wait()
                raise


def sftp(root, folder, trace, upload):
    # OpenSSH direct subsystem over pipes. No transport cipher or login.
    script = folder/'subsystem'
    script.write_text('#!/bin/sh\nexec '+shlex.join(arm(root,SFTP))+ ' 2>'+shlex.quote(str(trace))+'\n')
    script.chmod(0o700)
    src = folder/'www/fixture.bin'
    dst = folder/('upload.bin' if upload else 'download.bin')
    action = ('put' if upload else 'get')+f' {src} {dst}\n'
    sp.run(['sftp','-F','/dev/null','-D',script,'-b','-','-B','32768','-R','1','localhost'],
           input=action,text=True,check=True,capture_output=True,timeout=20,cwd=folder)
    require(dst.read_bytes()==DATA,'SFTP integrity')
    return dict(block_B=32768,depth=1,transport='pipes')


def capture(root, out):
    out.mkdir(mode=0o700)
    require(re.fullmatch(r'/[A-Za-z0-9._/-]+',str(out)), 'path')
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        folder = Path(tmp)
        (folder/'www').mkdir()
        (folder/'www/fixture.bin').write_bytes(DATA)
        meta = {}
        for case in ('http','http-writev','https','sftp-get','sftp-put'):
            trace = out/(case+'.trace')
            if case.startswith('sftp'):
                result = sftp(root,folder,trace,case=='sftp-put')
            else:
                result = web(root,folder,trace,case=='https',case=='http-writev')
            meta[case] = result
        (out/'run.json').write_text(json.dumps(meta,sort_keys=True)+'\n')


def trace_counts(case, lines):
    """Retain the complete ordered lengths for file I/O, no paths or PIDs."""
    name = 'upload.bin' if case=='sftp-put' else 'fixture.bin'
    starts = [(i,int(r.rsplit(' = ',1)[1])) for i,r in enumerate(lines)
              if ' openat(' in r and '/'+name+'"' in r]
    require(len(starts)==1 and starts[0][1]>=0, 'file open')
    start, fd = starts[0]
    stops = [i for i,r in enumerate(lines) if i>start and f' close({fd}) = 0' in r]
    require(stops,'file close')
    channel = None
    if case.startswith('http'):
        clients = [int(x) for r in lines[:start] if ' accept4(' in r
                   for x in re.findall(r' = (\d+)$',r)]
        require(len(clients)==1,'one client')
        channel = clients[0]
    file_io, socket_io, unknown = [], [], []
    for line in lines[start+1:stops[0]]:
        if ' Unknown syscall ' in line:
            unknown.append(int(line.split()[-1]))
        m = re.match(r'^\d+ (\w+)\((\d+),([^)]*)\) = (-?\d+)',line)
        if not m:
            continue
        op, first, args, value = m.groups()
        first, value = int(first),int(value)
        require(op not in ('vmsplice','splice','tee','copy_file_range'), 'unexpected movement')
        if op=='sendfile64':
            require(first==channel and int(args.split(',')[0])==fd, 'sendfile pair')
            file_io.append((op,value))
        elif first==fd and op in ('read','readv','pread64','preadv','preadv2','write','writev'):
            file_io.append((op,value))
        elif first==channel and op in ('write','writev','sendmsg','sendto'):
            socket_io.append((op,value))
    moves = [(op,v) for op,v in file_io if v>0]
    require(sum(v for _,v in moves)==SIZE and len({op for op,_ in moves})==1,'coverage')
    return dict(syscall=moves[0][0],positive=len(moves),file_io=file_io,
                socket_writes_after_open=socket_io,unknown_arm=unknown)


def media(raw):
    require(digest(raw)=='f6d5e3614fffaf537bf251f46a958dfc606b0101c9ba366177b51dddbc0a2947',
            'historical media')
    events = re.findall(rb'\bsendfile64\([^)]*\) = (-?\d+)',raw.read_bytes())
    sizes = [int(x) for x in events if int(x)>0]
    require(len(sizes)==18 and sum(sizes)==171619,'media aggregate')
    return dict(source_sha256=digest(raw),success_B=sizes,
                scope='ARM user historical 1.0.2 mixed requests, not a single movie')


def reduce(out, history):
    cases = json.loads((out/'run.json').read_bytes())
    require(set(cases)=={'http','http-writev','https','sftp-get','sftp-put'}, 'inventory')
    for case, meta in cases.items():
        trace = out/(case+'.trace')
        meta.update(trace_sha256=digest(trace),
                    **trace_counts(case,trace.read_text(errors='replace').splitlines()))
    return dict(schema='eth06-paths-arm-v1',fit_allowed=False,origin='QEMU user ARM926',
                p1_sha256=P4,elf_sha256=PINS,size_B=SIZE,sha256=hashlib.sha256(DATA).hexdigest(),
                checked_bytes=True,cases=cases,dlna_history=media(history),
                scope='File syscalls from object open to close. SFTP direct, web loopback. '
                      'Unknown ARM 392 = preadv2. Positive bytes only for coverage. '
                      'Socket writes exclude sendfile and may include HTTP or TLS control.')


if __name__ == '__main__':
    if len(sys.argv)==4 and sys.argv[1]=='reduce':
        print(json.dumps(reduce(Path(sys.argv[2]),Path(sys.argv[3])),indent=2,sort_keys=True))
    else:
        root, img, out = [Path(p).resolve() for p in sys.argv[1:]]
        verify(root,img)
        capture(root,out)
