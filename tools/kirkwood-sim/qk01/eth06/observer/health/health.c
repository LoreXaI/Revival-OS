/* Offline fixture primitives only. No path, subprocess or live readiness. */
#include "health.h"
#include <inttypes.h>
#include <stdio.h>
#include <string.h>

static int complete(struct bytes x)
{
    return x.p && x.n && x.n <= 65536 && x.p[x.n-1]=='\n'
        && !memchr(x.p,0,x.n) && !memchr(x.p,'\r',x.n);
}

static int eq(struct bytes x,const char *s)
{
    return x.n==strlen(s) && !memcmp(x.p,s,x.n);
}

static int exact(struct bytes x,const char *s)
{
    if(!complete(x)) return 0;
    --x.n;
    return eq(x,s);
}

static int decimal(struct bytes x, uint64_t *v)
{
    uint64_t n=0;
    if(!x.n || (x.n>1 && x.p[0]=='0')) return 0;
    for(size_t i=0;i<x.n;++i){
        unsigned c=(unsigned)(x.p[i]-'0');
        if(c>9 || n>(UINT64_MAX-c)/10) return 0;
        n=n*10+c;
    }
    *v=n;
    return 1;
}

static struct bytes take(struct bytes *in,char sep)
{
    const char *end=memchr(in->p,sep,in->n);
    size_t n=end?(size_t)(end-in->p):in->n;
    struct bytes word={in->p,n};
    size_t used=n+(end!=NULL);
    in->p+=used;
    in->n-=used;
    return word;
}

static int fields(struct bytes x, struct bytes *v, size_t n)
{
    if(!x.n || x.p[x.n-1]==' ') return 0;
    for(size_t i=0;i<n;++i){
        v[i]=take(&x,' ');
        if(!v[i].n) return 0;
        for(size_t j=0;j<v[i].n;++j)
            if(v[i].p[j]<33 || v[i].p[j]>126) return 0;
    }
    return !x.n;
}

static int uptime(struct bytes x,uint64_t *now)
{
    struct bytes v[2];
    if(!complete(x)) return 0;
    --x.n;
    if(!fields(x,v,2)) return 0;
    for(int i=0;i<2;++i){
        struct bytes seconds=take(&v[i],'.');
        uint64_t s;
        if(!decimal(seconds,&s) || v[i].n!=2 ||
           (unsigned)(v[i].p[0]-'0')>9 || (unsigned)(v[i].p[1]-'0')>9) return 0;
        if(i==0) *now=s;
    }
    return 1;
}

static int storage_gate(struct bytes x,struct bytes up)
{
    struct bytes v[7];
    uint64_t now,stamp;
    if(!complete(x) || !uptime(up,&now)) return 0;
    --x.n;
    if(!fields(x,v,7) || !eq(v[0],"v1") || v[1].n>12 ||
       !decimal(v[1],&stamp) || stamp>now || now-stamp>330) return 0;
    for(int i=2;i<7;++i) if(!eq(v[i],"0") && !eq(v[i],"1")) return 0;
    return eq(v[4],"0") && (now-stamp>30 || eq(v[6],"0"));
}

static int data_mount(struct bytes x)
{
    const char prefix[]="/dev/md0 /srv/revival/data ext4 rw,";
    if(!complete(x)) return 0;
    while(x.n){
        struct bytes line=take(&x,'\n');
        if(line.n>=sizeof(prefix)-1 && !memcmp(line.p,prefix,sizeof(prefix)-1)) return 1;
    }
    return 0;
}

enum partial health_md_check(const struct health_md *m)
{
    if(!m || !storage_gate(m->gate,m->uptime) || !data_mount(m->mounts) ||
       !exact(m->action,"idle") || !exact(m->level,"raid1") || !exact(m->disks,"2") ||
       !exact(m->min,"0") || !exact(m->max,"max") ||
       !exact(m->speed_min,"1000 (system)") || !exact(m->speed_max,"200000 (system)") ||
       !exact(m->degraded,"0") || !exact(m->mismatch,"0") || !exact(m->ext4_errors,"0"))
        return HALT;
    return REQUIRE_THERMAL;
}

