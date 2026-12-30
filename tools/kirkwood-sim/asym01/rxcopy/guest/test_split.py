#!/usr/bin/env python3
"""Replay RX-ALIGN on a host. Pass a trusted RX-ALIGN.patch, optionally --sanitize.

Compiles the patch's actual filter, compactor, mode selection and saved-page
formula. Synthetic TCP read limits and disjoint 4 KiB pages replace transport
and physical cache effects. No guest, sockets, real identifiers or payloads.
"""
import argparse
import hashlib
from pathlib import Path
import subprocess
import tempfile


def extract(path):
    patch = path.read_bytes()
    print("patch.sha256", hashlib.sha256(patch).hexdigest(), flush=True)
    changes = patch.decode().split("+++ b/net/sunrpc/svcsock.c\n", 1)[1]
    src = "\n".join(line[1:] for line in changes.splitlines()
                    if line.startswith("+"))
    def portion(start, end):
        assert src.count(start) == 1, start
        begin = src.index(start)
        return src[begin:src.index(end, begin) + len(end)]
    helpers = portion("static bool rx_write_shape(", "\n}")
    helpers += "\n" + portion("static void rx_compact(", "\n}")
    choose = portion("mode = READ_ONCE(rx_align);", "received:")
    counts = [s.strip() for s in src.splitlines() if s.strip().startswith("npages = ")]
    assert len(counts) == 3 and len(set(counts)) == 1
    return (TEST.replace("/* functions */", helpers)
            .replace("/* choose */", choose).replace("/* count */", counts[0]))


