# ASYM-01 · Quanto costa ricevere e verificare 512 MiB?

**[Selezione aggiornata e registro delle opportunità](asym01-selezione.md)** · H3, RX256 e prova separata su ext4 con ripristino del donatore.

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

## RX-COPY · Si può ricevere direttamente nel file?

**Solo se la pagina resta privata fino all'ammissione della scrittura.** Nel [kit Linux 6.12.119](https://github.com/LoreXaI/Revival-OS/tree/0aad09d8bb26ab7b82bff50f443cd6dc45613322/tools/kirkwood-sim/asym01/rxcopy) il trasporto riceve il payload allineato e il filesystem può adottare quella stessa memoria a RPC completa. Una pagina già visibile nel file esporrebbe invece dati incompleti a lettori o mappature. Un blocco trattenuto in attesa di TCP legherebbe il filesystem ai tempi del client. Restano da eseguire autenticazione, decodifica, controllo dei duplicati, verifica dell'export e scrittura VFS. Per WRITE v3 il controllo duplicati può usare fino a 256 byte degli argomenti, inclusi almeno 168 del payload nelle richieste lunghe. Nessuna autorizzazione si deduce dal solo prefisso.

Il [disassemblato H3/96 e i moduli della p1 N256](evidence/asym01-rx/v2/calls.txt) confermano le due copie ordinarie. Dal socket alle pagine SunRPC e da queste alla page cache di tmpfs o ext4 si arriva a `__memcpy` ARM, con PLD fino a +124, LDM/STM a otto registri e ricomposizione per sorgente disallineata a parola. Una fase diversa modulo 32 non impone da sola la ricomposizione. Il driver passa i dati a GRO per riferimento. L'eventuale copia di una testa lineare condivisa o priva di head_frag in `linear_to_page` riguarda splice TCP. La WRITE qui studiata usa recvmsg. Gli archivi non misurano le frequenze di teste clonate, frammenti dopo GRO o chiamate a quella funzione. RX-SYNC e page_pool incidono sulla disponibilità dei buffer del MAC, senza conferire al filesystem la proprietà dei loro frammenti.

### Quanto lavoro si elimina?

Nel [turno fisico NFS-04](opt02phy.md) i sei trasferimenti di 1 MiB + 37 B totalizzano 50 WRITE. Tolti tre byte di padding per trasferimento si ottengono 132 B medi per RPC oltre al payload, compatibili con marker di 4 B e prefisso XDR di 128 B. Nel guest il corrispondente valore è 116 B, compatibile con XDR di 112 B. La [geometria a MSS 1448](evidence/asym01-rx/v2/geometry.json) distingue i resti modulo 4, 8, 32 e 4096 dai contatori reali. Con header costante, posizioni allineate e RPC piene più coda, il modello dà 513 tratti per la seconda copia fisica. Le 256 pagine intere per trasferimento sono un massimo geometrico. La fixture di B **riempiva già di zeri l'intero file** prima di ciascun braccio e lo riscriveva senza troncarlo. Ci si attende quindi che il trasferimento di proprietà sia escluso. L'archivio non osserva la residenza delle singole pagine.

Nel guest ARM926, TCP su loopback, NFSv3 AUTH_SYS su tmpfs, due worker, 8 MiB + 37 B, 33 WRITE per invio a 256 KiB. La tabella usa la prima scrittura dopo troncamento e i [contatori degli iteratori](evidence/asym01-rx/v2/guest.json). La prima copia comprende gli altri corpi RPC presenti nella finestra. La seconda riguarda solo WRITE.

| Percorso | Ingressi ricevitore | Tratti TCP | Tratti verso file | Byte verso file | Slot NULL prima del reintegro |
| --- | ---: | ---: | ---: | ---: | ---: |
| REF nello stesso kernel | 39 | 2.471 | 4.097 | 8.388.645 | 128 |
| Prefisso separato | 71 | 2.467 | 2.049 | 8.388.645 | 129 |
| Vettore unico | 40 | 2.466 | 2.049 | 8.388.645 | 144 |
| Vettore e ricambio immediato | 39 | 2.468 | 1 | 37 | 129 |
| Vettore e reintegro in blocco | 39 | 2.469 | 1 | 37 | 2.176 |

I cinque percorsi copiano 8.392.716 B dal socket nella finestra. Il prefisso separato richiede altri 32 ingressi, uno per RPC piena. Il vettore unico conserva quasi lo stesso numero di ingressi del riferimento. Il conteggio delle pagine da reintegrare comprende i vuoti ordinari. Per 2.048 pagine cedute il ricambio immediato alloca altrettante pagine direttamente. Il reintegro successivo lascia il lavoro a SunRPC. Nessuno dei due azzera il costo di allocazione. A 64 e 512 KiB si confermano i 37 B residui col reintegro in blocco. Alla riscrittura con contenuti differenti tutte le 2.048 posizioni già popolate tornano al percorso di copia, in 2.049 tratti con vettore allineato. Il file viene verificato sul server, dal client e dopo lo smontaggio.

### Il risparmio sopravvive sul servizio?

