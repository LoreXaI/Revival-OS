/* Sequential selector tests. Simulate namespace membership independently of ifindex. */
static void check_port(int index, int peer, int isolated, int bank)
{
    struct net_device d = { .ifindex = index };
    struct sock sk = {
        .sk_family = AF_INET, .sk_rcv_saddr = htonl(1), .sk_daddr = htonl(peer),
        .sk_num = 1445, .sk_dport = htons(9998 + peer), .icsk_ca_state = 3
    };
    struct sk_buff skb = { .seq = 55000, .len = 1448 };
    device_ns = socket_ns = isolated ? &lab_net : &init_net;
    struct t0_bank *polls = t0_match(&d);
    struct f25_bank *events = f25_match(&d);
    assert(polls == (bank < 0 ? NULL : &t0_banks[bank]));
    assert(events == (bank < 0 || isolated ? NULL : &f25_b[bank]));

    /* packet() uses the index as synthetic peer, so exercise data on unchanged
       indices only. The TCP callback has no ifindex. */
    unsigned b = peer - 2, other = 1 - b;
    unsigned start = f25_b[b].seen, untouched = f25_b[other].seen;
    assert(f25_b[b].anchored);
    if (peer == index)
        packet(&d, false, 1);
    unsigned frames = f25_b[b].seen - start;
    assert(frames == (unsigned)(peer == index && !isolated));
    mv_f25_retransmit(&sk, &skb, 1, 0, false);
    mv_f25_retransmit(&sk, &skb, 1, 0, true);
    unsigned callbacks = f25_b[b].seen - start - frames;
    assert(callbacks == (isolated ? 0u : 2u));
    assert(f25_b[other].seen == untouched);
    printf("%d %d %d %d %d %u %u\n", index, peer, isolated, bank,
           events ? (int)(events - f25_b) : -1, frames, callbacks);
}

int main(void)
{
    t0_ifindex = 2;
    t0_peer = 3;
    assert(!f25_sizes_set("4096,4096,4096,4096,0", NULL));
    assert(!f25_set(arm, NULL));
    assert(!t0_set("1", NULL));
    /* Start isolated before any anchor. No TCP, packet or missing-anchor
       counter is emitted for the rejected device and socket. */
    device_ns = socket_ns = &lab_net;
    struct net_device cold = { .ifindex = 2 };
    packet(&cold, false, 0);
    retry(false, 0);
    retry(true, 0);
    assert(t0_match(&cold) == t0_banks && !f25_match(&cold));
    assert(!f25_b[0].anchored && !f25_b[0].seen && !f25_b[0].unanchored);
    device_ns = socket_ns = &init_net;
    for (int i = 2; i <= 3; i++) {
        struct net_device dev = { .ifindex = i };
        packet(&dev, false, 0);
    }
    puts("ifindex peer isolated t0_bank f25_bank frames retx_callbacks");
    check_port(2, 2, 0, 0);
    check_port(3, 3, 0, 1);
    check_port(3, 3, 1, 1);
    check_port(2, 3, 1, 0); /* same index as management in a different namespace */
    check_port(4, 3, 1, -1);
    check_port(4, 3, 0, -1); /* old tuple still matches TCP after renumbering */
    check_port(3, 3, 0, 1);
    assert(!f25_b[0].errors && !f25_b[1].errors);
    assert(!t0_set("0", NULL));
    assert(!f25_set("0", NULL));
    assert(!f25_sizes_set("0", NULL) && !live);
    return 0;
}
