# RX-COPY · Quali copie attraversano il MAC e la consegna TCP?

Linux 6.12.119, Kirkwood H3/96, MTU 1500. **Il driver consegna il payload a GRO senza copiarlo.** La copia ordinaria verso il ricevitore avviene molto più tardi. Una richiesta da 64 KiB può comportare decine di copie su pezzi distinti. Nel ramo splice di TCP il limite effettivo può essere il numero di riferimenti nella pipe. Nessuna misura nuova sul NAS.

## Dal descrittore al processo

- Driver della build 96, SHA-256 `8686333b897d10e6ce4a6503f9dad0fc454e607c0fff950aa093466bda5b342a`, righe 506–655 e 2452–2478. La testa è allocata con netdev_alloc_skb. La mappa RX copre 1536 B. Pubblicazione dopo wmb, OWN e rmb al ritorno, unmap completo, convalida FIRST/LAST, errori e lunghezza, scarto dei due byte iniziali e dei quattro CRC. Il percorso valido usa skb_put, eth_type_trans e napi_gro_receive. La manutenzione cache DMA resta separata dalla copia.
- `net/core/skbuff.c` 729–792 e `include/linux/skbuff.h` 5268–5279. Per richiesta 1536 B, padding 32 B, coda 256 B, GFP_ATOMIC, il ramo page_frag alloca 1824 B, __build_skb e head_frag=1. Al fallimento ritorna NULL. L'altro percorso __alloc_skb dipende dalla dimensione o dai flag di allocazione. La presenza di head_frag al refill non ne prova la permanenza fino a splice. Un clone effettivamente condiviso è diverso da una testa allocata su frammento di pagina.
- `net/core/gro.c` 91–220. Se la fusione riesce e c'è spazio, la testa del successivo frame viene rappresentata con un descrittore di pagina. Si trasferiscono riferimenti e metadati. Se i frammenti superano il limite, è possibile concatenare SKB in frag_list o interrompere l'aggregazione. `net/ipv4/tcp_input.c` 4930–4947, 5208 ss. e `net/core/skbuff.c` 6073–6147. TCP può accorpare ulteriormente, anche con una copia skb_copy_bits quando c'è tailroom sufficiente. Il conteggio TCPRcvCoalesce da solo non discrimina questo ramo.
- `net/ipv4/tcp.c` 2759–2806, `net/core/datagram.c` 388–468 e 521–541. Con recv ordinario skb_copy_datagram_iter visita la testa, i frags e ricorsivamente la frag_list. La chiamata a copy_to_iter dipende dalle porzioni utili interessate. CONFIG_HIGHMEM assente, quindi skb_frag_must_loop non forza una copia per pagina fisica attraversata (`include/linux/skbuff.h` 407–445). MSG_TRUNC evita la copia a destinazione, ma conserva avanzamento della sequenza e lavoro TCP. Non è una modalità di consegna di dati utilizzabili.
- `net/ipv4/tcp.c` 754–878 e 1568–1649, `net/core/skbuff.c` 3082–3265. Con splice si percorrono anche le frag_list. La porzione lineare richiesta passa per linear_to_page e memcpy se `!skb->head_frag || skb_cloned(skb)`. Se la testa è saltata dall'offset non c'è tale copia. I frags leggibili passano per riferimento. L'accorpamento nello stesso elenco spd richiede medesima pagina e intervalli contigui. Il drain verso /dev/null non rappresenta una scrittura su filesystem.
- **Lavoro potenzialmente evitabile.** CONFIG_MAX_SKB_FRAGS=17 limita gli elementi di un singolo spd. A ogni chiamata skb_splice_bits si possono preparare fino a 17 elementi prima che splice_to_pipe accetti quelli che entrano e sock_spd_release rilasci gli eccedenti (`fs/splice.c` 196–241). Al progresso parziale il socket può riprovare, anche se la pipe si è riempita. Il controllo iniziale di do_splice_read usa slot liberi × PAGE_SIZE, non la densità del payload. Conteggiare separatamente byte effettivi inseriti e riferimenti costruiti poi rilasciati. Una modifica globale sarebbe prematura.

## Controprova economica

Nei due RX da 256 MiB di ETH-06 84a, GE1/GE0 registrano MSS 1448 a entrambi i bordi e 186373/186332 segmenti. Il rapporto 372705/30444 = 12,242 è un indicatore globale softnet. Il campo segments_per_ipv4_skb è nullo e nessuna di queste misure identifica frags per SKB, teste condivise o copie. Verificati manifesti SHA256SUMS di turn84-v1, gro-v1 e f6-86-v1, wiki sperimentale eed8418. La misura del turno 84a usa recv.

Se ogni MSS da 1448 B arriva come riferimento separato, una pipe a 16 slot ospita al più 23168 B per riempimento. Un blocco di 65536 B richiede almeno tre ingressi e tre drenaggi nel ciclo rx84.c, con almeno 46 riferimenti se allineato alla sequenza MSS. Per contro, in asym01-rx/v1/loop.json i 16 MiB con pipe 65536 B richiedono 273/344 ingressi host e 283/289 qemu-user, pari rispettivamente a circa 61455/48771 e 59283/58053 B per ingresso. Il loopback riempie la pipe diversamente da questo caso teorico.

Se il confronto interessa, usare F_SETPIPE_SZ sulla sola pipe esplicita, fuori dal cronometro, confrontando 16 e 64 slot con verifica F_GETPIPE_SZ, dose e blocchi di 64 KiB invariati. Nessun cambio globale. Raccogliere distribuzione dei ritorni, ingressi e drain per MiB, CPU globale e del processo, pause e scarti. Se diminuiscono gli ingressi senza vantaggio CPU, conservare recv. Il controllo alternativo MSG_TRUNC elimina la destinazione senza introdurre riferimenti alla pipe. Conservare una prova separata dei contenuti. Non usare catture di pacchetti sul ricevitore nel confronto prestazionale perché potrebbero generare clone e modificare il percorso da misurare.

## Riscontro sulle istruzioni

Offset relativi agli oggetti ARM di eth-06/a/napi96/a/obj, ricavati con objdump -dr. In mv643xx_eth.o __netdev_alloc_skb a 0x276c e dma_unmap_page_attrs seguito da napi_gro_receive a 0x2d24 e 0x2df0. In skbuff.o __netdev_alloc_skb da 0x4c30, chiamate __page_frag_alloc_align a 0x4ccc e 0x4d20, __build_skb a 0x4ce8. __skb_splice_bits verifica il flag a 0x460c e chiama skb_cloned a 0x4618. Ramo condizionale __splice_segment con sk_page_frag_refill a 0x2ac4 e memcpy a 0x2b28. In tcp.o tcp_splice_data_recv chiama skb_splice_bits a 0x5fc. tcp_recvmsg_locked da 0x4078 contiene chiamate a skb_copy_datagram_iter. Questi indirizzi attestano la compilazione dei rami, non la loro frequenza.

SHA-256 oggetti

- mv643xx_eth.o `79f6b2c8f1a6ebfa4f5f5271e4883ca299e98e55cad23974e5f7a053e36fb292`
- skbuff.o `8600a9a61ffdb31bd539edc0c29ccba1bed2b64254abb025b46e60ed768a0573`
- gro.o `e4a5739c7188981f1c2df83547fd29f449d079e304f701fc6eee7e433b435151`
- tcp.o `8d9f8a41ab27fe52a49d2e6e892125698ba57b28b9b6454176bc3cff344e3dd4`
