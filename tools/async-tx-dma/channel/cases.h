/* SPDX-License-Identifier: GPL-2.0-only */
#define CAPS (bit(DMA_XOR)|bit(DMA_MEMCPY)|bit(DMA_INTERRUPT))
#define N PAGE_SIZE
static struct mv_xor_chan provider;
static struct device node={NUMA_NO_NODE};
static struct dma_device device;
static struct page pages[16], *v[16], original[16], expected;
static void *scratch[24];
static unsigned offs[16];
static struct async_submit_ctl sub;
static const char *label;

static void callback(void *arg) {
    assert(arg==&logbook);
    logbook.callbacks++;
}

static void reset(const char *test, unsigned mask) {
    label=test;
    logbook=(typeof(logbook)){0};
    head=tail=dmaengine_ref_count=0;
    memset(table,0,sizeof(table));
    memset(slots,0,sizeof(slots));
    memset(offs,0,sizeof(offs));
    for (int i=0;i<16;i++) {
        v[i]=pages+i;
        for (int j=0;j<N;j++)
            original[i].bytes[j]=pages[i].bytes[j]=(i*43+j*7+(i+j*j)%113)&255;
    }
    pq_scribble_page=&pages[14];
    provider=(struct mv_xor_chan){.channel.device=&device,
        .dummy_src_addr=(uintptr_t)pages[12].bytes,.dummy_dst_addr=(uintptr_t)pages[13].bytes};
    device=(struct dma_device){.cap_mask=mask,.channels=&provider.channel,.max_xor=8,.dev=&node,
        .device_issue_pending=dma_async_issue_pending,
        .device_prep_dma_memcpy=mv_xor_prep_dma_memcpy,.device_prep_dma_xor=mv_xor_prep_dma_xor,
        .device_prep_dma_interrupt=mv_xor_prep_dma_interrupt,
        .device_prep_dma_pq=unavailable,.device_prep_dma_pq_val=unavailable,
        .device_prep_dma_xor_val=unavailable};
    assert(!device_has_all_tx_types(&device));
    dma_device_list=mask?&device:NULL;
    for (int i=0;i<DMA_TX_TYPE_END;i++) channel_table[i]=table+i;
    assert(!async_tx_init());
    assert(dmaengine_ref_count==ON);
    assert(!!table[DMA_XOR].chan==(ON && (mask&bit(DMA_XOR)) && !(mask&bit(DMA_PRIVATE))));
    assert(!!table[DMA_MEMCPY].chan==(ON && (mask&bit(DMA_MEMCPY)) && !(mask&bit(DMA_PRIVATE))));
    assert(!table[DMA_PQ].chan && !table[DMA_XOR_VAL].chan && !table[DMA_PQ_VAL].chan);
    init_async_submit(&sub,0,NULL,callback,&logbook,(addr_conv_t *)scratch);
}

static void report(const char *result) {
    assert(head==tail && !logbook.live && logbook.maps==logbook.unmapped);
    assert(logbook.submitted==logbook.done+logbook.failed);
    printf("%s\t%s\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%s\n",
        ON?"ON":"OFF",label,logbook.lookups,logbook.selected,logbook.maps,logbook.unmapped,
        logbook.prep_refusals,logbook.submitted,logbook.done,logbook.failed,
        logbook.callbacks,logbook.waits,logbook.software_xor,logbook.software_pq,logbook.recovered,result);
}

static void finish(Tx *tx,int transfers,int callbacks) {
    if (tx) {
        assert(!tx->complete && !logbook.callbacks);
        async_tx_quiesce(&tx);
        assert(!tx);
    }
    assert(logbook.done==transfers && !logbook.failed && logbook.callbacks==callbacks);
    report("ok");
}

static void copy_case(const char *name,unsigned mask,int mode) {
    reset(name,mask);
    int n=mode==4?64:N;
    if (mode==1) logbook.no_resource=1;
    if (mode==2) logbook.denied_slot=1;
    if (mode==3) { device.copy_align=6; n=N-1; }
    if (mode==5) n=N-1;
    int offset=N-n;
    expected=original[1];
    memcpy(expected.bytes+offset,original[0].bytes+offset,n);
    Tx *t=async_memcpy(v[1],v[0],offset,offset,n,&sub);
    bool dma=ON && mask==CAPS && (!mode || mode==5);
    assert(!!t==dma);
    finish(t,dma,1);
    assert(!memcmp(v[1],&expected,N) && !memcmp(v[0],original,N));
}

