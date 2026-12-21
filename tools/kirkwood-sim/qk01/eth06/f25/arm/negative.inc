static void extra_checks(void) {
  struct net_device d={.ifindex=2};
  struct sk_buff s={.protocol=htons(ETH_P_IP),.len=40};
  struct iphdr ip={.version=4,.ihl=5,.protocol=IPPROTO_TCP,.tot_len=htons(40),
                   .saddr=htonl(2),.daddr=htonl(1)};
  struct tcphdr tcp={.source=htons(10001),.dest=htons(1445),.seq=htonl(30000),
                     .ack_seq=htonl(55000),.ack=1,.doff=5};
  assert(!f25_sizes_set("4096,0,4096,4096,1",NULL));
  assert(f25_set("1,2,1,2,1445,10000,2,1,3,1445,10001",NULL)==-EINVAL);
  assert(!f25_set(arm,NULL));
  memcpy(s.data,&ip,20);memcpy(s.data+20,&tcp,20);
  f25_packet(&d,&s,false);
  assert(!f25_b[0].seen && !f25_b[0].anchored);
  tcp.source=htons(10000);tcp.syn=1;
  memcpy(s.data+20,&tcp,20);
  f25_packet(&d,&s,false);
  assert(f25_b[0].errors==1 && !f25_b[0].seen);
  tcp.syn=0;tcp.doff=7;
  memcpy(s.data+20,&tcp,20);
  f25_packet(&d,&s,false);
  assert(f25_b[0].errors==2);
  tcp.doff=5;
  memcpy(s.data+20,&tcp,20);
  f25_packet(&d,&s,false);
  assert(f25_b[0].anchored && !f25_b[0].data[0].seq && !f25_b[0].data[0].ack);
  assert(!f25_set("0",NULL));
  assert(!t0_set("5",NULL));
  for(unsigned j=0;j<20511;j++)poll_event(0,j);
  assert(t0_banks[0].used==4096 && t0_banks[0].lost==7);
  assert(t0_at(t0_banks,0)->id==36 && t0_at(t0_banks,4095)->id==20511);
  assert(f25_b[0].seen==1);
  assert(!t0_set("0",NULL) && !f25_sizes_set("0",NULL) && !live);
  /* ARM layout has pointer and struct tail padding. Never export them. */
  unsigned char out[184];
  struct t0_sample probe;
  memset(&probe,0xab,sizeof(probe));
  probe.reason="write";
  assert(!f25_encode(out,&probe));
  assert(out[92]==6 && !(out[93]|out[94]|out[95]));
  for(int j=0;j<4;j++)assert(!out[124+j] && !out[156+j]);
  probe.reason="unknown";
  assert(f25_encode(out,&probe)==-EIO);
}
