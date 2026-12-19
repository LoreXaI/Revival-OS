/* Exercise the real control callbacks, ring wrap, sampling and reporting. */
static void controls(void)
{
    char page[PAGE_SIZE];
    reset();
    assert(!t0_ops.set("0",NULL));
    assert(!t0_enter(&p, 0) && !ticks);
    assert(t0_ops.set("3",NULL)==-EINVAL);
    t0_ifindex=2;
    assert(!t0_ops.set("3",NULL) && t0_ops.set("1",NULL)==-EBUSY);
    dev.ifindex=t0_ifindex=3;
    assert(!t0_enter(&p, 0) && !ticks);
    dev.ifindex=2;
    struct t0_sample *s=t0_enter(&p, 0);
    assert(s && t0_ops.get(page,NULL)==-EBUSY);
    assert(!t0_ops.set("0",NULL));
    assert(t0_ops.get(page,NULL)==-EBUSY && t0_ops.set("3",NULL)==-EBUSY);
    t0_finish(s);
    t0_ifindex=2;
    assert(!t0_ops.set("3",NULL));
    for (unsigned k=0;k<769;k++)
        assert(!mv643xx_eth_poll(&p.napi,0));
    assert(t0_seen==769 && t0_used==256 && t0_lost==1 && t0_slots[255].id==766);
    assert(!t0_ops.set("0",NULL));
    t0_offset=256;
    assert(t0_ops.get(page,NULL)==-ERANGE);
    t0_offset=252;
    int n=t0_ops.get(page,NULL);
    assert(n>0 && n<PAGE_SIZE && !memcmp(page,"t0-v1 3 769 256 1 0\n",20));
    assert(!t0_ops.set("1",NULL));
    assert(!mv643xx_eth_poll(&p.napi,0));
    add_tx(0,0);
    start();
    p.napi.missed=true;
    add_tx(0,1);
    budget_now=64;
    assert(!mv643xx_eth_poll(&p.napi,64));
    assert(armed==1 && !accepts && t0_slots[1].reads==2);
    assert(!t0_ops.set("0",NULL));
    n=t0_ops.get(page,NULL);
    assert(n>0 && n<PAGE_SIZE);
    fwrite(page,1,n,stdout);
    calls=0;
}
