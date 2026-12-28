#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare the 96 and S5 MD predicates and EDMA response handling on ARM926."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess as sp
import tempfile

PATCH = Path(__file__).with_name('s5.patch')
INPUTS = {
    'drivers/md/md.c': ('a35c725362a78ab10d8df88ec8b8823107c49895931f9a8905f97bde1112ced1',
                        '78cab0206a245b6597e34fa643e600fb418d99a24cdb46e481124c94dc7aabfc'),
    'drivers/ata/sata_mv.c': ('a66456a982c5907c7fb01edac26da8555cdc0bf0c3777ccac7eb7183540f8577',
                              '3de499b73e86417d2f5dc631cf3643c17feee10d7ad3e25b3b1e00008a0e4403'),
}


def sources(tree, work):
    # Reverse only local copies. Both kernel inputs stay untouched.
    files = []
    for path, hashes in INPUTS.items():
        data = (tree / path).read_bytes()
        if sha256(data).hexdigest() != hashes[1]:
            raise ValueError('unexpected S5 source ' + path)
        tmp = work / path
        tmp.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_bytes(data)
        files.append(data.decode())
    sp.run(['patch', '--batch', '-s', '-p1', '-R', '--fuzz=0'],
           cwd=work, input=PATCH.read_bytes(), check=True)
    for path, hashes in INPUTS.items():
        data = (work / path).read_bytes()
        if sha256(data).hexdigest() != hashes[0]:
            raise ValueError('unexpected pre-S5 source ' + path)
        files.append(data.decode())
    return files


SHIM = r"""
#include <stdint.h>
#include <stdio.h>
#include <stdbool.h>
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef uint64_t sector_t;
struct mddev { unsigned long resync_mark; sector_t resync_mark_cnt; int recovery_active; int md_minor; };
struct out {unsigned int result, min, max, tick, rate, samples, reads;};
static struct out x;
static int floor_v, ceil_v, enabled;
#define HZ 100
#define MD_SYNC_IO_DEPTH 4
#define lower_32_bits(v) ((u32)(v))
#define upper_32_bits(v) ((u32)((v)>>32))
#define PHY(g,e,...) do { if(enabled) { \
    const u32 a[12]={__VA_ARGS__}; \
    if ((g)!=5 || ((e)==9 && (a[0]!=0 || a[3]!=(u32)(MD_SYNC_IO_DEPTH*sectors))) || \
        ((e)==21 && (a[0]!=1 || a[1]!=7 || a[2]!=status || a[3]!=ncq))) __builtin_trap(); \
    x.samples++; \
} } while(0)
static unsigned sectors, status, ncq;
#define PHY_WAIT(e,w) do {} while(0)
#define PHY_MD(e,...) do { if(enabled) { \
    const u32 a[12]={mddev->md_minor,__VA_ARGS__}; \
    x.tick=a[1]; x.rate=a[2]; \
    if((e)!=6 || a[3]!=(u32)floor_v || a[4]!=(a[2]>(u32)floor_v ? (u32)ceil_v : 0) || \
       a[5]!=mddev->resync_mark || ((sector_t)a[7]<<32 | a[6])!=mddev->resync_mark_cnt || \
       ((sector_t)a[9]<<32 | a[8])!=io_sectors || ((sector_t)a[11]<<32 | a[10])!=recovery_done) \
        __builtin_trap(); \
    x.samples++; \
} } while(0)
#define speed_min(mddev) (x.min++,floor_v)
#define speed_max(mddev) (x.max++,ceil_v)
#define atomic_read(xp) (x.reads++, *(xp))
#define jiffies (x.reads++, tick)
static void sleep_for(unsigned int ms) { if(ms!=500)__builtin_trap(); x.result=2; }
struct ata_port {unsigned port_no;};
struct mv_crpb {u16 flags;};
#define le16_to_cpu(v) (v)
#define EDMA_ERR_DEV 4
#define CRPB_FLAG_STATUS_SHIFT 8
/* The real ac_err_mask distinguishes HSM/device errors. Only zero is tested. */
#define ac_err_mask(v) ((v) & (128|32|8|1))
"""


