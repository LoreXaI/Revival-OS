
static unsigned cases;

static void trial(int count,int ready,int start,int causes,int status,int incoming,int success) {
    memset(&port,0,sizeof(port));
    port.dev=&dev;port.txq_count=1;port.napi.ready=success;
    port.int_mask=INT_EXT|INT_RX_0|INT_TX_END_0;
    struct tx_queue *q=port.txq;
    q->tx_ring_size=512;q->tx_used_desc=start;q->tx_wake_threshold=147;
    q->tx_desc_count=count;q->tx_curr_desc=(start+count)%512;
    nq0.stopped=count>=295;
    unsigned expected=q->tx_curr_desc*sizeof(struct tx_desc);
    active=status==1;
    ptr=status==2 ? expected^16u : expected;
    mainreg=((causes&1)?INT_TX_END_0:0)|((causes&2)?INT_EXT:0)|((causes&4)?INT_RX_0:0);
    extreg=(causes&2)?1:0;
    freed=pages=singles=rx=returned=rearm=refill=0;
    rx=causes&4?incoming:0;
    int served=rx;
    unsigned old=enable;
    for(int i=0;i<count;i++) {
        int j=(start+i)%512;
        struct tx_desc *d=&q->tx_desc_area[j];
        d->cmd_sts=i>=ready?BUFFER_OWNED_BY_DMA:0;
        if(i==count-1 || (i+1)%75==0) {d->cmd_sts|=TX_ENABLE_INTERRUPT;q->tx_skb++;}
        if(i%2) d->cmd_sts|=TX_LAST_DESC;
        if(i==5) d->cmd_sts|=ERROR_SUMMARY;
        d->buf_ptr=1+i%3;q->tx_desc_mapping[j]=i%3==1;
    }
    assert(mv643xx_eth_collect_events(&port));
    int polls=0;
    for(;;) {
        int before=q->tx_desc_count;
        int n=mv643xx_eth_poll(&port.napi,64);
        assert(++polls<16 && !locked && before-q->tx_desc_count<=64);
        if(n!=64) break;
    }
    assert(returned==served && !refill && rearm==success && !port.work_tx_end);
    int end=(causes&1) && status==2;
    int recovered=(causes&2) || (PROBE && served);
    int cleared=JOINT && (causes&2) && ready==count && count<=16;
    assert(enable-old==(unsigned)(end&&!cleared));
    int used=recovered?ready:0;
    assert(q->tx_desc_count==count-used && q->tx_used_desc==(start+used)%512);
    assert(freed==used/75+(used==count && count%75!=0));
    assert(singles==used/3 && pages==(used+1)/3);
    if(used && count-used<=147)assert(!nq0.stopped);
    /* Late ownership and final interrupt. No further RX or enqueue. */
    for(int i=0;i<count;i++)q->tx_desc_area[(start+i)%512].cmd_sts&=~BUFFER_OWNED_BY_DMA;
    mainreg=INT_EXT;extreg=1;
    assert(mv643xx_eth_collect_events(&port));
    while(mv643xx_eth_poll(&port.napi,64)==64) assert(++polls<32);
    assert(!q->tx_desc_count && q->tx_used_desc==q->tx_curr_desc && !q->tx_skb);
    assert(freed==(count+74)/75 && singles==count/3 && pages==(count+1)/3 && !locked);
    cases++;
}
int main(void) {
    int sizes[]={0,1,15,16,17,63,64,65,75,94,107,300,511};
    for(size_t i=0;i<sizeof(sizes)/sizeof(*sizes);i++)
        for(int ready=0;ready<=sizes[i];ready++)
            for(int status=0;status<3;status++)
                for(int c=1;c<=7;c++)
                    for(int start=0;start<=511;start+=511)
                        trial(sizes[i],ready,start,c,status,start?64:1,ready%2);
    port.oom=1;
    assert(!mv643xx_eth_poll(&port.napi,0) && port.oom);
    port.oom=0;port.work_rx=1;rx=4;allocfail=1;
    assert(mv643xx_eth_poll(&port.napi,64)==4 && port.oom && refill==4);
    allocfail=0;
    assert(!mv643xx_eth_poll(&port.napi,64) && !refill && !port.oom);
    printf("%u %u %u %u %u\n",cases,commands,pointers,enable,locks);
    return 0;
}