static void md_copy(int skip,int block,int write,int partial,const char *name) {
    reset(name,CAPS);
    struct bio bio={.vec={.bv_len=partial?512:N,.bv_page=v[0]}};
    struct r5conf cfg={.skip_copy=skip};
    struct stripe_head stripe={&cfg};
    struct page *page=v[1];
    Tx *t=async_copy_data(write,&bio,&page,0,0,NULL,&stripe,block);
    bool bypass=write && skip && !block && !partial;
    assert((page==v[0])==bypass);
    assert(!!t==(ON && !bypass));
    if (bypass) assert(!logbook.lookups && !logbook.selected);
    finish(t,ON && !bypass,0);
    assert(!memcmp(page,v[0],bio.vec.bv_len));
    if (partial) assert(!memcmp(page->bytes+512,original[1].bytes+512,N-512));
}

static void chain(void) {
    /* Explicit prior descriptor from a different client. OFF never originates it. */
    reset("existing-compatible-dependency",CAPS);
    Tx *prev=mv_xor_prep_dma_memcpy(&provider.channel,(uintptr_t)v[1],(uintptr_t)v[0],N,0);
    prev->tx_submit(prev);
    sub.depend_tx=prev;
    Tx *t=async_memcpy(v[2],v[1],0,0,N,&sub);
    assert(t && !logbook.lookups && async_tx_test_ack(prev) && logbook.selected==1);
    finish(t,2,1);
    assert(!memcmp(v[2],v[0],N));

    reset("copy-followed-by-callback",CAPS);
    sub.cb_fn=NULL;
    sub.depend_tx=async_memcpy(v[1],v[0],0,0,N,&sub);
    sub.cb_fn=callback;
    t=async_trigger_callback(&sub);
    finish(t,ON*2,1);
    if (ON) assert(slots[1].len==128 && slots[1].sources==1);
    assert(!memcmp(v[1],v[0],N));
}

static void two_devices(void) {
    reset("two-providers-one-cpu",CAPS);
    struct mv_xor_chan second=provider;
    struct dma_device other=device;
    second.channel.device=&other;
    other.channels=&second.channel;
    device.following=&other;
    dmaengine_ref_count=provider.channel.client_count=second.channel.client_count=0;
    assert(!async_tx_init());
    if (ON) {
        assert(table[DMA_MEMCPY].chan==&provider.channel);
        assert(table[DMA_XOR].chan==&second.channel);
        assert(provider.channel.table_count==1 && second.channel.table_count==1);
    }
    sub.cb_fn=NULL;
    Tx *t=async_memcpy(v[1],v[0],0,0,N,&sub);
    assert(!ON || (t && t->chan==&provider.channel));
    init_async_submit(&sub,ASYNC_TX_XOR_ZERO_DST,t,NULL,NULL,(void *)scratch);
    t=async_xor_offs(v[3],0,v+1,offs+1,2,N,&sub);
    assert(!ON || (t && t->chan==&provider.channel));
    async_tx_quiesce(&t);
    init_async_submit(&sub,ASYNC_TX_XOR_ZERO_DST,NULL,callback,&logbook,(void *)scratch);
    t=async_xor_offs(v[4],0,v+1,offs+1,2,N,&sub);
    assert(!ON || (t && t->chan==&second.channel));
    finish(t,ON*3,1);
    for (int i=0;i<N;i++)
        assert(v[3]->bytes[i]==(v[0]->bytes[i]^v[2]->bytes[i]) &&
               v[4]->bytes[i]==v[3]->bytes[i]);
}

static void xor_case(const char *name,int sources,int mode) {
    reset(name,CAPS);
    if (mode==1) logbook.denied_slot=1;
    if (mode==2) logbook.no_resource=1;
    if (mode==3) { device.xor_align=6; offs[1]=1; }
    int n=mode==3?N-64:N;
    struct page *dst=mode==4?v[0]:v[11];
    sub.flags=mode==4?ASYNC_TX_XOR_DROP_DST:ASYNC_TX_XOR_ZERO_DST;
    expected=*dst;
    for (int i=0;i<n;i++) {
        u8 x=0;
        for (int j=0;j<sources;j++) x^=v[j]->bytes[offs[j]+i];
        expected.bytes[i]=x;
    }
    Tx *t=async_xor_offs(dst,0,v,offs,sources,n,&sub);
    bool dma=ON && mode!=2 && mode!=3;
    assert(!!t==dma);
    finish(t,dma?(sources>8?2:1):0,1);
    assert(logbook.prep_refusals==(ON && mode==1));
    assert(!memcmp(dst,&expected,N));
}

