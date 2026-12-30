# Quale ipotesi Ethernet vale una misura?

**1.91 H3/96, candidata a6c926c, scelte sperimentali.** Partire da RX128
e separare il verificatore dal trasferimento. Il primo confronto di geometria
è RX128 → RX256 → RX160 a parità di tutto il resto. RX-SYNC rimane
un esperimento a parte per completamenti brevi. Nessuna modifica al NAS
o alla configurazione operativa.

## Replay senza rete

Da questa directory, con K radice del checkout del simulatore e JSON estratto
dalla wiki. Serve Python 3. La procedura non invoca ethtool.

```sh
set -eu
python3 -B ether.py "$K" > "$OUT"
cmp "$OUT" "$JSON"
```

Con archivio privato sono disponibili anche `--p1` per l'immagine ext4
809b8018, `--driver` per il sorgente H3/96 8686333b e `--rx84-arm` per
l'ELF ricompilato secondo il [kit RX84](../../rx84/README.md).
Le opzioni controllano ulteriori identità senza cambiare l'estratto.
Il replay esegue history, rings e i controlli [RX-SYNC](../../rxsync/test.py).
Verificati anche la ricostruzione statica GCC ARM 13.3.0 di RX84, l'andata e
il ritorno testuale delle patch sul driver, il confronto dei due log
locali conservati con loop.json e la presenza di ethtool nella p1.

## Bilancio e ipotesi congelate

Le sei finestre di ETH-06 84a vengono incrociate con F5 e F6. Per le coppie
si usa il bordo globale della porta col corpo più lungo. Resta descrittivo,
specialmente se contiene avvio o drenaggio. Escludere qualsiasi somma fra
le due finestre globali sovrapposte, oppure fra processo e softirq.

| Flusso | MiB/s | Globale occupata ms/MiB | Utente | Sistema | Softirq | Processo |
|---|---:|---:|---:|---:|---:|---:|
| RX GE1 | 63,064 | 15,859 | 4,531 | 5,820 | 5,508 | 12,840 |
| RX doppia, bordo GE1 | 69,557 | 14,375 | 3,809 | 4,492 | 6,074 | 12,823 |
| TX GE1 | 112,319 | 5,234 | 0,195 | 1,211 | 3,828 | 1,585 |

- **Verifica.** Sedici confronti completi e due MiB di letture logiche
  per MiB utile. Su GE1 RX basterebbero 9,91 µs netti per blocco per
  restituire un punto del core. I 4,531 ms/MiB comprendono tutto il tempo
  utente. Mancano tempi fisici della singola verifica. In QEMU user ARM926
  full meno copy vale 1,477/1,443 ms/MiB, scan meno base 1,467/1,427.
  Si prevede segno positivo in entrambi gli ordini. La magnitudine emulata
  non è trasferibile. Il controllo copy meno trunc cambia segno sull'host.
- **RX dati.** Su GE1 728,50 segmenti TCP per MiB, 62,11 eventi softnet
  processed/MiB. Il caso condizionale 1 assume un descrittore per segmento,
  solo frame pieni, riempimento riuscito e ring equilibrato. Risulterebbero
  728,50 chiamate netdev_alloc_skb, altrettanti refill, map e unmap per MiB.
  Sono chiamate al percorso di allocazione con cache dei frammenti, senza
  equivalenza con pagine nuove. Ogni map interessa 1.536 B. RX-SYNC non
  riduce alcun intervallo sui frame pieni. Controllare anche il costo del ramo.
- **Controprova fisica distinta.** Nel turno 85, finestra 7, limitata a
  circa 4 MiB/s e strumentata, 23.040 segmenti dati da 1.448 B e 513 da
  376 B comprendono 376 B ritrasmessi. Il conteggio esclude gli ACK puri.
  Con 72 B di overhead del descrittore, solo il 2,178% dei segmenti dati
  entra per taglia in RX-SYNC. Un risparmio netto ipotetico di 250 ns su
  ciascuno vale 4,008 µs/MiB. Un aggravio di 5,57 ns per pieno lo annulla.
