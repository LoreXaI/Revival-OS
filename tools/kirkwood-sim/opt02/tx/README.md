# OPT-02 · TX Marvell e controllo per ASYM-01

**Esito**. Conservare il driver originale. Il meccanismo è plausibile. Per il nostro 88F6282 mancano conferma del layout, credito utilizzabile e byte addebitati. La sola riduzione della capacità a velocità di linea può lasciare intatti i treni di pacchetti. Nessun accesso al banco, modifica di registri o nuova calibrazione.

## Dato osservato

In experimental/kirkwood-sim a 8e61ed1618b9891e8da4d6809d1475f5d3bf1a5e, ETH-06 85, observed.json, finestra 2 tx-single completa, 32 MiB in 7,988 s a domanda controllata (4,006 MiB/s). Risultano 1.302 SKB TX, 1.096 TSO, 23.621 segmenti TSO (21,55 per SKB TSO), 48.080 descrittori (36,93 per SKB), 991 avvii. Il conto dei descrittori torna con 23.621 recuperi coerenti, 24.137 mappe TSO, 206 teste e 116 frammenti. Picco 114, zero stops e busy, 99 ritrasmissioni e 140.136 byte ritrasmessi. Nessuna attribuzione causale. Il turno non misura l'intervallo fra trame al filo né il credito. Nessun fit su questa validazione.

## Cosa determina il software

