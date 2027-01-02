// SPDX-License-Identifier: GPL-3.0-or-later
// Ordered RPC and readahead dependencies from pipeline01.chain, 64 KiB, integer ns.
// No device or network operations. Private monotone clocks per simulated transfer.
#include <stdint.h>
#include <assert.h>

typedef int64_t tick;
enum { UNIT=64, M=16, MAX=264*M, N=MAX+32 };
enum { RPC, DEPTH, WORKERS, WIDTH, RESIDUE, START, CREDIT, ACK, THINK, WIRE, MEDIA,
       SETUP, PRESSURE, OUTAGE, PENALTY, SIZE, PREP, HOT, MESSAGE, FIELDS };
enum { TOTAL, FIRST, P99, MAXGAP, REQUESTS, UNUSED, LIVE, WAIT, READY, COLUMNS };

static inline tick max(tick a,tick b){ return a>b?a:b; }
static inline tick min(tick a,tick b){ return a<b?a:b; }

static void transfer(const tick *a, tick *out, const tick *clock, int shift)
{
    // File-scoped scratch. The real growth guard remains authoritative.
    tick done[N], insert[N], host[8]={0}, release[MAX], ack[MAX];
    tick storage=0, queue=0, line=0, cpu=0, prev=0, wait=0, fourth[4]={0};
    int pos=0, jobs=0, op=0, live=0, freed=0, hits=0, marker=0;
    int stop=a[SIZE], rpc=a[RPC], width=a[WIDTH], first=a[START];
    assert(stop>=16*M && stop<=MAX && !(stop%M) && !(stop%rpc));
    assert(rpc>=1 && rpc<=128 && a[DEPTH]>0 && a[WORKERS]>=1 && a[WORKERS]<=8);
    assert(width>=2 && width<=16 && first>=4 && a[RESIDUE]>=1 &&
           a[RESIDUE]<=width && a[CREDIT]>0 && a[WIRE]>0 && a[MEDIA]>0);
    for(int i=0;i<stop;i+=rpc,op++){
        int w=0;
        for(int h=1;h<a[WORKERS];h++) if(host[h]<host[w]) w=h;
        tick arrive=op<a[DEPTH]?0:release[op-a[DEPTH]]+a[THINK];
        tick start=max(arrive,host[w]), ready=start;
        int end=i+rpc;
        while(marker<end){
            assert(marker>=i && marker<=pos);
            if(marker>i) ready=max(ready,done[marker-1]);
            if(marker<pos) ready=max(ready,insert[marker]);
            int wide=(pos>=first && pos<a[PRESSURE]);
            // Startup reproduces initial requests of 128,128 then marker at 192.
            int len=wide?width:((pos==0 && first%2)?1:2);
            if(!pos && a[HOT]) len=2;
            assert(pos+len<=N);
            if(!a[HOT]){
                tick cost=pos?0:10000000;
                if(pos<=a[OUTAGE] && a[OUTAGE]<pos+len) cost+=a[PENALTY];
                tick service=a[SETUP]+len*a[MEDIA];
                if(clock) service=clock[pos+len]-clock[pos];
                storage=max(storage,ready)+cost+service;
                jobs++;
            }
            for(int j=pos;j<pos+len;j++){
                done[j]=storage;
                insert[j]=ready;
            }
            // Peak referenced span, including issued tail, not allocated bytes.
            while(freed<i && ack[freed]<=ready) freed++;
            if(!a[HOT]) live=max(live,pos+len-freed);
            pos+=len;
            if(wide) marker=pos-a[RESIDUE];
            else if(first==262 && pos<=4) marker=pos==4?3:pos;
            else marker=pos-2;
            if(marker<0) marker=0;
        }
        assert(pos>=end);
        tick finish=max(ready,done[end-1]);
        hits+=finish==start;
        wait+=finish-start;
        if(a[MESSAGE]){
            cpu=max(cpu,finish)+rpc*a[PREP];
            finish=cpu;
        }
        queue=max(queue,finish);
        for(int j=i;j<end;j++){
            if(j>=a[CREDIT]) queue=max(queue,ack[j-a[CREDIT]]);
            // PREP is an alternative serialized production stage, NOT added to
            // an envelope that already charges CPU service.
            if(!a[MESSAGE] && a[PREP]) cpu=max(cpu,queue)+a[PREP];
            queue=max(cpu,queue);
            tick dt=clock? clock[N+((j/M+shift)%263)] : a[WIRE];
            line=max(line,queue)+dt;
            ack[j]=line+a[ACK];
            if(!((j+1)%M)){
                if(!prev) out[FIRST]=line;
                else {
                    tick d=line-prev;
                    for(int t=0;t<4;t++) if(d>fourth[t]){
                        tick swap=fourth[t]; fourth[t]=d; d=swap;
                    }
                }
                prev=line;
            }
        }
        host[w]=queue;
        release[op]=line;
    }
    out[TOTAL]=line;
    out[P99]=fourth[(stop/M-1)/100];
    out[MAXGAP]=fourth[0];
    out[REQUESTS]=jobs;
    out[UNUSED]=a[HOT]?0:(pos-stop)*UNIT;
    out[LIVE]=live*UNIT;
    out[WAIT]=wait;
    out[READY]=hits;
}

void batch(const tick *a, tick *out, int n, int threads){
    #pragma omp parallel for schedule(static) num_threads(threads)
    for(int j=0;j<n;j++)
        transfer(a+j*FIELDS,out+j*COLUMNS,0,0);
}

// 263 empirical intervals. Rotate the delivery record, never the first MiB.
void record(const tick *a, tick *out, int n, int threads, const tick *clock){
    #pragma omp parallel for schedule(static) num_threads(threads)
    for(int j=0;j<n;j++)
        transfer(a+j*FIELDS,out+j*COLUMNS,clock,j%263);
}
