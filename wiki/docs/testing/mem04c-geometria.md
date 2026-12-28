# MEM-04C · Quanto lavoro nasce prima dello scheduler I/O?

**Su una lettura fredda e lineare conviene prima verificare quanto il consumatore chiede già al VFS.** Con Linux 6.12.119 e le code osservate sulla 96, una richiesta buffered da 512 KiB può già allargare la finestra utile a 512 KiB. Per chi consuma 128 KiB alla volta, anticipare sulla stessa page cache può ottenere la stessa geometria di comando. Se il lettore si ferma dopo il primo blocco, però, fino a tre quarti di quella lettura rimangono inutilizzati.

È un risultato condizionale di [MEM-04C](mem04c.md). La [mappa riproducibile](evidence/mem04c/v1/geometry.json) separa l'analisi dei sorgenti, i [limiti fisici della 96](evidence/phy01/resume-v1/queues.json) e la [verifica nel guest ARM926](evidence/mem04c/v1/arm.json). Nessuna taratura sulle durate, nessun cambio al sistema.

## Perché il riferimento da 128 KiB può essere superato?

Nel [block layer](https://github.com/gregkh/linux/blob/v6.12.119/block/blk-settings.c#L61-L73) `ra_pages` e `io_pages` hanno origini distinte. Dalle code si ricavano 32 pagine ordinarie e 320 per il secondo limite. I 32.767 KiB hardware non sostituiscono il massimo operativo di 1.280 KiB. Il [percorso buffered](https://github.com/gregkh/linux/blob/v6.12.119/mm/filemap.c#L2536-L2580) calcola la domanda residua fino all'ultima pagina compresa. Contano l'allineamento, le pagine già presenti e la dimensione realmente giunta qui.

| Meccanismo | Trasformazione osservabile nel codice | Possibile costo residuo |
|---|---|---|
| NORMAL | [Su una mancanza](https://github.com/gregkh/linux/blob/v6.12.119/mm/readahead.c#L522-L576) il massimo è `max(ra_pages, min(req_size, io_pages))`. L'[avvio](https://github.com/gregkh/linux/blob/v6.12.119/mm/readahead.c#L360-L389) arrotonda e può allargare le piccole richieste | La [ripresa asincrona attesa](https://github.com/gregkh/linux/blob/v6.12.119/mm/readahead.c#L612-L677) conserva almeno la finestra raggiunta, anche quando resta meno da consumare |
| SEQUENTIAL | [Raddoppia](https://github.com/gregkh/linux/blob/v6.12.119/mm/fadvise.c#L79-L118) il riferimento sulla descrizione di file. Qui 64 pagine | Descrittori duplicati possono condividere lo stato. Usare un'apertura dedicata |
| RANDOM | Forza le pagine richieste su mancanza. Una lettura grande può ancora creare un lotto grande | Può mancare la sovrapposizione della lettura successiva |
| WILLNEED | Include le pagine parziali, limita a `max(io_pages, ra_pages)`, poi [suddivide a 2 MiB](https://github.com/gregkh/linux/blob/v6.12.119/mm/readahead.c#L327-L353). Qui interviene prima il tetto da 1.280 KiB | Chiamata, allocazione, mapping e possibile attesa. Il ritorno non certifica il completamento |
| NOREUSE e DONTNEED | La prima influenza il riuso, la seconda tenta di invalidare pagine intere e può avviare writeback | Da valutare con un secondo lettore, separatamente dalla geometria |

[readahead()](https://github.com/gregkh/linux/blob/v6.12.119/mm/readahead.c#L678-L705) e [MADV_WILLNEED su file ordinario](https://github.com/gregkh/linux/blob/v6.12.119/mm/madvise.c#L290-L312) possono convergere su WILLNEED. MADV_SEQUENTIAL riguarda la VMA. Per readv contano i byte rimasti nell'iteratore. Per sendfile e splice va ricostruita la [capienza per passaggio](https://github.com/gregkh/linux/blob/v6.12.119/mm/filemap.c#L2903-L2935). Nessuna equivalenza automatica con la lunghezza richiesta dal peer.

## Quanto cambia a parità di contenuto?

Scansione modellata di 16 MiB, senza buchi su disco, da offset zero. Ogni lettera corrisponde alla matrice di lettura. W indica WILLNEED immediatamente prima del consumo, una volta per finestra disgiunta. Le ultime tre colonne contano richieste dati prima di eventuali fusioni fra richieste. Profili compatti allineati, oppure ogni pagina fisicamente isolata.

| Casi | Consumo KiB | Politica | 96 compatta | 96 dispersa | Guest disperso |
|---|---:|---|---:|---:|---:|
| A | 128 | NORMAL | 128 | 128 | 128 |
| B | 128 | SEQUENTIAL | 64 | 64 | 64 |
| C | 256 | NORMAL | 64 | 64 | 64 |
| D, H | 512 | NORMAL, RANDOM | 32 | 32 | 64 |
| E, I | 1.024 | NORMAL, RANDOM | 16 | 32 | 48 |
| F, J, L | 128 | NORMAL, RANDOM, SEQUENTIAL con W512 | 32 | 32 | 64 |
| G, K, M | 128 | stesse tre con W1024 | 16 | 32 | 48 |

**Che cosa cambia alla fine di un prefisso?** La tabella usa un file da 16 MiB con arresto a EOF. Il lettore ARM926 della campagna consuma invece 16 MiB di un file da 128 MiB. Il controllo separato `guest_prefix_KiB`, ricavato dall'ispezione del lettore, conserva la stessa regola senza il taglio a EOF. A–E possono così emettere un'altra finestra rispettivamente da 128, 256, 256, 512 e 1.024 KiB, portando i conteggi compatti a 129, 65, 65, 33 e 17. F–M restano invariati. Avvisando con una finestra di distanza (P, Q) si scopre il tratto iniziale e si anticipano 512 o 1.024 KiB oltre il termine. T e V sono controlli di equivalenza con F e D per readahead e readv. Il modello conta il lavoro prodotto, mentre allo scatto finale possono esserci ancora operazioni da completare. Queste deduzioni successive alla definizione del carico restano separate dal congelamento iniziale.

**D, H e F producono gli stessi 32 comandi nel caso compatto, con costi diversi.** D e H fanno 32 letture. F ne fa 128 e aggiunge 32 avvisi. Il massimo di pagine già richieste e ancora da consumare, incluso il blocco corrente, è rispettivamente 256, 128 e 128. Questa grandezza dipende dall'ordine della simulazione e non misura la profondità hardware o la RAM residente totale. Gli avvisi non richiedono un secondo buffer di contenuto, le copie verso l'applicazione rimangono.

Anche la frequenza conta. Con W512 e consumo da 128 KiB, ripetere l'avviso a ogni lettura crea 125 richieste perché dopo la prima finestra mancano solo 128 KiB per volta. Ogni 512 KiB ne bastano 32. Ogni 1.024 KiB ne risultano 95 per l'intervento della lettura automatica nei vuoti. Partire 128 KiB oltre il consumatore, ogni 512, dà 33. Se si abbandona dopo 128 KiB, W512 e W1024 senza distanza amplificano i byte di 4 e 8 volte. W2048 raggiunge 10 volte per il tetto del dispositivo. Su dati già in cache si ottengono zero richieste dati, restano le chiamate. Prima scelta per una qualifica è evitare avvisi sovrapposti, sospendendoli a seek, interruzione o pressione di altri lettori.

## Quando 512 KiB rimangono indivisi?

1. [ext4](https://github.com/gregkh/linux/blob/v6.12.119/fs/ext4/readpage.c#L342-L389) può chiudere un BIO per discontinuità di blocchi, vincoli del mapping o esaurimento dei vettori. [bio_add_page](https://github.com/gregkh/linux/blob/v6.12.119/block/bio.c#L1148-L1174) tenta prima di estendere il vettore contiguo. Il limite di 256 vettori è distinto dai segmenti ammessi dalla coda. Anche una [pagina già residente](https://github.com/gregkh/linux/blob/v6.12.119/mm/readahead.c#L238-L265) può interrompere un lotto.
2. [MD](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/md.c#L442-L457) suddivide ai limiti della coda e rimuove `REQ_NOMERGE`. [RAID1](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid1.c#L1698-L1715) limita ulteriormente al termine della regione da 64 MiB. Qui si modella la lettura ordinaria su un membro scelto, con ricontrollo dei segmenti. Il check che confronta le copie segue un percorso diverso.
3. Il [conteggio SG](https://github.com/gregkh/linux/blob/v6.12.119/block/blk-merge.c#L232-L355) considera sia la lunghezza massima sia il confine fisico. [sata_mv](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L657-L673) espone 128 segmenti e maschera `0xffff`. [mv_fill_sg](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L1742-L1785) divide ancora per frontiere DMA da 64 KiB. Nel modello DMA identico all'indirizzo fisico i segmenti già tagliati richiedono un ePRD ciascuno. L'oracolo MEM-02 verifica anche gli indirizzi disallineati. Il campo `dma_alignment=511` descrive un diverso vincolo.
4. Nel guest si usano 96 segmenti da 64 KiB per SYM53c8xx, senza EDMA. La [maschera speciale](https://github.com/gregkh/linux/blob/v6.12.119/drivers/scsi/sym53c8xx_2/sym_glue.c#L1400-L1408) riguarda il 53C896 delle prime revisioni. L'ipotesi ordinaria qui è un confine a 4 GiB. Il limite nel caso disperso scende a 384 KiB.

Con la 96, **508, 512 e 516 KiB** allineati e dispersi richiedono **1, 1 e 2** comandi. A offset 512 **byte** una lettura buffered da 512 KiB coinvolge già 129 pagine. Un MiB compatto produce 16 segmenti, 17 traslando la base fisica di 4 KiB. A coppie di pagine contigue separate da un vuoto di una pagina, le 128 coppie incontrano otto tagli interni su frontiere da 64 KiB. Il risultato è di 136 segmenti in due comandi da 960 e 64 KiB.

**Controllo di identificabilità.** Due comandi identici da 512 KiB per un MiB sono compatibili con tre cause nel modello. Una discontinuità di blocchi a metà genera due BIO ext4. Pagine disperse o attraversamento di una regione RAID1 a metà ne generano uno solo, con due diverse cause di split. Servono almeno settori iniziali e finali per livello, vettori, SG e causa del taglio. Il numero di blocchi liberi del buddy non identifica la mappa delle pagine assegnate.

## Le priorità impediscono fusioni utili?

In [mq-deadline](https://github.com/gregkh/linux/blob/v6.12.119/block/mq-deadline.c#L108-L128) BE4, BE5 e BE7 condividono la classe. [Il confronto per la fusione](https://github.com/gregkh/linux/blob/v6.12.119/block/blk-merge.c#L991-L1027) considera la priorità completa. Il controllo DEP-02/03 usa un primo lettore BE4 e un secondo con sei profili distinti dalle lettere della matrice storage.

| Profili | Nice del secondo | I/O del secondo | Coppie ancora ammissibili |
|---|---|---|---:|
| A, C, E | 0, +5, +15 | BE4, derivato solo in A | 7 su 80 ciascuno |
| B, D | +5, +15 | BE5, BE7 derivati | 0, sette escluse solo dalla priorità nel modello |
| F | +15 | IDLE | 0, cambia anche la classe |

Si incrociano 64, 128, 256, 512 e 1.024 KiB per richiesta, RAM compatta o dispersa, adiacenza, contemporaneità e membro. Il primo filtro fallisce per posizione in 40 casi, per tempo in 20, per membro in 10, per byte in 2 e per SG in uno. Le sette restanti presuppongono visibilità allo scheduler, stessa direzione e nessun ulteriore veto. Due processi non condividono automaticamente il plug. L'ordine dei filtri serve ad attribuire un solo motivo e non replica l'ordine delle istruzioni Linux.

Le sette possibilità sono sintetiche. Restano 17 fusioni sui membri nel precedente ReadyMedia con 43.161 letture MD e zero fusioni nelle scansioni [MEM-04](mem04.md). Prima di cambiare priorità occorrono coppie reali altrimenti compatibili e un costo per MiB misurabile. Nessun vantaggio quantificabile da questi totali soli.

## Quanto può costare un lotto più grande?

Il [dispatch](https://github.com/gregkh/linux/blob/v6.12.119/block/mq-deadline.c#L329-L409) può continuare per settore crescente entro il lotto, poi rivaluta la scadenza. `fifo_batch=16` è rilevato nel guest e ipotetico sulla 96. La prova `expiry_15MiB` fissa 15 MiB di fondo e 20 MiB/s ipotetici. La prima richiesta è sul dispositivo, segue una lettura a settore inferiore prima nella FIFO, poi richieste a settori superiori. Solo letture BE, scadenza a 50 tick da 10 ms, servizio seriale in ordine di dispatch, nessuna fusione o riordinamento NCQ.

Con un posto e lotti da 16, il lettore basso comincia a 600 ms per comandi da 256 KiB e a 750 ms da 512 KiB. Con lotti da otto i valori scendono a 500 e 600 ms. Con 31 posti diventano tutti 750 ms perché il dispositivo ha già ricevuto il lavoro prima della scadenza. I campi `dispatch_ms` e `start_ms` distinguono i due istanti. Questo controesempio sconsiglia di convertire un numero di richieste per lotto in un tempo massimo. Su carichi misti intervengono anche aging tra classi, scelta delle scritture, disponibilità dei tag, riordino e consumo del core.

## Come ripetere o confutare la mappa?

Da `tools/kirkwood-sim` usare `python3 -B -m unittest mem04c.test_geometry` e il replay del [dossier](mem04c.md). `mem04c/geometry.py` verifica l'impronta di `queues.json`. `cold_16MiB`, `single_read_KiB`, `controls`, `hint_sweep`, `pair_exclusions` ed `expiry_15MiB` sono risultati condizionati. In `calls` i campi sync e async contano tentativi interni inclusi quelli a fine file. Le pagine esplicite utilizzate includono anche la domanda corrente, mentre `ahead_pages` considera solo quelle oltre la richiesta corrente.

Il modello assume pagine da 4 KiB di ordine zero, flusso lineare, acquisizione delle pagine riuscita, assenza di reclaim, mapping stabile, nessun retry e nessun traffico di metadati. Non temporizza la disponibilità dei dati né simula la sostituzione delle pagine. Su un file reale confrontare prima byte, residenti iniziali, settore del mapping, chiamate e dimensione VFS. Se differiscono le operazioni, isolare BIO per lotto, split, SG e merge prima di correggere i parametri. Il controllo negativo più economico è la stessa dose a cache calda. Una diversa durata a parità di comandi resta compatibile con costi di chiamata, copie, attese e interferenza.

