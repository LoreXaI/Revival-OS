/* Supplemental UP/PREEMPT_NONE laboratory observer. IPv4/TCP only.
 * One fixed flow per port in init_net, exact four-tuple, no data export
 * except relative metadata. IRQ and NAPI contexts can nest on this CPU.
 */
#ifdef CONFIG_MV643XX_ETH_F25
#if !defined(CONFIG_PREEMPT_NONE) || !defined(CONFIG_PROC_FS) || defined(CONFIG_CPU_BIG_ENDIAN)
#error "F25 requires the H3 UP PREEMPT_NONE LE profile with procfs"
#endif
#include <linux/proc_fs.h>
#include <linux/vmalloc.h>
#include <net/tcp.h>
#define F25_TAIL 64
struct f25_event {
	u64 ns;
	u32 poll, irq, seq, ack, length, tag;
};
struct f25_bank {
	struct f25_event *data;
	u32 capacity, seen, poll, irq, errors, unanchored;
	int target;
	u32 local, peer, lbase, pbase;
	u16 lp, pp;
	bool anchored;
};
static struct f25_bank f25_b[2];
static bool f25_auto, f25_wrap, f25_trigger, f25_prepared, f25_done;
static unsigned int f25_tail, f25_readers;
static DEFINE_MUTEX(f25_lock);
bool mv_f25_active;

/* Counters in the hot path are serialized on this UP build. Never hold
 * the IRQ mask across packet inspection, allocation, or user access. */
static noinline void f25_put(struct f25_bank *b, u32 kind, u32 seq, u32 ack,
			      u32 length, u32 detail)
{
	unsigned long flags;
	struct f25_event *e;

	local_irq_save(flags);
	if (!READ_ONCE(mv_f25_active))
		goto end;
	if (kind == 1)
		b->irq++;
	if (kind == 2)
		b->poll++;
	if (f25_wrap || b->seen < b->capacity) {
		e = &b->data[b->seen & (b->capacity - 1)];
		e->ns = ktime_get_ns();
		e->poll = b->poll;
		e->irq = b->irq;
		e->seq = seq;
		e->ack = ack;
		e->length = length;
		e->tag = kind << 24 | detail;
	}
	if (++b->seen == U32_MAX) {
		b->errors++;
		WRITE_ONCE(mv_f25_active, false);
	} else if (f25_trigger) {
		if (!--f25_tail)
			WRITE_ONCE(mv_f25_active, false);
	} else if (f25_auto && kind == 7) {
		f25_trigger = true;
		f25_tail = F25_TAIL;
	}
end:
	local_irq_restore(flags);
}

static inline struct f25_bank *f25_match(struct net_device *dev)
{
	if (likely(!READ_ONCE(mv_f25_active)) ||
	    !net_eq(dev_net(dev), &init_net))
		return NULL;
	if (dev->ifindex == f25_b[0].target)
		return &f25_b[0];
	if (dev->ifindex == f25_b[1].target)
		return &f25_b[1];
	return NULL;
}

static noinline void f25_packet(struct net_device *dev, struct sk_buff *skb, bool tx)
{
	struct f25_bank *b = f25_match(dev);
	int off = tx ? ETH_HLEN : 0;
	struct iphdr ip;
	struct tcphdr tcp;
	u32 ih, th, total, seq, ack, flags, segs;

	if (!b || skb->protocol != htons(ETH_P_IP))
		return;
	if (skb_copy_bits(skb, off, &ip, sizeof(ip)))
		goto bad;
	if (ip.protocol != IPPROTO_TCP ||
	    ntohl(tx ? ip.saddr : ip.daddr) != b->local ||
	    ntohl(tx ? ip.daddr : ip.saddr) != b->peer)
		return;
	ih = ip.ihl * 4;
	total = ntohs(ip.tot_len);
	if (ip.version != 4 || ih < sizeof(ip) || ip_is_fragment(&ip) ||
	    total < ih + sizeof(tcp) || total > skb->len - off ||
	    skb_copy_bits(skb, off + ih, &tcp, sizeof(tcp)))
		goto bad;
	if (ntohs(tx ? tcp.source : tcp.dest) != b->lp ||
	    ntohs(tx ? tcp.dest : tcp.source) != b->pp)
		return;
	th = tcp.doff * 4;
	if (th < sizeof(tcp) || total < ih + th)
		goto bad;
	if (!tcp.ack || tcp.syn || tcp.fin || tcp.rst)
		goto bad;
	seq = ntohl(tcp.seq);
	ack = ntohl(tcp.ack_seq);
	if (!b->anchored) {
		b->lbase = tx ? seq : ack;
		b->pbase = tx ? ack : seq;
		b->anchored = true;
	}
	flags = ((u8 *)&tcp)[13];
	segs = tx && skb_is_gso(skb) ? skb_shinfo(skb)->gso_segs : 1;
	f25_put(b, tx ? 5 : 4, seq - (tx ? b->lbase : b->pbase),
		ack - (tx ? b->pbase : b->lbase), total - ih - th, flags << 16 | segs);
	return;
bad:
	b->errors++;
}

