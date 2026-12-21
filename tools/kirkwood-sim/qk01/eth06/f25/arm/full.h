/* Two independent synthetic ports. Model record volume, not TCP state. */
static void inject(unsigned i, unsigned cursor) {
    struct sk_buff skb={.seq=55000U+cursor,.len=1448};
    struct sock sk={.sk_family=AF_INET,.sk_rcv_saddr=htonl(1),.sk_daddr=htonl(2+i),
                    .sk_num=1445,.sk_dport=htons(10000+i),.icsk_ca_state=3};
    mv_f25_retransmit(&sk,&skb,1,0,false);
    mv_f25_retransmit(&sk,&skb,1,0,true);
}
static noinline void synthetic(unsigned polls) {
    u32 ids[2]={}, nsinks[2]={}, requests[2]={};
    for(unsigned k=1;k<=polls;k++)for(unsigned i=0;i<2;i++) {
        struct net_device d={.ifindex=2+i};
        struct f25_bank *f=f25_match(&d);
        if(f) {
            if (!(k&1)) f25_put(f,1,0,0,0,0);
            f25_put(f,2,0,0,64,0);
            while(ids[i] < k*35781U/polls) packet(&d,false,ids[i]++);
            while(nsinks[i] < k*35771U/polls) packet(&d,true,++nsinks[i]);
            if(requests[i]<k*272U/polls) inject(i,1448*requests[i]++);
            f25_put(f,3,0,0,0,0);
        }
        if(READ_ONCE(t0_stride)) {
            struct t0_bank *b=&t0_banks[i];
            struct t0_sample *s=t0_begin(b,0);
            b->total.polls++;b->total.zero++;
            if(s){s->reason="zero";s->tail=ktime_get_ns();t0_finish(s);}
        }
    }
}
int main(int argc, char **argv){
    t0_ifindex=2;t0_peer=3;
    assert(argc==4);
    int cap=atoi(argv[1]), ring=atoi(argv[2]), test=atoi(argv[3]);
    char cfg[128],head[1024];
    assert(f25_sizes_set("32768,32768,524288,4096,1",NULL)==-EINVAL && !live);
    assert(f25_sizes_set("32768,32768,524288,524288,1",NULL)==-EINVAL && !live);
    assert(f25_sizes_set("131072,32768,32768,32768,1",NULL)==-EINVAL && !live);
    snprintf(cfg,sizeof(cfg),"32768,32768,%d,%d,%d",cap,cap,ring);
    assert(!f25_sizes_set(cfg,NULL));
    assert(!t0_set("1",NULL));
    assert(!f25_set("2,2,1,2,1445,10000,3,1,3,1445,10001",NULL));
    assert(!f25_auto && !f25_trigger);
    int before=calls;
    real_clock=!test;
    u64 t=now(CLOCK_PROCESS_CPUTIME_ID);
    synthetic(28382);
    u64 duration=now(CLOCK_PROCESS_CPUTIME_ID)-t;
    assert(mv_f25_active && !f25_trigger && !f25_tail && calls==before);
    assert(!f25_set("0",NULL) && !t0_set("0",NULL));
    assert(f25_get(head,NULL)>0);
    if(test) {
        FILE *fp=fopen("events.txt","wb");assert(fp);
        assert(fputs(head,fp)>=0);assert(!fclose(fp));
    }
    for(unsigned i=0;i<2;i++){
        assert(f25_b[i].seen==143051 && t0_banks[i].used==28382 && !t0_banks[i].lost);
        assert(!f25_b[i].errors && !f25_b[i].unanchored);
        if(test){
            dump(i,28382,ring);
            dump(i+2,min(143051,cap),ring);
        }
    }
    u64 end=ticks;
    synthetic(64);
    assert(end==ticks && !f25_readers && !f25_sizes_set("0",NULL) && !live);
    printf("%d,%d,%llu,%llu,%d,%d\n",cap,ring,duration,ticks,peak,live);
    return 0;
}
