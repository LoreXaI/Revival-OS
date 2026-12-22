// SPDX-License-Identifier: GPL-3.0-or-later
// Private fixture stderr only. No live branch, no altered response to the supervisor.
static bool continuity(const struct standby_status *prev, const struct standby_status *s)
{
    return s->observed>=prev->observed && s->published>=prev->published
        && s->id[0]==prev->id[0] && s->id[1]==prev->id[1]
        && s->stamp[0]==prev->stamp[0] && s->stamp[1]==prev->stamp[1];
}

static bool record(const struct guard *g,const struct standby_status *prev,
                   const struct response *r,const char *why)
{
    struct timespec t;
    if(clock_gettime(CLOCK_MONOTONIC,&t)) _exit(81);
    uint64_t ns=(uint64_t)t.tv_sec*1000000000+t.tv_nsec;
    char p=marker(g->fd,PROTECT "pending"),o=marker(g->fd,PROTECT "overflow");
    bool valid=!tap.body && continuity(prev,&r->standby);
    uint64_t gen=generation(g->fd);
    fprintf(stderr,"%" PRIu64 " %" PRIu64 " %" PRIu64 " %s %s %s %s %s %c%c %d %d %s |%s",
            ns,diag.generation,gen,why?why:"ok",tap.body?tap.body:"ok",
            diag.first?diag.first:"-",diag.last?diag.last:"-",diag.markers,
            p,o,tap.trusted,valid,r->digest[0]?r->digest:"-",
            strchr(tap.gate,'\n')?tap.gate:"-\n");
    return valid && tap.trusted && p=='0' && o=='0' && diag.generation && gen;
}

static void probe(const struct guard *g,const struct standby_status *prev,
                  const struct response *r,const char *why,unsigned seq)
{
    if(!record(g,prev,r,why) || !diag.first || strcmp(diag.first,"GATE_INODE")
            || diag.last || strcmp(why,"storage")) return;
    struct response second={0};
    const char *again=observe(g,&second);
    if(again && !strcmp(again,"storage")){
        char detail[257];
        int n=storage_frame(g->fd,detail,sizeof(detail),"",seq);
        if(n<=0 || (size_t)n>=sizeof(detail)) _exit(82);
        fprintf(stderr,"SD1 %s",detail);
    }
    record(g,&r->standby,&second,again);
}
