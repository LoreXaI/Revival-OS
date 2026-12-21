"""Generate two self-contained incremental patches on the pinned ETH-T0 driver and Linux TCP sender."""
from pathlib import Path
import sys, hashlib, difflib
here=Path(__file__).resolve().parent
def edit(s,a,b):
    if s.count(a)!=1: raise ValueError((s.count(a),a))
    return s.replace(a,b)
def save(s,t,name):
    n=Path(name).name
    with Path(n).open('x') as out: out.write(t)
    with Path(n+'.patch').open('x') as out: out.write(''.join(difflib.unified_diff(s.splitlines(True),t.splitlines(True),'a/'+name,'b/'+name)))
def opt(c,old=''):
    return '#ifdef CONFIG_MV643XX_ETH_F25\n'+c+'\n'+(('#else\n'+old+'\n') if old else '')+'#endif\n'
def driver(s):
    t=edit(s,'\tstruct t0_sample slots[256];',opt('\tstruct t0_sample *large;\n\tu32 capacity;')+'\tstruct t0_sample slots[256];')
    k='static struct t0_sample *t0_begin'
    t=edit(t,k,(here/'instrument.inc').read_text()+(here/'binary.inc').read_text()+'\n'+k)
    a='''	if (b->used >= ARRAY_SIZE(b->slots)) {
		b->lost++;
		return NULL;
	}
	s = &b->slots[b->used++];'''
    t=edit(t,a,opt('''	if (b->large) {
		if (b->used == b->capacity) {
			b->lost++;
			if (!f25_wrap)
				return NULL;
		} else {
			b->used++;
		}
		s = t0_at(b, b->used - 1);
	} else''')+'''	{
		if (b->used >= ARRAY_SIZE(b->slots)) {
			b->lost++;
			return NULL;
		}
		s = &b->slots[b->used++];
	}''')
    # Pin a frozen generation from open through release. Serialize all
    # state transitions, leaving just the bounded original arm under BH mask.
    start='\tlocal_bh_disable();\n\tif (stride && (t0_ifindex'
    t=edit(t,start,opt('\tmutex_lock(&f25_lock);')+'\tlocal_bh_disable();\n'+opt('''	if (stride && (f25_readers || (f25_prepared && t0_period))) {
		err = -EBUSY;
	} else''')+'\tif (stride && (t0_ifindex')
    t=edit(t,'\tlocal_bh_enable();\n\treturn err;','\tlocal_bh_enable();\n'+opt('\tmutex_unlock(&f25_lock);')+'\treturn err;')
    a='\tif (t0_port >= ARRAY_SIZE(t0_banks) || t0_offset >= 256)'
    t=edit(t,a,opt('''	if (t0_port >= ARRAY_SIZE(t0_banks) ||
	    t0_offset >= (t0_banks[t0_port].capacity ?: 256))''',a).rstrip())
    a='\t\tconst struct t0_sample *s = &b->slots[i];'
    t=edit(t,a,opt('\t\tconst struct t0_sample *s = t0_at(&t0_banks[t0_port], i);',a).rstrip())
    a='\t\tnapi_gro_receive(&mp->napi, skb);'
    t=edit(t,a,opt('''		if (unlikely(READ_ONCE(mv_f25_active)))
			f25_packet(mp->dev, skb, false);''')+a)
    a='\tT0_ADD(dev, xmit, 1);'
    t=edit(t,a,opt('''	if (unlikely(READ_ONCE(mv_f25_active)))
		f25_packet(dev, skb, true);''')+a)
    a='\tt0_irq(dev);'
    t=edit(t,a,opt('''	{
		struct f25_bank *f = f25_match(dev);

		if (f)
			f25_put(f, 1, 0, 0, 0, 0);
	}''')+a)
    a='''	if (!b)
		return t0_poll_body(napi, budget, NULL, NULL);'''
    t=edit(t,a,opt('''	struct f25_bank *f = f25_match(mp->dev);

	if (f)
		f25_put(f, 2, 0, 0, budget, 0);
	if (!b) {
		ret = t0_poll_body(napi, budget, NULL, NULL);
		if (f)
			f25_put(f, 3, 0, 0, ret, 0);
		return ret;
	}''',a).rstrip())
    t=edit(t,'\tt0_pending--;\n','\tt0_pending--;\n'+opt('''	if (f)
		f25_put(f, 3, 0, 0, ret, 0);'''))
    return t
def tcp(s):
    a='#include <net/tcp.h>\n'
    t=edit(s,a,a+opt('''extern bool mv_f25_active;
extern void mv_f25_retransmit(struct sock *, struct sk_buff *, int, int, bool);'''))
    a='\tWRITE_ONCE(tp->bytes_retrans, tp->bytes_retrans + skb->len);\n'
    t=edit(t,a,a+opt('''	if (unlikely(READ_ONCE(mv_f25_active)))
		mv_f25_retransmit(sk, skb, segs, 0, false);'''))
    a='\tif (BPF_SOCK_OPS_TEST_FLAG(tp, BPF_SOCK_OPS_RETRANS_CB_FLAG))'
    return edit(t,a,opt('''	if (unlikely(READ_ONCE(mv_f25_active)))
		mv_f25_retransmit(sk, skb, segs, err, true);''')+a)
if __name__=='__main__':
    d,c=[Path(p).read_text() for p in sys.argv[1:]]
    if hashlib.sha256(d.encode()).hexdigest()!='a894b9a0af02c577bdecca4cf29d3d36c6cd40d5f2bb5ce04a9945c308014d6a':
        raise ValueError('driver')
    if hashlib.sha256(c.encode()).hexdigest()!='56ad53cbb1b75e39cf6ea350a907277ccb66a12ac2a96a96753a61a403e69ed1':
        raise ValueError('TCP source')
    save(d,driver(d),'drivers/net/ethernet/marvell/mv643xx_eth.c')
    save(c,tcp(c),'net/ipv4/tcp_output.c')