void mv_f25_retransmit(struct sock *, struct sk_buff *, int, int, bool);
void mv_f25_retransmit(struct sock *sk, struct sk_buff *skb, int segs, int result, bool after)
{
	int i;

	if (sk->sk_family != AF_INET || !net_eq(sock_net(sk), &init_net))
		return;
	for (i = 0; i < 2; i++) {
		struct f25_bank *b = &f25_b[i];

		if (!b->target || b->local != ntohl(sk->sk_rcv_saddr) ||
		    b->peer != ntohl(sk->sk_daddr) || b->lp != sk->sk_num ||
		    b->pp != ntohs(sk->sk_dport))
			continue;
		if (!b->anchored) {
			b->unanchored++;
			return;
		}
		if (segs <= 0 || segs > U16_MAX || !skb->len) {
			b->errors++;
			return;
		}
		f25_put(b, after ? 7 : 6, TCP_SKB_CB(skb)->seq - b->lbase,
			after ? (u32)result : 0, skb->len,
			(u32)inet_csk(sk)->icsk_ca_state << 16 | segs);
		return;
	}
}

static void f25_clear(struct f25_bank *b)
{
	struct f25_event *p = b->data;
	u32 cap = b->capacity;

	memset(b, 0, sizeof(*b));
	b->data = p;
	b->capacity = cap;
}

static int f25_args(const char *s, u32 *out, int room)
{
	char buf[160], *p = buf, *arg;
	int n = 0;

	if (strscpy(buf, s, sizeof(buf)) < 0)
		return -EINVAL;
	while ((arg = strsep(&p, ",")) != NULL) {
		if (n >= room || kstrtou32(arg, 10, &out[n++]))
			return -EINVAL;
	}
	return n;
}

static bool f25_capacity(u32 n)
{
	return !n || n == 4096 || n == 16384 || n == 32768 || n == 65536;
}

/* Parameter callbacks serialize with each other. An open binary reader
 * pins the frozen generation until proc_release. Never allocate in hot paths. */
static int f25_sizes_set(const char *s, const struct kernel_param *kp)
{
	u32 v[5];
	void *p[4] = {};
	int i, rc, n = f25_args(s, v, ARRAY_SIZE(v));

	if (system_state != SYSTEM_RUNNING)
		return -EBUSY;
	if (!(n == 1 && !v[0]) && !(n == 5 && v[4] <= 1))
		return -EINVAL;
	mutex_lock(&f25_lock);
	rc = -EBUSY;
	if (f25_readers || t0_stride || t0_pending || mv_f25_active)
		goto out;
	if (n == 1) {
		t0_period = 0;
		for (i = 0; i < 2; i++) {
			vfree(t0_banks[i].large);
			vfree(f25_b[i].data);
			memset(&t0_banks[i], 0, sizeof(t0_banks[i]));
			memset(&f25_b[i], 0, sizeof(f25_b[i]));
		}
		f25_auto = f25_prepared = f25_done = f25_trigger = f25_wrap = false;
		f25_tail = 0;
		rc = 0;
		goto out;
	}
	if (f25_prepared)
		goto out;
	rc = -EINVAL;
	if (!(v[0] | v[1] | v[2] | v[3]) || (v[3] && !v[2]))
		goto out;
	for (i = 0; i < 4; i++)
		if (!f25_capacity(v[i]) && !(i >= 2 && (v[i] == 131072 ||
				v[i] == 262144 || v[i] == 524288)))
			goto out;
	if (v[2] + v[3] > 524288)
		goto out;
	rc = -ENOMEM;
	for (i = 0; i < 4; i++) {
		size_t bytes = (size_t)v[i] * (i < 2 ? sizeof(struct t0_sample) :
							 sizeof(struct f25_event));

		if (!bytes)
			continue;
		p[i] = vzalloc(bytes);
		if (!p[i]) {
			while (i--)
				vfree(p[i]);
			goto out;
		}
	}
	t0_period = 0;
	for (i = 0; i < 2; i++) {
		t0_banks[i].large = p[i];
		t0_banks[i].capacity = v[i];
		f25_b[i].data = p[i+2];
		f25_b[i].capacity = v[i+2];
	}
	f25_prepared = true;
	f25_wrap = v[4];
	rc = 0;
out:
	mutex_unlock(&f25_lock);
	return rc;
}