[splice.c, Linux 6.12.119](https://github.com/gregkh/linux/blob/v6.12.119/fs/splice.c#L802-L900) passa al massimo 16 vettori a sock_sendmsg, anche con MSG_MORE in presenza di SPLICE_F_MORE o residuo e occupazione. La pipe può separare la taglia letta dalla dimensione del lotto socket. Lotti contigui possono ancora produrre una raffica. NFSD raccoglie pagine col proprio actor e poi usa SunRPC.

[mv643xx_eth.c](https://github.com/gregkh/linux/blob/v6.12.119/drivers/net/ethernet/marvell/mv643xx_eth.c#L1128-L1203) SHA256 4342e279b6d1f2013d977bc9ff2423d9b1600cd8eba54c89fd0b28040e28737b. In apertura (2353–59) porta e code richiedono 1 Gbit/s e 16 MiB. Il driver arrotonda a unità di 256 B e satura a 65.535 (16.776.960 B), MTU 1500 diventa 6. La porta controlla tutte le code secondo il layout NEW o OLD. Se ABSENT la funzione di porta non scrive. Il probe (2672–87) discrimina con scritture e riletture già proprie del driver. Non ripeterlo. La coda riceve comunque token_rate << 14 e (bucket_size << 10) | token_rate. Il numero di code TX predefinito è uno, da verificare sulla configurazione attiva. Considerare la reinizializzazione anche al cambio MTU.

Il driver (3179) parte da 133 MHz di ripiego, usa il clock di porta o condiviso se disponibile. [Kirkwood](https://github.com/gregkh/linux/blob/v6.12.119/drivers/clk/mvebu/kirkwood.c#L86-L92) ammette 166.666.667 o 200.000.000 Hz. Il passo nominale TCLK/64 vale circa 2,604 o 3,125 Mbit/s. A 200 MHz il codice per il gigabit è 320. Il valore scritto di coda è 5.242.880, ipoteticamente 81.920 B se valesse la scala del 6281. Il percorso di porta non imposta esplicitamente il credito corrente.

[Marvell ARMADA 300/310](https://cdn.thomasnet.com/ccp/20089370/111998.pdf) identifica le due GbE. Nessun riscontro sufficiente del layout del nostro esemplare fra archivi, documentazione pubblica e precedenti BSP/OpenWrt consultati. Il [manuale del vicino 6281, p.146](https://lafibre.info/images/free/201101_Marvell_Kirkwood_88F6281_3_Functional_Spec.pdf#page=146) indica una soglia di trasmissione oltre MTU. Le [tabelle 456–457](https://lafibre.info/images/free/201101_Marvell_Kirkwood_88F6281_3_Functional_Spec.pdf#page=593) pongono il limite della coda a partire dal bit 16 e la velocità nei bit 14–0. Trasporre questa codifica nel driver che usa lo shift 10 sarebbe ingiustificato. Non assumere nemmeno che il layout di porta provi la codifica delle code.

## Controprova sintetica

Dalla cartella del kit, con K radice del checkout del simulatore, senza rete

```sh
sha256sum -c SHA256SUMS
python3 -B replay.py "$K/wiki/docs/testing/evidence/eth06/t0-85-v1/observed.json" | cmp - sensitivity.json
```

64 sensibilità deterministiche, separate dal turno 85. Modello fluido con linea L di 125 MB/s, accredito R in B/s, costo a per byte equivalente al filo, disponibilità iniziale U da zero a capacità meno 1.536 B ipotizzati. Per X byte il tempo minimo è max(X/L, (aX−U)/R). Due ipotesi per a, 1 oppure 1514/1538 per trame piene escludendo preambolo, intervallo e FCS. Il valore null della distanza indica assenza di esaurimento nel modello. Non simula pacchetti discreti, ACK, TCP, code, DMA o costo CPU.

A 200 MHz, a=1, partenza piena, 256 KiB equivalenti al filo

| Mbit/s | Capacità KiB | Treno senza attesa KiB | Ritardo aggiunto µs |
|---:|---:|---:|---:|
| 1000 | 16 | senza limite | 0 |
| 900 | 32 | 305 | 0 |
| 900 | 16 | 145 | 101,035 |

A 900 Mbit/s bastano 58,254 µs di vuoto per recuperare quanto consumato da un lotto da 64 KiB. Quattro lotti distanziati così possono sfuggire interamente alla regolazione. A credito utile iniziale nullo il treno da 256 KiB costerebbe invece 233,017 µs in più. Un limite permanente a 900 Mbit/s ammetterebbe al massimo 107,29 MiB/s addebitati, già sotto i 112,15 MiB/s utili storici GE0.

## Proposta economica per ASYM-01

Prima confrontare i vuoti al ricevitore con il tempo di ripristino del credito, includendo il caso di riempimento fra due lotti. Servono tempi sul filo o una stima del raggruppamento del ricevitore. Se gli intervalli bastano a ripristinare il credito, rinunciare al limite per quel carico. Alla prossima diagnostica autorizzata riportare una volta i campi software già letti tx_bw_control, t_clk e txq_count. Nessuna nuova lettura MMIO. Se ABSENT chiudere. Se presente e documentato, valutare solo in ASYM-01 una sostituzione temporanea dei due argomenti di porta alla chiamata esistente con ritorno all'originale. Nessuna variazione di coda. Controlli incrociati di velocità e capacità per isolare l'effetto di un semplice rallentamento. A domanda e byte uguali verificare treni, ritrasmissioni, p95 e massimo concorrenti, CPU/MiB, occupazione anello, completamenti, stops e wakes. Il regolatore hardware potrebbe spostare l'attesa sui descrittori e coinvolgere tutti i servizi della porta. Nessun risparmio CPU dimostrato.

## Controllo per trama per ASYM-01

Le sezioni 8.8.4–8.9 del [manuale 6281](https://lafibre.info/images/free/201101_Marvell_Kirkwood_88F6281_3_Functional_Spec.pdf#page=146) distinguono porta, code e regolazione EJP. [HAL Marvell, mvEthRegs.h](https://github.com/MarvellEmbeddedProcessors/u-boot-marvell/blob/7250729a77289e375195264ae9fac3d8ebe3a3e3/board/mv_ebu/common/mv_hal/eth/gbe/mvEthRegs.h#L119-L132) usa offset compatibili col layout spostato Linux, compresi 0x4e0/0x4e8/0x4ec e 0x700/0x704. [mvEth.c](https://github.com/MarvellEmbeddedProcessors/u-boot-marvell/blob/7250729a77289e375195264ae9fac3d8ebe3a3e3/board/mv_ebu/common/mv_hal/eth/gbe/mvEth.c#L531-L565) inizializza le code usate con 0x3fffffff e 0x03ffffff e pone la soglia MTU a zero per disabilitare il limite. Nessuna deduzione sul bootloader installato.

```sh
python3 -B frames.py "$K/wiki/docs/testing/evidence" | cmp - frames.json
```

Per verificare anche la fonte privata passare come secondo argomento il console originale ctrl64. ctrl64.json contiene soltanto i due contatori cumulativi sendfile attorno all'ultimo GET again. Su ARM926 loopback il delta per 8 MiB allineati è 33 letture, 2.048 vettori, 129 invii e 96 MSG_MORE. Sono compatibili con 252 KiB, 31 × 256 KiB e 4 KiB finali. Le intestazioni HTTP restano fuori dal modello.

54 scenari, FIFO unica, porta e coda inizialmente piene, parametri [Mbit/s, KiB], soglia stretta oltre 1.536 B su entrambe, addebito dei byte al filo alla partenza e ricarica durante ogni trama e pausa. Passo del credito 1/64 bit per ciclo per unità di rate, interpolato al ns. MSS 1448, 90 B aggiuntivi, nessuna VLAN. Ogni lotto è disponibile al suo inizio, la coda TCP può riaggregare i 16 vettori entro il lotto. Il parametro TSO raggruppa soltanto le notifiche ideali di fine gruppo, senza imporre pause. Con 1, 16 o 22 trame per gruppo si ottengono 5.824, 385 o 289 gruppi per D256 e la stessa durata. Nessuna simulazione di ring pieni, IRQ o costo del core.

**Controprova a domanda uguale**. D256 con 90 MiB/s offerti, TCLK 200 MHz. Passando dal riferimento a 900 Mbit/s e 16 KiB sulla porta il treno massimo senza pausa aggiuntiva scende da 262.144 a 140.456 B utili. I 3,691 ms cumulativi di attesa cadono entro i vuoti disponibili, durata invariata a 88,880 ms. A domanda sempre pronta occorrono invece 79,091 contro 71,302 ms. Con offerta 90 e D64 o D128 il limite non interviene. La coda da 900/16 sotto porta 950/32 impone lo stesso limite del caso opposto. Con una sola coda la durata da sola non identifica il livello che sta limitando.

**Controllo fisico indipendente**. PHY-01 v3 misura sul Ryzen prima di GRO 192,471 µs mediani per gruppi pieni di 16 e 1.469/1.501 ACK esatti. Al filo 16 trame da 1.538 B richiedono almeno 196,864 µs. Non imporre quel periodo al MAC. ETH-06 94 mostra tre buchi da 9, 9, 12 MSS distanti 567,446 e 1.150,813 µs, chiusi in 2,681479 ms. Sono tre salti dello stesso episodio. I 526 MSS di B2 aggregati su due campioni TCP non consentono di ricostruire gli episodi. Nessuna perdita dedotta dalla sola periodicità o dal regolatore.
