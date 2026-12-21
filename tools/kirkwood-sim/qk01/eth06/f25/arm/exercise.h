/* Synthetic events; no socket, device, machine identity, or network. */
static const char *arm="1,2,1,2,1445,10000,3,1,3,1445,10001";
static void packet(struct net_device *d, bool tx, unsigned step) {
  struct sk_buff skb={.protocol=htons(ETH_P_IP),.len=tx?54:1488};
  u32 a=d->ifindex;
  struct iphdr ip={.version=4,.ihl=5,.protocol=IPPROTO_TCP,.tot_len=htons(tx?40:1488),
              .saddr=htonl(tx?1:a),.daddr=htonl(tx?a:1)};
  struct tcphdr tcp={.source=htons(tx?1445:9998+a),.dest=htons(tx?9998+a:1445),
      .seq=htonl(tx?55000:0xfffffe00U+step*1448),.ack_seq=htonl(tx?0xfffffe00U+step*1448:55000),
      .ack=1,.doff=5};
  size_t offset=tx?14:0;
  memset(skb.data,0xda,sizeof(skb.data));
  memcpy(skb.data+offset,&ip,sizeof(ip));memcpy(skb.data+offset+20,&tcp,sizeof(tcp));
  f25_packet(d,&skb,tx);
}
static void poll_event(unsigned index, unsigned step) {
  struct net_device d={.ifindex=index+2};
  struct f25_bank *f=f25_match(&d);
  if(f) {
    f25_put(f,1,0,0,0,0);
    f25_put(f,2,0,0,64,0);
    packet(&d,false,step);
    packet(&d,true,step+1);
    f25_put(f,3,0,0,1,0);
  }
  if(t0_stride) {
    struct t0_bank *b=&t0_banks[index];
    struct t0_sample *s=t0_begin(b,0);
    b->total.polls++;b->total.zero++;
    if(s) {s->reason="zero";s->tail=ktime_get_ns();s->returned=ktime_get_ns();}
  }
}
static void retry(bool after,int err) {
  struct sk_buff skb={.seq=55000,.len=1448};
  struct sock sk={.sk_family=AF_INET,.sk_rcv_saddr=htonl(1),.sk_daddr=htonl(2),
                  .sk_num=1445,.sk_dport=htons(10000),.icsk_ca_state=3};
  mv_f25_retransmit(&sk,&skb,1,err,after);
}
static void dump(unsigned id,unsigned cap, bool circular) {
  char name[64],buf[8192];
  struct inode ino={.data=(void *)(unsigned long)id};
  struct file f;
  loff_t off=0;
  int k;
  assert(!f25_open(&ino,&f));
  assert(f25_sizes_set("0",NULL)==-EBUSY && t0_set("1",NULL)==-EBUSY);
  snprintf(name,sizeof(name),"bank%u.bin",id);
  FILE *fp=fopen(name,"wb"); assert(fp);
  for(unsigned j=0;;j++) {
    ssize_t n=f25_read(&f,buf,j==0?1:j==1?181:sizeof(buf),&off);
    assert(n>=0); if(!n)break;
    assert(fwrite(buf,1,n,fp)==(size_t)n);
  }
  assert(!fclose(fp));
  assert(!f25_release(&ino,&f));
  assert(off==(loff_t)cap*(id<2?184:32));
  if(id<2){
    t0_port=id;t0_offset=cap-1;
    assert(t0_get(buf,NULL)>0);
    t0_offset=t0_banks[id].capacity;
    assert(t0_get(buf,NULL)==-ERANGE);
    t0_offset=0;
    k=t0_get(buf,NULL);
    assert(k>0 && k<PAGE_SIZE);
    snprintf(name,sizeof(name),"bank%u.txt",id);
    fp=fopen(name,"wb");assert(fp);
    assert(fwrite(buf,1,k,fp)==(size_t)k);assert(!fclose(fp));
  }
}
static void functional(unsigned n, bool ring) {
  char setup[128],buf[4096];
  struct file f;
  struct inode ino={.data=(void *)2};
  snprintf(setup,sizeof(setup),"%u,%u,%u,%u,%d",n,n,n,n,ring);
  assert(!f25_sizes_set(setup,NULL));
  assert(live==(int)n*432);
  int before=calls;
  assert(f25_sizes_set(setup,NULL)==-EBUSY);
  assert(f25_set("1,2,1,2,1445,10000,3,1,2,1445,10000",NULL)==-EINVAL);
  assert(!f25_set(arm,NULL));assert(f25_set(arm,NULL)==-EBUSY);
  assert(f25_get(buf,NULL)==-EBUSY && f25_open(&ino,&f)==-EBUSY);
  assert(!t0_set("1",NULL));
  assert(f25_sizes_set("0",NULL)==-EBUSY);
  u64 t=ticks;
  for(unsigned k=0;k<n+13;k++) {poll_event(0,k);poll_event(1,k);}
  assert(ticks>t);
  assert(!t0_set("0",NULL));
  t0_pending=1;
  assert(t0_get(buf,NULL)==-EBUSY);
  t0_pending=0;
  retry(false,0);retry(true,-16);
  assert(f25_trigger && f25_tail==64);
  for(int j=0;j<64;j++) {
    assert(mv_f25_active);
    f25_put(&f25_b[j&1],1,0,0,0,0);
  }
  assert(!mv_f25_active && !t0_stride && !masked && f25_tail==0);
  assert(f25_b[0].seen==5*(n+13)+34 && f25_b[1].seen==5*(n+13)+32);
  t=ticks;
  poll_event(0,0);poll_event(1,0);
  assert(t==ticks && calls==before);
  assert(!f25_set("0",NULL));
  assert(f25_set(arm,NULL)==-EBUSY);
  int k=f25_get(buf,NULL);assert(k>0);
  assert(!strstr(buf,"1445") && !strstr(buf,"10000"));
  FILE *fp=fopen("events.txt","wb");assert(fp);
  assert(fwrite(buf,1,k,fp)==(size_t)k);assert(!fclose(fp));
  for(unsigned i=0;i<4;i++)dump(i,n,ring);
  assert(!f25_sizes_set("0",NULL) && !live && !f25_readers);
  assert(f25_open(&ino,&f)==-EBUSY && t0_get(buf,NULL)==-EBUSY);
}
static void negative(void) {
  struct net_device dev={.ifindex=2};
  struct sk_buff bogus={.protocol=htons(ETH_P_IP),.len=3};
  assert(f25_sizes_set("0,0,0,4096,0",NULL)==-EINVAL);
  assert(f25_sizes_set("0,0,65537,0,0",NULL)==-EINVAL);
  assert(f25_sizes_set("4096,0,0,0,2",NULL)==-EINVAL);
  assert(f25_sizes_set("1",NULL)==-EINVAL);
  for(int i=0;i<4;i++) {
    fail_at=calls+i;
    assert(f25_sizes_set("4096,4096,4096,4096,1",NULL)==-ENOMEM);
    assert(!live && !f25_prepared);
  }
  fail_at=-1;
  assert(!f25_sizes_set("0,4096,4096,4096,1",NULL));
  assert(!f25_set(arm,NULL));
  retry(false,0);retry(true,0);
  assert(f25_b[0].unanchored==2 && !f25_b[0].seen);
  f25_packet(&dev,&bogus,false);assert(f25_b[0].errors==1);
  dev.ifindex=4;packet(&dev,true,0);
  assert(!f25_b[0].seen && !f25_b[1].seen);
  assert(!f25_set("0",NULL));
  t0_pending=1;assert(f25_sizes_set("0",NULL)==-EBUSY);t0_pending=0;
  assert(!f25_sizes_set("0",NULL));
  assert(!t0_set("3",NULL));
  for(int i=0;i<775;i++)poll_event(0,i);
  assert(t0_banks[0].used==256 && t0_banks[0].lost==3);
  assert(!t0_set("0",NULL));
  assert(!f25_sizes_set("0",NULL) && !live);
}
#include "negative.inc"
int main(int argc,char **argv) {
  t0_ifindex=2;t0_peer=3;
  assert(argc==3);
  unsigned cap=atoi(argv[1]);
  bool wrap=atoi(argv[2]);
  negative();
  extra_checks();
  functional(cap,wrap);
  assert(peak==432*(int)cap);
  printf("PASS %u %u %d %d\n",cap,wrap,peak,live);
  return 0;
}