static int f25_sizes_get(char *buf, const struct kernel_param *kp)
{
	return scnprintf(buf, PAGE_SIZE, "%u %u %u %u %u\n",
		t0_banks[0].capacity, t0_banks[1].capacity,
		f25_b[0].capacity, f25_b[1].capacity, f25_wrap);
}

static int f25_set(const char *s, const struct kernel_param *kp)
{
	int i, n, rc;
	u32 v[11];
	unsigned long flags;

	n = f25_args(s, v, ARRAY_SIZE(v));
	if (n == 1 && !v[0]) {
		WRITE_ONCE(mv_f25_active, false);
		return 0;
	}
	if ((n != 6 && n != 11) || (v[0] != 1 && v[0] != 2))
		return -EINVAL;
	for (i = 1; i < n; i += 5)
		if (!v[i] || v[i] > INT_MAX || !v[i+1] || !v[i+2] ||
		    !v[i+3] || !v[i+4] || v[i+3] > U16_MAX || v[i+4] > U16_MAX)
			return -EINVAL;
	if (n == 11 && (v[1] == v[6] || !memcmp(v+2, v+7, 4*sizeof(u32))))
		return -EINVAL;
	mutex_lock(&f25_lock);
	rc = -EBUSY;
	if (mv_f25_active || f25_readers || f25_done)
		goto out;
	rc = -EINVAL;
	if (!f25_b[0].capacity || ((n == 11) != !!f25_b[1].capacity))
		goto out;
	local_irq_save(flags);
	for (i = 0; i < 2; i++) {
		u32 *p = v + 1 + 5*i;
		struct f25_bank *b = &f25_b[i];

		f25_clear(b);
		if (!b->capacity)
			continue;
		b->target = p[0];
		b->local = p[1];
		b->peer = p[2];
		b->lp = p[3];
		b->pp = p[4];
	}
	f25_auto = v[0] == 1;
	f25_trigger = false;
	f25_tail = 0;
	f25_done = true;
	WRITE_ONCE(mv_f25_active, true);
	local_irq_restore(flags);
	rc = 0;
out:
	mutex_unlock(&f25_lock);
	return rc;
}

static int f25_get(char *buf, const struct kernel_param *kp)
{
	int n = 0, i;

	if (!f25_done || mv_f25_active)
		return -EBUSY;
	for (i = 0; i < 2; i++) {
		struct f25_bank *b = &f25_b[i];
		u32 saved = min(b->capacity, b->seen);

		if (b->target)
			n += scnprintf(buf+n, PAGE_SIZE-n,
				"f25-v2 %d %u %u %u %u %u %u %u %u %u %u\n",
				i, b->capacity, b->seen, saved, b->seen - saved,
				b->unanchored, b->errors, f25_wrap, f25_trigger, f25_tail, f25_auto);
	}
	return n;
}
static const struct kernel_param_ops f25_ops = { .get = f25_get, .set = f25_set };
static const struct kernel_param_ops f25_sizes_ops = { .get = f25_sizes_get, .set = f25_sizes_set };
module_param_cb(f25_capture, &f25_ops, NULL, 0600);
module_param_cb(f25_sizes, &f25_sizes_ops, NULL, 0600);
#endif