static void check_p(bool mismatch) {
    reset(mismatch?"raid5-bad-P":"raid5-check-P",CAPS);
    for (int i=0;i<N;i++) pages[0].bytes[i]=pages[1].bytes[i]^pages[2].bytes[i];
    pages[0].bytes[99]^=mismatch;
    struct stripe_head stripe={.disks=3,.pd_idx=0,.qd_idx=-1,.ops.zero_sum_result=3};
    struct raid5_percpu pc={0};
    for (int j=0;j<3;j++) stripe.dev[j].page=v[j];
    ops_run_check_p(&stripe,&pc);
    assert(!stripe.count && stripe.ops.zero_sum_result==(mismatch?SUM_CHECK_P_RESULT:0));
    finish(NULL,ON,1);
}

static void raid5(int disks,int mode,const char *name) {
    reset(name,CAPS);
    struct r5conf config={0};
    struct stripe_head sh={.raid_conf=&config,.disks=disks,.pd_idx=disks-1,.qd_idx=-1};
    struct raid5_percpu pc={0};
    struct page *p=v[sh.pd_idx];
    for (int i=0;i<disks;i++) sh.dev[i].page=sh.dev[i].orig_page=v[i];
    if (mode==1 || mode==2) {
        for (int i=0;i<N;i++) p->bytes[i]=v[0]->bytes[i]^v[1]->bytes[i];
    }
    Tx *t=NULL;
    if (mode==1) {
        sh.reconstruct_state=reconstruct_state_prexor_drain_run;
        set_bit(R5_Wantdrain,&sh.dev[0].flags);
        t=ops_run_prexor5(&sh,&pc,NULL);
        struct bio bio={.vec={.bv_len=512,.bv_page=v[6]}};
        t=async_copy_data(1,&bio,&sh.dev[0].page,0,0,t,&sh,0);
        sh.dev[0].written=1;
    } else if (mode==2) {
        memset(v[0],0,N);
        set_bit(R5_Wantcompute,&sh.dev[0].flags);
        t=ops_run_compute5(&sh,&pc);
        finish(t,ON,1);
        assert(!memcmp(v[0],original,N));
        return;
    } else if (mode==3) {
        for (int j=0;j<disks-1;j++) set_bit(R5_Discard,&sh.dev[j].flags);
    }
    ops_run_reconstruct5(&sh,&pc,t);
    if (head<tail) dma_async_issue_pending(&provider.channel);
    if (mode==3) {
        assert(test_bit(R5_Discard,&sh.dev[sh.pd_idx].flags) && !logbook.selected);
        finish(NULL,0,1);
        return;
    }
    assert(!sh.count);
    if (mode==1) {
        assert(!memcmp(v[0],v[6],512));
        assert(!memcmp(v[0]->bytes+512,original[0].bytes+512,N-512));
    }
    for (int i=0;i<N;i++) {
        u8 check=0;
        for (int j=0;j<disks;j++) check^=v[j]->bytes[i];
        assert(!check);
    }
    finish(NULL,ON*(mode==1?3:1),mode==1?2:1);
}

static void pq_case(const char *name,int mode) {
    reset(name,CAPS);
    u8 *a=v[0]->bytes,*b=v[1]->bytes,*p=v[2]->bytes,*q=v[3]->bytes;
    /* Independent reference for the two-data layout. */
    for (int i=0;i<N;i++) {
        original[2].bytes[i]=a[i]^b[i];
        unsigned z=(unsigned)b[i]*2;
        original[3].bytes[i]=a[i]^(z>=256?z^0x11d:z);
    }
    *v[2]=original[2]; *v[3]=original[3];
    Tx *t=NULL;
    int transfers=0;
    enum sum_check_flags outcome=3;
    if (mode==0 || mode==1) {
        memset(p,0,N); memset(q,0,N);
        if (mode==1) sub.flags=ASYNC_TX_PQ_XOR_DST;
        t=async_gen_syndrome(v,offs,4,N,&sub);
    } else if (mode<=5) {
        if (mode==3) p[31]^=4;
        if (mode==4) q[67]^=1;
        if (mode==5) v[2]=NULL;
        t=async_syndrome_val(v,offs,4,N,&outcome,v[4],0,&sub);
        assert(outcome==(mode==3?SUM_CHECK_P_RESULT:mode==4?SUM_CHECK_Q_RESULT:0));
        if (mode==3) p[31]^=4;
        if (mode==4) q[67]^=1;
        if (mode==5) v[2]=&pages[2];
        else transfers=ON;
    } else if (mode==6 || mode==7) {
        memset(a,0,N);
        if (mode==6) {
            memset(b,0,N);
            t=async_raid6_2data_recov(4,N,0,1,v,offs,&sub);
        } else {
            memset(p,0,N);
            t=async_raid6_datap_recov(4,N,0,v,offs,&sub);
        }
        assert(logbook.recovered==1);
    } else {
        /* Same helper sequence as missing D+Q. No MD state machine in this unit. */
        memset(a,0,N); memset(q,0,N);
        init_async_submit(&sub,ASYNC_TX_FENCE|ASYNC_TX_XOR_ZERO_DST,NULL,NULL,NULL,(void *)scratch);
        t=async_xor_offs(v[0],0,v+1,offs+1,2,N,&sub);
        init_async_submit(&sub,ASYNC_TX_FENCE,t,callback,&logbook,(void *)scratch);
        t=async_gen_syndrome(v,offs,4,N,&sub);
        transfers=ON;
    }
    assert(!t);
    finish(t,transfers,1);
    assert(!memcmp(original,pages,4*sizeof(*pages)));
}

