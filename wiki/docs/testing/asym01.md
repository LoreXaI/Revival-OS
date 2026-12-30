# ASYM-01 · Conviene regolare il MAC o togliere lavoro per pacchetto?

**[Selezione aggiornata e registro delle opportunità](asym01-selezione.md)** · H3, RX256 e prova separata su ext4 con ripristino del donatore.

**[ASYM-01 · Limite RX e riserva](asym01-rx.md)** · Verifica del ricevitore 84a e confronto RX128/160/256 per B.

**30 dicembre 2026 · Esperimenti offline su Linux 6.12.119 per la candidata 1.91.** Conservare il riferimento H3 con riarmo NAPI condizionale. La prima verifica utile riguarda la sincronizzazione DMA dei pacchetti brevi. Il limite di porta a 900 Mbit/s riduce alcuni treni di trasmissione ma penalizza la domanda continua. Nessuna promozione, modifica al NAS o scrittura di registri. La validazione fisica compete ad A e B.

[Indice dei collaudi](index.md) · [Metodo su main](https://github.com/LoreXaI/Revival-OS/blob/dede857544d6acf3e9f1bfb91a962b63cadbb3fe/wiki/docs/testing/metodo-laboratorio.md) · [Kit e criteri](https://github.com/LoreXaI/Revival-OS/tree/118cfd2a89869d1e3d8dd65944d8e84c37381db9/tools/kirkwood-sim/asym01)

## Quale lavoro rimane nella 1.91?

Base di progetto [87030aa](https://github.com/LoreXaI/Revival-OS/tree/87030aa60f4a80351b5c9065f768a0fdead224e8). L’avanzamento [e49d96b](https://github.com/LoreXaI/Revival-OS/commit/e49d96ba9c1443d2604ba14f1a1b95cbba32e39e) aggiunge solo wiki ed evidenze OPT-02-PHY. Si conservano LDMIA-U, CTR, MC-14 e 01B. Il driver di riferimento dopo le patch H3/96 ha SHA-256 `8686333b897d10e6ce4a6503f9dad0fc454e607c0fff950aa093466bda5b342a`. Le prove storiche con sonde, i dati dei servizi su firmware diversi e le esecuzioni guest rimangono separati. [OPT-02-PHY](opt02phy.md) documenta il preflight e i controlli funzionali. I profili NFS da 64, 256 e 512 KiB sono ipotesi di produzione in questa analisi.

| Riscontro | Quantità utile alla decisione | Limite |
| --- | --- | --- |
| [ETH-06 e BUS-01](eth06.md), [PHY-01](phy01.md) | Dati dai due versi e cadenza al ricevitore | MAC e CPU degli endpoint diversi |
| [SIM-07](sim07.md), [SIM-07B](ritrasmissioni.md), [SIM-07C](sim07c.md) | Concorrenza, pause, geometria e controlli di recupero | La presenza di un ACK non misura l'uscita sul filo |
| [MEM-04](mem04.md), [MEM-04B](mem04b.md) | Code, riprese del produttore e autotuning | La riduzione delle riprese può rallentare il concorrente |
| [MEM-04C](mem04c.md), [OPT-02](opt02.md) | Aggregazione e anticipazione | Le richieste storage non descrivono le trame |
| [SCHED-00](sched00.md), [SIM-08](sim08.md) | RAID1-OPT, R-ML, separazione fra costo e regolazione | La cessione non si somma automaticamente al risparmio |
| [HW-TX-01](hw-tx-01.md), [F6](eth06-f6.md) | Layout, TSO, R1, tempi e contatori | Non identificano la geometria dei registri del 6282 |

## RX · Perché partire da una sincronizzazione più corta?

Nel [bilancio per descrittore](evidence/asym01/v1/dma.json) si usa il MIDR storico 56251311 del Feroceon 88FR131, la configurazione, gli oggetti ARM e la ricetta di inizializzazione L2. Manca una lettura diretta dello stato L2 nel boot corrente. Su H3, per MTU 1500, il frammento di 1.824 B lascia una regione DMA di 1.536 B allineata a 32. Il map prepara il buffer completo. La L1 lavora per intervallo al map, al ritorno la funzione specifica esce subito. Le due passate L2 terminano ciascuna con DSB. Ogni intervallo maschera localmente gli IRQ e si arresta a 1.024 B o alla fine della pagina. Su percorso non coerente senza bounce si contano una coppia MCR L1 e da quattro a sei coppie L2. Le linee coperte non misurano il traffico RAM.

**Due prove indipendenti.** Il [precedente mvpp2](https://github.com/gregkh/linux/blob/v6.12.119/drivers/net/ethernet/marvell/mvpp2/mvpp2_main.c#L3947-L3969) sincronizza la parte ricevuta e, nel ramo privo di pool, [smappa l'estensione originale](https://github.com/gregkh/linux/blob/v6.12.119/drivers/net/ethernet/marvell/mvpp2/mvpp2_main.c#L4060-L4063) con `DMA_ATTR_SKIP_CPU_SYNC`. [mvneta](https://github.com/gregkh/linux/blob/v6.12.119/drivers/net/ethernet/marvell/mvneta.c#L2586-L2612) ha un percorso HWBM con copia breve e soglia predefinita di 256 B. Il ramo Page Pool configura il pool, sincronizza la ricezione e marca lo SKB per il riciclo alle righe 3349, 2325 e 2405. Il riciclo può risincronizzare per device tutta max_len. H3 non include CONFIG_PAGE_POOL. Il precedente vendor CONFIG_NET_SKB_RECYCLE resta un'indicazione storica senza una build vendor attestata qui.

| Variante ARM separata | Cosa cambia | Cosa rimane |
| --- | --- | --- |
| [RX-SYNC](evidence/asym01/v1/rxsync.json), +180 B di codice | Per byte_cnt da 20 a 1.024, sincronizzazione CPU dalla base fino alla linea finale, poi unmap originale con SKIP | Map completo, SKB, gestione del ring, nessuna copia |
| [CB128](evidence/asym01/v1/copybreak.json), +460 B | Fino a 128 B copia in uno SKB indipendente, mapping originale trattenuto nello slot | Sync CPU parziale, sync device completa, allocazione piccola, copia, refill ordinato e rilascio finale |
| [MAP2](evidence/asym01/v1/map2.json), +336 B | SW0 verso HW2, senza EJP | Indice software per lock, SRAM, ring e lavoro NAPI |

Il conteggio include prefisso di 2 B e CRC di 4 B. Con byte_cnt 72 si sincronizzano 96 B e CB128 copia 66 B. Un pacchetto pieno segue H3. A geometria omogenea discendente di 32 KiB, quattro posizioni su 17 richiedono tre intervalli L2 per passata. Su 17 pacchetti brevi si passa da 76 a 55 intervalli complessivi, **−27,6% di operazioni L2 nel modello**. Restano le barriere. La riduzione di tempo è ignota. Con stride di 2.048 B il riferimento scende a quattro intervalli per pacchetto ma perde uno slot. Con allocazioni da 4 KiB sparisce il vantaggio geometrico. La distribuzione effettiva degli offset resta da rilevare.

**Criterio di esclusione.** Il bit SKIP non restituisce automaticamente alla CPU le linee omesse. Occorre provare che il dispositivo non vi scriva, che la memoria sia valida anche per chi usa la coda dello SKB e che le garanzie valgano fino alla liberazione. Controllare arrotondamenti e prefisso prima di cambiare burst SDMA. Il modello non certifica queste condizioni. Mantenere lo smappaggio completo ordinario su errore, frammentazione, dimensioni inattese o allineamento insufficiente. In CB128 il buffer originale non entra in GRO quando resta mappato. Conservare il ripiego su allocazione fallita e memoria di emergenza. Il deinit H3 smappa gli slot presenti, compresi quelli in attesa di riarmo nel prototipo. Restano da provare arresto DMA e concorrenza reali.

**Quanto vale per servizio?** Nei due esempi diagnostici da 32 MiB del turno 85 si contano 70 map RX/MiB durante TX e 742,406 durante RX. Per recuperare 1 ms CPU/MiB a 70 eventi occorrerebbero 14,29 µs per evento se tutti idonei. A 742,406 ne basterebbero 1,35, ma gran parte dei dati in RX potrebbe non passare dal percorso breve. Senza istogramma di byte_cnt non usare il tasso delle trame grandi per stimare il beneficio sugli ACK.

## R1, SDMA e ring · Quale controprova vale il tempo del banco?

Il [riesame RX](evidence/asym01/v1/rx.json) distingue il riuso della testa SKB dalla memoria dati e dal mapping. Nel turno 95, RX GE1 a 2 MiB/s, 16 MiB, con riarmo attivo il confronto 100→110 dà 1.880→1.800 ms globali, **−5 ms/MiB**. Il processo aumenta di 0,339 ms/MiB, il softirq già compreso passa da 30 a 290 ms, la pausa massima cresce di 3,247 ms e le ritrasmissioni passano da zero a quattro. Una sola coppia diagnostica. Nei quattro confronti a riarmo spento del 94 cala sempre il costo del processo ma il totale aumenta in tre. Lasciare R1 fuori.

Nel [luglio 2008](https://github.com/torvalds/linux/commit/cd4ccf76bfd2c36d351e68be7e6a597268f98a1a) Marvell aumentò insieme RX e TX da 32 a 128 B per un vantaggio di alcuni punti nelle sue prove. Il [ritorno a 32 B del gennaio 2009](https://rtime.ciirc.cvut.cz/gitweb/lisovros/linux_canprio.git/log/c338ba3ca5bef2df2082d9e8d336ff7b2880c326) cita il vincolo di una linea della scheda Pegasos e contempla il recupero su ARM. Il [HAL vendor](https://github.com/MarvellEmbeddedProcessors/linux-marvell/blob/c8ae519736bba6de02ace596b438f14d168648ae/crypto/ocf/kirkwood/mvHal/mv_hal/eth/gbe/mvEth.c#L485-L530) distingue la coerenza hardware. Non è emersa una specifica risolutiva sul 6282. Per 1.536 B allineati i gruppi ideali passano da 48 a 12. Il numero di map, sincronizzazioni e sezioni critiche resta uguale. Tenere la controprova RX16 separata da TX e RX-SYNC.

128 descrittori senza servizio assorbono circa 1,575 ms a trame piene o 86 µs a trame minime a Gigabit. A 4 MiB/s la diagnostica 85 non giustifica un aumento del ring. Acquisire occupazione sotto domanda libera e fallimenti di refill. Il [meccanismo ForceFCMode del 6281](https://lafibre.info/images/free/201101_Marvell_Kirkwood_88F6281_3_Functional_Spec.pdf#page=156) richiede rilevamento iniziale e rilascio software. Una pausa del vicino tocca anche i flussi innocenti. Il rinnovo a circa 4,2 ms è distinto dalla durata indicata nel frame. Evitare una ripresa dipendente dal prossimo pacchetto su un link sospeso.

## TX · Gli ACK cambiano il risultato del regolatore?

Sì, nel [modello a due clock](evidence/asym01/v1/model.json). A TCLK 200 MHz il driver H3 calcola `(250 × 200000000 + 31999999) // 64000000 = 781`. L'intervallo nominale è **249,92 µs**. Una lettura intera da 250 µs non ne misura la cadenza. La mediana [PHY-01](evidence/phy01/v3/clock.json) è 191,971 µs, 192,471 per i gruppi da 16. La coincidenza di 1.469 su 1.501 eventi non dimostra l'orario dei frame sul filo.

Sensibilità con MSS 1.448, 724 trame, 32 segmenti di credito, salvo diversa indicazione. Primo ACK immediato, poi servizio degli ACK in gruppi. 46 scenari per otto regole, ripetuti in ordine inverso per escludere stato residuo. I numeri sono MiB/s utili simulati. Il servizio del destinatario, la finestra fissa e i tempi di ritorno sono ipotesi.

| Caso | REF | Porta 900 Mbit/s, 16 KiB | Porta 993,75 Mbit/s, 2 KiB | IPG ideale |
| --- | ---: | ---: | ---: | ---: |
| Solo moderazione del peer | 110,60 | 101,89 | 110,56 | 99,96 |
| Entrambi | 106,06 | 101,89 | 106,06 | 99,94 |
| Entrambi, primo ACK differito | 101,92 | 101,88 | 101,92 | 98,07 |
| Entrambi, credito 16 | 70,28 | 70,28 | 70,28 | 68,45 |
| Ricevitore lento, credito 96 | 84,98 | 84,98 | 84,98 | 84,98 |
| Flusso continuo, 5.800 trame, senza moderazione | 112,23 | 101,18 | 111,54 | 100,98 |

Con credito pari alla dose di 724 segmenti, il controllo lascia 48 ACK e lo stesso tempo di consegna, ma i turni di elaborazione scendono da 48 a 38. Nessuna riduzione delle ricezioni DMA. Con credito 32 il circuito reagisce e gli ACK passano da 48 a 50.

## NAPI · Quando conviene anticipare il refill?

Il [replay dei crediti](evidence/asym01/v1/budget.json) varia nove profili su 28 tracce sintetiche. H3 separa RX, 64 descrittori TX e 64 tentativi di refill in quanti di 16. Conserva il refill dopo budget RX pieno, il costo del fallimento, la ripresa OOM, budget zero e riarmo solo a completamento accettato. Il modello di carico considera il caso ordinario a una coda. Errori e riarmo restano separati. Assume costi in ns di 3.600 per dato, 2.600 per ACK, 650 per reclaim e 2.300 per refill. La sensibilità sottrae 500 ns solo agli ACK. Nessuna calibrazione fisica.

Con traffico misto, moderazione RX nominale e stallo iniziale di 750 µs, anticipare un quanto quando sono dovuti 32 rifornimenti abbassa il massimo da 122 a 110 posti su 128. L'attesa massima di refill scende da 208,58 a 141,06 µs. Con ACK più economici si passa da 121 a 109 posti. Senza stallo da 40 a 37. In RX massivo isolato nessun intervento. TX80 nello stress passa invece da 122 a 124. Nel TSO allineato il primo SKB finisce al descrittore 75, quindi la misura utile è quante volte il credito TX finisce senza liberare uno SKB già completato. Il debito di refill è visibile, i descrittori già consumati dal MAC ma non ancora processati restano ignoti. Mantenere i crediti attuali e censire queste condizioni prima di introdurre regole. Su 128 offset allineati RX-SYNC risparmia uno o due intervalli con 96 B, ma zero in 16 posizioni con 1.024 B.

Con entrambi i clock il picco di rilascio del credito passa da 16 a 32 segmenti rispetto al solo peer. Nel caso lento il distanziamento ideale riduce il massimo di descrittori occupati da 36 a 30. La porta 900 lo lascia a 36. La regola vicina al Gigabit rispetta meglio la banda ma addebitando 1.514 anziché 1.538 B può ricaricare più del consumo e diventare inerte. Per HTTP e NFS256 il massimo intervallo simulato fra consegne scende rispettivamente da 584 a 400 µs e da 1.347 a 1.164 µs con PORT16, a pari velocità di finestra. Resta un picco di 16 partenze in 191,971 µs. Non dedurre una riduzione dei recuperi. I lotti da 64 KiB, il controllo ideale per frame e il tick da 10 ms isolano la distribuzione dal limite medio. Nessun costo attribuito a timer, IRQ o scheduling. Lasciare TSQ, autotuning e disciplina ordinari.

**Curva di ricarica.** A 900 Mbit/s, partendo da zero, dopo 96 µs il primo treno contiene 88.328 B. A 191,971 µs sono 140.456 B con capacità 16 KiB e 189.688 con 32 KiB. Un debito di una trama o un credito iniziale eccedente spostano la curva. Sul tracciato originale da 8 MiB si confermano 140.456 contro 680.920 B prima della prima attesa. A soli MSS pieni il secondo valore è 680.560 B. Il credito iniziale `token_rate << 14` appartiene alla coda. La porta ha registri distinti. I due layout di coda, l'interpretazione del bit 15 e le divergenze del manuale restano [ipotesi aperte](hw-tx-01.md). Una capacità inferiore alla soglia può impedire il progresso.

Nel [prototipo MAP2](https://github.com/LoreXaI/Revival-OS/tree/118cfd2a89869d1e3d8dd65944d8e84c37381db9/tools/kirkwood-sim/asym01/map2) sono stati verificati 16.384 vettori IRQ e 400 coppie di sequenze. Il ramo sperimentale richiede il nodo DT di GE0, una coda e layout NEW. Non caricarlo sul percorso di gestione. Il precedente HAL non certifica EJP sul 6282. Conservare separati REF, MAP2 ed EJP2. Il campo IPG di Q2/Q3, la discrepanza HI/LO degli offset 0x7a8 e 0x7b8, il clock, PTP, l'arbitraggio delle code inattive e il comportamento durante PAUSE richiedono riscontro. I 28 bordi senza frame di controllo in [SIM-07C](sim07c.md) non certificano la negoziazione. Escludere EJP con flow control atteso, half duplex o 10 Mbit/s.

**TSO.** Il [controllo DMA TX](evidence/asym01/v1/txdma.json) conferma 61→17 mapping ideali su 64 KiB, 107 descrittori e due SKB. Conservare le protezioni di vita dei dati fino all'ultimo completamento. Il percorso H3 di errore intermedio nel submit TSO lascia aperto il ritorno dei mapping già creati. Il modello include 17 posizioni di guasto e 107 tagli. Nessuna evidenza di errore sul NAS, nessuna proposta di riuso prima di provare il recupero su stop, link down e timeout.

## Secondo flusso · Quanta capacità si recupera?

Nel [replay delle due porte ETH-06 84a](evidence/asym01/v1/flows.json) i 512 MiB TX richiedono 3,349 s insieme contro 4,562 s sommando gli isolati. Nei 13 intervalli lenti di GE0, 392,17 ms in totale, GE1 supera 39 marcatori locali da 1 MiB contro 21–34 spostando la fase. L'avanzamento compatibile è 29–50 MiB. Il segnale inverso rientra nei controlli. La CPU dei processi passa da circa 0,95 a 1,94 s. Il p95 per MiB peggiora su entrambe le porte da 13,82 a 25,08 e da 11,69 a 30,67 ms. In RX si contano appena 17 marcatori per verso e 616 ritrasmissioni complessive. Il primo flusso può dunque pagare il vantaggio aggregato del secondo.

Nel guest NFS si osservano 430 accettazioni WRITE locali e 23 ritorni fsync durante 98 pause del lettore. Nessuna singola pausa ha copertura sufficiente per attribuire il lavoro RPC. I gap privi di origine comune consentono solo limiti variando la fase. Per SCHED-01 misurare avanzamento utile, p95 e costo dell'altra attività su un solo orologio. I marcatori del mittente non misurano il tempo libero del MAC.

Mantenere le [cinque firme TCP](tcp-replay.md). A, fine dati con coda da 376 B, e B, fine credito da 1.448 B, ammettono TLP spurie con DSACK. Il ritmo di ricezione degli ACK può cambiare il timer. C, vuoti interni da 9, 9 e 12 MSS nella READ 47, richiede localizzare la mancata consegna. D riguarda la chiusura senza byte ripetuti. B2 aggrega 526 MSS, 761.648 B, 35 fuori ordine, un RTO e zero DSACK. La sola serializzazione di queste copie a Gigabit piena richiederebbe 6,47 ms con 90 B aggiuntivi per trama. Non spiega da sola il ritardo osservato. Nel [modello di retroazione](https://github.com/LoreXaI/Revival-OS/blob/7f28d58/tools/kirkwood-sim/sim07c/FEEDBACK.md) il costo di recupero può amplificare la coda CPU vicino alla saturazione. Non assegnare questa causa al caso B2 senza la sequenza.

## Quali verifiche passano ad A e B?

1. Conservare REF. Prima censire profilo passivo, link, code, MTU, clock, ring, moderazione, PAUSE nei due versi e riferimento di rientro. Nessun nuovo accesso richiesto qui. Controllare integrità, errore e costo con sonde spente e attive. Congelare prima dose, ordine e geometrie. Una misura con errori di clock resta esclusa dal tempo, conservando i contatori indipendenti.
2. **Priorità RX-SYNC.** Prima della rete confrontare in RAM map/unmap intero, sync+unmap intero con SKIP, sync parziale+unmap con SKIP e riuso con copia. Solo con driver di prova e dispositivo DMA identificato da A, mai assegnare il buffer al MAC in questa prova. Blocchi 96, 128, 512, 1.024 e 1.536 B, offset interni e a cavallo pagina. Ordini inversi e controllo a vuoto. Preparazione, controllo sentinelle e rilascio fuori dalla finestra del tratto misurato. Abbinare al conteggio per classe in RX massivo, TX con ACK e traffico misto. Se la classe breve non è frequente o il costo aggiuntivo annulla il vantaggio, archiviare.
3. Prima di attivare un prototipo servono revisione di proprietà DMA, controlli delle scritture effettive e ripristino H3 provato. Sulla medesima porta confrontare isolati e coppia RAM con domanda equivalente, secondo flusso nullo e ordine inverso. Separare throughput, CPU globale/MiB, softirq, p95, massimo, ritrasmissioni, scarti e lavoro altrui. Fermarsi su perdita di progresso, dati discordanti, timeout o errori. Tornare al kernel di riferimento. GE1 diretta solo se separata dalla gestione.
4. **Registro delle opportunità del ramo.** RX-SYNC da discriminare, CB128 controllo, SDMA RX16 condizionato alle errata, R1 e padding differiti, MAP2 solo sperimentale. Nessun limite permanente di porta supera il criterio congiunto di minore pressione e durata entro +1% nella domanda satura. Non procedere con Q0, EJP o PAUSE dinamica. Trasferire il verdetto ad A per il [registro di main](https://github.com/LoreXaI/Revival-OS/blob/dede857544d6acf3e9f1bfb91a962b63cadbb3fe/wiki/docs/testing/opportunita.md) e il quaderno SCHED-01. Per NFS WRITE conservare [RX-ALIGN vettoriale e RX-PAGE](asym01-rx.md#rx-copy-si-puo-ricevere-direttamente-nel-file) come prototipi isolati. Prima del kernel provare in RAM il costo della divisione delle copie. Nessuna cessione prevista sulle posizioni già popolate.

## Come separare le due componenti sul Feroceon?

Piano A/B di sola qualificazione futura, senza caricamento automatico. Usare un banco diagnostico in RAM su avvio ripristinabile. Prima verificare che la versione del MAC, gli attributi del dispositivo e la L2 corrispondano al riferimento. Se la massima scrittura oltre byte_cnt rimane ignota, escludere RX-SYNC dal traffico reale e mantenere il microbenchmark senza periferica attiva.

| Braccio RAM | Prima fase | Operazione a fine ricezione sintetica |
| --- | --- | --- |
| REF | map 1.536 | unmap 1.536 |
| FULL | identico | sync CPU 1.536 e unmap 1.536 con SKIP |
| SHORT | identico | sync CPU di 96/128/512/1.024 e unmap 1.536 con SKIP |
| KEEP | mapping persistente | sync CPU breve, copia utile, sync device 1.536 e rilascio integrale alla fine |

Controllare prima FULL meno REF per isolare il prezzo della chiamata aggiuntiva. SHORT meno FULL separa la lunghezza, KEEP meno SHORT include anche copia e riuso. Congelare gruppi omogenei di 128 buffer, quattro ordini bilanciati e ripetizione inversa, stessa dose, controllo a vuoto, contatori di tempo per lotto. Nessun accesso CPU a una regione posseduta dal dispositivo. Preparare i dati sintetici prima del map. Tenere traccia di ogni mapping riuscito, annullare quelli pendenti su uscita anticipata. Separare attesa, IRQ e costo della verifica. Questo distingue il costo delle primitive a cache controllata. Non riproduce le scritture del MAC o la contesa del bus.

La conferma applicativa richiede un istogramma di byte_cnt per descrittore valido, piuttosto che classificare come ACK tutto il verso opposto. Per classi 20–96, 97–128, 129–256, 257–512, 513–1.024 e maggiori stimare ms/MiB come somma di conteggi per MiB per risparmio netto in ns, divisa per un milione. Sottrarre il costo di selezione sui pacchetti non idonei. Controllare REF con e senza contatori, poi misurare a sonde spente. Una diminuzione del numero di interruzioni da sola non modifica il conto dei descrittori.

Il [confronto dei crediti](asym01-crediti.md) separa il recupero dei descrittori dal rilascio degli SKB.

## Come si riproduce?

Da `tools/kirkwood-sim/asym01` eseguire `./check.sh`. Le verifiche di sorgente aggiuntive accettano il percorso assoluto del driver H3. La compilazione richiede gli ingressi Kbuild originali. [Manifesto e unità](evidence/asym01/v1/manifest.json) · [Impronte](evidence/asym01/v1/SHA256SUMS.txt). La simulazione non sostituisce la convalida su silicio. Nessuna nuova prova ARM926 di rete con la 8139cp può risolvere la semantica del MAC.
