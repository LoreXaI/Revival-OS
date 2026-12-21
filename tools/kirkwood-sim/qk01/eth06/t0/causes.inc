/* Sequential MMIO mock. Test both call sites including unsampled NAPI. */
static void causes(void) {
    t0_ifindex=2;
    for (unsigned which=0;which<2;which++) {
        for (unsigned bits=0;bits<17;bits++) {
            reset();
            assert(!t0_ops.set("3",NULL));
            if (bits&1) reg[INT_CAUSE]|=INT_TX_END_0|(INT_TX_END_0<<7);
            if (bits&2) reg[INT_CAUSE_EXT]|=0x81;
            if (bits&4) reg[INT_CAUSE]|=INT_RX_0|(INT_RX_0<<7);
            if (bits&8) reg[INT_CAUSE_EXT]|=INT_EXT_LINK_PHY;
            if (bits==16) reg[INT_CAUSE_EXT]|=1u<<15;
            reg[INT_CAUSE]|=1u<<31; /* unmasked foreign bit */
            reg[TXQ_COMMAND]=1; /* TX_END0 not actionable */
            if (which)
                assert(mv643xx_eth_collect_events(&p,false,NULL)==!!bits);
            else
                assert(mv643xx_eth_irq(0,&dev)==(bits?IRQ_HANDLED:IRQ_NONE));
            assert(mmio_reads==1U+!!(bits&5)+!!((bits&10)||bits==16));
            assert(mmio_writes==0U+!!(bits&5)+!!(bits&10)+(!which&&bits));
            assert(p.work_tx_end==((bits&1)?128:0));
            assert(p.work_tx==((bits&2)?129:0));
            assert(p.work_rx==((bits&4)?129:0));
            assert(p.work_link==!!(bits&8));
            assert(reg[INT_CAUSE]==(1u<<31));
            assert(reg[INT_CAUSE_EXT]==(bits==16?(1u<<15):0));
            assert(!ticks);
            assert(!t0_ops.set("0",NULL));
            for(unsigned j=0;j<17;j++) {
                assert(t0_banks[0].total.irq_cause[j]==(!which&&j==bits));
                assert(t0_banks[0].total.poll_cause[j]==(which&&j==bits));
            }
        }
    }
    reset();
    assert(!t0_ops.set("1",NULL));
    memset(&t0_banks[0].total, 0xff, sizeof(t0_banks[0].total));
    t0_banks[0].used=2;
    for (unsigned i=0;i<2;i++) {
        struct t0_sample *s=&t0_banks[0].slots[i];
        memset(s,0xff,sizeof(*s));
        s->reason="refill";
    }
    assert(!t0_ops.set("0",NULL));
    char page[PAGE_SIZE];
    int n=t0_ops.get(page,NULL);
    assert(n>0&&n<PAGE_SIZE&&page[n-1]=='\n');
    t0_ifindex=0;
}
