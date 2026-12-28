/* SPDX-License-Identifier: GPL-2.0-only */
/* Included after the setup and posting functions of the historical SATA oracle. */
static __attribute__((noinline,noclone)) int measure(struct ata_host *h)
{
    asm volatile(".global cost_first\ncost_first:" ::: "memory");
    int ret = mv_interrupt(0,h);
    asm volatile(".global cost_last\ncost_last:" : "+r"(ret) :: "memory");
    return ret;
}
int main(int argc, char **argv)
{
    assert(argc==4);
    unsigned a=atoi(argv[1]), b=atoi(argv[2]), mode=atoi(argv[3]);
    assert(a<=15 && b<=15 && a+b<=16 && mode<=2);
    setup(4,0,0);
    for(unsigned round=0;round<2;++round) {
        for(unsigned p=0; p<2; ++p) {
            for(unsigned i=0;i<(p?b:a);++i) {
                clear_counts();
                issue(p,i*2);
                post(p,i*2,0x50);
            }
        }
        *reg32(hp.main_irq_cause_addr)=(a?DONE_IRQ:0)|(b?DONE_IRQ<<2:0);
        HC(HC_IRQ_CAUSE)=(a?DMA_IRQ:0)|(b?DMA_IRQ<<1:0);
        clear_counts();
        clock_reads=0;
#if PROFILE
        setting=mode;
#endif
        int handled=measure(&host);
        unsigned ports=!!a+!!b;
        assert(handled==!!ports && !host.lock && !errors && !ata_warnings);
        assert(!ports || !HC(HC_IRQ_CAUSE));
        assert(!host.ports[0]->qc_active && !host.ports[1]->qc_active);
        assert(reads==1+!!ports+2*ports && writes==!!ports+ports);
        unsigned bytes=0;
#if PROFILE == 1
        if(mode) {
            volatile struct summary *s=&records[round];
            assert(!lost && s->chip==1 && s->ordinal==round+1 && s->booked==s->ordinal);
            assert(s->start && s->end>s->start && s->result==handled);
            assert(s->count[0]==a && s->count[1]==b && !s->count[2] && !s->count[3]);
            assert(s->cause==s->pending && s->pending==((a?DONE_IRQ:0)|(b?DONE_IRQ<<2:0)));
            for(unsigned p=0;p<2;++p) {
                unsigned expected=0;
                for(unsigned i=0;i<(p?b:a);++i) expected|=1U<<(2*i);
                assert(s->mask[p]==expected);
            }
            if(mode==2) {
                assert(tag_count==(a+b)*(round+1));
                for(unsigned j=0;j<a+b;++j) {
                    volatile struct tag_cost *t=&tags[round*(a+b)+j];
                    assert(t->ordinal==round+1 && t->port==(j>=a));
                    assert(t->tag==2*(j>=a?j-a:j) && t->duration==1);
                }
            }
            bytes=64+(mode==2?16*(a+b):0);
        } else assert(!seq && !lost && !tag_count && !clock_reads);
#elif PROFILE == 2
        unsigned n=mode?a+b+2*ports:0;
        assert(emitted==n*(round+1) && clock_reads==n);
        bytes=64*n;
#endif
        printf("%u %u %u %u\n",reads,writes,clock_reads,bytes);
    }
#if PROFILE == 1
    setting=1;
    seq=8;
    enter_irq(1);
    assert(!level && lost==1);
    tag_count=32;
    record_tag(0,0,0);
    assert(tag_count==32 && lost==2);
#endif
}
