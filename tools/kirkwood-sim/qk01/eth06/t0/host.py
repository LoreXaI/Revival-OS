"""Differential replay. Run in scratch dir, with historic C0/T0 git archive."""
import sys, tempfile, subprocess, runpy, hashlib
from pathlib import Path
src=Path(sys.argv[1]).resolve()
E=Path('historic/docs/evidence/v1.91-rc1/tools/ethernet/eth-t0').resolve()
sys.path.insert(0,str(E))
A=runpy.run_path(str(E/'check.py'))
C=A['C2']
API=A['API']
orig=Path('H3.c').read_text()
t0=Path('T0.c').read_text()
insert=Path('t0.inc').read_text()
assert t0.count(insert)==1
pfx='''#define noinline __attribute__((noinline))
#define local_bh_disable() do {} while(0)
#define local_bh_enable() do {} while(0)
#include "t0-host.h"
#include "extra.h"
'''
controls=Path('causes.inc').read_text()+'''
static void controls(void) {
    char page[PAGE_SIZE];
    causes();
    reset();
    assert(!t0_ops.set("0",NULL));
    assert(!t0_match(&dev) && !ticks);
    assert(t0_ops.set("1",NULL)==-EINVAL);
    t0_peer=t0_ifindex=2;
    assert(t0_ops.set("1",NULL)==-EINVAL);
    t0_peer=3;
    assert(!t0_ops.set("3",NULL) && t0_ops.set("1",NULL)==-EBUSY);
    dev.ifindex=4;
    assert(!t0_match(&dev));
    dev.ifindex=2;
    assert(t0_match(&dev)==t0_banks);
    assert(mv643xx_eth_irq(0,&dev)==IRQ_NONE);
    for(unsigned i=0;i<769;i++) assert(!mv643xx_eth_poll(&p.napi,0));
    assert(t0_ops.get(page,NULL)==-EBUSY);
    dev.ifindex=3;
    assert(mv643xx_eth_irq(0,&dev)==IRQ_NONE);
    p.oom=1;p.rx_oom.due=42;
    for(unsigned i=0;i<30;i++) assert(!mv643xx_eth_poll(&p.napi,0));
    assert(p.oom && p.rx_oom.due==42 && !t0_banks[1].total.failed);
    assert(!t0_ops.set("0",NULL) && !t0_pending);
    assert(t0_banks[0].lost==1 && t0_banks[0].slots[255].id==766);
    assert(t0_banks[1].used==10 && !t0_banks[1].lost);
    t0_offset=256;
    assert(t0_ops.get(page,NULL)==-ERANGE);
    for(t0_port=0;t0_port<2;t0_port++)
        for(t0_offset=0;t0_offset<t0_banks[t0_port].used;t0_offset+=2) {
            int n=t0_ops.get(page,NULL);
            assert(n>0 && n<PAGE_SIZE);
            fwrite(page,1,n,stderr);
        }
    assert(t0_ops.get(page,NULL)==-ERANGE);
    reset();
    assert(!t0_ops.set("1",NULL));
    assert(!mv643xx_eth_poll(&p.napi,0));
    add_tx(0,0);
    start();
    p.napi.missed=true;
    add_tx(0,1);
    dev.q[0].stopped=true;
    budget_now=64;
    assert(!mv643xx_eth_poll(&p.napi,64));
    assert(t0_banks[0].total.wake_locks==1 && t0_banks[0].total.wakes==1 && t0_banks[0].slots[1].locks==queue_locks);
    assert(armed==1 && !accepts && t0_banks[0].total.denied==1 && t0_banks[0].slots[1].reads==2);
    assert(!t0_ops.set("0",NULL));
    int n=t0_ops.get(page,NULL);
    assert(n>0 && n<PAGE_SIZE);
    fwrite(page,1,n,stderr);
    reset();
    assert(!t0_ops.set("1",NULL));
    p.rxq[0].rx_desc_count--;
    mock_map_fail=1;
    assert(!rxq_refill(&p.rxq[0],1));
    assert(t0_banks[0].total.rx_map_fail==1 && !t0_banks[0].total.rx_map_ok);
    assert(p.oom && p.work_rx_refill==1 && p.rxq[0].rx_desc_count==127);
    mock_map_fail=0;
    assert(!t0_ops.set("0",NULL));
    calls=0;
}
'''
def run(tmp,name,host,enable):
    host=host.replace('struct net_device {','struct net_device { int ifindex;').replace("typedef uint64_t u64;", "typedef unsigned long long u64;")
    file=tmp/(name+'.c')
    file.write_text(host)
    cmd=API['CC']+['-I',str(tmp),'-I',str(E),'-Wno-unused-function','-DC1=1','-DC2=1','-DSTAGE_R4']
    if enable: cmd.append('-DCONFIG_MV643XX_ETH_T0')
    subprocess.run([*cmd,file,'-o',tmp/name],check=True)
    obj=subprocess.run([tmp/name],stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=10)
    if obj.returncode: print(obj.stderr.decode()[-1500:]); obj.check_returncode()
    if name=='ring' and enable is True:
        Path('mock.txt').write_bytes(obj.stderr)
        print(obj.stderr.decode().splitlines()[-1])
    return obj.stdout
