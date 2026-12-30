# TX-RECLAIM-01 · Chi garantisce l’ultimo completamento?

**Conservare il riavvio su TxEnd e la restituzione per SKB in H3.** La prima variante da isolare è la lettura condizionata di TXQ_COMMAND. La riduzione delle letture si conta nel codice. L’effetto su ordine delle scritture, tempo di servizio e interrupt richiede una verifica distinta. Nessuna promozione.

Riesame in sola lettura per il simulatore e0ba53ce, candidata 9a8e73e1 e metodo 1.1 di main cde24dfb, riferimenti locali. TS-419P+, 88F6282, GE0 e GE1 con una coda TX ciascuna. Si applicano i limiti del piano TX-RECLAIM-01. Per il riferimento vedere ASYM-01 crediti e HW-TX-01 nel simulatore, HR-SOFTIRQ-01, ASYM-01-PHY e OPT-03 nella candidata. Nessun nuovo accesso fisico.

## Due BSP Kirkwood, una sola famiglia di precedenti

Confronto fra QNAP GPL_TS/src/linux-3.4.6 (Q) e [Synology GPL 6.2-25556/6281, linux-2.6.32](https://global.synologydownload.com/download/ToolChain/Synology%20NAS%20GPL%20Source/6.2-25556/6281/linux-2.6.32.txz) (S). Righe Q/S. Il codice pertinente è in arch/arm/plat-feroceon, escludendo omonimi SATA e OCF. Questi profili sorgente non provano le opzioni del prodotto installato. Il nome mv88fx_eth nei riscontri QNAP indica la famiglia.

- Il file mach-feroceon-kw/config/mvSysHwConfig.h sotto arch/arm (176–179 / 172–175) pone MV_ETH_TX_EN_DEFAULT a zero e lascia commentato ETH_TX_DONE_ISR. Le costanti di coalescenza sono 200 µs per verso. S in synoconfigs/88f6281, righe 265–309 e 377, seleziona MV_ETHERNET, una coda per verso, RX128/TX532, TSO, HZ100, periodo 10 ms e NFP spento. Per Q il Kconfig della rete propone 10 ms. I valori iniziali possono cambiare.
- mv_netdev.h (145,391–395 / 111,349–353) abilita nel registro principale riepilogo esteso e cause RX, senza TxEnd. Nel ramo senza ETH_TX_DONE_ISR la maschera estesa abilita solo il collegamento. Richiedere l’interrupt nel descrittore e abilitarne la propagazione sono due scelte distinte.
- mv_netdev.c (105,903–947,2362,2723,2753–2767 / 63,785–828,2203,2526,2549–2561) conta pacchetti consegnati al HAL, anche segmenti TSO. Con quota iniziale 16, alla fine di un invio che raggiunge la soglia prova eth_tx_done. Sedici è la soglia d’ingresso. Il ciclo poi libera tutti i pacchetti pronti fino a NULL. mvEthPortTxDone si ferma sul primo OWN, distingue il vuoto con le risorse e restituisce il pacchetto al descrittore finale. Con una coda, interfaccia attiva e almeno un completamento può risvegliare il produttore.
- mvEthGbe.h (96–151 in entrambi) contiene la correzione opzionale mvEthPortTxEnable. Se il gruppo di code è fermo riscrive il comando. Se attivo confronta i puntatori e, nella zona a rischio di profondità configurabile, attende la fine prima di riscriverlo, con uscita dopo oltre 10.000 iterazioni. Profondità iniziale uno. L’opzione è distinta dal riavvio periodico.
- mv_ethernet.c (154–158 / 173–177) arma il timer. mv_netdev.c (1885–1926 / 1734–1771) sotto lock richiama mvEthPortTxRestart **anche senza pacchetti pendenti**. Questo riscrive direttamente il comando. Segue, nel ramo senza ISR TX, la raccolta per le code con conteggio positivo, poi l’eventuale recupero RX. Riarmo condizionato all’abilitazione del timer. Con S la formula intera produce un jiffy per turno. Copiare questo schema trasferirebbe lavoro al produttore e al timer anche a riposo e lascerebbe la coda corta dipendente dalla fase del tick.

I tre corpi HAL sono byte-identici. Per riprodurre le impronte applicare a mv_hal/eth/gbe/mvEthGbe.h, per ciascun nome, `sed -n "/^static INLINE .*NOME(/,/^}/p" | sha256sum`, includendo il newline finale. Evitare di contare le due distribuzioni come due qualifiche indipendenti.

| Funzione | SHA-256 comune |
|---|---|
| mvEthPortTxEnable | c08c516d194bcdbc1919c47fd010db0f9ec57b33437665224f12a38bcf126551 |
| mvEthPortTxRestart | 4282c08a46c1b287efe3bed6bb475cff5b82a20b4df0df2f18a5c7e5b9b7e557 |
| mvEthPortTxDone | 36caa7f41498b36132aed61e75a64111fa080e0b932356bc59f772b75871c065 |

## Che cosa trasferire dai driver Linux 6.12.119?

- [mvneta.c](https://github.com/gregkh/linux/blob/v6.12.119/drivers/net/ethernet/marvell/mvneta.c#L1868-L1932), anche righe 301, 1759–1780 e 3300. La soglia iniziale zero richiede un interrupt per pacchetto. Il poll serve le cause TX prima di RX, legge il conteggio hardware dei descrittori inviati, restituisce i buffer secondo tipo e riferimento, contabilizza pacchetti e byte per BQL e controlla la soglia di risveglio. In H3 la prova di avanzamento ordinario rimane OWN. Utile la separazione del riferimento SKB dalla frequenza di notifica.
- [mvpp2_main.c](https://github.com/gregkh/linux/blob/v6.12.119/drivers/net/ethernet/marvell/mvpp2/mvpp2_main.c#L4486-L4505), anche righe 2871–2912, 3535–3558, 4554–4559, 4934 e mvpp2.h 683–685. Con IRQ TX serve le cause nel poll. Senza IRQ TX tenta il recupero a soglia (iniziale 64, confronto sul conteggio per CPU), arma il timer soft locale se restano da uno a frags descrittori e lo rinnova finché resta lavoro. Periodo richiesto 1 ms. Il principio utile è garantire il residuo senza risvegli perpetui. H3 usa HZ100 periodico senza HIGH_RES_TIMERS. Un timer di questo tipo non garantisce il millisecondo richiesto dal piano.

## Revisione H3 e delle varianti isolate

Linux 6.12.119 con modifiche 96. mv643xx_eth.c righe 775–781, 882–896, 928, 977, 995, 1033, 1045–1137, 2069–2070, 2178–2223, 2276–2365. TX512 con massimo 100 segmenti e 17 frammenti riserva 217 descrittori. Stop da 295 occupati, wake fino a 147 inclusi. Il bit TX_LAST_DESC delimita anche segmenti interni TSO. TX_ENABLE_INTERRUPT identifica l’ultimo descrittore dello SKB e governa il dequeue. Diradare questo secondo bit richiederebbe prima una prova indipendente di fine SKB anche nei percorsi forzati. Preservare la pubblicazione ordinata della testa, unmap page/single salvo header coerenti, conteggio errori e restituzione unica.

Applicazione individuale con patch --dry-run -p1 --fuzz=0 riuscita per le tre varianti sulla stessa sorgente. Nessuna deduzione su combinazioni o comportamento elettrico.

| Variante e prefisso SHA-256 | Effetto e controprova |
|---|---|
| guard 601c5f25 | Dopo aver tolto EXT, se MAIN contiene RX senza END il termine calcolato vale già zero. Si risparmia una readl anche se EXT include DONE. Nessun risparmio per EXT puro o MAIN vuoto. La lettura seguiva la writel di riconoscimento e poteva drenare scritture postate. Verificare IRQ condiviso, riasserzioni e nuova causa durante ACK, sia in IRQ sia in poll. Il modello logico non prova l’ordine sul bus. |
| joint cc674269 | Con credito TX e DONE serve prima fino a 16 descrittori. Annulla END sotto lock solo nel recupero normale a conteggio zero con indici coincidenti. Se OWN resta al primo descrittore, gli indici divergono o il drenaggio è parziale, mantiene il controllo del kick. END isolato o credito esaurito restano serviti. Verificare reale necessità di restart con nuovo invio fra unlock e controllo, wrap, errore e coda fermata. Il ritardo di un quanto comprende unmap e rilascio, senza limite temporale misurato. |
| rx 361a7eb0 | Solo UP, singola TX, RX0 e credito disponibile. Una prova prima di RX per poll può aprire fino a quattro quanti da 16. A 64 esatti resta work_tx fino al controllo successivo. Verificare repoll extra, zero avanzamento con OWN, DONE tardivo e priorità RX in bidirezionale. L’occasione di recupero anticipato non cancella la causa hardware. |

**Alternativa a costo limitato.** Se la priorità TX di rx penalizza il primo RX, confrontare una sola raccolta opportunistica dopo il primo lotto RX, massimo un quanto e credito residuo, senza creare lavoro persistente per il solo sondaggio. Lasciare intatte le cause reali e il wake. Serve un percorso che distingua il sondaggio dalle notifiche già pendenti. Se il vantaggio si limita ad anticipare un controllo che avviene comunque, conservare H3. Prima di introdurre un timer confrontare la coalescenza nativa T1 del piano, mantenendo END indipendente.

**Vincoli di decisione.** Nel diagnostico RX escluso dalla graduatoria, 408 controlli senza riattivazioni occupano 231 µs inclusivi. Solo una parte sarebbe interessata da joint. Il TX storico 85-02 presenta 474 END isolati su 3.575 IRQ. Le due serie non sono intercambiabili. Mancano sequenza degli ACK puri, costo RX indipendente durante TX e storia esaustiva delle transizioni OWN. Verificare ultimo SKB senza traffico ulteriore, invio durante arresto DMA, ritorno da link down, stop e riapertura, timeout, credito zero, OOM e riarmo NAPI rifiutato. Lasciare invariati i percorsi forzati e i controlli di rientro. Se il progresso dipende da un altro pacchetto o peggiorano i criteri del piano, escludere la variante e mantenere il riferimento 96.

## Impronte dei sorgenti

SHA-256 dei file interi. Per Q e S i file mv_netdev e mv_ethernet si trovano sotto mv_drivers_lsp/mv_network/mv_ethernet.

| File | Q | S |
|---|---|---|
| mvEthGbe.h | ed5c53d23eb650524a74ba640b67fa15ab5d7d1a0060528521d6d23421133a17 | c06075f0f67cc4d2496d60758de3d3491bb8cef0578b708db124772acdcacdc7 |
| mv_netdev.c | 3524dab112d4fd0d623a40570a5ef81604397a3425f791725d4355e01f2d49e5 | 7947e3d4b479f302501460bfcfe9f546f20e8c8a49adfb5e151fa17d34e0807b |
| mv_netdev.h | 9621a05ce654032320f47dcc7f72cc3e429b5fc171149807ff9ecb7e99a63dba | 74a1a5026da85c07301b0b36cbbf8596a12443ba24707e4e85ae6b2a01c90eea |
| mv_ethernet.c | 61b79b1acfe9c1eee6d6975294858f09015d014cd8b9ad37b8b5a1d0e6bbb701 | 97976f0dade6f408a0261e4019e4569d51dd9975f12f122b43cf90f92ea1be3c |
| mvSysHwConfig.h | 3cb99e77bb51ac00fa9c39b3924e8b3f25e732d523b1ead55f8420a95ebaa423 | 2b1c4b25f84544b88b0b3f1ea30e2e72f6075b0278b1bea397950c44428bcf30 |
| Kconfig di rete Q o synoconfigs/88f6281 S | a59c51df59f4b26f9c582b1e11bbf969d8b2df740317f64c63e767976c964396 | a7d13f25f27a9c37e16c33325aaffdd09f6f655b9c205ab6335f9a819f2efb61 |

| Linux | SHA-256 |
|---|---|
| H3 mv643xx_eth.c | 8686333b897d10e6ce4a6503f9dad0fc454e607c0fff950aa093466bda5b342a |
| H3 .config | e6f1dd0846f208efe38330dc95c6bc0ce3b46c450e68a847b108ae424d547d06 |
| mvneta.c | 590d61e8dda1b344835a7932b934ae368be932f878454bdbe3f6678af79c52ea |
| mvpp2_main.c | 3810a47c72eefb48e8c566c500fd7eb153de0d8716b3e28a28c812bd7f5b01a3 |
| mvpp2.h | 6dbacd0554496fb8701140d20458b22835ba179d61a3bdc31a818796eebb8efc |
