# QK-W02 · La finestra annunciata sposta il taglio interno?

**Sì, ma la posizione del primo taglio non è sempre la larghezza della finestra.** Due controlli con finestra 65.535 B riproducono il taglio a 65.535 B. Con finestra 49.152 B si sposta a 49.152 B. Con 32.768 B si sposta quasi sempre a 64.624 B. Il verdetto preregistrato è misto. Nessuna conclusione sulle prestazioni del NAS o sulla causa delle ritrasmissioni fisiche.

## Come leggere la prova

La base è la revisione sperimentale 7f4d88a002b721b95aec9897e8a9fe3c31ffff5f. Quattro avvii nuovi, QEMU ARM926 e 8139cp, guest Linux 6.12.119 con Samba Revival r4 4.22.11 e RAID1 sintetico. Una connessione SMB 3.1.1 cifrata per avvio con limite 8 MiB. Stessi dati sintetici e stessa sequenza di 10 READ complete, quindi una da 16 B su 4.096 richiesti. Una sola operazione pendente per volta, senza cadenza temporale forzata. Ogni risposta completa porta altri 136 B di intestazioni e incapsulamento. Gli offset partono dal primo byte Direct TCP di ogni risposta.

Il client SMB gira sull'host via loopback. Il proxy usernet ristretto termina TCP e origina la connessione verso la VM. Sul solo collegamento emulato, il filtro QEMU e due socket Unix privati portano la finestra annunciata dal proxy al valore pianificato. Identico percorso e ricalcolo checksum nei controlli. La configurazione dello stack TCP host non cambia. Nessuna cattura sulla LAN. La statistica host del filtro misura il solo lavoro da trama ricevuta a consegna al socket, esclude il tempo in coda e non si somma ai tempi virtuali.

La cattura a valle verifica in tutti gli avvii il valore nel SYN e in tutti gli ACK. Il SYN usa il valore grezzo. Nessun window scale, SACK o timestamp negoziato. MSS nel SYN del proxy 1.460 B, nel SYN-ACK del guest 1.448 B. Con MTU guest 1.488 e 40 B di testate IPv4 e TCP, le dieci risposte mostrano sempre segmenti pieni da 1.448 B. Sequenze contigue, nessuna duplicazione nei dati osservati. La configurazione di rete del NAS resta fuori da questa prova.

| Braccio | Finestra B | ACK del proxy | Primo taglio B | Ultimo ACK relativo B | Spazio apparente dopo B |
|---|---:|---:|---:|---:|---:|
| A | 65.535 | 1.734 | 65.535 × 9 | 63.712 | 63.712 |
| B | 49.152 | 1.736 | 49.152 × 9 | 46.336 | 46.336 |
| C | 32.768 | 1.744 | 64.624 × 9 | 31.856 | 0 |
| C, prima READ | 32.768 | incluso sopra | 110.960 × 1 | 78.192 | 0 |
| D | 65.535 | 1.734 | 65.535 × 9 | 63.712 | 63.712 |

In A, B e D la prima READ non contiene un segmento corto interno. I resti osservati al primo taglio sono rispettivamente 375, 1.368, 912 e 375 B. La regola richiedeva almeno 8 primi tagli su 10 alla posizione W in **ciascuno** dei bracci B e C, con controlli positivi. Il braccio C ne ha zero. Anche l'alternativa di un taglio fisso a 65.535 B fallisce.

## Quali ACK sono compatibili?

Lo spazio apparente è ACK + W − fine del segmento, con ACK cumulativo più recente sulla NIC virtuale, relativo all'inizio della risposta. L'estratto permette l'inversione della formula. La coincidenza con il bordo ACK + W richiede spazio zero. Accade al primo taglio in C e al secondo in B (98.304 B in otto risposte). In A e D il primo taglio lascia 44 MSS, in B ne lascia 32. Nel controllo storico senza filtro il taglio a 65.535 B lasciava 45 MSS. L'ordine di arrivo degli ACK può cambiare anche tra controlli che conservano la posizione del taglio.

La cattura non indica quando lo stack ha elaborato l'ultimo ACK visibile, deciso l'invio, segmentato lo SKB o esaurito cwnd. Non distingue quando Samba ha consegnato i byte al socket. In C i successivi tagli a 95.568 B e 97.392 B lasciano rispettivamente 1.824 B e 30.944 B. Quest'ultimo segmento corto misura 376 B in sette risposte. La sola lunghezza non identifica una scrittura TCP da 64 KiB.

## Ipotesi discriminante successiva

In C, per nove risposte, 64.624 = 32.768 + 22 × 1.448. Qui 22 è anche la parte intera di W/MSS. Nella prima risposta l'ACK relativo vale 54 MSS. L'ipotesi riguarda le nove successive e nasce dopo i dati. Per separare una quantità intera dipendente da W da un gruppo costante di 22 segmenti, si potrebbero confrontare 31.728 e 31.984 B, a ±128 B da 22 MSS, conservando la stessa sequenza. Con ACK relativo pari a floor(W/MSS) × MSS il taglio previsto è 62.136 e 63.840 B. Con 22 MSS fissi sarebbe 63.584 e 63.840 B. Confrontare prima l'ACK effettivamente visibile e il bordo, mantenendo separata la prima READ. La prova successiva QK-W03 è documentata in EDGE.md.

## Riproduzione

Dalla directory qk01, D indica la directory degli allegati e PY il Python di QK-01. Solo la replica completa richiede gli ingressi della fixture QK, LAB esportata, QEMU, un percorso di lavoro privato nuovo e corto e il client. Nessuna credenziale reale. Per l'estratto basta Python.

~~~bash
python3 -B -m eth06.qk_tcp.verify_limit "$D/plan.json" "$D/window.json.gz"
python3 -B -m unittest test_eth06_limit
~~~

Replica con nuova destinazione T e slot autorizzato per il guest.

~~~bash
set -eu
umask 077
for arm in a b c d; do
    "$PY" -B eth06/qk_tcp/window_limit.py "$D/plan.json" "$arm" "$T/$arm"
done
python3 -B -m eth06.qk_tcp.verify_limit "$D/plan.json" "$T/new.json.gz" --pack "$T"
~~~

L'archivio conserva solo geometrie di trama anonime, tempi relativi, contatori, lunghezze e impronte. I prefissi PCAP temporanei sono rimossi con la VM. Gli ACK relativi sono ricavati dagli spazi del parser, senza seconda decodifica indipendente dei numeri di sequenza. Una nuova esecuzione può cambiare conteggi, posizioni, tempi e impronte.
