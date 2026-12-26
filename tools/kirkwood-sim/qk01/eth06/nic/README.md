# ETH-06 F4.1 · Ritorno di una NIC PCI nel guest

Il test usa due RTL8139 C+ emulati sullo stesso hub QEMU, chiuso al PC.
Si riusano il kernel ARM926 Linux 6.12.119 del laboratorio XOR, la sua
initramfs minimale ricostruita e le funzioni Netlink della prova VETH.
Il sorgente precedente è identificato da SHA-256
`e42de84e310fa08cf229c75cb357ee9cdc33ddc1ae5de5b0568280cce1c5d52f`.
La fixture non richiede privilegi sul PC. Il programma C va eseguito
solo dal suo init nel guest sintetico.

## Riproduzione

Usare percorsi assoluti senza spazi, un percorso di uscita nuovo e corto
per il socket Unix di QMP e gli ingressi identificati in
`wiki/docs/testing/evidence/eth06/nic-v1/guest.json`. Il kernel deve
includere NET_NS, PCI, 8139CP e initramfs. Servono un compilatore ARM
per il collegamento statico, BusyBox ARM statica, DTB VersatilePB,
gen_init_cpio, gzip e l’helper di uscita del guest. Da qk01 eseguire

```sh
timeout -k 2 20 python3 -B eth06/nic/guest.py \
  --cc "$CC" --qemu "$QEMU" --kernel "$ZIMAGE" --dtb "$DTB" \
  --busybox "$BUSYBOX" --exit "$GUEST_EXIT" --cpio "$GEN_INIT_CPIO" --out "$OUT"
```

La sequenza esatta di 19 marcatori include il riavvio della sola macchina
emulata tramite QMP, con i due socket TCP del trasferimento ancora aperti.
Il verbale conserva le impronte del log privato e degli ingressi, nonché
la sequenza da confrontare. Le assegnazioni di prova avvengono solo dopo
il controllo dei nomi e degli indirizzi hardware sintetici.

## Interpretazione

Due servizi UDP ricevono sulla stessa porta, uno nella rete di gestione
e l’altro nella rete di prova. Per ogni messaggio si verificano sorgente,
contenuto, destinatario positivo e assenza di copie per 100 ms. L’indirizzo
duplicato viene assegnato nei due spazi e instradato esplicitamente dal
peer. Si osservano la consegna locale e quella dalla scheda emulata.
Questo caso non copre il routing di un firmware completo. La continuità
di gestione è campionata tramite una connessione TCP di loopback per
avvio. Non si presume continuità fra gli avvii.

Il descrittore del namespace viene chiuso lasciando aperto il listener.
Una nuova connessione al listener riesce. Dopo la sua chiusura si aspetta
il ritorno della scheda e si controllano nome, indirizzo hardware, stato
amministrativo e assenza di IPv4. L’altra scheda viene disattivata ed
esplicitamente restituita. Sul ferro servono comunque la compatibilità
del driver, la politica di avvio, un mezzo di recupero indipendente e il
controllo dei servizi reali.

## F4.2 e F4.3 nel guest

Con gli stessi argomenti di guest.py eseguire `python3 -B eth06/nic/dual.py`
su una nuova destinazione. Lanciare solo dal PC con un kernel guest dotato di
NET_NS. Il programma di init allestisce quattro domini e due hub interni
senza collegamento alla LAN. Riusa le primitive di return.c. Ogni direzione
è vista dal lato pari della coppia di schede. Il primo mittente consegna un
blocco da 16 KiB al socket prima di sbloccare il secondo. L'ordine di arrivo
resta libero. Le prove misurano il primo e ultimo blocco ricevuto e il
massimo intervallo fra completamenti. Il controllo finale comprende EOF,
ritorno delle porte e disponibilità del servizio sintetico di gestione.

In dual.json il valore null del limite per flusso indica domanda libera.
Ogni flusso trasporta 512 KiB. Confrontare una linea a 4 MiB/s con due
linee a 2 MiB/s per la stessa offerta nominale totale. Usare il confronto
a pari limite per linea per studiare la concorrenza. Il tempo virtuale di
icount e i costi della 8139cp non stimano la capacità del Kirkwood.
