/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Test-only. Time tx_read and the independent linear oracle separately. */
#define main original_main
#include "test.c"
#undef main
#include <time.h>
static uint64_t stamp(void)
{
    struct timespec t;
    CHECK(!clock_gettime(CLOCK_PROCESS_CPUTIME_ID, &t));
    return t.tv_sec * 1000000000ULL + t.tv_nsec;
}
int main(void)
{
    batch=BATCH;
    puts("read,tx_ns,oracle_ns,cbc,ecb,gather,wipe");
    for(unsigned i=0;i<49;i++){
        struct fixture f;
        init(&f,NETTLE_FIXTURE,1048576+80,300+i);
        struct tx *t=&f.tx;
        uint64_t a=stamp();
        CHECK(tx_read(t,f.key)==SEALED);
        uint64_t b=stamp();
        CHECK(!tx_cancel(t) && atomic_load(&t->gate)==PUBLISHED);
        oracle(&f,false);
        uint64_t c=stamp();
        const struct counters *s=&t->stats;
        CHECK(s->gathered==batch-PREFIX && s->cbc==9 && s->ecb==9 && s->xored==1048576+80 &&
              s->wipe==batch+32);
        printf("%u,%llu,%llu,%zu,%zu,%zu,%zu\n",i+1,(unsigned long long)(b-a),(unsigned long long)(c-b),
               (size_t)s->cbc,(size_t)s->ecb,(size_t)s->gathered,(size_t)s->wipe);
        drop(&f);
    }
}
