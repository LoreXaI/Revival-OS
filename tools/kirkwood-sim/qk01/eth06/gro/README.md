# ETH-06 · Aggregazione IPv4

Le unità sono segmenti equivalenti per SKB IPv4. Il rapporto H3 basato su
softnet rimane in un campo diverso anche nella riduzione per F6.
Da `tools/kirkwood-sim/qk01` si possono rigiocare gli estratti senza rete.

```sh
python3 -B -m eth06.gro ../../../wiki/docs/testing/evidence/eth06/gro-v1
python3 -B -m unittest test_eth06_gro
```

## Acquisizione minima ai bordi

`edges.sh` legge soltanto le tabelle Linux aggregate. Eseguirlo nel contesto
di misura esistente, ai bordi quieti, fuori dal tratto cronometrato. Inviare
il resoconto sul canale di controllo dopo la lettura. Nessuna sessione
aggiuntiva per il singolo contatore. Conservare le due risposte integrali
anonimizzate, le rispettive impronte e i tempi monotoni di inizio e fine.
La terza tabella è una seconda lettura di snmp per rilevare movimento nel
corso dell'acquisizione. Se ha un costo rilevante valutarlo separatamente.

`tables(text)` produce righe strutturate in ordine, mantenendo anche colonne
inattese e sentinelle con segno. Il chiamante verifica i delimitatori e
conserva l'originale separato prima di ridurre. Per vecchi file privi della
seconda lettura usare la sola proiezione con incertezza di bordo esplicita.

```sh
python3 -B -m eth06.gro before.txt after.txt
```

Il riduttore per coppie accetta anche gli snapshot storici con Ip e IpExt
in ordine diverso. L'identità di avvio e namespace, il verso, la copertura
del flusso e il traffico estraneo richiedono le ricevute della campagna.
Controllare anche errori TCP, NIC, scarti MIB e softnet, MTU, LRO, GRO
software e hardware. Non dedurre la suddivisione per porta, le cause di
flush o il lavoro CPU a partire dalla sola media.

## Controllo differenziale nel guest

Usare la fixture privata di rilascio, gli ingressi di QK-01 e una copia
sacrificabile della p1 P4. Aggiungere solo nel guest `/usr/bin/testgro`
da `receiver.c` compilato con `arm-linux-gcc -Os -static -s` e
`/usr/bin/testedge` da `edges.sh`. Verificare l'impronta della copia prima e
dopo. Avvio minimale con /bin/sh, proc, sysfs, tmpfs, VersatilePB ARM926 e
8139cp. Rete utente QEMU isolata, inoltri TCP da localhost a 10.0.2.15
porte 19000–19003 e filter-dump maxlen 80 nella directory privata temporanea.

1. Leggere il flag iniziale con `testgro`. Per ogni porta avviare nella
   console seriale `testgro MODE PORT`, con MODE secondo l'ordine del lotto.
   Verificare il flag tramite ioctl e, per la variante conclusiva, anche
   con `/usr/libexec/revival/chassis/ethtool -k eth0`.
2. Acquisire il bordo, inviare `bytes(range(256)) * 32768` dall'host,
   terminare la scrittura e verificare EOF. Il ricevente confronta tutti
   i byte, legge TCP_INFO e ripristina lo stato. Attendere la chiusura
   e il drenaggio prima del secondo bordo. Se il ricevente fallisce,
   interrompere il lotto e distruggere il guest di prova.
3. Contare con `net_capture._records` le trame IPv4 in ingresso per porta.
   Verificare Ethernet senza VLAN, IPv4 senza opzioni, lunghezza IP al più
   1500 e solo TCP per il destinatario. Confrontare con la somma ECN.
   Conservare conteggi e impronte del PCAP, rimuovere i prefissi temporanei.
4. Le sessioni 1–3 hanno una sola coppia di letture, la 4 ripete snmp e
   la 5 usa le tabelle complete. La 1 precede il controllo TCP_INFO e softnet.
   I risultati sono funzionali. Il tempo del guest non calibra il Marvell.
