# Da dove vengono i 126,52 ms?

**MEM-04C · VersatilePB ARM926, QEMU TCG.** Il tempo speso a confrontare i dati spiega quasi tutta la differenza **anche a disco fermo**. Spostare il riferimento di una sola pagina la riduce drasticamente. È un controllo sulla validità delle prove storage. La causa esatta nel percorso di traduzione rimane aperta.

[MEM-04C](mem04c.md) · [Controllo a caldo](evidence/mem04c/v1/control.json) · [Microbenchmark](evidence/mem04c/v1/micro.json) · [Riduzione e tick](evidence/mem04c/v1/comparison.json) · [TCG](mem04c-tcg.md) · [Confronto MD](mem04c-pagine.md)

## Che cosa cambia lasciando intatti i dati?

Stesso eseguibile, 144 MiB nominali, 16 MiB già residenti per cella, sequenza A D E E D A in quattro gruppi di distanza ABBA. Tutte le 24 celle hanno zero letture storage. L'integrità ha scartato una preparazione errata del pattern prima di raccogliere righe. Il controllo riutilizza il campo del tempo dei suggerimenti per cronometrare il solo confronto, senza suggerimenti. Mediane indipendenti in ms di tempo trascorso.

| Distanza virtuale | Lettura | Totale | Confronto | Resto |
|---|---:|---:|---:|---:|
| 1 MiB | 128 KiB | 208,647 | 159,144 | 49,503 |
| 1 MiB | 512 KiB | 137,009 | 88,511 | 49,098 |
| 1 MiB | 1 MiB | 81,900 | 32,621 | 49,607 |
| 1 MiB + 4 KiB | 128 KiB | 73,709 | 22,205 | 51,504 |
| 1 MiB + 4 KiB | 512 KiB | 69,389 | 20,403 | 49,189 |
| 1 MiB + 4 KiB | 1 MiB | 69,562 | 20,200 | 49,703 |

La differenza A meno E è 126,747 ms sul totale e **126,5235 ms** nel confronto, con −0,104 ms sul resto. Le mediane non sono additive. Nella replica completa senza clock aggiuntivo nel ciclo il vantaggio a caldo di E su A passa da circa +103% a −2,8% di banda. Il vincolo prospettico sotto il 20% è rispettato. Conservare entrambi i lotti per rilevare regressioni dell'osservatore.

## È la libc, l'emulatore o la macchina ospite?

Due ordini, sei ripetizioni, la prima conservata ma esclusa dalla mediana di regime. Stesso eseguibile ARM nei due QEMU, nativo host separato. 75 condizioni continue e 52 con cessione del core per ambiente. Distanza, disallineamento, ampiezza della regione, passo di visita e taglia sono fattori distinti.

* **Continuo.** A blocchi da 128 KiB su 1 MiB, distanze di 256 e 257 pagine, il guest impiega 1,273 e 1,281 ms CPU/MiB. Qui la previsione di conflitto fallisce. Con distanza 512/513 e regione 512 KiB il rapporto aggregato supera due, ma 9,702 contro 1,105 ms in andata diventa 1,192 contro 1,102 al ritorno. Il segnale dipende dall'ordine. A passi da 4 KiB sulla coppia 256/257 si osservano 9,739 contro 1,294 ms, con passaggi a stride 17 o 255 vicini a 1,3. Il primo ciclo C a parole contiene due chiamate a memcpy per parola dopo compilazione a −Os. Non isola il costo di due caricamenti diretti.
* **Cessione controllata.** Con otto richieste di sonno da 1 µs per MiB, i tempi trascorsi del guest sono entrambi vicini a 79,93 ms/MiB. La libc consuma **13,797 contro 3,663 ms CPU/MiB**, QEMU user 0,674 contro 0,712 e host 0,051 contro 0,053. Nel guest il ciclo a parole ora compilato con LDR dà 12,945 contro 3,031 e quello volatile a byte 41,706 contro 7,639. Con una sola pausa e blocchi da 1 MiB la libc passa a 2,630 contro 2,563. Il segnale sopravvive a implementazioni diverse. Rispetto alla prima serie per il ciclo a parole sono cambiati sia il codice sia le sospensioni.

La CPU host censita espone L1D 32 KiB a otto vie, L2 512 KiB a otto vie e ultimo livello 96 MiB a 16 vie con linee da 64 B. Nessun vincolo di affinità o contatore di miss. L'alias della [TLB software](mem04c-tcg.md) è compatibile con i risultati. Servirebbe contare conflitti e recuperi dalla victim TLB o spostarne la periodicità. La geometria [Feroceon](mem04c-feroceon.md) pone una domanda diversa.

## Sono comparabili i 69 e i 52 tick?

**Sì come controllo di direzione e ordine di grandezza nel guest.** Riduzione separata delle scansioni da 128 MiB sul file intero, A meno B. I tick occupati comprendono il lavoro del guest fra i bordi, dedotti idle e iowait. Non sommare a questi il tempo di processo.

| Serie | MiB | Letture evitate | Tick prima → dopo | Sistema + utente risparmiati | ms globali/MiB | ms processo risparmiati | ms trascorsi risparmiati |
|---|---:|---:|---:|---:|---:|---:|---:|
| MEM-04 | 1.024 | 4.092 | 823 → 754 | 67 + 2 | 0,674 | 647,049 | 665,096 |
| MEM-04C iniziale | 768 | 3.071 | 1.220 → 1.168 | 42 + 10 | 0,677 | 547,651 | 537,955 |
| MEM-04C + 4 KiB | 768 | 3.075 | 544 → 492 | 59 − 7 | 0,677 | 516,277 | 531,962 |

Le 20 coppie migliorano tutte per tick, CPU di processo e durata. Il quoziente fra risparmio globale e operazioni eliminate dà 168,62, 169,33 e 169,11 µs. Non identifica un costo unitario causale. Restringendo a 96 e 192 MiB, stessa storia e ordine, i risparmi sono **40, 44 e 34 tick per 512 MiB**. A 144 MiB gli 8 e 18 tick per 256 MiB compensano esattamente lo scarto fra i due totali recenti. I livelli assoluti e la ripartizione fra utente e sistema divergono.

Il campione di bordo comprende letture di clock, CPU, stat del dispositivo, memoria e residenza. MEM-04C acquisisce anche vmstat e stampa fra scansione e riuso. Le differenze aggregate fra estensione dei bordi e finestra cronometrata valgono circa 1,14, 0,365 e 3,097 ms. Il tick da 10 ms limita la precisione della singola coppia. Non trasferire questi coefficienti a MD, al Kirkwood o alla latenza successiva al trattamento.
