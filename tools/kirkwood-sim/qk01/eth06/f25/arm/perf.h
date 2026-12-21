/* Identical synthetic workload with the same driver taps in every mode.
 * Volatile accesses avoid optimizing the control loop away. No wire I/O. */
static volatile unsigned sum;
static noinline void loop(unsigned n) {
  struct net_device d={.ifindex=2};
  struct sk_buff skb={.protocol=htons(ETH_P_IP),.len=1488};
  struct sk_buff ack={.protocol=htons(ETH_P_IP),.len=54};
  struct iphdr ip={.version=4,.ihl=5,.protocol=IPPROTO_TCP,.tot_len=htons(1488),
              .saddr=htonl(2),.daddr=htonl(1)};
  struct tcphdr tcp={.source=htons(10000),.dest=htons(1445),.seq=htonl(150000),
      .ack_seq=htonl(55000),.ack=1,.doff=5};
  memcpy(skb.data,&ip,20);memcpy(skb.data+20,&tcp,20);
  ip.tot_len=htons(40);ip.saddr=htonl(1);ip.daddr=htonl(2);
  tcp.source=htons(1445);tcp.dest=htons(10000);tcp.seq=htonl(55000);
  memcpy(ack.data+14,&ip,20);memcpy(ack.data+34,&tcp,20);
  for(unsigned i=0;i<n;i++) {
#ifndef NO_TAPS
    struct f25_bank *f=f25_match(&d);
    if(f)f25_put(f,1,0,0,0,0);
    f=f25_match(&d);
    if(f)f25_put(f,2,0,0,64,0);
    struct t0_sample *s=NULL;
    if(READ_ONCE(t0_stride))s=t0_begin(t0_banks,64);
#endif
    for(unsigned j=0;j<4;j++) {
      u32 x=htonl(150000U+(4*i+j)*1448);
      memcpy(skb.data+24,&x,4);
      sum+=skb.data[26];
      __asm__ volatile(""::"r"(&skb):"memory");
#ifndef NO_TAPS
      if(READ_ONCE(mv_f25_active))f25_packet(&d,&skb,false);
#endif
      if(j&1){
        x=htonl(150000U+(4*i+j+1)*1448);
        memcpy(ack.data+42,&x,4);
        sum+=ack.data[44];
        __asm__ volatile(""::"r"(&ack):"memory");
#ifndef NO_TAPS
        if(READ_ONCE(mv_f25_active))f25_packet(&d,&ack,true);
#endif
      }
    }
#ifndef NO_TAPS
    if(s){s->rx=4;s->tail=ktime_get_ns();t0_finish(s);}
    if(f)f25_put(f,3,0,0,4,0);
#endif
  }
}
int main(void){
  const int caps[]={4096,16384,32768,65536};
  t0_ifindex=2;t0_peer=3;
  for(unsigned run=0;run<6;run++){
    for(unsigned index=0;index<4;index++){
      int cap=caps[(index+run)%4];
      for(int phase=0;phase<7;phase++){
        int mode=(run&1)?6-phase:phase;
#ifdef NO_TAPS
        if(mode)continue;
#endif
        char cfg[128];
        if(mode>=2){
          snprintf(cfg,sizeof(cfg),"%d,%d,%d,%d,1",cap,cap,cap,cap);
          assert(!f25_sizes_set(cfg,NULL));
        }
        if(mode==5)assert(!t0_set("17",NULL));
        if(mode==6) {
          assert(!t0_set("1",NULL)); assert(!f25_set(arm,NULL));
          loop(128); assert(!f25_set("0",NULL)); assert(!t0_set("0",NULL));
        }
        if(mode==1 || mode==2 || mode==4)assert(!t0_set("1",NULL));
        if(mode==3 || mode==4)assert(!f25_set(arm,NULL));
        sum=0;real_clock=1;ticks=0;
        u64 start=now(CLOCK_PROCESS_CPUTIME_ID);
        loop(16384);
        u64 elapsed=now(CLOCK_PROCESS_CPUTIME_ID)-start;
        real_clock=0;
        if(mode==3 || mode==4)assert(f25_b[0].seen==16384*9);
        if(mode==1 || mode==2 || mode==4 || mode==5)assert(t0_banks[0].seen==16384);
        printf("%u,%d,%d,%llu,%llu,%u\n",run,cap,mode,elapsed,ticks,sum);
        assert(!f25_set("0",NULL) && !t0_set("0",NULL));
        assert(!f25_sizes_set("0",NULL) && !live);
      }
    }
  }
  return 0;
}