def histories(tmp,s,enabled):
    (tmp/'extra.h').write_text(insert if s==t0 else '')
    out=API['propagation']['extract'](s,True)
    if s==t0:
        out['driver.h']=out['driver.h'][:out['driver.h'].index('static int mv643xx_eth_poll(')] + s[s.index('#ifdef CONFIG_MV643XX_ETH_T0\nstatic noinline int t0_poll_body'):s.index('static inline void oom_timer_wrapper(')]
    for k,v in out.items(): (tmp/k).write_text(v)
    main=(API['IRQ']/'propagation.c').read_text()
    main=main.replace('#include "driver.h"',pfx+'#include "driver.h"\n#undef writel')
    main=main.replace('port = (struct mv643xx_eth_private) {','port = (struct mv643xx_eth_private) { .base=fake_base, .dev=&dev,')
    if enabled is True: main=main.replace('int main(void)\n{','int main(void)\n{\n t0_ifindex=dev.ifindex=2; assert(!t0_ops.set("1",NULL));')
    irqs=run(tmp,'orion',main,enabled)
    C['prepare_headers'](s,tmp)
    (tmp/'c0.h').write_text('')
    host=A['ring_host']()
    host=host.replace('#include "helpers.h"',pfx+'''static int mock_map_fail;
#define dma_mapping_error(...) mock_map_fail
#define dev_kfree_skb_any(skb) ((void)(skb))
#define ETH_HLEN 14
#include "helpers.h"''')
    host=host.replace('p.dev = &dev;', 'p.dev = &dev; p.base = fake_base; dev.ifindex=2;')
    if enabled is True:
        host=host.replace('    reset();','    reset();\n    assert(!t0_ops.set("1",NULL));')
        host=host.replace('    printf("%d %d','''    assert(!t0_ops.set("0",NULL));
    struct t0_bank *b=t0_banks;
    assert(!t0_pending && b->seen==(unsigned)polls && b->total.polls==b->seen);
    assert(b->total.polls==b->total.zero+b->total.repoll+b->total.complete);
    assert(b->total.tx==(unsigned)nt && b->total.rx==(unsigned)nr && b->total.refill==(unsigned)nr);
    assert(b->total.failed+b->total.refill==alloc_attempts && b->total.failed==b->total.rx_alloc_fail);
    assert(b->total.wakes==(unsigned)wakes);
    assert(b->total.rx_map_ok==b->total.refill && b->total.unmap_rx==b->total.rx);
    assert(b->total.tx==b->total.unmap_single && !b->total.forced);
    assert(b->total.ie_normal==b->total.tx && !b->total.ie_forced && !b->total.ie_missing_skb);
    unsigned irqsum=0,np=0;
    for(int j=0;j<17;j++) {
        irqsum += b->total.irq_cause[j];
        np += b->total.poll_cause[j];
    }
    assert(irqsum==t0_irqs[0]-t0_start[0] && b->total.poll_cause[0]==b->total.complete);
    unsigned reads=0;
    for(unsigned j=0;j<b->used;j++) reads+=b->slots[j].reads;
    assert(reads==np);
    assert(b->total.kicked+b->total.reclaim_locks+b->total.wake_locks==queue_locks);
    u64 sum=0;
    for(int i=0;i<8;i++) sum+=b->total.drain[i];
    assert(sum==b->total.reclaim_locks);
    printf("%d %d''')
        host=host.replace('    assert(ret>=0','''    const struct t0_sample *s=&t0_banks[0].slots[polls-1];
    assert(s->budget==(unsigned)budget && s->links==(unsigned)initial);
    assert(s->tx==(unsigned)(txdone-tx_start) && s->rx==(unsigned)(dev.stats.rx_packets-rx_start));
    assert(s->refill==(unsigned)(refs-ref_start) && s->failed==!!p.oom && s->pair==1);
    assert(!!s->write==(ret<budget) && !!s->accepted==(ret<budget) && s->returned>s->tail);
    if(ret<budget) assert(s->request<s->result && s->result<s->write && s->write<s->tail);
    assert(ret>=0''')
        host=host.replace('int main(void)\n{', controls+'\nint main(void)\n{\n controls();')
    if enabled=='runtime-off':
        host=host.replace('    return 0;\n}', '    assert(!ticks); return 0;\n}')
    return irqs,run(tmp,'ring',host,enabled)
with tempfile.TemporaryDirectory(dir='.') as tmp:
    tmp=Path(tmp).resolve()
    API['write_core'](src,tmp)
    baseline=histories(tmp,orig,False)
    for armed in (False,'runtime-off',True):
        trial=histories(tmp,t0,armed)
        assert trial==baseline
        print('T0 compiled',armed,[(len(v.splitlines()),hashlib.sha256(v).hexdigest()) for v in trial])
