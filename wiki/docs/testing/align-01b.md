# ALIGN-01B · Perché GROW può restare a zero con READ da 128 KiB?

[GROW-FINAL-01](grow-final-01.md) confronta le quattro configurazioni compilate, la persistenza oltre la RAM e il rischio per il lettore concorrente. Per la decisione di qualifica usare la sua scheda aggiornata.

**Mantenere G512, MD128, N256 e due worker sulla 1.91.** ARM926 riproduce sia l'ingresso sia lo zero a parità di 160 READ da 128 KiB. Basta invertire due richieste adiacenti prima della soglia per perdere il credito accumulato. Anche una seconda apertura che popola le pagine del prossimo marcatore provoca uno zero, pur mantenendo l'ordine. La continuità del credito e il momento del rinnovo richiedono decisioni separate.

Riferimenti di laboratorio sul ramo `experimental/kirkwood-sim`. [ALIGN-01](align-01.md) a 758cf9e8, [PIPELINE-01](pipeline-01.md), [GROW512 della candidata](https://github.com/LoreXaI/Revival-OS/blob/48dbb568ffedd322ef8634f4c25f8de92a6c4c49/kernel/grow512-191/grow512.patch), Linux 6.12.119 H3 e p1 RC2 67d1d758. Metodo 1.1 di main a 0be6f890. Nessuna modifica alla candidata, al banco o alla stabile.

## Cosa si può ricostruire delle dosi originali?

Riletti i nove boot e le 74 dosi ALIGN-01, più quattro boot di G512 da PIPELINE-01. I contatori originari coprono solo le pagine da 3968 inclusa a 4864 esclusa, fra 15,5 e 19 MiB. Con E384 riallineata e senza veto, a 128 KiB si vedono 28 marcatori per dose, `req_count=16` e zero concessioni. A 256 KiB si vedono sette e sei concessioni. Nel secondo avvio a 128 l'attore arretra da 4720 a 4672, dopo il primo ingresso atteso. Il primo avvio non mostra arretramenti nella finestra. **Mancano il credito iniziale e le decisioni precedenti**. Non si può assegnare retroattivamente un reset preciso a ciascuno dei due zeri, né escludere ingressi fuori finestra.

W256 a 128 dà 11 e zero. G512 senza limitazione del disco dà zero e zero contro sei e sei a 256. Con limitazione sintetica a 16 MiB/s per membro G512 dà quattro e una a 128, zero e zero a 256. Il solo taglio delle READ non determina l'esito. Anche la cache mista conta. Nel controllo E384 dal MiB 17, con 384 pagine residenti, cambiando la distribuzione si passa da sette a tre. Dal MiB 16 con 512 residenti si arriva a zero.

## Dove si spezza la sequenza?

Nuove prove mirate su un solo core ARM926, 256 MiB, ext4 md0 RAID1 metadata 1.0, LDMIA-U, modulo 6ec4adcd e configurazione 50f26a7e. Dieci boot ammessi, 40 dosi di osservazione, 40 di controllo dell'ordine e sei di cache condivisa. Esclusa una prima prova della strumentazione G con etichette di ramo sovrapposte. Ogni dose legge e confronta 20 MiB di un file di 40 MiB. Cache rilasciata prima della dose nel solo guest. NFSv3 TCP in loopback, `rsize=262144`. La traccia in RAM associa ogni evento all'apertura e al worker senza pubblicare indirizzi. I conteggi nuovi coprono tutti i 20 MiB. Le BIO ext4 restano osservate solo nella finestra storica.

1. **Domanda e ammissione.** In `mm/filemap.c:2532` il conteggio è `last_index - folio->index`. Nel percorso `nfsd_splice_read` e in `sendfile` il pipe limita il tratto disponibile (`filemap_splice_read`, righe 2922 e 2980). Qui si osservano tratti di 16 pagine da 4 KiB anche con READ da 256 KiB. `prev_pos` avanza durante splice, mentre il percorso buffered lo pubblica alla fine del ciclo (2727). A freddo compare la richiesta sincrona a 0 e poi il primo marcatore a 16 con `async_size=16` e credito ancora nullo. A 32 comincia la sequenza valida.
2. **Persistenza.** `page_cache_sync_ra` (552) azzera il credito prima del recupero nativo. `page_cache_async_ra` richiede ordine zero e indice atteso `round_down(start + size - async_size, 1 << order)`. Un marcatore inatteso cancella il credito anche se Linux ritrova la sequenzialità dalla cache. Per `grow512` servono `req_count` da 1 a 32, `ra_pages`, BDI, `size` e `async_size` tutti a 32, `index=start` e distanza da `prev_pos >> 12` fra 0 e 32 pagine. La sottrazione senza segno respinge anche l'arretramento. Ogni incontro valido aggiunge 32 a `grow_pages`. Dopo 128 incrementi, il 129º incontro può concedere la finestra larga.
3. **Protezioni.** Restano i vincoli di inode regolare e apertura propria su ext4 md0, folio minimo, file di almeno 32 MiB e modalità compatibile, senza RANDOM, NOREUSE o scrittura. Il percorso asincrono si ritira con anticipo disabilitato, writeback o congestione del gruppo. Alla concessione si ricontrollano dispositivo, RAID1 completo a due membri senza recovery, scrittori e mapping scrivibili, distanza da EOF e pressione VM. Nessun veto tardivo o uscita anticipata per congestione, writeback o `ra_pages=0` nelle 40 dosi. Rimangono validi i controlli negativi di ALIGN-01.
4. **Rinnovo.** Con ingresso ordinato a pagina 4128 la prima emissione parte da 4160. G512 emette 128 pagine e richiama a 4256. W256 ne emette 64 e richiama a 4192, poi ogni 64. E384 ne emette 128 e richiama a 4192, poi ogni 128, con 96 pagine residue. Conserva `size=async_size=32`, usa 4128 come stato maturo e riallinea il rientro al veto sul marcatore atteso. La guardia EOF passa da 160 a 224 pagine. Nessuna di queste differenze di rinnovo entra in gioco prima della prima concessione.

### Ordine spontaneo

Per variante, stesso mount e una sola apertura server osservata per dose. Ogni coppia riporta le concessioni a 128 e a 256 KiB, rispettivamente 161 e 81 READ. Cambia il numero dei worker da due a uno e di nuovo a due. Il loro ordine effettivo varia fra esecuzioni.

| Variante | Due | Uno | Due al ritorno | Prima perdita della prima dose da 128 KiB |
|---|---:|---:|---:|---|
| G512 | 5 / 0 | 8 / 9 | 0 / 9 | Sync a 448 invece di 416, crescita recuperata a 4576 |
| W256 | 0 / 17 | 16 / 17 | 3 / 17 | Sync a 224, credito 160. Altri reset a 2560 e 3648 |
| E384 | 0 / 0 | 9 / 9 | 9 / 9 | Sync a 576, credito 512. Secondo reset a 2560, credito 1920 |
| Coppia su G512 | 8 / 9 | 8 / 9 | 8 / 0 | Nessuna. Al ritorno inversione recuperata a 1888 |

E384 a 128 mostra il primo scarto completo. Il worker 0 accede a 528. Mentre `start=prev=544` il worker 1 entra a 576 e manca la pagina. La lettura sincrona cancella 512 pagine di credito. A 607 restano `req_count=async_size=1`. Il marcatore 544 arriva quando è atteso 608. Dopo la seconda interruzione la serie finale raggiunge solo 2560 pagine di credito. Anche a 256 un salto a 2944 invece di 2880 azzera 2848 pagine. G512 al ritorno a 128 perde la serie a 832 e 1888.

C'è una seconda causa indipendente. In G512 a 256 un worker ripassa per 4016 dopo 4080. Al marcatore 4096 la geometria è corretta ma `prev_pos` vale 4032 pagine. Distanza 64, credito 4064 perduto. Il prototipo riproduce questo limite a 3648. I due worker condividono lo stato di lettura. Non si osserva una riapertura intermedia. L'ordine di scheduling e la frequenza dei casi sul Feroceon restano ignoti. Ridurre NFSD a un worker comprometterebbe il parallelismo.

## Stessa domanda, una sola inversione

Il client guest usa `POSIX_FADV_RANDOM` solo sul proprio descrittore NFS per impedire l'anticipo locale. Il server conserva la propria politica. Due worker, 160 pread sincrone da 128 KiB, 160 READ verificate, ogni intervallo letto una volta. Indici a partire da zero. Le colonne pG e pE aggiungono il recupero sperimentale di una coppia.

| Ordine delle READ | G512 | W256 | E384 | pG | pE |
|---|---:|---:|---:|---:|---:|
| Crescente | 8 | 16 | 9 | 8 | 9 |
| 80 prima di 79 | 0 | 0 | 0 | 8 | 8 |
| 79 rinviata alla fine | 0 | 0 | 0 | 0 | 0 |
| 81 prima di 79 e 80 | 0 | 0 | 0 | 0 | 0 |
| 134 prima di 133 dopo l'ingresso | 1 | 2 | 9 | 1 | 9 |
| Due scambi, 17/18 e 79/80 | 0 | 0 | 0 | 7 | 8 |

Con lo scambio 79/80 la chiamata sincrona a 2560 cancella 2496 pagine. Seguono marcatore corto a 2591 e marcatore tardivo 2528. A 2592 la crescita ricomincia da zero. Servirebbe raggiungere 6688 senza altre perdite. Nel caso post-ingresso E384 ha già coperto il tratto richiesto. Con G512 e W256 compare invece una nuova richiesta sincrona a 4288.

La minima correzione sperimentata sul NAS congela il credito prima della maturità e usa due bit liberi per attendere esattamente il marcatore corto e quello tardivo, in entrambi gli ordini. Non accredita il tratto saltato. Di fronte a un altro evento incompatibile scarta la coppia. Pagine 2592 e 4192 rispettivamente per ripresa con credito 2496 e prima concessione. Nella finestra ext4 si passa da 28 BIO da 32 pagine a otto da 32 e cinque da 128 sia per pG sia per pE. Con domanda ordinata si contano 12 BIO per G512 ed E384 e 17 per W256. Queste BIO precedono l'eventuale fusione e selezione MD.

**Limiti di trasferibilità.** Lo scambio produce lo stesso recupero con sendfile verso socket locale drenato. La lettura buffered da 128 presenta invece `req_count=32` al salto e non recupera. Buffered a 256 in ordine presenta `size=64` e poi `req_count=64`, senza precredito nelle tre varianti. Splice a 256 in ordine cresce. Nessuna deduzione automatica per SMB, TLS o le applicazioni HTTP.

**Seconda apertura.** Prima della richiesta 79, un descrittore locale indipendente legge 128 KiB senza prefetch. Alla pagina 7168 di controllo, buffered, sendfile e NFSD conservano otto concessioni G512 ciascuno. Alla pagina 2560 già popolata manca il nuovo marcatore e il lettore riparte in sincrono a 2592 con perdita di 2528 pagine di credito. Tutti e tre finiscono a zero. La coppia sperimentale richiede un salto e una chiusura riconoscibile. Non copre questa lacuna di cache. Nessuna giustificazione per considerare ogni pagina residente una prova di sequenzialità.

## Quanto varrebbe intervenire?

Oggetti Kirkwood senza tracce. G512 passa da 3420 a 3936 byte di testo e da 84 a 101 salti condizionali statici. E384 corretta da 3520 a 4036 e da 88 a 104. Dati 44 B e BSS zero invariati. Nessun campo aggiunto, ma anche il percorso sincrono paga una verifica. I bit di credito condivisi non costituiscono una transazione atomica fra worker. La prova copre il guest a singolo core e il risultato dei dati letti. Restano da qualificare concorrenza, errori EIO, BBL, degrado, reclaim, ritiro e troncamento su ogni eventuale delta. **Scartare pG e pE per la 1.91.**

Sensibilità condizionata del calendario ALIGN-01, READ 128, 264 MiB, profondità due, due worker, costo iniziale per operazione storage di 50 o 350 µs. Imposto solo il primo invio largo, cella 420 o 264 da 64 KiB, e ipotizzo sequenzialità completa nel seguito. Lo scambio stesso, il costo del nuovo codice e i reset ripetuti non sono simulati. Un solo recupero anticipa l'ingresso di 9,75 MiB. Nessuna calibrazione sulle durate guest.

| Configurazione | 50 µs, MiB/s | 350 µs, MiB/s | Operazioni nel modello |
|---|---:|---:|---:|
| G512, ingresso tardivo | 68,96 | 65,44 | 686 |
| Solo recupero, pG | 68,22 | 65,06 | 628 |
| Solo rinnovo anticipato, E384 | 97,16 | 90,32 | 687 |
| Entrambi, pE | 97,27 | 90,97 | 628 |
| W256, ingresso tardivo | 96,40 | 85,53 | 1162 |

A profondità uno il recupero su E384 cambia persino segno, da 80,66 a 80,20 MiB/s con 50 µs. Sui 20 MiB del controllo a profondità uno e 50 µs G512 senza crescita dà 90,38 e pG 81,70. Il minor numero di operazioni non garantisce continuità. Il modello non quantifica un guadagno fisico di E384 e non predice il p99 del NAS. Il punto interessante resta la posizione del marcatore dopo l'ingresso, se la finestra è davvero utilizzata.

## Unica discriminante per A e B

Solo se serve verificare la trasferibilità, sulla 1.91 invariata B può confrontare **ordine crescente contro il solo scambio 79/80** con lo stesso lettore Linux controllato, N256, due worker, MD128. Usare due intervalli già disponibili, freddi, contigui internamente e di geometria equivalente, uno per ordine, 20 MiB ciascuno con margine da EOF e nuova apertura. Nessun rilascio forzato della cache, cambio globale, risveglio deliberato, firmware o sonda aggiuntiva. Attendere dischi già attivi per attività ordinaria. Chiudere il descrittore elimina il consiglio locale.

A controlla identità, allineamento e contenuto. B confronta 160 READ per ordine, settori e letture complessive dei membri, tempi per MiB e CPU. Con copertura storage simile il controllo ordinato dovrebbe richiedere meno letture nel tratto finale. Le otto concessioni contro zero sono il riferimento del guest. I contatori aggregati possono suggerire o smentire una differenza apprezzabile, senza identificare il reset. Con cache, altre attività o geometrie RPC divergenti sospendere la sola inferenza interessata. Se la differenza non emerge, chiudere senza patch. Una differenza coerente giustifica soltanto la revisione del rinnovo, senza promozione.

## Riproduzione

[Strumenti e ricetta](https://github.com/LoreXaI/Revival-OS/tree/9aafb5a79311bb2d25e8d80ee1f2723e6f8c17e1/tools/kirkwood-sim/align01/admission) · [Tracce ridotte e impronte](evidence/align-01b/v1/capture.json) · [Contrasti e sensibilità](evidence/align-01b/v1/analysis.json) · [Oggetto e delta pG](evidence/align-01b/v1/codeG.json) · [Oggetto e delta pE](evidence/align-01b/v1/codeE.json) · [Manifesto](evidence/align-01b/v1/manifest.json) · [SHA256](evidence/align-01b/v1/SHA256SUMS.txt).

Da `tools/kirkwood-sim` usare `python3 -B -m align01.admission.review` e `python3 -B -m unittest align01.admission.test_admission`. I grezzi privati richiedono gli archivi PIPELINE-01, ALIGN-01 e ALIGN-01B. In `steps` ogni terna contiene numero, primo e ultimo evento. Solo gli incrementi consecutivi sono compressi. `I` apertura, `P/B` ingresso splice/buffered, `S` richiesta sincrona, `X` ordine o indice inatteso, `A` primo filtro, `M/L` dispositivo o protezione finale, `U` uscita asincrona anticipata, `C` incremento, `G` concessione, `T` coppia pendente. Il credito è osservato prima della decisione.