enum partial health_member_check(const struct health_members *m,unsigned ages[2])
{
    uint64_t now,id[2],stamp,published;
    unsigned seen=0,a[2]={0};
    if(!ages || !m || !uptime(m->uptime,&now) || !complete(m->publication)) return HALT;
    for(int i=0;i<2;++i){
        struct bytes seq=m->diskseq[i];
        if(!complete(seq)) return HALT;
        --seq.n;
        if(!decimal(seq,&id[i]) || !id[i]) return HALT;
    }
    if(!id[0] || !id[1] || id[0]==id[1]) return HALT;
    struct bytes pub=m->publication;
    if(!decimal(take(&pub,'\n'),&published) ||
       published>now || now-published>330) return HALT;
    while(pub.n){
        struct bytes v[9];
        uint64_t key;
        if(!fields(take(&pub,'\n'),v,9) || !decimal(v[0],&key)) return HALT;
        if(key!=id[0] && key!=id[1]) continue;
        int i=key==id[1];
        if((seen & (1u<<i)) || !eq(v[2],"spinning") || !eq(v[5],"passed") || !eq(v[6],"good") ||
            !decimal(v[3],&stamp) || stamp>published || now-stamp>=1800) return HALT;
        a[i]=(unsigned)(now-stamp);
        seen|=1u<<i;
    }
    if(seen!=3 || !exact(m->state[0],"in_sync") || !exact(m->state[1],"in_sync") ||
       m->shutdown!=ABSENT || m->maintenance!=ABSENT ||
       m->layout_hold!=ABSENT || m->layout_pending!=ABSENT) return HALT;
    memcpy(ages,a,sizeof(a));
    return REQUIRE_IDENTITY;
}

enum partial health_after_identity(struct bytes action)
{
    return exact(action,"idle") ? REQUIRE_OBSERVATIONS : HALT;
}

int health_prefix(char *buf,size_t cap,unsigned seq,uint64_t pid,uint64_t start)
{
    if(!buf || !cap || !seq || pid<2 || pid>999999999 || !start ||
       start>UINT64_C(9999999999999999999)) return -1;
    buf[0]=0;
    if(seq!=1) return 0;
    int n=snprintf(buf,cap,"a=%" PRIu64 ",%" PRIu64 " ",pid,start);
    if(n<0 || (size_t)n>=cap){ buf[0]=0; return -1; }
    return n;
}

/* Deliberate stop until every other stage and the acquisition layer exist. */
int guard_health(int argc,char **argv)
{
    return argc>0 && argv && argv[0] && !strcmp(argv[0],"health") ? 1 : 2;
}

#include "health_thermal.h"

/* Checkpoint --check-uart. Inspect only the port 1 line and whole tokens. */
static int uart1(struct bytes serial)
{
    if(!complete(serial)) return 0;
    int seen=0,matched=0;
    while(serial.n){
        struct bytes line=take(&serial,'\n');
        if(!eq(take(&line,' '),"1:")) continue;
        if(++seen>1) return 0;
        while(line.n){
            struct bytes word=take(&line,' ');
            const char prefix[]="mmio:0x",suffix[]="f1012100";
            size_t i=0;
            while(i<word.n && prefix[i] &&
                (word.p[i]==prefix[i] ||
                 (word.p[i]>='A' && word.p[i]<='Z' && word.p[i]+32==prefix[i]))) ++i;
            if(prefix[i]) continue;
            while(i<word.n && word.p[i]=='0') ++i;
            if(word.n-i!=sizeof(suffix)-1 || (word.p[i]!='f' && word.p[i]!='F') ||
               memcmp(word.p+i+1,suffix+1,sizeof(suffix)-2)) return 0;
            ++matched;
        }
    }
    return matched==1;
}

static int labelled(struct bytes x,const char *label,uint64_t *n)
{
    size_t size=strlen(label);
    if(x.n<=size || memcmp(x.p,label,size)) return 0;
    return decimal((struct bytes){x.p+size,x.n-size},n);
}