static void failures(void) {
    reset("partial-after-submit",CAPS);
    logbook.torn=1;
    if (setjmp(trap)==0) {
        Tx *t=async_memcpy(v[1],v[0],0,0,N,&sub);
        async_tx_quiesce(&t);
        assert(!ON && !memcmp(v[1],v[0],N));
        finish(NULL,0,1);
    } else {
        assert(ON && logbook.failed==1 && !logbook.callbacks);
        assert(!memcmp(v[1],v[0],N/2) && !memcmp(v[1]->bytes+N/2,original[1].bytes+N/2,N/2));
        report("panic-intercepted-no-retry");
    }
    /* Stop an otherwise unbounded retry, never use it as evidence of completion. */
    reset("persistent-XOR-refusal",CAPS);
    logbook.stuck=1;
    if (setjmp(trap)==0) {
        sub.flags=ASYNC_TX_XOR_ZERO_DST;
        Tx *t=async_xor_offs(v[2],0,v,offs,2,N,&sub);
        assert(!ON);
        finish(t,0,1);
    } else {
        assert(ON && logbook.prep_refusals==8 && logbook.issued==7 &&
               logbook.live==1 && !logbook.submitted && !logbook.callbacks);
        dmaengine_unmap_put(last_alloc); /* Harness teardown only. */
        report("guard-stop-no-progress");
    }
}

int main(void) {
    puts("profile\tcase\tlookups\tunmap_requests\tmaps\tmodel_unmaps\trefusals\tsubmitted\tdone\tfailed\tcallbacks\twaits\tCPU_XOR\tCPU_PQ\tCPU_recov\toutcome");
    copy_case("page",CAPS,0);
    copy_case("absent",0,0);
    copy_case("private",CAPS|bit(DMA_PRIVATE),0);
    copy_case("missing-copy",CAPS&~bit(DMA_MEMCPY),0);
    copy_case("out-of-unmap-data",CAPS,1);
    copy_case("no-copy-slot",CAPS,2);
    copy_case("strict-copy-alignment",CAPS,3);
    copy_case("below-128-B",CAPS,4);
    copy_case("byte-alignment",CAPS,5);
    md_copy(0,0,1,0,"drain-copy");
    md_copy(1,0,1,0,"skip-copy");
    md_copy(1,0,1,1,"drain-partial");
    md_copy(1,1,1,0,"writeback-no-skip");
    md_copy(1,0,0,0,"fill-copy");
    chain();
    two_devices();
    xor_case("P-2",2,0);
    xor_case("P-3",3,0);
    xor_case("P-9",9,0);
    xor_case("XOR-retry",3,1);
    xor_case("XOR-no-unmap",3,2);
    xor_case("strict-XOR-alignment",3,3);
    xor_case("P-update",3,4);
    check_p(false); check_p(true);
    raid5(3,0,"RAID5-3");
    raid5(4,0,"RAID5-4");
    raid5(3,1,"RAID5-RMW");
    raid5(3,2,"RAID5-missing");
    raid5(3,3,"RAID5-discard");
    pq_case("PQ-gen",0);
    pq_case("PQ-update",1);
    pq_case("PQ-check",2);
    pq_case("PQ-bad-P",3);
    pq_case("PQ-bad-Q",4);
    pq_case("Q-only-check",5);
    pq_case("D+D",6);
    pq_case("D+P",7);
    pq_case("D+Q",8);
    failures();
    return 0;
}
