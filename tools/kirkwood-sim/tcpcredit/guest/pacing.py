"""Instrument only the guest TX controls, no window policy."""
from pathlib import Path
import sys
k=Path(sys.argv[1]).resolve()
if k.name not in ('src','src-hr') or not (k.parent/'base/zImage').exists():
    raise ValueError('guest only')
for name in ('net/ipv4/tcp_input.c','net/ipv4/tcp_output.c','net/ipv4/tcp.c','net/sunrpc/svcsock.c'):
    f=k/name
    old=f.with_suffix('.baseline')
    if not old.exists():
        old.write_bytes(f.read_bytes())
    f.write_bytes(old.read_bytes())
base=k/'net/ipv4'
scope='(sk->sk_rcv_saddr == htonl(0xc6120001) && (sk->sk_num == 4226 || sk->sk_num == 4227))'
def inject(file,pairs):
    p=base/file
    s=p.read_text()
    for old,new in pairs:
        if s.count(old)!=1 and not (old.startswith(('list_move_tail','set_bit(TSQ')) and s.index(old) > s.index('static void tcp_update_skb_after_send(')):
            raise ValueError(old)
        s=s.replace(old,new,1)
    p.write_text(s)

def count(old,i):
    return (old, 'do { extern u32 tc_tx[7]; if ('+scope+') tc_tx['+str(i)+']++; } while (0);\n\t\t'+old)

inject('tcp_output.c',[
    count('hrtimer_start(&tp->pacing_timer,',0),
    count('tcp_tsq_handler(sk);\n\tsock_put(sk);',1),
    count('tp->tcp_wstamp_ns += len_ns;',2),
    count('list_move_tail(&skb->tcp_tsorted_anchor, &tp->tsorted_sent_queue);',3),
    count('set_bit(TSQ_THROTTLED, &sk->sk_tsq_flags);',4)])
inject('tcp_input.c',[
    count('rate = (u64)tp->mss_cache * ((USEC_PER_SEC / 100) << 3);',5),
    count('tcp_init_metrics(sk);',6)])
inject('tcp.c', [
    ('void tcp_get_info(struct sock *sk, struct tcp_info *info)',
     'u32 tc_tx[7];\nvoid tcp_get_info(struct sock *sk, struct tcp_info *info)'),
    ('info->tcpi_state = inet_sk_state_load(sk);','''if ('''+scope+''')
        pr_info("TXCNT %u %u %lu %lu %u %u %u %u %u %u %u\\n",
            sk->sk_num, sk->sk_pacing_status, sk->sk_max_pacing_rate, sk->sk_pacing_rate,
            tc_tx[0],tc_tx[1],tc_tx[2],tc_tx[3],tc_tx[4],tc_tx[5],tc_tx[6]);
    info->tcpi_state = inet_sk_state_load(sk);''')])
