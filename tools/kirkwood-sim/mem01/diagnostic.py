"""MEM-T0 layer on the pinned ETH-T0 input. UP, no netpoll, built-in drivers."""
from pathlib import Path
import difflib,sys

HERE=Path(__file__).resolve().parent

def sub(src,old,new):
    if src.count(old)!=1:
        raise ValueError(f"source drift {old!r} count={src.count(old)}")
    return src.replace(old,new)

def instrument(src,pool):
    hook=(HERE/"mem_t0.inc").read_text()
    if pool:
        hook="#define MT_POOL\n"+hook
    mark="static int rxq_process(struct rx_queue *rxq, int budget)"
    src=sub(src,mark,hook+"\n"+mark)
    mark="\t\tnapi_gro_receive(&mp->napi, skb);"
    arg="rxq->pool && skb->pp_recycle ? buf : NULL" if pool else "NULL"
    src=sub(src,mark,"#ifdef CONFIG_MV643XX_ETH_MEM_T0\n\t\tmt_deliver(mp, "+arg+");\n#endif\n"+mark)
    mark="\ts = t0_enter(mp, budget);"
    src=sub(src,mark,"#ifdef CONFIG_MV643XX_ETH_MEM_T0\n\tmt_boundary(mp);\n#endif\n"+mark)
    mark="struct t0_cause cause[2];"
    src=sub(src,mark,mark+"\n#ifdef CONFIG_MV643XX_ETH_MEM_T0\n\tu32 irq_delta;\n#endif")
    for mark,line in (("s->entry = ktime_get_ns();","s->irq_delta = kstat_cpu_irqs_sum(0);"),
                      ("s->tail = ktime_get_ns();","s->irq_delta = (u32)kstat_cpu_irqs_sum(0) - s->irq_delta;")):
        src=sub(src,mark,mark+"\n#ifdef CONFIG_MV643XX_ETH_MEM_T0\n\t"+line+"\n#endif")
    mark="module_param_cb(t0_capture, &t0_ops, NULL, 0600);"
    return sub(src,mark,mark+"""
#ifdef CONFIG_MV643XX_ETH_MEM_T0
static int mt_irqs(char *buf, const struct kernel_param *kp)
{
	unsigned int i;
	int n = 0;

	spin_lock_bh(&t0_lock);
	if (!t0_period || t0_stride || t0_pending) {
		spin_unlock_bh(&t0_lock);
		return -EBUSY;
	}
	spin_unlock_bh(&t0_lock);
	if (t0_offset >= ARRAY_SIZE(t0_slots))
		return -ERANGE;
	for (i = t0_offset; i < t0_used && i < t0_offset + 4; i++)
		n += scnprintf(buf+n, PAGE_SIZE-n, "%llu %u\\n",
				t0_slots[i].id, t0_slots[i].irq_delta);
	return n;
}
static const struct kernel_param_ops mt_irq_ops = {.get = mt_irqs};
module_param_cb(mt_irq, &mt_irq_ops, NULL, 0400);
#endif""")

def core(src):
    anchor="static void page_pool_return_page(struct page_pool *pool, netmem_ref netmem);"
    src=sub(src,anchor,anchor+"""
#ifdef CONFIG_MV643XX_ETH_MEM_T0
extern void mv_mem01_return(const struct page_pool *, const struct page *, unsigned int);
#define MT_OBSERVE(p, m, n) do { if (!netmem_is_net_iov(m)) mv_mem01_return((p), netmem_to_page(m), (n)); } while (0)
#else
#define MT_OBSERVE(p, m, n) do { } while (0)
#endif""")
    for mark,add in (
        ("\tbool put;\n\n\tput = true;","\tMT_OBSERVE(pool, netmem, 4);"),
        ("\tpool->alloc.cache[pool->alloc.count++] = netmem;\n\trecycle_stat_inc(pool, cached);","\tMT_OBSERVE(pool, netmem, 2);"),
        ("\tret = !__ptr_ring_produce(&pool->ring, (__force void *)netmem);","\tif (ret)\n\t\tMT_OBSERVE(pool, netmem, 3);"),
        ("\t\t\trecycle_stat_inc(pool, ring_full);\n\t\t\tbreak;\n\t\t}","\t\tMT_OBSERVE(pool, (__force netmem_ref)data[i], 3);"),
        ("unsigned int dma_sync_size, bool allow_direct)\n{\n\tlockdep_assert_no_hardirq();","\tMT_OBSERVE(pool, netmem, 1);")):
        src=sub(src,mark,mark+"\n"+add)
    return src

def patch(tree,pool):
    driver="drivers/net/ethernet/marvell/mv643xx_eth.c"
    for path in [driver]+(["net/core/page_pool.c"] if pool else []):
        before=(tree/path).read_text()
        after=instrument(before,pool) if path==driver else core(before)
        yield from difflib.unified_diff(before.splitlines(True),after.splitlines(True),"a/"+path,"b/"+path)

if __name__=="__main__":
    if len(sys.argv)!=3 or sys.argv[2] not in ("R0","R2"):
        sys.exit("diagnostic.py TREE R0|R2")
    sys.stdout.writelines(patch(Path(sys.argv[1]),sys.argv[2]=="R2"))