Nel guest senza contatori sugli iteratori, ordine diretto e inverso, la prima scrittura a vettore unico impiega 203,321 e 197,916 ms. Con ricambio immediato scende a 186,077 e 186,546 ms, con quello differito a 184,489 e 185,819 ms. La CPU globale occupata vale rispettivamente 25/25, 22,5/23,75 e 23,75/23,75 ms per MiB circa. Include il client locale. Un tick vale circa 1,25 ms/MiB. Il riferimento senza allineamento varia da 227,197 a 191,260 ms e da 23 a 19 tick. Sulla riscrittura il ricambio immediato passa da 176,662 a 175,586 ms contro 160,584 e 179,349 ms a solo vettore. **Il vantaggio di servizio sulla candidata rimane aperto.** I dati non misurano il Feroceon e non isolano la quota di CPU impiegata dall'allocatore.

Il [microbenchmark RAM](evidence/asym01-rx/v2/ram.json) riusa i 932 B della primitiva H3. In qemu-arm su 16 MiB sintetici, dividere la seconda copia a offset 128 richiede 2,495 e 2,539 ms CPU contro 2,383 e 2,392 ms con pagine intere. La prima discriminante fisica per B resta il kit RAM senza rete con fasi alternate, distinto dal ricevitore 84a e da RX256. La misura MEM-02 di libc non sostituisce questa prova.

### Come fallisce e come si torna indietro?

La prova C su host con ASan e UBSan controlla 278.528 geometrie e 425 ricezioni, con 65 ricompattazioni e 32 prefissi corti. Su tmpfs limitato a 48 MiB, lasciando 32 pagine libere e chiedendone 64, il guest ha segnalato ENOSPC e conservato 128 KiB corretti. Il troncamento locale dopo l'errore ha lasciato ricomparire il byte 57 all'offset zero in una successiva scrittura da offset 1. Il fenomeno si riproduce anche con il kernel originale. La causa esatta rimane aperta. Un controllo su inode distinti ha superato la verifica dei contenuti ma è scaduto allo spegnimento ed è escluso.

Liberando spazio e troncando dallo stesso client NFS con fsync prima dello smontaggio, il recupero sullo stesso inode passa tre volte sul kernel originale e nei tre profili REF, immediato e differito sul kernel di prova. Verificati anche scrittura disallineata, due scrittori su intervalli separati, rifiuto di modifica dell'ingresso e di creazione, ripristino del limite e arresto. La [selezione anonimizzata](evidence/asym01-rx/v2/observations.json) conserva anche gli esiti esclusi. Restano aperti duplicati e interruzioni reali, lettori mmap, troncamento concorrente, pressione di memoria e durabilità su disco. NFSD è integrato nel kernel guest e modulare sulla candidata. Il ramo di cessione è circoscritto al primo caso. Nessuna estensione ext4 o promozione. Il ritorno consiste nell'avvio dell'immagine originale del guest.

[Manifesto RX-COPY](evidence/asym01-rx/v2/manifest.json) · [SHA-256](evidence/asym01-rx/v2/SHA256SUMS.txt) · [Replay e condizioni di riapertura](https://github.com/LoreXaI/Revival-OS/blob/0aad09d8bb26ab7b82bff50f443cd6dc45613322/tools/kirkwood-sim/asym01/rxcopy/README.md)

### Cosa cambia dopo il confronto indipendente?

La [controprova sulle opportunità](evidence/asym01-rx/v2/opportunity.json) confronta anche il ciclo prima scrittura più riscrittura. Somma i tratti cronometrati ed esclude verifiche e pause. Rispetto al solo vettore, il reintegro differito perde 0,638 ms all'andata e risparmia 27,212 ms al ritorno. Il ricambio immediato risparmia 1,166 e 15,133 ms. Il solo vettore guadagna 2,089 e 2,479 ms sul riferimento in riscrittura, ma la deriva è maggiore del vantaggio.

- **Allineamento.** Applicando la geometria del guest al codice H3, 112 B di prefisso dividono una pagina in 3.984 + 112 B. Restano 127 gruppi da 32 B a fase sorgente 16 e otto parole singole. Con i 128 B ipotizzati sul NAS, 3.968 + 128 B danno già 128 gruppi allineati. Il vettore elimina una chiamata per pagina in entrambi i casi. La differenza sui gruppi non si trasferisce automaticamente.
- **Riscrittura.** Un primo riscontro di pagina occupata potrebbe far rinunciare alle restanti offerte della stessa RPC. A N256, da 2.048 controlli aggiuntivi a 32 su 8 MiB già popolati. Con la prima pagina presente e 63 buchi il criterio perde invece 63 cessioni possibili. Due riscontri consecutivi spostano il problema ai primi due slot occupati. Conservare il veto come ipotesi e non usarlo mai per autorizzare una cessione.
- **Ripristino.** Il controllo riuscito cambia anche la posizione di sync e smontaggio. Il ritorno di close dopo ENOSPC non è stato registrato. Per separare l'effetto dell'errore dal riuso dell'inode, la controprova futura più breve sostituisce la scrittura parziale con una scrittura riuscita di 128 KiB. Controllare subito il file di uscita prima di leggere quello di ingresso. Il precedente GET da 32 MiB riguarda un file diverso.