enum thermal_step health_thermal_check(const struct thermal_readings *r)
{
    if(!r || (r->profile!=FULL_ONLY && r->profile!=STABLE) ||
       r->flock!=PRESENT || r->setsid!=PRESENT || r->timeout!=PRESENT ||
       r->runtime_symlink!=ABSENT || r->worker_lock!=REGULAR_NOFOLLOW_WOULD_BLOCK ||
       r->stop!=ABSENT || r->controller_lock!=REGULAR_NOFOLLOW_WOULD_BLOCK ||
       r->ttyS1_char!=PRESENT || !uart1(r->serial) ||
       !complete(r->threshold) || !complete(r->state)) return THERMAL_HALT;

    struct bytes state=r->state,limit=r->threshold,w[7];
    uint64_t threshold,temp,stamp,now;
    --state.n;
    --limit.n;
    if(!decimal(limit,&threshold) || !threshold || threshold>125000) return THERMAL_HALT;
    int adaptive=fields(state,w,7);
    if(adaptive){
        if(r->profile!=STABLE || !eq(w[2],"fan-write=submitted") ||
           !(eq(w[5],"level=low") || eq(w[5],"level=medium") ||
             eq(w[5],"level=high") || eq(w[5],"level=full"))) return THERMAL_HALT;
    }else if(!fields(state,w,6) || !eq(w[2],"full-write=submitted")) return THERMAL_HALT;
    if(!eq(w[0],"REVIVAL_THERMAL_CHECK") || !eq(w[1],"observed") ||
       !eq(w[3],"sensor=ok") || !labelled(w[4],"mC=",&temp) ||
       !labelled(w[5+adaptive],"uptime_s=",&stamp) || !uptime(r->uptime,&now) ||
       temp>=threshold || stamp>now || now-stamp>15) return THERMAL_HALT;
    return REQUIRE_MAINTENANCE;
}

/* Compact single-line JSON emitted by storage-maintenance. Restrict
 * syntax to the published subset. Inspect every status, including
 * additional volumes. Fail on ambiguity rather than skipping a branch. */
static int consume(struct bytes *x,char c)
{
    if(!x->n || x->p[0]!=c) return 0;
    ++x->p;
    --x->n;
    return 1;
}

static int quoted(struct bytes *x,struct bytes *s)
{
    if(!consume(x,'"')) return 0;
    const char *end=memchr(x->p,'"',x->n);
    if(!end) return 0;
    for(const char *p=x->p;p!=end;++p)
        if((unsigned char)*p<32 || *p=='\\') return 0;
    *s=take(x,'"');
    return 1;
}

static int report_value(struct bytes *x,unsigned depth)
{
    if(depth>12 || !x->n) return 0;
    struct bytes s;
    if(consume(x,'{')){
        int status=0;
        if(consume(x,'}')) return depth>0;
        do {
            if(!quoted(x,&s) || !consume(x,':')) return 0;
            if(eq(s,"status")){
                if(status || !quoted(x,&s) ||
                   !(eq(s,"idle") || eq(s,"disabled") || eq(s,"deferred"))) return 0;
                status=1;
            }else if(!report_value(x,depth+1)) return 0;
        }while(consume(x,','));
        return consume(x,'}') && (depth>0 || status);
    }
    if(!depth) return 0;
    if(consume(x,'[')){
        if(consume(x,']')) return 1;
        do {
            if(!report_value(x,depth+1)) return 0;
        }while(consume(x,','));
        return consume(x,']');
    }
    if(*x->p=='"') return quoted(x,&s);
    size_t n=0;
    while(n<x->n && x->p[n]!=',' && x->p[n]!=']' && x->p[n]!='}') ++n;
    s=(struct bytes){x->p,n};
    x->p+=n;
    x->n-=n;
    uint64_t u;
    return eq(s,"true") || eq(s,"false") || eq(s,"null") || decimal(s,&u);
}

enum thermal_step health_maintenance_check(const struct maintenance_readings *r)
{
    if(!r || r->active!=ABSENT || r->journal_active!=ABSENT || !complete(r->report))
        return THERMAL_HALT;
    struct bytes x=r->report;
    --x.n;
    return report_value(&x,0) && !x.n ? REQUIRE_LISTENER : THERMAL_HALT;
}
