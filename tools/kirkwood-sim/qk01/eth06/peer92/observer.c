// SPDX-License-Identifier: GPL-2.0
#include <linux/bpf.h>
#include <bpf/bpf_helpers.h>
typedef __u8 u8;
typedef __u16 u16;
typedef __u32 u32;
typedef __u64 u64;
struct config { u32 index, local, remote, port, ino; };
struct totals { u64 seen, lost, bad, nonlinear, fragment, other, rx, tx, timer; };
#define SINGLE(name,maptype,value_type) struct { __uint(type,maptype); __type(key,u32); __type(value,value_type); __uint(max_entries,1); } name SEC(".maps")
SINGLE(peer, BPF_MAP_TYPE_HASH, u32);
SINGLE(config, BPF_MAP_TYPE_ARRAY, struct config);
SINGLE(counts, BPF_MAP_TYPE_ARRAY, struct totals);
struct {__uint(type,BPF_MAP_TYPE_RINGBUF); __uint(max_entries, 16 << 20);} meta SEC(".maps");
#define IFINDEX cfg->index
#define NETINO cfg->ino
#define LOCAL4 cfg->local
#define PEER4 cfg->remote
#define PORT cfg->port

struct event {
    u64 ns;
    u32 seq, ack, len;
    u16 win, gso;
    u8 kind, flags, nopt, cpu;
    u8 options[40];
    u32 pad[7];
}; // 96 bytes, kind at offset 24 for both formats
#define GET(x,base,off) do { if (bpf_probe_read_kernel(&(x), sizeof(x), (char *)(base)+(off))) goto fail; } while (0)
#define INC(x) __sync_fetch_and_add(&c->x,1)
#define BE16(x) __builtin_bswap16(x)
struct v4 {u8 v,tos;u16 len,id,frag;u8 ttl,proto;u16 sum;u32 src,dst;};
struct tcp {u16 src,dst;u32 seq,ack;u8 off,flags;u16 win,sum,urg;};

static __always_inline int packet(void *skb, u8 kind) {
    u64 stamp=bpf_ktime_get_ns();
    u32 zero=0, ifindex=0, len=0, paged=0, end=0;
    struct totals *c=bpf_map_lookup_elem(&counts,&zero);
    struct config *cfg=bpf_map_lookup_elem(&config,&zero);
    if (!cfg) return 0;
    if (!c || !skb) return 0;
    void *dev=0,*head=0,*data=0;
    GET(dev,skb,16);
    if (!dev) return 0;
    GET(ifindex,dev,224);
    if (ifindex!=IFINDEX) return 0;
    void *net=0; u32 ino=0;
    GET(net,dev,264); if (!net) return 0;
    GET(ino,net,280); if (ino!=NETINO) return 0;
    u16 protocol=0; GET(protocol,skb,180); if (protocol!=BE16(0x0800)) return 0;
    GET(data,skb,208); GET(len,skb,112); GET(paged,skb,116);
    GET(head,skb,200); GET(end,skb,192);
    if (!data || !head || paged>len) goto fail;
    u32 linear=len-paged;
    char *ip=data;
    if (kind==2) {
        u16 off=0;
        GET(off,skb,184);
        ip=(char *)head+off;
        if ((u64)ip<(u64)data || (u64)ip-(u64)data>linear) return 0;
        linear-=(u64)ip-(u64)data;
    }
    if (linear<20) { INC(nonlinear); return 0; }
    struct v4 v={};
    GET(v,ip,0);
    if ((v.v>>4)!=4 || v.proto!=6) return 0;
    if (v.src!=(kind==2 ? LOCAL4 : PEER4) || v.dst!=(kind==2 ? PEER4 : LOCAL4)) return 0;
    if (BE16(v.frag)&0x3fff) { INC(fragment); return 0; }
    u32 ihl=(v.v&15)*4;
    if (ihl<20 || linear<ihl+20) { INC(nonlinear); return 0; }
    struct tcp t={};
    GET(t,ip,ihl);
    if (BE16(kind==2 ? t.dst : t.src)!=PORT) return 0;
    u32 client=BE16(kind==2 ? t.src : t.dst);
    if (kind==2 && (t.flags&0x12)==2) bpf_map_update_elem(&peer,&zero,&client,BPF_NOEXIST);
    u32 *bound=bpf_map_lookup_elem(&peer,&zero);
    if (!bound || *bound!=client) { INC(other); return 0; }
    u32 thl=(t.off>>4)*4;
    if (thl<20 || BE16(v.len)<ihl+thl) goto fail;
    if (linear<ihl+thl) { INC(nonlinear); return 0; }
    struct event e={};
    e.kind=kind; e.ns=stamp; e.cpu=bpf_get_smp_processor_id();
    e.seq=__builtin_bswap32(t.seq); e.ack=__builtin_bswap32(t.ack);
    e.flags=t.flags; e.win=BE16(t.win); e.len=BE16(v.len)-ihl-thl;
    GET(e.gso,head,end+6);
    e.nopt=thl-20;
    // Do not fetch a fixed prefix beyond the TCP header.
    if (thl>20 && thl<=60 && bpf_probe_read_kernel(e.options,thl-20,ip+ihl+20)) goto fail;
    if (kind==2) INC(tx); else INC(rx);
    INC(seen);
    if (bpf_ringbuf_output(&meta,&e,sizeof(e),1)) INC(lost);
    return 0;
fail:
    INC(bad);
    return 0;
}
#ifdef TAP
SEC("raw_tp/netif_receive_skb_entry")
#else
SEC("raw_tp/napi_gro_receive_entry")
#endif
int ingress(struct bpf_raw_tracepoint_args *ctx) {return packet((void *)ctx->args[0],1);}
SEC("raw_tp/net_dev_start_xmit")
int egress(struct bpf_raw_tracepoint_args *ctx) {return packet((void *)ctx->args[0],2);}