- **TX e ACK in ritorno.** A GE1, ipotizzando un ACK ogni 2 o 16 segmenti,
  le ricezioni brevi variano fra 362,09 e 45,26 per MiB trasmesso. Un
  vantaggio netto di 250 ns per ACK vale rispettivamente 90,52 o 11,32
  µs/MiB. Un ACK con byte_cnt 72 e allineamento valido richiede 96 B di
  sync CPU seguiti da unmap intero con SKIP. Restano map, refill e allocazione.
  La preparazione copre ancora 1.536 B. Nel modello a 17 slot in 32 KiB,
  map e completamento insieme scendono da 76 a 55 intervalli L2 ogni 17
  ricezioni. Non sono miss o trasferimenti DRAM. Veto alla prova in rete
  finché non è dimostrato il limite reale della scrittura DMA. Tenere
  separati RX-SYNC, SDMA128, refill anticipato e regolazione TX.

## Protocollo reversibile per A e B

Solo B dopo ammissione di A. Nessuna attivazione automatica.

1. Gestione e recupero indipendenti via GE0. Identificare GE1 per topologia,
   peer diretto, isolamento e assenza di dipendenze. Confrontare con le
   impronte autorizzate. La p1 809b8018 include l'ELF ARM statico ethtool
   6.14 in `/usr/libexec/revival/chassis/ethtool`, fuori dai percorsi
   usuali, SHA-256 nel JSON. Verificate le stringhe -g e -G offline.
   Usare il percorso assoluto. Prima salvare stato amministrativo, indirizzi,
   route, MTU, velocità e duplex, driver, WOL, code, TX, RX, PAUSE, IRQ,
   moderazione e offload. Verificare che i servizi non riarmino GE1.
   Rinviare se mancano identità, recuperabilità o letture essenziali.
2. Con RX128 confermato, prima base/scan/scan/base in RAM, poi full/copy/
   trunc/splice/splice/trunc/copy/full secondo RX84, 256 MiB per tratto.
   Full verifica tutti i blocchi. Gli scarti di controllo non provano integrità.
   Su sorgente identica distinguere dati consegnati, durata, CPU globale e
   processo, p95/p99/massimo, scarti, ritrasmissioni e progressione del peer.
3. Per ogni cambio fermare il carico, drenare, porre GE1 amministrativamente
   giù e verificare IFF_UP assente. Solo allora usare
   `"$ET" -G "$IF" rx "$N"`. Il setter del driver su porta attiva esegue
   stop/open interno. A porta giù `-g` certifica solo il parametro salvato.
   Verificare RX e TX prima e dopo riapertura controllata, link, driver,
   memoria, contatori, assenza di errori e trasferimento integro. Il refill
   iniziale può essere parziale anche con apertura riuscita. La capienza
   effettiva richiede una sonda dedicata. Se la porta non si riapre lasciare
   GE1 giù, ripristinare il parametro iniziale a porta giù e applicare
   il rientro di B. Nessun setter in caso di stato amministrativo ambiguo.
4. Stimare il disturbo con due riferimenti RX128 separati da una vera
   transizione 128→160→128. Poi 128–256–160–160–256–128. Il centro è una
   replica senza riallocazione. Mantenere TX, NAPI, frequenza di moderazione,
   PHY e sorgente invariati. Usare full con offerta regolare e raffiche
   di pari dose. Solo se discriminante aggiungere un flusso concorrente utile.
   Misurare CPU per MiB verificato, IRQ, memoria, progressione, p95 e massimo,
   variazioni dei contatori MAC e TCP sullo stesso tratto. Raccogliere
   anche il drenaggio separatamente.
5. Previsione primaria a offerta regolare senza scarti, nessun risparmio di
   lavoro per pacchetto da un ring più ampio. In 30 stress ipotetici completano
   13, 30 e 23 casi rispettivamente. La RAM nominale supplementare di RX256
   è 260.608 B per porta, quella di RX160 è 65.152 B. Il costo cresce se
   cambiano allocazione e cache. A +500 ns per arrivo RX256 scende a 29/30.
   Preferire il ring minimo che riduce scarti o pause oltre la dispersione
   dei riferimenti in entrambi gli ordini senza regressioni oltre la stessa
   dispersione su CPU/MiB, banda e servizio concorrente. Altrimenti tenere
   RX128. Il secondo RX128 dopo riallocazione e i due estremi delimitano
   il campo di variazione. Per i tick applicare almeno la risoluzione di
   due bordi, 20 ms per dose a HZ=100. Risultati discordanti restano aperti.
6. Anche su veto anticipato verificare ripristino RX128, TX, stato GE1
   originale, WOL, servizi, memoria e gestione GE0. Nessuna persistenza.