TEST = r"""
#include <arpa/inet.h>
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/types.h>
#define PAGE_SIZE 4096u
#define PAGE_SHIFT 12
#define PAGE_MASK (~(PAGE_SIZE - 1UL))
#define DIV_ROUND_UP(n,d) (((n)+(d)-1)/(d))
#define min(x,y) ((x)<(y)?(x):(y))
#define min_t(t,x,y) min((t)(x),(t)(y))
#define READ_ONCE(x) (x)
#define page_address(p) ((void *)((p)->buf))
#define flush_dcache_page(p) ((p)->flush++)
#define svc_sock_final_rec(sk) ((sk)->final)
typedef uint32_t __be32;
typedef unsigned char byte;
enum { NP=259 };
struct page { uint32_t before, buf[1024], after, flush; };
struct svc_rqst {
    struct page *rq_pages[NP];
    struct { struct { void *iov_base; } head[1]; } rq_arg;
};
static struct page pages[NP];
static struct svc_rqst rq;
struct sock { size_t sk_rx_pad, sk_tcplen, sk_datalen; int final; };
struct prog { unsigned pg_prog; };
struct serv { struct prog *sv_programs; };
static struct prog program = {100003};
static struct serv server = {&program};
#define trace_svcsock_tcp_recv(x,y) ((void)0)
static unsigned rx_align, cases, filters, compacted, aligned, shortfall;
static uint32_t wire[NP*1024];
#define W ((byte *)wire)
static size_t limit, offset, response, total;

/* functions */

static ssize_t svc_tcp_read_msg(struct svc_rqst *r, size_t buflen,
                                size_t seek, size_t h)
{
    size_t n = min(buflen-seek,limit), left=n;
    response=DIV_ROUND_UP(buflen,PAGE_SIZE);
    assert(response<NP && (!h || !seek));
    assert(offset+n<=total);
    if (!n) return -11; /* EAGAIN including after the separate prefix */
    for (size_t j=0; left; j++) {
        assert(j<response);
        size_t size=(!j && h) ? h : PAGE_SIZE;
        if (seek>=size) { seek-=size; continue; }
        size_t step=min(size-seek,left);
        memcpy(page_address(r->rq_pages[j])+seek,W+offset,step);
        offset+=step; limit-=step; left-=step;
        seek=0;
    }
    return n;
}
static void receive(struct sock *svsk)
{
    struct svc_rqst *rqstp=&rq;
    struct serv *serv=&server;
    size_t base=svsk->sk_datalen, want=total-base, head,pad;
    ssize_t len;
    unsigned mode;
    /* choose */
    if (len>=0) {
        svsk->sk_tcplen+=len;
        svsk->sk_datalen+=len;
    }
    assert(svsk->sk_datalen==offset && svsk->sk_tcplen==offset+4);
}

static size_t saved(struct sock *svsk)
{
    size_t len=svsk->sk_datalen, npages;
    /* count */
    return npages;
}

/* Independent encoder grows the header sequentially in XDR order. */
static size_t record(unsigned name,unsigned ng,unsigned fh,unsigned stable,
                     unsigned data)
{
    unsigned w=0;
#define OUT(x) do { wire[w++]=htonl(x); } while (0)
    OUT(42); OUT(0); OUT(2); OUT(100003); OUT(3); OUT(7); OUT(1);
    OUT(0); OUT(12); OUT(name);
    for(unsigned j=0;j<name;j+=4) OUT(0x41414141);
    OUT(101); OUT(101); OUT(ng);
    for(unsigned j=0;j<ng;j++) OUT(101+j);
    wire[7]=htonl((w-8)*4);
    OUT(0); OUT(0); OUT(fh);
    for(unsigned j=0;j<fh;j+=4) OUT(0xbadc0de);
    OUT(1); OUT(0x2000); OUT(data); OUT(stable); OUT(data);
#undef OUT
    return w*4;
}
static void check_bytes(struct sock *s,size_t h,size_t used)
{
    size_t physical=0;
    for(size_t j=0;j<used;) {
        if(j==h) physical+=s->sk_rx_pad;
        size_t k=physical/PAGE_SIZE, off=physical%PAGE_SIZE;
        size_t n=min(used-j,PAGE_SIZE-off);
        if (j<h) n=min(n,h-j);
        assert(k<saved(s));
        assert(!memcmp(page_address(rq.rq_pages[k])+off,W+j,n));
        j+=n; physical+=n;
    }
}
static void replay(unsigned mode,size_t h,size_t data,int valid,size_t cut,int final)
{
    struct sock sk={.sk_tcplen=4,.final=final};
    total=h+data; offset=0; limit=cut; rx_align=mode;
    size_t expected=DIV_ROUND_UP(total,PAGE_SIZE);
    for(size_t j=0;j<=expected;j++) {
        rq.rq_pages[j]=&pages[expected-j];
        memset(rq.rq_pages[j],0x5a,sizeof(struct page));
        rq.rq_pages[j]->flush=0;
    }
    rq.rq_arg.head[0].iov_base=page_address(rq.rq_pages[0]);
    receive(&sk);
    assert(offset==min(cut,total));
    int hit=mode && final && valid && cut>=h;
    assert(sk.sk_rx_pad==(hit ? PAGE_SIZE-h : 0));
    if(hit) aligned++;
    if(mode==2 && !valid && final && cut>h) {
        compacted++;
        for(size_t j=0;j<DIV_ROUND_UP(offset,PAGE_SIZE);j++)
            assert(rq.rq_pages[j]->flush);
    }
    if(mode && cut<h && cut) shortfall++;
    check_bytes(&sk,h,offset);
    while(offset<total) {
        /* Only the saved prefix can be trusted after a worker switch. */
        size_t keep=saved(&sk);
        assert(keep<=expected);
        for(size_t j=keep;j<expected;j++)
            memset(page_address(rq.rq_pages[j]),0x99,PAGE_SIZE);
        rx_align=0; /* changing policy must not lose prior geometry */
        limit=offset<2*PAGE_SIZE ? 2049 : total;
        receive(&sk);
    }
    check_bytes(&sk,h,total);
    assert(response==expected && saved(&sk)==expected);
    for(size_t j=0;j<=expected;j++)
        assert(pages[j].before==0x5a5a5a5a && pages[j].after==0x5a5a5a5a);
    for(size_t j=0;j<1024;j++) assert(pages[0].buf[j]==0x5a5a5a5a);
    cases++;
}

int main(void)
{
    for(size_t i=0;i<sizeof(wire);i++) W[i]=(i*73u+i/251u+i/4096u)%251u;
    for(unsigned name=0;name<=255;name++)
      for(unsigned ng=0;ng<=16;ng++)
        for(unsigned fh=1;fh<=64;fh++) {
            size_t h=record(name,ng,fh,ng%3,PAGE_SIZE);
            assert(rx_write_shape(wire,h,PAGE_SIZE)); filters++;
            assert(!rx_write_shape(wire,h-4,PAGE_SIZE));
            assert(!rx_write_shape(wire,h+4,PAGE_SIZE));
        }
    size_t h=record(8,1,32,1,65536);
    assert(h==128);
    unsigned bad[][2]={{1,1},{2,3},{3,0},{4,4},{5,6},{6,6},{7,20},{9,256},
                       {14,17},{16,1},{17,1},{18,0},{18,65},{28,4},
                       {29,4096},{30,3},{31,0}};
    for(size_t i=0;i<sizeof(bad)/sizeof(*bad);i++) {
        unsigned k=bad[i][0]; uint32_t old=wire[k];
        wire[k]=htonl(bad[i][1]);
        assert(!rx_write_shape(wire,h,65536));
        replay(2,h,65536,0,65536+h,1);
        wire[k]=old;
    }
    assert(!rx_write_shape(wire,127,65536));
    assert(!rx_write_shape(wire,516,65536));
    assert(!rx_write_shape(wire,h,65535));
    assert(!rx_write_shape(wire,h,0));
    for(unsigned g=0;g<4;g++) {
        unsigned data=(unsigned[]){4096,65536,262144,1048576}[g];
        h=record(g==3?255:8,g==3?16:1,g==3?64:32,g%3,data);
        size_t cuts[]={0,1,h-1,h,h+1,4095,4096,4097,h+4095,h+4096,h+4097,
                       data-1,data,data+1,h+data-1,h+data};
        for(unsigned invalid=0;invalid<=1;invalid++) {
            wire[5]=htonl(invalid ? 6 : 7);
            for(unsigned mode=0;mode<=2;mode++) {
                for(size_t j=0;j<sizeof(cuts)/sizeof(*cuts);j++)
                    replay(mode,h,data,!invalid,cuts[j],1);
                replay(mode,h,data,!invalid,h+data,0);
            }
        }
    }
    printf("PASS filters=%u records=%u aligned=%u compacted=%u short_prefix=%u\n",
           filters,cases,aligned,compacted,shortfall);
}
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("patch", type=Path, nargs="?",
                        default=Path(__file__).resolve().parents[1] / "align" / "RX-ALIGN.patch")
    parser.add_argument("--sanitize", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="rx-split-") as tmp:
        exe = Path(tmp) / "check"
        flags = ["-fsanitize=address,undefined", "-no-pie"] if args.sanitize else []
        subprocess.run(["cc", "-std=gnu11", "-O1", "-Wall", "-Wextra", "-Werror",
                        *flags, "-x", "c", "-", "-o", str(exe)], input=extract(args.patch),
                       text=True, check=True, cwd=tmp)
        subprocess.run([str(exe)], cwd=tmp, check=True)


if __name__ == "__main__":
    main()
