/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Serial, two isolated UP guests. Never linked into an installed kernel. */
#include <linux/ktime.h>
struct ab_row {
	u64 ns;
	u32 una, nxt, write, sndbuf, queued, cwnd, flight, max_window;
	u32 backlog, nospace, locked, tail, detail, detail2;
	char tag;
};
static struct ab_row ab_data[512];
static struct sock *ab_sk;
static u32 ab_count, ab_mode;
static u64 ab_t0;
static bool ab_paused;

void ab_mark(const struct sock *sk, char tag, u32 detail, u32 detail2);
void ab_mark(const struct sock *sk, char tag, u32 detail, u32 detail2)
{
	const struct tcp_sock *tp;
	struct ab_row *r;
	unsigned long flags;
	const struct sk_buff *tail;
	if (sk != ab_sk)
		return;
	local_irq_save(flags);
	if (ab_count >= ARRAY_SIZE(ab_data)) {
		ab_count = ARRAY_SIZE(ab_data)+1;
		local_irq_restore(flags);
		return;
	}
	tp = tcp_sk(sk);
	r = &ab_data[ab_count++];
	r->tag = tag;
	r->ns = ktime_get_ns() - ab_t0;
	r->una = tp->snd_una - m4_base;
	r->nxt = tp->snd_nxt - m4_base;
	r->write = tp->write_seq - m4_base;
	r->sndbuf = sk->sk_sndbuf;
	r->queued = sk->sk_wmem_queued;
	r->cwnd = tcp_snd_cwnd(tp);
	r->flight = tcp_packets_in_flight(tp);
	r->max_window = tp->max_window;
	r->backlog = sk->sk_backlog.len;
	r->nospace = !!test_bit(SOCK_NOSPACE, &sk->sk_socket->flags);
	r->locked = !!(sk->sk_userlocks & SOCK_SNDBUF_LOCK);
	tail = skb_peek_tail(&sk->sk_write_queue);
	r->tail = tail ? tail->len : 0;
	r->detail = tag == 'A' ? detail - m4_base : detail;
	r->detail2 = detail2;
	if (tag == 'O')
		ab_sk = NULL;
	local_irq_restore(flags);
}

static bool ab_intervene(struct sock *sk)
{
	u64 until;
	bool drained;
	if (sk != ab_sk || ab_paused ||
	    !(ab_mode == 2 || ab_mode == 3 || ab_mode == 5) ||
	    tcp_sk(sk)->snd_nxt == m4_base)
		return false;
	ab_paused = true;
	ab_mark(sk, 'P', 0, 0);
	until = ktime_get_ns() + 6000000;
	while (ktime_get_ns() < until)
		cpu_relax();
	ab_mark(sk, 'I', 0, 0);
	if (ab_mode != 5)
		return false;
	drained = sk_flush_backlog(sk);
	ab_mark(sk, 'J', drained, 0);
	return drained;
}

static void ab_show(struct seq_file *m)
{
	u32 i;
	seq_printf(m, "ABH %u %u\n", m4_port - 10001, ab_count);
	for (i = 0; i < min_t(u32, ab_count, ARRAY_SIZE(ab_data)); i++) {
		const struct ab_row *r = &ab_data[i];
		seq_printf(m, "ABE %c %llu %u %u %u %u %u %u %u %u %u %u %u %u %u %u\n",
			   r->tag, r->ns, r->una, r->nxt, r->write, r->sndbuf,
			   r->queued, r->cwnd, r->flight, r->max_window,
			   r->backlog, r->nospace, r->locked, r->tail, r->detail, r->detail2);
	}
}
