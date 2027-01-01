# TCP-CREDIT-03 · Il lettore e NET_RX

**Nelle due COPY GE0 il processo può restare pronto mentre RX continua a lavorare.** Tutte le 82 attese pronte di almeno 1,6 ms includono ingressi NET_RX. Tuttavia 64 contengono anche un tratto continuo senza NET_RX di almeno 1,6 ms. Non conosciamo gli arrivi al MAC durante quei tratti, né la disponibilità DMA istantanea. Conservare il blocco totale periodico di 1,8 ms ogni 8 ms come stress sintetico. Mantenere REF.

## Tracce e correzione del conteggio

HR-SOFTIRQ-01, DIAG v2, H3, RX128/TX512, 250/0 µs, GE0 1 Gb/s, 100 Hz, N256 e LCD a 300 ms. Stesso avvio storico, precedente alla p1 combined-8 464d73db con servizi rivisti. Su ge0-cadence-02 sono le due dosi OBS della sequenza REF, OBS, REF ripetuta a controllo del custode ogni 16 e 13 blocchi. Sonda 704, modalità 1, criterio a jiffies, ABI 2 senza eventi persi. COPY completa i blocchi senza confronto integrale del contenuto. Le letture di stato ai bordi comprendono anche lavoro fuori dal segmento tra i marcatori.

| Misura sul NAS | COPY 1 | COPY 2 |
|---|---:|---:|
| Eventi registrati su 65.535 disponibili | 41.235 | 42.502 |
| Primo completamento da 64 KiB, ns monotoni | 1394610575055 | 1407527717045 |
| Ultimo completamento, ns monotoni | 1396910627860 | 1410479257300 |
| Identificatore locale rimappato | 20 | 19 |
| NET_RX | 12.673 | 12.625 |
| Massimo NET_RX, µs | 332,970 | 338,090 |
| Intervalli applicativi [1,6 – 2) ms / ≥2 ms | 3 / 10 | 4 / 73 |
| Attese pronte preliminari [1,6 – 2) ms / ≥2 ms | 0 / 18 | 2 / 70 |
| Attese pronte corrette [1,6 – 2) ms / ≥2 ms | 0 / 10 | 2 / 70 |
| Attesa pronta massima, µs | 10.098,870 | 20.114,670 |
| Uscita → ingresso NET_RX [1,6 – 2) ms / ≥2 ms | 0 / 3 | 7 / 85 |
| Silenzio interno massimo in una lunga attesa pronta, µs | 6.339,825 | 12.850,280 |
| Sonno massimo fra uscita e risveglio, µs | 207,170 | 318,750 |

Il riduttore riusa `dispatch.report`, `periodic.edges`, `trace.unpack` ed `events.scheduler` della candidata. Il primo completamento si ricava sottraendo i 4.095 intervalli dalla fine. È successivo al primo progresso del lettore, `start_mono_ns + first_ns`. Il thread è quello corrente a tutti i 4.098 riscontri, con un'unica creazione coerente, nessun cambio di contesto mancante, nessun marcatore dentro un vettore. L'identità è inferita entro la singola cattura. Non si confrontano TID fra catture. Gli intervalli sono semiaperti.

Il controllo negativo `first_pending` avvia il conteggio al primo wake o all'uscita runnable e lo ferma al prossimo switch verso il lettore. Riproduce 90/90 con NET_RX, ma ignora che `ttwu_do_wakeup` può marcare il task ancora corrente. Nella COPY 1 ci sono dieci wake di questo tipo, otto intervalli preliminari lunghi iniziano così. **Durante ciascuna presunta attesa il lettore completa da 4 a 15 blocchi**, 68 in totale. Escludere queste otto durate dal conto delle attese pronte. Nella seconda COPY nessun wake di questo tipo.

L'uscita dallo scheduler ha stato 0 in 91/147 casi e stato 1 in 243/1. Nessun flag preempt. Con stato 0 il tempo pronto comincia all'uscita, con stato 1 occorre il wake corrispondente. Non si deduce dal sonno una specifica attesa socket, né dall'assenza del flag l'assenza di IRQ. Il tempo da task corrente comprende softirq e interruzioni. Anche il tempo NET_RX include osservatore e interruzioni sovrapposte.

* Esistono effettivamente 90 **intervalli fra completamenti** di almeno 1,6 ms, tutti con almeno un ingresso NET_RX e tempo pronto positivo. Le 82 attese pronte lunghe ricadono qui in 82 intervalli distinti. Un intervallo può contenere attese più brevi multiple. Non equiparare le due popolazioni.
* Nelle 10/72 attese pronte lunghe si osservano 146/497 ingressi NET_RX. Il tempo inclusivo dei vettori copre 18,098/54,668 ms su 50,281/672,072 ms di attesa. Le sovrapposizioni sono intersezioni temporali e non si sommano all'attesa come altro tempo trascorso.
* Le attese di 1.841,020 e 1.828,190 µs includono sei ingressi ciascuna, rispettivamente 631,300 e 703,015 µs di NET_RX. Il tratto più lungo senza azione è soltanto 490,475 e 488,590 µs. Per contro, in 3/10 e 61/72 attese lunghe almeno un silenzio interno raggiunge 1,6 ms, includendo i bordi dell'attesa. Nessuna delle due osservazioni identifica il lavoro di una specifica porta.
* Fra le letture dei contatori di ciascuna dose, RX discard, overrun, errori e drop sono invariati, come gli scarti softnet e squeeze. Sul mittente 0/24 repliche, 0/24 DSACK e zero RTO. Mancano timestamp delle singole repliche e una misura degli arrivi durante le pause. Non si inferiscono né perdita sul ring né flusso continuo.