def fragments(text, sata, old):
    d0 = text.index("/* Don't advance any baseline")
    d1 = text.index("/* e5797ae7033f:", d0)
    s0 = text.index("recovery_done = io_sectors - atomic_read(", text.index("void md_do_sync("))
    s1 = text.index("goto repeat;", s0)
    c0 = sata.index("static bool mv_process_crpb_response(")
    c1 = sata.index("static void mv_process_crpb_entries(", c0)
    return f"""
static int depth{old}(struct mddev *mddev,int init,int sectors,unsigned tick)
{{
    {text[d0:d1]}return false;
}}
static void calc{old}(struct mddev *mddev,sector_t io_sectors,unsigned tick)
{{
    unsigned currspeed;
    sector_t recovery_done;
    {'unsigned long speed_tick; int limit_min, limit_max;' if not old else ''}
    {text[s0:s1].replace('msleep(500);','sleep_for(500);')}return;
          }}
          x.result=1;
    }}
}}
{sata[c0:c1].replace("mv_process_crpb_response", "reply"+str(old))}
"""


CASES = r"""
static unsigned total, depths, replies;
static unsigned values[]={0,1,2,99,100,101,255,256,299,300,301,499,500,511,512,513,1000,65535,65536,0x7fffffff,0xfffffffe,0xffffffff};
int main(void)
{
 struct mddev m={0}; unsigned n=sizeof(values)/sizeof(values[0]);
 struct ata_port p={1};
 if(sizeof(unsigned long)!=4) return 1;
 for(enabled=0;enabled<=1;enabled++) {
   for(status=0;status<=65535;status++)
   for(ncq=0;ncq<2;ncq++) {
     struct mv_crpb response={status};
     x=(struct out){0};
     bool original=reply1(&p,&response,7,ncq);
     bool observed=reply0(&p,&response,7,ncq);
     if(original!=observed || x.samples!=enabled)return 5;
     replies++;
   }
   for(unsigned a=0;a<n;a++) {
     m.recovery_active=values[a];
     for(int sectors=8;sectors<=128;sectors*=16){
       for(int init=0;init<2;init++) {
         x=(struct out){0};
         int r=depth1(&m,init,sectors,0);
         unsigned c=x.reads;
         x=(struct out){0};
         int t=depth0(&m,init,sectors,0);
         if(t!=r || x.reads!=c+enabled*!init || x.samples!=enabled*!init)return 2;
         depths++;
       }
     }
   }
   for(unsigned j=0;j<n;j++)
   for(unsigned k=0;k<n;k++)
   for(unsigned u=0;u<n;u++)
   for(unsigned v=0;v<n;v++) {
     unsigned tick=values[j];
     m.resync_mark=tick-values[k];
     m.resync_mark_cnt=0xffffffffULL;
     m.recovery_active=512;
     sector_t i=m.resync_mark_cnt+values[u]+512;
     floor_v=values[v]; ceil_v=values[(v+5)%n];
     x=(struct out){0};
     calc1(&m,i,tick);
     struct out a=x;
     x=(struct out){0};
     calc0(&m,i,tick);
     if(a.result!=x.result || a.min!=x.min || a.max!=x.max || a.reads!=x.reads || x.samples!=enabled)return 3;
     if(enabled && (x.tick!=tick || x.rate!=values[u]/2/(values[k]/100+1)+1))return 4;
     total++;
   }
 }
 printf("{\"depth\":%u,\"speed\":%u,\"edma_status\":%u}\n",depths,total,replies);
}
"""


def run(args, work):
    md, sata, old_md, old_sata = sources(args.src, work)
    program = SHIM + fragments(md, sata, 0) + fragments(old_md, old_sata, 1) + CASES
    c = work / 'md.c'
    exe = work / 'test'
    c.write_text(program)
    sp.run([args.arm_cc, '-std=gnu11', '-O2', '-Werror', '-Wall',
            '-static', '-mcpu=arm926ej-s', c, '-o', exe], check=True)
    results = json.loads(sp.check_output([args.qemu, '-cpu', 'arm926', exe], timeout=30))
    if results != dict(depth=176, speed=468512, edma_status=262144):
        raise ValueError('incomplete coverage')
    return dict(results, source_sha256=sha256(c.read_bytes()).hexdigest(),
                binary_sha256=sha256(exe.read_bytes()).hexdigest())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('src', type=Path)
    parser.add_argument('--arm-cc', required=True)
    parser.add_argument('--qemu', required=True)
    with tempfile.TemporaryDirectory() as d:
        print(json.dumps(run(parser.parse_args(), Path(d)), sort_keys=True, indent=2))
