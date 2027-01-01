"""Private 6.12.119 guest only, dual and instrumented versions on the same base."""
from pathlib import Path
import subprocess as sp
import sys
import shutil
here = Path(__file__).resolve().parent
root = Path(sys.argv[1]).resolve()
trace = sys.argv[2] == 'trace'
if not (root.parent/'base/zImage').is_file() or root.name != 'src':
    raise ValueError('guest only')
for name in ('net/ipv4/tcp_input.c','net/ipv4/tcp_output.c','net/ipv4/tcp.c','net/sunrpc/svcsock.c'):
    f=root/name
    old=f.with_suffix('.baseline')
    if not old.exists():
        shutil.copyfile(f,old)
    else:
        shutil.copyfile(old,f)
sp.run([sys.executable,'-B',here.parent/'arm/patch.py', root,'dual'],check=True)
ipv4=root/'net/ipv4'
for f in (ipv4/'tcp_input.c',ipv4/'tcp_output.c'):
    if trace:
        f.write_text('#define TCP_CREDIT_TRACE\n'+f.read_text())
with (ipv4/'tcp_input.c').open('a') as f:
    f.write((here/'control.inc').read_text())
if trace:
    f=ipv4/'tcp.c'
    text=f.read_text()
    old='ret = tcp_recvmsg_locked(sk, msg, len, flags, &tss, &cmsg_flags);'
    if text.count(old)!=1:
        raise ValueError('recvmsg')
    f.write_text(text.replace(old,old+'''
    if (sk->sk_num == 2049 && sk->sk_daddr == htonl(0xc6120002)) {
        extern u32 revival_rpc[12];
        revival_rpc[0]++;
        if (flags & MSG_PEEK) revival_rpc[1]++;
        else if (ret > 0) revival_rpc[2] += ret;
    }'''))
    f=root/'net/sunrpc/svcsock.c'
    text=f.read_text()
    for before, i, want in [('\\tlen = svc_tcp_sock_recvmsg(svsk, &msg);', 6, 'buflen'),
                            ('\\t\\tlen = svc_tcp_sock_recvmsg(svsk, &msg);', 3, 'want')]:
        line='\n'+before.replace('\\t','\t')
        if text.count(line)!=1:
            raise ValueError('sunrpc')
        text=text.replace(line,line+'''
        {
            extern u32 revival_rpc[12];
            struct sock *child = svsk->sk_sock->sk;
            if (child->sk_num == 2049 && child->sk_daddr == htonl(0xc6120002)) {
                revival_rpc[%d]++;
                if (len > 0) {
                    revival_rpc[%d] += len;
                    if (len < %s) revival_rpc[%d]++;
                } else revival_rpc[%d]++;
            }
        }'''%(i,i+1,want,i+2,9 if i==3 else 10))
    f.write_text(text)
