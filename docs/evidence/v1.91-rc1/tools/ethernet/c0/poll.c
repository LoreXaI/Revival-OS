static unsigned total_polls, zeroes, repolls, zero_work;
static int one(int budget)
{
    assert(p.napi.scheduled && ++polls < 1024);
    ++total_polls;
    tx_start=txdone;
    rx_start=dev.stats.rx_packets;
    ref_start=refs;
    budget_now=budget;
    initial=!!(p.work_link && budget);
    int ret=mv643xx_eth_poll(&p.napi,budget);
    assert(ret>=0 && ret<=budget);
    zeroes+=!budget;
    repolls+=budget && ret==budget;
    zero_work+=tx_start==txdone && rx_start==dev.stats.rx_packets && ref_start==refs && !initial;
#ifdef CONFIG_MV643XX_ETH_IRQ_DIAG
    struct mv643xx_c0_stats *s=&p.c0_stats;
    assert(!p.c0_lock);
    assert(s->napi_polls==(unsigned)polls && s->napi_zero_budget==zeroes);
    assert(s->napi_repoll_requests==repolls && s->napi_complete_calls==(unsigned)completed);
    assert(s->napi_polls==zeroes+repolls+completed);
    assert(s->tx_reclaimed==(unsigned)txdone && s->rx_processed==(unsigned)dev.stats.rx_packets);
    assert(s->rx_refilled==(unsigned)refs && s->rx_refill_failed==alloc_attempts-refs);
    assert(s->poll_without_work==zero_work);
    assert(s->irq_total==1 && s->irq_handled==1 && !s->irq_snapshots);
    assert(s->napi_schedule_calls>=1);
#endif
    return ret;
}

static void trial(int budget, int nt, int nr, int fail_at)
{
    reset();
    zeroes=repolls=zero_work=0;
    fails=fail_at;
    add_tx(0,nt);
    add_rx(0,nr);
    start();
    assert(!one(0));
    int ret=one(budget);
    if (C2 && budget==64 && nr>=64) {
        /* Publication after the final RX turn, including OOM on attempt 64. */
        assert(ret==budget && dev.stats.rx_packets==64);
        assert(refs==(fail_at && fail_at<=64 ? fail_at-1 : 64));
    }
    int first_refs=refs, first_attempts=alloc_attempts;
    while(p.napi.scheduled || p.rx_oom.due) {
        if(!p.napi.scheduled) {
            assert(p.oom && p.rx_oom.due);
            p.rx_oom.due=0;
            oom_timer_wrapper(&p.rx_oom);
        }
        one(budget);
    }
    assert(txdone==nt && dev.stats.rx_packets==nr && refs==nr);
    assert(alloc_attempts==(unsigned)(nr+!!(fail_at && fail_at<=nr)));
    assert(!p.work_tx && !p.work_rx && !p.work_rx_refill && !p.oom && armed==completed);
    printf("%d %d %d %d %d %d %d %d %d %d %u %u %u %u\n",budget,nt,nr,fail_at,
           ret,first_refs,first_attempts,polls,completed,txdone,alloc_attempts,
           mmio_reads,mmio_writes,queue_locks);
}

int main(void)
{
    const int budgets[]={1,16,63,64,65,128};
    const int transmit[]={0,1,63,64,65,129,512};
    const int receive[]={0,1,16,17,63,64,65,128};
    const int failed[]={0,1,16,17,63,64,65,128};
    for(unsigned b=0;b<6;b++)
        for(unsigned t=0;t<7;t++)
            for(unsigned r=0;r<8;r++)
                for(unsigned f=0;f<8;f++)
                    trial(budgets[b], transmit[t], receive[r], failed[f]);
    fprintf(stderr,"%d trials, %u callbacks\n",calls,total_polls);
    return 0;
}
