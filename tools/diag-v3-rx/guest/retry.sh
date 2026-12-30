#!/bin/bash
# Inject one mid-record stream close and one lost WRITE reply. Guest only.
set -euo pipefail
umask 077
here=$(realpath "$(dirname "$0")")
root=$1
mkdir "$root"
cp -a "$J/guest/src" "$root/src"
cd "$root/src"
python3 -B - <<'PY'
from pathlib import Path
src = Path("net/sunrpc/svcsock.c")
text = src.read_text()
def sub(old,new):
    global text
    assert text.count(old)==1,old
    text=text.replace(old,new)
sub('static ssize_t svc_tcp_read_msg(','''static atomic_t rx_cut = ATOMIC_INIT(0);
static atomic_t rx_reply = ATOMIC_INIT(0);
static __be32 rx_lost;
static ssize_t svc_tcp_read_msg(''')
sub('len = svc_tcp_sock_recvmsg(svsk, &msg);\n\tif (len > 0)','''if (head && buflen > head + PAGE_SIZE && !atomic_read(&rx_cut))
                iov_iter_truncate(&msg.msg_iter, head + PAGE_SIZE);
        len = svc_tcp_sock_recvmsg(svsk, &msg);\n\tif (len > 0)''')
sub('svc_tcp_save_pages(svsk, rqstp);','''svc_tcp_save_pages(svsk, rqstp);
        if (svsk->sk_rx_pad && svsk->sk_datalen > head &&
            !atomic_cmpxchg(&rx_cut, 0, 1)) {
                pr_warn("RXTEST cut=%u pad=%u\\n",
                        svsk->sk_datalen, svsk->sk_rx_pad);
                goto err_delete;
        }''')
sub('err = svc_tcp_sendmsg(svsk, rqstp, marker, &sent);','''if (rqstp->rq_prog == 100003 && rqstp->rq_vers == 3 &&
            rqstp->rq_proc == 7) {
                if (!rqstp->rq_pages[1] && !atomic_cmpxchg(&rx_reply, 0, 1)) {
                        rx_lost = rqstp->rq_xid;
                        pr_warn("RXTEST close-after-adoption\\n");
                        err = -EPIPE;
                        goto out_close;
                }
                if (atomic_read(&rx_reply) && rqstp->rq_xid == rx_lost)
                        pr_warn("RXTEST retry-same-xid\\n");
        }
        err = svc_tcp_sendmsg(svsk, rqstp, marker, &sent);''')
src.write_text(text)
src=Path('fs/nfsd/nfssvc.c')
text=src.read_text()
sub('case RC_REPLY:\n\t\tgoto out_cached_reply;', '''case RC_REPLY:
                if (rqstp->rq_proc == 7)
                        pr_warn("RXTEST cached-WRITE\\n");
                goto out_cached_reply;''')
src.write_text(text)
PY
bash "$here/../build.sh" "$root" guest
cmp "$J/guest/native" "$root/native"