#ifdef SENDER
struct instant {
    u64 ns, now, expires;
    u8 kind, pending, ca, cpu;
    u32 srtt8, packets, una, nxt, mss, cwnd, ssthresh, lost, sacked, retrans, high, rto;
    u32 seq, endseq;
    int err;
    u32 bits, wnd;
};
static __always_inline int record_timer(void *sk,u8 kind,u32 bits,void *skb,int err) {
    u64 stamp=bpf_ktime_get_ns();
    u32 zero=0;
    u32 *bound=bpf_map_lookup_elem(&peer,&zero);
    struct totals *c=bpf_map_lookup_elem(&counts,&zero);
    struct config *cfg=bpf_map_lookup_elem(&config,&zero);
    if (!cfg) return 0;
    if (!bound || !c || !sk) return 0;
    u16 family=0,local=0,remote=0;
    GET(family,sk,16); GET(local,sk,14); GET(remote,sk,12);
    if (family!=2 || *bound!=local || BE16(remote)!=PORT) return 0;
    u32 src=0,dst=0,ino=0;
    void *net=0;
    GET(src,sk,4); GET(dst,sk,0); GET(net,sk,48);
    if (src!=LOCAL4 || dst!=PEER4 || !net) return 0;
    GET(ino,net,280); if (ino!=NETINO) return 0;
    struct instant t={};
    t.ns=stamp; t.now=bpf_jiffies64(); t.kind=kind;
    t.cpu=bpf_get_smp_processor_id();
    GET(t.expires,sk,464); GET(t.pending,sk,1290); GET(t.ca,sk,1288); t.ca&=31;
    GET(t.srtt8,sk,1744); GET(t.packets,sk,1748);
    GET(t.una,sk,1736); GET(t.nxt,sk,1732); GET(t.mss,sk,1488);
    GET(t.cwnd,sk,1492); GET(t.ssthresh,sk,1540); GET(t.lost,sk,1500);
    GET(t.sacked,sk,1504); GET(t.retrans,sk,1528); GET(t.high,sk,1520);
    GET(t.rto,sk,1224); GET(t.wnd,sk,1484);
    u8 flags=0; GET(flags,sk,1977); t.bits=bits|(flags&4);
    if (skb) {GET(t.seq,skb,40); GET(t.endseq,skb,44); t.err=err;}
    INC(timer); INC(seen);
    if (bpf_ringbuf_output(&meta,&t,sizeof(t),1)) INC(lost);
    return 0;
fail:
    INC(bad);
    return 0;
}
SEC("fentry/tcp_schedule_loss_probe")
int schedule_enter(u64 *ctx) {
    return record_timer((void *)ctx[0],3,ctx[1]&1,0,0);
}
SEC("fexit/tcp_schedule_loss_probe")
int schedule_exit(u64 *ctx) {
    return record_timer((void *)ctx[0],4,(ctx[1]&1)|((ctx[2]&1)<<1),0,0);
}
SEC("fentry/tcp_send_loss_probe")
int fire_enter(u64 *ctx) {
    return record_timer((void *)ctx[0],5,0,0,0);
}
SEC("fexit/tcp_send_loss_probe")
int fire_exit(u64 *ctx) {
    return record_timer((void *)ctx[0],6,0,0,0);
}
SEC("raw_tp/tcp_retransmit_skb")
int rexmit(struct bpf_raw_tracepoint_args *ctx) {
    return record_timer((void *)ctx->args[0],7,0,(void *)ctx->args[1],(int)ctx->args[2]);
}
_Static_assert(sizeof(struct instant)==96, "timer");
#endif
_Static_assert(sizeof(struct event)==96, "packet");
char LICENSE[] SEC("license")="GPL";
