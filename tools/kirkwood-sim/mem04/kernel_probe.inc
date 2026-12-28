/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Only for one serialized QK-TCP transfer in a disposable UP guest. */
#include <linux/proc_fs.h>
#include <linux/seq_file.h>
struct m4_skb {
	u32 seq, len, truesize, data_len, headroom, end, frags, packets;
};
struct m4_edge {
	u32 sndbuf, queued, una, nxt, write, wnd, max_window, cwnd;
	u32 lowat, effective, shrink, count, rtx;
	struct m4_skb skbs[512];
};
struct m4_return {
	u32 call, requested, copied, site, goal, mss;
	int wait, ret;
	struct m4_edge before, after;
};
static struct m4_return m4_rows[2];
static u32 m4_port, m4_base, m4_call;

static void m4_begin(struct sock *sk)
{
	u32 port = ntohs(inet_sk(sk)->inet_dport);
	if (port < 10001 || port > 10029)
		return;
	if (port != m4_port) {
		m4_rows[0].call = m4_rows[1].call = 0;
		m4_call = 0;
		m4_port = port;
		m4_base = tcp_sk(sk)->write_seq;
	}
	m4_call++;
}

static void m4_record(struct m4_edge *e, const struct sk_buff *skb)
{
	u32 i = e->count++;
	if (i >= ARRAY_SIZE(e->skbs))
		return;
	e->skbs[i] = (struct m4_skb) {
		TCP_SKB_CB(skb)->seq - m4_base, skb->len, skb->truesize,
		skb->data_len, skb_headroom(skb), skb_end_offset(skb),
		skb_shinfo(skb)->nr_frags, tcp_skb_pcount(skb)
	};
}

static void m4_snapshot(struct sock *sk, struct m4_edge *e)
{
	struct tcp_sock *tp = tcp_sk(sk);
	struct sk_buff *skb;
	e->sndbuf = sk->sk_sndbuf;
	e->queued = sk->sk_wmem_queued;
	e->una = tp->snd_una - m4_base;
	e->nxt = tp->snd_nxt - m4_base;
	e->write = tp->write_seq - m4_base;
	e->wnd = tp->snd_wnd;
	e->max_window = tp->max_window;
	e->cwnd = tcp_snd_cwnd(tp);
	e->lowat = tp->notsent_lowat;
	e->effective = tcp_notsent_lowat(tp);
	e->shrink = sock_net(sk)->ipv4.sysctl_tcp_shrink_window;
	e->count = 0;
	for (skb = tcp_rtx_queue_head(sk); skb; skb = skb_rb_next(skb))
		m4_record(e, skb);
	e->rtx = e->count;
	skb_queue_walk(&sk->sk_write_queue, skb)
		m4_record(e, skb);
}

static struct m4_return *m4_save(struct sock *sk, int site, int goal,
				int mss, size_t size, int copied, long timeo)
{
	struct m4_return *r = &m4_rows[!copied];
	if (timeo || r->call || !m4_port || ntohs(inet_sk(sk)->inet_dport) != m4_port)
		return NULL;
	r->call = m4_call;
	r->requested = size;
	r->copied = copied;
	r->site = site;
	r->goal = goal;
	r->mss = mss;
	m4_snapshot(sk, &r->before);
	return r;
}

static int m4_end(struct sock *sk, struct m4_return *r, int ret)
{
	if (r) {
		r->ret = ret;
		m4_snapshot(sk, &r->after);
	}
	return ret;
}

static void m4_dump(struct seq_file *m, struct m4_edge *e)
{
	u32 i;
	seq_printf(m, "M4Q %u %u %u %u %u %u %u %u %u %u %u %u %u\n",
		e->sndbuf, e->queued, e->una, e->nxt, e->write, e->wnd,
		e->max_window, e->cwnd, e->lowat, e->effective, e->shrink,
		e->count, e->rtx);
	for (i = 0; i < min_t(u32, e->count, ARRAY_SIZE(e->skbs)); i++) {
		struct m4_skb *s = &e->skbs[i];
		seq_printf(m, "M4S %u %u %u %u %u %u %u %u\n", s->seq,
			s->len, s->truesize, s->data_len, s->headroom, s->end,
			s->frags, s->packets);
	}
}

static int m4_show(struct seq_file *m, void *unused)
{
	u32 i;
	seq_printf(m, "M4H %u %u %u %u\n", m4_port - 10001, m4_call,
		!!m4_rows[0].call, !!m4_rows[1].call);
	for (i = 0; i < ARRAY_SIZE(m4_rows); i++) {
		struct m4_return *r = &m4_rows[i];
		if (!r->call)
			continue;
		seq_printf(m, "M4R %u %u %u %u %u %u %d %d\n", r->call,
			r->requested, r->copied, r->site, r->goal, r->mss,
			r->wait, r->ret);
		m4_dump(m, &r->before);
		m4_dump(m, &r->after);
	}
	return 0;
}

static int __init m4_init(void)
{
	return proc_create_single("mem04", 0400, NULL, m4_show) ? 0 : -ENOMEM;
}
late_initcall(m4_init);