## Osservazione diretta più breve

Solo il pilota GE0 ge0-01 OBS da 16 MiB comprende S9 nel lotto considerato. È escluso dalla graduatoria per stderr nel preambolo. Maschera 963, 7.229 eventi, zero persi. Fra i marcatori 801 azioni NET_RX contengono 844 poll su ifindex 2, 758 con un poll e 43 con due. **250 azioni non trattano alcun descrittore RX.** Le rimanenti 551 comprendono 577 poll con RX positivo. Su 11.514 descrittori si contano 11.514 reintegri. Nessun OOM, budget interamente consumato o debito di refill segnalato al ritorno. Il massimo è 31 RX in un poll.

Sull'intera cattura, bordi inclusi, 925 azioni, 971 poll, 11.650 RX e 11.650 reintegri. Ogni poll ha reintegrato lo stesso numero di descrittori trattati. Per 588 poll successivi a una conclusione confermata con un solo ingresso IRQ valido di origine anche RX tra i due poll, senza attraversamento del ritorno e senza OOM, il massimo ingresso IRQ → inizio poll è 85,490 µs. È prossimità fra marcatori software, non latenza arrivo → servizio. Le completions DMA in attesa di esame e il minimo di descrittori disponibili durante il poll restano ignoti.

ETH-06 F2.5, finestra 7, P4 con T0 e F2.5, 32 MiB a 4,008 MiB/s. La riduzione del banco originale conferma 34.685 eventi senza perdite, 3.376 poll, 1.547 con dati del flusso, lavoro massimo 38 su 64. Durata inclusiva mediana 42,340 µs, p95 205,155, p99 211,035 e massimo 284,270 µs, rango superiore. Le 23.553 osservazioni dati precedono GRO, con 376 byte ripetuti. Carico cadenzato, sonda e sistema diversi dalle due COPY libere. Nessuna trasposizione delle durate o dei poll nelle pause lunghe. Nessun nuovo fit sulla validazione consumata.

## Limiti ipotetici del ring

A trama piena ogni 12.304 ns, da vuoto senza servizio, 128 posti coprono nominalmente 1.574.912 ns. Con q descrittori inizialmente indisponibili e nessun ritorno, la capacità residua è 128 − q. Con servizio, ogni prefisso della sequenza degli arrivi deve rispettare quel limite più i reintegri già effettuati per evitare perdite. La sola uscita di un descrittore dalla coda di completamento non restituisce ancora il buffer al MAC.

Esempi su 1,8 ms, due fasi di partenza (zero o periodo meno 1 ns), servizio ipotetico ogni 250 µs prima di un arrivo coincidente. Si suppone q inizialmente pronto da trattare. Refill immediato o al turno seguente. I risultati sono esempi discreti, senza pretesa di estremi universali.

| q | Arrivi | Servizio per turno | Rinvio refill | Scarti |
|---:|---:|---:|---:|---:|
| 0 | 146–147 | 0 | 0 | 18–19 |
| 0 | 36–37 | 0 | 0 | 0 |
| 0 | 146–147 | 8 | 0 | 0 |
| 64 | 146–147 | 8 | 0 | 30–31 |
| 112 | 146–147 | 32 | 0 | 4–5 |
| 112 | 146–147 | 32 | 1 | 24–25 |

I 250 µs sono una scelta di sensibilità, non un periodo di poll garantito dalla moderazione. Con domanda nulla anche il silenzio più lungo è compatibile con zero scarti. Per riaprire l'attribuzione servirebbe una cattura breve sullo stesso asse NAS che includa una pausa con domanda documentata, completamenti del lettore, scheduler, S1/S9 e disponibilità DMA o delta degli scarti isolato ai bordi della pausa. In mancanza, la decisione di ammissione si valuta sul ritardo applicativo direttamente osservabile, senza attribuirgli scarti.

## Replay

Dal worktree del simulatore, con `CAND` che indica un checkout della candidata contenente gli strumenti e i dati HR-SOFTIRQ-01 al commit `5480f2df7bf740cf94ca026d4cc342d2dc2d3058` o invariati. Il replay pubblico usa ge0.json v2 con eventi ABI 2 rimappati e le riduzioni ETH-06 t0-85-v1 del commit `174e382cbf3305e5209a7a50b2ece8ae50df22e4`. L'opzione privata ripete l'esportazione direttamente dalle catture originali GE0 e la misura dei poll da bank2.bin. Verifica coincidenza con i dati pubblici prima di emettere lo stesso JSON. Nessuna nuova prova.

```sh
cd tools/kirkwood-sim
python3 -B -m unittest tcpcredit.admission.test_physical
python3 -B tcpcredit/admission/physical.py "$CAND" | sha256sum
python3 -B tcpcredit/admission/physical.py "$CAND" --private "$LAB" | sha256sum
```

Entrambi i replay hanno prodotto `a48d37808f2a2d57e6d47b10a140eb1db8d694edb56d745126e662943f452d46`. I pin dei dati e dei riduttori sono in `ge0_sources` ed `eth06`. I campi di dettaglio dei singoli intervalli sono relativi al primo completamento. `frame_delta` conserva separatamente l'intero perimetro dei contatori della dose. `hypothetical` contiene solo scenari sintetici. Il replay non richiede dispositivi o collegamenti di rete.
