// SPDX-License-Identifier: GPL-2.0-only
#define _GNU_SOURCE
#include <stdint.h>
#include <limits.h>
#include <errno.h>
#include <stdbool.h>
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef uint8_t u8;
typedef uint32_t u32,dma_addr_t;
typedef uint64_t u64;
typedef int dma_cookie_t;
#define U32_MAX UINT32_MAX
#define IS_ALIGNED(x,a) (!((x)% (a)))
#define ALIGN(x,a) ((((x)+(a)-1)/(a))*(a))
#define DMA_TO_DEVICE 1
#define DMA_BIDIRECTIONAL 0
#define DMA_PREP_INTERRUPT 1
#define DMA_CTRL_ACK 2
#define DMA_COMPLETE 0
#define dma_submit_error(rc) ((rc)<0)
#define dma_mapping_error(dev,x) (!(x))
#define get_unaligned_le32(p) (*(uint32_t *)(p))
#define put_unaligned_le32(x,p) (*(uint32_t *)(p)=(x))
#define cond_resched() ((void)0)
#define fatal_signal_pending(t) 0
#define msecs_to_jiffies(ms) (ms)
#define READ_ONCE(v) (++reads, *(volatile u32 *)&(v))
static unsigned reads;
static void *memchr_inv(u8 *p,u8 value,unsigned n) {
    for(unsigned i=0;i<n;++i) if(p[i]!=value) return p+i;
    return NULL;
}
static int kstrtouint(const char *s,int base,unsigned *v) {
    unsigned long long parsed=strtoull(s,NULL,base);
    if(parsed>UINT32_MAX)return -ERANGE;
    *v=parsed;
    return 0;
}
static u64 ktime_get_ns(void) { static u64 n; return ++n; }
struct completion { unsigned n; };
static void reinit_completion(struct completion *c) { c->n=0; }
static void complete(struct completion *c) { assert(!c->n++); }
static bool wait_for_completion_timeout(struct completion *c, unsigned ms) {assert(ms==500); return c->n==1;}
struct dma_async_tx_descriptor {
    void *callback_result,*callback_param;
    void (*callback)(void *);
};
struct dma_chan;
struct dma_device {
    void *dev;
    struct dma_async_tx_descriptor *(*device_prep_dma_xor)(struct dma_chan*,dma_addr_t,dma_addr_t*,unsigned,unsigned,unsigned long);
};
struct dma_chan { struct dma_device *device; };
static dma_addr_t dma_map_single(void*,u8*,unsigned,int);
static void dma_unmap_single(void*,dma_addr_t,unsigned,int);
static int dmaengine_submit(struct dma_async_tx_descriptor*);
static void dma_async_issue_pending(struct dma_chan*);
static int dma_async_is_tx_complete(struct dma_chan*,int,void*,void*);
#include "extract.h"
enum fault { OK, EARLY, MAP, ALIAS, PREP, SUBMIT, TIMEOUT, STATUS, STALE, EXTRA, WRONG };
static enum fault fault;
static struct dma_async_tx_descriptor tx;
static unsigned size,mapped;
static u8 *ptr[4];
static dma_addr_t address[4];
static dma_addr_t dma_map_single(void *d,u8 *p,unsigned n,int dir) {
    unsigned i=mapped;
    assert(d && i<4 && p==job.cell[i] && n==size+192 && dir==!!i);
    if(fault==MAP && i==2) return 0;
    for(unsigned j=0;j<i;++j) assert(ptr[j]!=p);
    ptr[i]=p; mapped++;
    return address[i]=(fault==ALIAS && i==1)?65536:(i+1)*65536;
}
static void dma_unmap_single(void *d,dma_addr_t a,unsigned n,int dir) {
    unsigned i=--mapped;
    assert(d && i<4 && a==address[i] && n==size+192 && dir==!!i);
}
static struct dma_async_tx_descriptor *prep(struct dma_chan *c,dma_addr_t dst,dma_addr_t *src,unsigned n,unsigned len,unsigned long flags) {
    assert(c==job.chan && mapped==4 && n==3 && len==size && flags==3 && dst==address[0]+GUARD);
    for(unsigned i=0;i<3;i++) assert(src[i]==address[i+1]+GUARD);
    return fault==PREP?NULL:&tx;
}
static void finish(void) {
    assert(mapped==4);
    if(fault!=STALE) for(unsigned i=GUARD;i<GUARD+size;i++)
        ptr[0][i]=ptr[1][i]^ptr[2][i]^ptr[3][i];
    if(fault==EXTRA) ptr[0][GUARD+size-1]^=1;
    if(fault==WRONG) ptr[0][GUARD]^=8;
    tx.callback(tx.callback_param);
}
static int dmaengine_submit(struct dma_async_tx_descriptor *d) {
    assert(d==&tx && d->callback && !d->callback_result);
    if(fault==EARLY)finish();
    return fault==SUBMIT?-1:12;
}
static void dma_async_issue_pending(struct dma_chan *c) {
    assert(c==job.chan);
    if(fault!=TIMEOUT && fault!=EARLY)finish();
}
static int dma_async_is_tx_complete(struct dma_chan *c,int cookie,void *a,void *b) {
    assert(c==job.chan && cookie==12 && !a && !b);
    return fault==STATUS?1:DMA_COMPLETE;
}
static struct dma_device dev={&dev,prep};
static struct dma_chan chan={&dev};
static _Alignas(64) u8 cells[4][8][16384+192];
static void example(bool dma,unsigned len,bool bad,enum fault f,int want) {
    struct xl_result r={.first_byte=-1};
    char command[100];
    memset(&job,0,sizeof(job));
    memset(cells,POISON,sizeof(cells));
    fault=f; mapped=0; size=len; reads=0;
    snprintf(command,sizeof(command),"%s %s %u %u 00 reuse8 1",dma?"dma0":"cpu",bad?"badp":"checkp",size,8388608/size);
    assert(!parse(command,&r.req));
    if(dma)job.chan=&chan;
    for(unsigned j=0;j<4;++j) for(unsigned i=0;i<8;i++) job.area[j][i]=cells[j][i];
    assert(!pattern(&r.req,false));
    unsigned n=r.req.reps;
    for(unsigned i=1;i<=n;++i) {
        int result=one(&r,i);
        assert(result==want);
        assert(reads*4==r.scanned);
        if(result) {
            assert(i==1);
            bool retain=f==SUBMIT||f==TIMEOUT||f==STATUS;
            assert(r.held==retain && mapped==(retain?4:0) && r.maps==r.unmaps+mapped);
            assert(r.checked==0 && r.scanned==(result==-EILSEQ?size:0));
            if(f==EXTRA) assert(r.bad_bytes==2);
            if(f==TIMEOUT) {finish();assert(mapped==4 && r.held);}
            return;
        }
        assert(!mapped && !r.held && r.checked==i && r.scanned==size*i);
        if(i<=8) {
            assert(memchr_inv(job.p[1],0,size) && memchr_inv(job.p[2],0,size) && memchr_inv(job.p[3],0,size));
            assert(memcmp(job.p[1],job.p[2],size) && memcmp(job.p[1],job.p[3],size) && memcmp(job.p[2],job.p[3],size));
        }
    }
    assert(!pattern(&r.req,true));
    assert(r.issued==dma*n && r.callbacks==dma*n && r.completed==n && r.restored==n);
    assert(r.cb_after_return==(dma && f!=EARLY?n:0));
    assert(r.bad_reqs==(bad?3*n/8:0) && r.bad_bytes==r.bad_reqs);
    assert(r.first_byte==(bad?0:-1) && r.first_req==(unsigned)bad);
    assert(r.maps==4*dma*n && r.maps==r.unmaps);
    job.area[3][7][0]^=1;
    assert(pattern(&r.req,true)==-EILSEQ);
}
int main(void) {
    for(unsigned i=0;i<8;i++)example(i&1,i&2?16384:4096,i&4,OK,0);
    example(true,4096,true,EARLY,0);
    example(true,4096,true,MAP,-EIO);
    example(true,4096,true,ALIAS,-EADDRINUSE);
    example(true,4096,true,PREP,-ENOSPC);
    example(true,4096,true,SUBMIT,-EIO);
    example(true,4096,true,TIMEOUT,-ETIMEDOUT);
    example(true,4096,true,STATUS,-EIO);
    example(true,4096,true,STALE,-EILSEQ);
    example(true,4096,true,EXTRA,-EILSEQ);
    example(true,4096,true,WRONG,-EILSEQ);
    char tests[][80]={"cpu checkp 1500 2048 00 reuse8 1","cpu checkp 4096 2048 01 reuse8 1",
        "cpu checkp 4096 2048 10 reuse8 1","dma0 checkp 4096 2048 00 reuse8 2",
        "dma1 checkp 4096 2048 00 reuse8 1","cpu checkp 4096 512 00 reuse8 1",
        "cpu checkp 4096 2048 00 reuse8 1 extra","cpu",""};
    for(unsigned i=0;i<sizeof(tests)/sizeof(*tests);i++) {
        struct xl_request q={0};assert(parse(tests[i],&q)==-EINVAL);
    }
    printf("PASS %s Linux xor_blocks excerpt, 8 full cases + early callback + 9 faults + 9 invalid forms, DMA modeled\n",native.name);
}
