#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run the 96 poll guards and a descriptor ordinal test on the patched driver."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import runpy
import subprocess as sp
import tempfile

HERE = Path(__file__).resolve().parent
DRIVER = '7059e526278408bdb8cc69c66bb5b277c827f5f96104816366c87e15e22f8320'

POLL = r"""
#define PHY(g,e,...) do { \
    const u32 value[12] = { __VA_ARGS__ }; \
    if ((g)==1 && (e)==13) { \
        assert(value[1]==grant); \
        assert(value[2]==(grant ? 0x1234U << port_id : 0)); \
    } \
} while(0)
"""

# Real reclaim body. Synthetic device and FIFO, independent publication oracle.
SHIM = r"""
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
typedef uint32_t u32;
enum { N=31, DESC_DMA_MAP_PAGE=1, TX_ENABLE_INTERRUPT=0x800000,
       ERROR_SUMMARY=1 };
#define BUFFER_OWNED_BY_DMA 0x80000000U
struct tx_desc { u32 cmd_sts, buf_ptr, byte_cnt; };
struct sk_buff { int unused; } skb;
struct tx_queue {
    int index, tx_used_desc, tx_ring_size, tx_desc_count;
    u32 tx_packets, tx_skb;
    struct tx_desc tx_desc_area[N];
    char tx_desc_mapping[N];
};
struct net_device { int ifindex; struct { int tx_errors; } stats; } dev = { .ifindex=3 };
struct mv643xx_eth_private { struct net_device *dev; int work_tx; } port={&dev, 1};
struct netdev_queue { int locked; } lock;
static unsigned unmaps, freed, reclaimed_slots, checks, groups;
static u32 posted[N];
#define txq_to_mp(q) (&port)
#define netdev_get_tx_queue(d,q) (&lock)
#define __netif_tx_lock_bh(nq) assert(!((nq)->locked++))
#define __netif_tx_unlock_bh(nq) assert((nq)->locked-- == 1)
#define skb_queue_len(p) (*(p))
#define IS_TSO_HEADER(q,ptr) ((ptr)==2)
#define dma_unmap_single(dev,addr,...) do {assert((addr)==0); ++unmaps;} while (0)
#define dma_unmap_page(dev,addr,...) do {assert((addr)==1); ++unmaps;} while (0)
#define WARN_ON(x) (x)
#define dev_consume_skb_any(s) (++freed)
#define netdev_info(...) ((void)0)
static struct sk_buff *__skb_dequeue(u32 *n) {assert(*n); --*n; return &skb;}
static void event(struct tx_queue *q, unsigned g, unsigned e, const u32 *v)
{
    assert(lock.locked && v[0]==3 && v[1]==1 && v[3]<N);
    if (g==1 && !q->tx_desc_count)
        assert(v[2]==(u32)(q->tx_packets+1));
    else
        assert(v[2]==posted[v[3]]);
    if (g==2 && e==13)
        assert(v[4]==q->tx_desc_area[v[3]].buf_ptr);
    ++checks;
}
#define PHY(g,e,...) do { if (groups & (1U<<((g)-1))) \
    event(txq,g,e,(const u32[12]){ __VA_ARGS__ }); } while (0)
"""

CASES = r"""
int main(void)
{
    for (groups=0; groups<4; ++groups) {
        struct tx_queue q = { .index=1, .tx_used_desc=N-1, .tx_ring_size=N,
                              .tx_packets=UINT32_MAX-3 };
        unsigned i, need_unmap=unmaps, old=freed;
        for (i=0; i<128; ++i) {
            for (int j=1; j<=6; ++j) {
                ++q.tx_skb;
                ++q.tx_packets;
                for (int k=0; k<j; ++k) {
                    int slot=(q.tx_used_desc + q.tx_desc_count++) % N;
                    posted[slot]=q.tx_packets;
                    int mode=(k+j)%3;
                    q.tx_desc_area[slot]=(struct tx_desc){
                        k==j-1 ? TX_ENABLE_INTERRUPT : 0, mode, 32 };
                    q.tx_desc_mapping[slot]=mode==1;
                    need_unmap+=mode!=2;
                }
            }
            struct tx_desc *d=&q.tx_desc_area[q.tx_used_desc];
            d->cmd_sts |= BUFFER_OWNED_BY_DMA;
            assert(txq_reclaim(&q, 2, 0)==0);
            if (i%2) d->cmd_sts &= ~BUFFER_OWNED_BY_DMA;
            while (q.tx_desc_count) {
                int n=txq_reclaim(&q, i%11+1, !(i%2));
                assert(n>0 && !lock.locked);
                reclaimed_slots+=n;
            }
            assert(!q.tx_skb && unmaps==need_unmap);
        }
        assert(freed-old==6*128);
    }
    printf("{\"freed\":%u,\"slots\":%u,\"events\":%u}\n",freed,reclaimed_slots,checks);
}
"""


def verify(args, work):
    source = args.driver.read_text()
    if sha256(source.encode()).hexdigest() != DRIVER:
        raise ValueError('driver')
    fields = json.loads((HERE/'s12.json').read_text())
    seen = set()
    for call in re.findall(r'PHY\((.*?)\);', source, re.S):
        g, e, *payload = re.sub(r'[(][^()]*[)]', '', call).split(',')
        key = f'{int(g)}.{int(e)}'
        if len(fields[key]) != 1+len(payload) or len(payload) > 12:
            raise ValueError(key)
        seen.add(key)
    if set(fields) != seen:
        raise ValueError('schema')
    # Reuse the pinned test without modifying its production hash.
    run = runpy.run_path(str(HERE.parent/'candidate-191/test-rearm.py'))['run']
    cfg = run.__globals__
    git = cfg['git']

    def fixture(name):
        text = git(name)
        if name.endswith('/shim.h'):
            text = text.replace('int mtu,phydev;', 'int mtu,phydev,ifindex;')
        return text

    cfg.update(git=fixture, DRIVER=DRIVER, SHIM=cfg['SHIM'] + POLL)
    results = run(args, work)
    results['events'] = len(seen)
    start = source.index('static int txq_reclaim(')
    stop = source.index('/* tx rate control', start)
    c = work/'reclaim.c'
    c.write_text(SHIM + source[start:stop] + CASES)
    for target, compiler, extra, command in (
            ('host', 'cc', ['-no-pie', '-fsanitize=address,undefined',
                            '-fno-sanitize-recover=all'], []),
            ('arm', args.arm_cc, ['-static'], [args.qemu, '-cpu', 'arm926'])):
        exe = work/('reclaim-' + target)
        sp.run([compiler, '-O1', '-Wall', '-Werror', *extra, '-o', exe, c], check=True)
        results[target] = json.loads(sp.check_output([*command, exe], timeout=30))
    if results['host'] != results['arm']:
        raise ValueError('reclaim drift')
    return results


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('driver', type=Path)
    parser.add_argument('--arm-cc', required=True)
    parser.add_argument('--qemu', required=True)
    with tempfile.TemporaryDirectory() as temp:
        print(json.dumps(verify(parser.parse_args(), Path(temp)), sort_keys=True, indent=2))
