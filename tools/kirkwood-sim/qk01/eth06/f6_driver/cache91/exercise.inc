/* SPDX-License-Identifier: GPL-2.0-only */
#undef ktime_get_ns
#define barrier() ((void)0)
#define system_state 1
#define SYSTEM_RUNNING 1
#define NETREG_REGISTERED 0
#define ARRAY_SIZE(x) (sizeof(x)/sizeof(*(x)))
#define HZ 100
static struct { unsigned long ticks_per_jiffy; } arm_delay_ops = {2000000};
struct device { struct mv643xx_eth_private *mp; };
struct device_attribute { int unused; };
#define netdev_priv(d) ((d)->priv)
#define to_net_dev(d) ((d)->mp->dev)
static bool admin = true, busy;
#define capable(x) admin
#define rtnl_trylock() (!busy)
#define rtnl_unlock() ((void)0)
#define sysfs_emit_at(b,i,...) snprintf((b)+(i),4096-(i),__VA_ARGS__)
#define sysfs_emit(b,...) sysfs_emit_at(b,0,__VA_ARGS__)
#define mutex_lock(lock) ((void)0)
#define mutex_unlock(lock) ((void)0)
#define local_bh_disable() ((void)0)
#define local_bh_enable() ((void)0)
static int f25_prepared, f25_readers, mv_f25_active;
#include "controls.h"

static unsigned diag;
static void check_controls(void)
{
	struct net_device n = { .ifindex=8 };
	struct mv643xx_eth_private p = { .dev=&n, .t_clk=200000000 };
	struct device d = {&p};
	char buf[4096];
	struct c91_turn *t = &p.cache91.rx;
	struct page_frag_cache frag = { .size=32768 };
	n.priv = &p;
	assert(f6_cache91_stats_show(&d,NULL,buf)==-ENODATA);
	admin = false;
	assert(f6_cache91_store(&d,NULL,"1",1)==-EPERM);
	admin = true;
	busy = true;
	assert(f6_cache91_store(&d,NULL,"1",1)==-EBUSY);
	busy = false;
	assert(c91_set(&p,"1x",2)==-EINVAL && c91_set(&p,"7",1)==-EINVAL);
	assert(f6_cache91_store(&d,NULL,"3\n",2)==2);
	assert(c91_set(&p,"3",1)==0 && p.cache91.generation==1);
	assert(c91_set(&p,"2",1)==-EBUSY && !dev.cache91.live);
	assert(f6_set(&p,"111",3)==-EBUSY && !f6_set(&p,"000",3));
	assert(f6_cache91_stats_show(&d,NULL,buf)==-EBUSY);
	assert(f6_cache91_show(&d,NULL,buf)==2 && !strcmp(buf,"3\n"));
	assert(cache90_enter(&t->base,0));
	for (int i=0; i<18; i++)
		assert(c91_frag(&frag,1824,0));
	assert(t->pages==18 && t->first==1 && t->roll==1 && t->changed==1);
	assert(t->boundary.count==1 && t->boundary.total==1);
	no_page = true;
	assert(!c91_frag(&frag,1824,0));
	no_page = false;
	frag.offset=0;
	frag.size=4096;
	frag.pfmemalloc=1;
	assert(c91_frag(&frag,1824,0));
	assert(t->miss==1 && t->small==1 && t->emergency==1);
	hard=true;
	assert(c91_frag(&frag,1824,0) && t->pages==20);
	hard=false;
	cache90_leave(&t->base);
	assert(!c91_set(&p,"0",1) && !c91_set(&p,"0",1));
	assert(f6_cache91_stats_show(&d,NULL,buf)>0 && strstr(buf,"rx 20 1 1 2 2 1 1 "));
	mv_f25_active=1;
	assert(f6_set(&p,"111",3)==-EBUSY);
	assert(!c91_set(&p,"1",1) && !c91_set(&p,"0",1));
	mv_f25_active=0;
	assert(!f6_set(&p,"111",3));
	assert(!c91_set(&p,"4",1) && p.cache91.generation==3 && !t->pages);
	stamp=UINT32_MAX;
	assert(cache90_enter(&t->base,0));
	cache90_leave(&t->base);
	assert(t->pair.count==1 && t->pair.total==1 && !t->pair.errors);
	no_time=true;
	t->pair.skip=0;
	assert(cache90_enter(&t->base,0));
	cache90_leave(&t->base);
	assert(t->pair.count==1 && t->pair.errors==1);
	no_time=false;
	assert(!c91_set(&p,"0",1));
	memset(&p.cache91,255,sizeof(p.cache91));
	p.cache91.live=0;
	p.cache91.tx.mode=p.cache91.rx.mode=2;
	int count=f6_cache91_stats_show(&d,NULL,buf);
	assert(count>2200 && count<4096 && buf[count-1]=='\n');
}
