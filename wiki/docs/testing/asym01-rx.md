# ASYM-01 · Quanto costa ricevere e verificare 512 MiB?

**30 dicembre 2026 · Laboratorio offline, candidata 1.91.** Nel turno 84a il NAS confrontava tutti i dati durante la ricezione. La misura RX include il verificatore. Per il confronto fisico successivo a OPT-02 entrano **RX128, RX160 e RX256** con crediti, quanti, moderazione e riarmo H3/96 invariati. RX128 resta il riferimento iniziale da confermare sulla porta di prova. Nessun intervento al banco.

[Indice](index.md) · [Crediti e riserva originale](asym01-crediti.md) · [DMA e MAC](asym01.md) · [Kit e scheda B](https://github.com/LoreXaI/Revival-OS/tree/51a654d04a3e2d605b75f4adf6366db73bc354a6/tools/kirkwood-sim/asym01/rx84) · [Candidata di confronto](https://github.com/LoreXaI/Revival-OS/commit/8c17942ca14445f4a13d65d6f0c90cc3b4777cac)

## Che cosa misura il limite storico?

Il [riepilogo 84a con le impronte del piano](evidence/eth06/turn84-v1/plateau-84a.json), il [profilo F5](evidence/eth06/f5-84-v1/core.json) e la [riduzione F6](evidence/eth06/f6-86-v1/cross.json) concordano. Per RX doppio il corpo comune dal primo I/O all'ultimo completamento dura 7,360885075 s per 512 MiB, pari a **69,557 MiB/s**. Le stime storiche seriale e a core condiviso sono 67,055 e 67,016 MiB/s. La stima indipendente sale a 126,127. Il divario indica contesa, senza localizzarla nel MAC.

La ricompilazione ARM statica del ricevitore originale riproduce dopo strip l'ELF del piano, SHA-256 `9d766cd836c45604464c8a7422c3d5d823cc824c7e3d00efd30a2a71f9b0527b`. Nell'[estratto di sorgente e disassemblato](evidence/asym01-rx/v1/receiver.txt) la sequenza viene generata una volta prima dei cronometri. Nel ciclo si cambiano due marcatori, si completano le letture corte e a 0x10c54 si chiama memcmp su 65.536 B prima di leggere l'orologio. I simboli memcmp e `__memcmpeq` coincidono. Sui dati uguali i due indirizzi sono allineati a parola. Il ciclo confronta quattro parole per 16 B con otto caricamenti. È un secondo passaggio completo, già a parole, diverso dal confronto byte per byte del vecchio RAID1. **4.096 confronti per porta, 8.192 in totale e 1 GiB di letture logiche** dei due array. Il traffico DRAM resta ignoto.

[Finestre e calcolo](evidence/asym01-rx/v1/history.json). GE1 racchiude 736 tick a 100 Hz, GE0 ne racchiude 821 con circa 858 ms prima del primo I/O. Entrambe leggono il medesimo core. Il profilo compilato 96 conferma HZ=100, contabilità a tick e IRQ_TIME_ACCOUNTING disabilitato. La 1.91 conserva il percorso RX H3 con riarmo NAPI condizionale aggiunto dopo 84a. Servono nuovi controlli per trasferire le velocità.

| Riferimento globale GE1 | Tick | ms/MiB sui 512 MiB |
|---|---:|---:|
| Utente | 195 | 3,809 |
| Sistema | 230 | 4,492 |
| Softirq | 311 | 6,074 |
| Idle | 0 | 0 |
| Totale | 736 | 14,375 |

I 6,565 s dei due processi più i 3,110 s di softirq eccedono di 2,315 s il totale a tick. Finestre e addebiti impediscono di sommarli. Il 26,49% comprende **tutto** lo user time. A costi restanti fissi eliminarlo interamente darebbe un limite aritmetico di 94,64 MiB/s. Per 90 servirebbero 3,264 ms/MiB, circa l'86% del tempo utente. Mancano i tempi separati di verifica, syscall, copia, TCP e driver. Un punto del core equivale a circa 9 µs per confronto oppure a 197,5 ns per segmento RX contato, con 372.705 segmenti e 616 ritrasmissioni lato mittente. I 30.444 eventi processed di softnet sono un altro denominatore.

In TX il controllo dei dati ricade sul peer. Nei 3,349 s per 512 MiB si contano 371.368 segmenti dati, zero ritrasmissioni. Un punto vale 90,17 ns per segmento TX. Con un ACK ogni 2 o 16 segmenti equivarrebbe rispettivamente a 180 o 1.443 ns per ACK. Sono ipotesi, manca il conteggio degli ACK corti appaiato. RX-SYNC sui pacchetti piccoli non accredita lo stesso risparmio ai frame pieni.

## Come distinguere confronto e copia?

[Prova locale](evidence/asym01-rx/v1/loop.json) su loopback Linux nativo e con QEMU user ARM926, 16 MiB per passaggio nei due ordini. Entrambi respingono flusso già iniziato, dose corta, eccedenza e corruzione. Il nuovo programma conserva sequenza, geometria e confronto. La sincronizzazione e la raccolta dei tempi cambiano. Solo full convalida i dati in ingresso.

| Differenza CPU del processo in ms/MiB | Primo ordine ARM emulato | Inverso |
|---|---:|---:|
| full meno copy | 1,477 | 1,443 |
| scan meno base in RAM | 1,467 | 1,428 |

La seconda prova isola il confronto su due buffer riutilizzati. Conferma il costo ricorrente nel modello di esecuzione. Il kernel è quello dell'host e il traduttore esegue le istruzioni ARM. **Nessuna conversione di questi tempi in punti CPU Feroceon.** Sul PC nativo full meno copy vale circa 0,034 e 0,019 ms/MiB. Il segno di copy meno trunc cambia fra gli ordini nativi. La copia resta da discriminare sul ferro.

[MSG_TRUNC su TCP](https://man7.org/linux/man-pages/man7/tcp.7.html) avanza la sequenza saltando la [copia applicativa](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp.c#L2759-L2798). La sentinella resta intatta. È un controllo di scarto, inutilizzabile come servizio di lettura. Il percorso splice trasferisce verso una pipe e poi /dev/null, con altri attraversamenti e possibili copie della parte lineare. Ritmo degli ACK, chiamate e accodamento possono cambiare anche a dose fissa. I contatori e i tempi di ogni modo restano distinti.

## Quanto margine acquista il ring?

[Estensione della griglia](evidence/asym01-rx/v1/rings.json) sui 30 casi serializzati del [replay storico](evidence/asym01-crediti/v1/reserve.json). Sei profili di ACK e fase, cinque stalli da 0 a 1.400 µs, una sola coda, medesima offerta. Si arresta al primo posto mancante. I casi hanno uguale peso, frequenza fisica ignota. Il sovraccosto è una sensibilità a carico di ogni arrivo dati e ACK sul ring ampliato.

| RX | RAM nominale aggiunta per porta | Casi completi | +250 ns | +500 ns | +1 µs |
|---|---:|---:|---:|---:|---:|
| 128 | 0 B | 13 | — | — | — |
| 160 | 65.152 B | 23 | 21 | 19 | 18 |
| 192 | 130.304 B | 25 | 24 | 24 | 22 |
| 208 | 162.880 B | 29 | 28 | 28 | 26 |
| 240 | 228.032 B | 29 | 29 | 29 | 27 |
| 256 | 260.608 B | 30 | 30 | 29 | 28 |
| 272 | 293.184 B | 30 | 30 | 30 | 28 |

Picco nativo di 251 posti. RX256 conserva cinque posti, circa 61,52 µs a trame piene o 3,60 µs con ACK da 90 B sul filo. A +500 ns manca un posto dopo 3,791344 ms nel caso con stallo 1,4 ms e ACK per segmento ogni epoca di 128 µs. RX272 supera questa singola soglia ma oltrepassa la pagina per i descrittori e non regge tutti i casi a +1 µs. Resta una controprova. RX208 e RX240 non coprono il massimo originale.

Sui 13 casi completati anche da RX128, senza sovraccosto RX256 lascia invariati i tempi per costruzione. A +250 ns per arrivo conserva 30/30 ma paga fra 0,190 e 0,342 ms CPU modellati per MiB dati, con 1.448 B utili ipotizzati per frame. Il p95 RX varia fra −23,54 e +15,76 µs. Il massimo ritardo TX peggiora fino a 215,38 µs. La permanenza va dall'arrivo a fine lavoro RX. I risultati sono estremi delle differenze appaiate. Una finestra interrotta non fornisce una latenza confrontabile.

A costo invariato EARLY32 su RX256 lascia 22 posti liberi nel caso peggiore e conserva 30/30. Sui casi comuni il p95 può però peggiorare di 11,09 µs. Nel controllo a +500 ns bastano separatamente un risparmio ipotetico di 500 ns per ACK, di 250 ns per dato oppure EARLY32 a riportare RX256 a 30/30. Si tratta di equivalenze nel modello. RX-SYNC e SDMA128 **non** hanno ancora prodotto questi risparmi fisici. Tenere separati i due prezzi, anche quando si prova la combinazione. Il modello non genera ritrasmissioni, scarti MAC reali o feedback dei servizi.

## Che cosa cambia fisicamente?

Driver 96 `8686333b`, DTB 01B, pagine 4 KiB, SLUB, linee 32 B, L2 Feroceon configurata. Il DTB non fornisce rx-sram-addr o rx-sram-size. Il percorso [rxq_init](https://github.com/gregkh/linux/blob/v6.12.119/drivers/net/ethernet/marvell/mv643xx_eth.c#L1950-L2005) usa DMA coerente per la tabella e kcalloc per i puntatori. A 128/160/256 servono rispettivamente 2.048/2.560/4.096 B più 512/640/1.024 B. Tutte le tabelle rientrano in una pagina. Per slot si aggiungono 1.824 B di frammento e 192 B di testa. Il saldo nominale esclude allineamento e frammentazione. La differenza reale dipende da pagine e classi effettivamente impegnate.

**Controprova sulla memoria.** La [cache dei frammenti](https://github.com/gregkh/linux/blob/v6.12.119/include/linux/mm_types.h#L538-L539) tenta [32 KiB e ripiega su 4 KiB](https://github.com/gregkh/linux/blob/v6.12.119/mm/page_alloc.c#L4658-L4668). Nel caso ideale omogeneo entrano 17 o 2 frammenti rispettivamente. A 32 KiB un tratto di N allocazioni consecutive partito alla fase j da 0 a 16 occupa ceil((j+N)/17) blocchi. RX128 ne tocca 8–9, RX160 10–11 e **RX256 sempre 16** perché 256 = 15 × 17 + 1. RX255 scende a 15 soltanto alla fase zero. Con pagine singole e partenza a pagina vuota servono 64/80/128 pagine. Questa geometria spiega perché togliere un posto raramente risparmia un blocco. È una stima per il riempimento, senza le pagine trattenute dallo stack o gli altri utilizzatori del pool di frammenti.

Il ring maggiore consente di affidare più buffer al MAC. Restano 1.536 B mappati per ricezione a MTU 1500, pubblicazione dopo wmb, verifica OWN e rmb prima del consumo, unmap intero. Il [percorso ordinario](https://github.com/gregkh/linux/blob/v6.12.119/net/core/skbuff.c#L729-L781) riutilizza la cache dei frammenti NAPI e costruisce lo SKB. Il riciclo delle teste R1 rimane separato. La mediana fra arrivi distanti un giro è 1,077/1,343/2,154 ms rispettivamente, calcolata sui treni offerti anche oltre l'esaurimento. Tornare allo stesso indice non implica ritrovare la stessa testa o pagina. L'area dati sincronizzata per frame rimane identica. La pressione L1/L2 effettiva richiede osservazioni indipendenti.

**Prova di B dopo OPT-02.** Solo su GE1 isolata con gestione da GE0 e ripristino predisposto. Il [setter](https://github.com/gregkh/linux/blob/v6.12.119/drivers/net/ethernet/marvell/mv643xx_eth.c#L1668-L1696) ferma e riapre la porta attiva. [Netlink](https://github.com/gregkh/linux/blob/v6.12.119/net/ethtool/rings.c#L190-L211) può ignorare una richiesta identica. Controllare l'effetto della riallocazione con 128→160→128 prima di 128–160–256–256–160–128. Misurare prima a domanda regolare, poi a raffiche equiparate, includendo il drenaggio e una seconda lettura. Confermare RX/TX, link, integrità, CPU/MiB, continuità, scarti, memoria, ritrasmissioni e rientro. Se il beneficio non supera la dispersione del controllo conservare 128. Nessuna promozione da simulazione.

[Manifesto](evidence/asym01-rx/v1/manifest.json) · [Impronte](evidence/asym01-rx/v1/SHA256SUMS.txt) · [ETH-06 F6](eth06-f6.md)
