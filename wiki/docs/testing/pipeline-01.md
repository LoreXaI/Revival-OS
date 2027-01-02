# PIPELINE-01 · Dove si perde la sovrapposizione fra disco e rete?

**Conservare GROW512, MD e TCP nativi nella 1.91.** Su Linux il client può già dimezzare le READ NFS aumentando il proprio anticipo da 128 a 256 KiB. Sul NAS la posizione del marcatore rispetto alla richiesta cambia quanto lavoro può proseguire durante la lettura seguente. La correzione di una sola condizione provata su ARM migliora una fase simulata e ne peggiora un'altra. Non è selezionata.

Esperimento offline del 2 gennaio 2027, H3 6.12.119, RC2 con GROW512. [Feroceon e dati precedenti al 48dbb568](https://github.com/LoreXaI/Revival-OS/tree/48dbb568ffedd322ef8634f4c25f8de92a6c4c49/wiki/docs/testing/evidence/grow512-191), [READ-04B](raid1-read-04.md#04b-conviene-modificare-md) a ed3ebf46, [codice, modello e precedenti upstream](https://github.com/LoreXaI/Revival-OS/tree/18509dfcb3bd1058499be1a601deb9b006ad65d7/tools/kirkwood-sim/pipeline01). Nessuna nuova acquisizione sul NAS. I commit identificano gli archivi e gli strumenti, non una nuova release.

## Quanto conta la dimensione delle READ?

Dosi fisiche NFS-READ-01B da 264 MiB su GE0 con chiamate applicative da 128 KiB, rsize 256 KiB. Il BDI è quello del client. La CPU globale NAS comprende il lavoro concorrente.

| Ordine e anticipo client | READ | MiB/s integrali | CPU ms/MiB | KiB per richieste pendenti stimati | Letture membri | MiB da disco |
|---|---:|---:|---:|---:|---:|---:|
| 1 · 128 KiB | 2.112 | 72,44 | 11,82 | 230,77 | 212 | 25,98 |
| 2 · 256 KiB | 1.056 | 80,35 | 8,45 | 456,68 | 533 | 57,46 |
| 3 · 256 KiB | 1.056 | 111,35 | 6,63 | 494,76 | 0 | 0 |
| 4 · 128 KiB | 2.112 | 106,79 | 7,69 | 246,35 | 0 | 0 |

Il dimezzamento ricorre in entrambi gli ordini. A caldo la CPU per MiB è inferiore del 13,8% nella coppia osservata. A 98 MiB/s resterebbero 3,58 contro 2,51 ms/MiB per il lavoro aggiuntivo, se il costo a caldo si conservasse. Una coppia non fissa una percentuale garantita. Le prime due dosi hanno cache diversa.

La somma dei tempi di risposta RPC divisa per la durata, moltiplicata per il payload medio, stima richieste intere pendenti. Include pagine che il disco deve ancora leggere. Il valore di 384 KiB di READ-04B indicava l'avanzamento del lettore rispetto al consumo del destinatario. Usare l'una come misura dell'altro è scorretto. Nelle acquisizioni fredde NFS-READ-01, L256 e L1024 danno 92,70 e 80,77 MiB/s con circa 490 e 494 KiB pendenti. REF128 varia da 63,27 a 73,73. SEQUENTIAL dà 93,95 e 70,70 con 1.057 RPC, nella seconda dose 89,92 dopo il MiB 16.

## Che cosa significano 60,34 e 98,28 MiB/s?

Nel calendario sincrono il produttore aspetta che siano usciti i primi 384 KiB prima di rinnovare la finestra. Per ogni 512 KiB a regime questo aggiunge circa 3,41 ms a 5,05 ms di servizio storage. Sull'intera dose risultano **60,34 MiB/s simulati**. In [READ-04B](raid1-read-04.md) l'anticipo aggiuntivo di 384 KiB dà 98,09, la combinazione 128 storage e 256 in consegna dà 98,24 e la consegna anticipata da sola 98,28 conservando 627 operazioni e una coda da 384 KiB. Questo è un vincolo del modello sincrono. Un worker reale può già tornare dalla consegna al socket mentre il ricevitore deve ancora consumare i dati.

La nuova simulazione distingue domanda RPC, attesa delle pagine, disponibilità della risposta, accodamento, filo e conferma. Con **due READ da 256 KiB**, circa 512 KiB medi pendenti e 256 KiB in coda o trasmissione al terzo marcatore largo, si ottengono due esiti.

| Posizione del marcatore | Dati pronti oltre quelli usciti | MiB/s simulati a 100 disco e 110 rete | MiB/s con scale calda e locale osservate |
|---|---:|---:|---:|
| Inizio della READ | 384 KiB | 69,25 | 69,01 |
| 128 KiB dentro la READ | 512 KiB | 98,29 | 97,27 |

Nel primo caso la risposta deve ancora attendere dati della prossima finestra. Nel secondo può già partire. Le scale osservate derivano dai tratti dopo il primo MiB locale B e BDI caldi. Nelle sette dosi fredde la fase effettiva non è osservata. Il modello non assegna una fase a posteriori per far coincidere i tempi. Nessun parametro TCP universale si ricava da queste quantità.

## Il guest conferma la dipendenza?

**Sette avvii ARM926 e 58 letture da 20 MiB con verifica integrale** su file di 40 MiB, ext4 md0, due membri metadata 1.0, LDMIA-U, RAM 256 MiB, p1 RC2 67d1d758 in sola lettura. I quattro avvii di riferimento confrontano read locale, sendfile su AF_UNIX e NFSv3 N256 su loopback con due worker. Due avvii provano la condizione alternativa. Il settimo varia la cache iniziale. Il tratto strumentato è fra 15,5 e 19 MiB.

- In 71 casi su 78 con marcatore ancora in attesa, il guest mostra in ordine marcatore, invio BIO, attesa e completamento. Eventi di worker differenti possono intercalarsi. Nelle 113 finestre larghe consecutive valutate, il marcatore è già pronto dopo il passaggio dei 384 KiB precedenti lato file. In 108 su 111 coppie valutabili si osserva attività sul residuo mentre è pendente la BIO seguente. Manca un riscontro sul filo Marvell.
- La variante posticipa di 32 pagine il primo GROW in base a un bit dell'indice. A offset zero il primo segnale resta 4128. A +128 KiB passa da 4176 a 4208, dal KiB 192 al 64 della richiesta. In quella fase il modello passa da 98,26 a 69,24 MiB/s. La geometria è osservata nel guest, il calo è simulato. Oggetto Kirkwood ricompilato due volte, riferimento identico, testo 3.420 → 3.436 B, salti condizionali statici 84 → 87, dati 44 B e BSS zero invariati. Eliminare la variante risparmia l'intero delta senza nuove verifiche nel percorso ordinario.

## Perché le richieste su cache mista sono piccole?

Le 212 e 533 letture equivalgono a 125,49 e 110,40 KiB per operazione. MD registra gli stessi conteggi, con zero fusioni osservate. I refault file globali coincidono con le pagine equivalenti lette, 6.651 e 14.711. Tra le dosi non cambiano i contatori verificati. Attribuendo tutti i refault al file e tutte le espulsioni al recupero contato, almeno 8.691 reinserimenti della seconda lettura richiederebbero ricambio durante la dose. **È un limite condizionale.** I contatori VM non identificano l'inode. Le ricostruzioni aritmetiche delle lacune non ricostruiscono una sequenza MD.

Nel guest, precaricando da 17 MiB intervalli alternati di 128 oppure 512 KiB, mincore conferma 384 pagine residenti in entrambi i casi. Lo stesso istogramma ext4, 14 BIO da 128, una da 256 e una da 512 KiB, accompagna sei oppure due concessioni GROW. Nel secondo caso la pagina 4384 destinata al marcatore è già residente. È una causa possibile di discontinuità. I soli totali dei dischi non distinguono frammentazione, perdita del segnale e contrazione. HTTP e HTTPS AES freddi coprono invece tutto il file sul solo rd0, rispettivamente 631 e 633 letture MD, quattro fusioni ciascuno e 627 e 629 letture finali.

## Quanto incidono le discontinuità dell'ordine di 400 ms?

Compatibili con un costo meccanico dei dischi del banco, incluso il possibile parcheggio delle testine WD Green. Manca l'osservazione diretta del parcheggio. HTTP mostra che una pausa simile si presenta anche con un solo membro letto, zero refault e nessun reclaim diretto osservato. Non è necessario ipotizzare un passaggio al secondo disco.

| Campione | MiB interessato e durata ms | MiB/s interi | MiB/s altri passi |
|---|---|---:|---:|
| Locale A | 1 · 426,76 | 84,89 | 98,03 |
| NFS REF iniziale | 1 · 423,86 | 63,27 | 70,15 |
| NFS SEQUENTIAL inversa | 3 · 405,45 e 5 · 415,46 | 70,70 | 89,94 |
| BDI 128 parziale | 1 · 421,83 | 72,44 | 81,62 |
| BDI 256 parziale | 28 · 404,82 | 80,35 | 91,30 |
| HTTP freddo | 1 · 436,43 | 78,09 | 89,32 |

La colonna finale esclude insieme byte e durata dei passi oltre 350 ms. È una misura descrittiva della continuità restante. Non stima la velocità garantita senza parcheggio. Il replay mantiene l'intera dose, l'avvio, il tratto dopo 16 MiB e il caso ipotetico di 400 ms. Nessuna indagine dedicata, compensazione specifica, lettura di mantenimento o modifica dello standby.

## Che cosa accade su SMB e sulle due porte?

Nel firmato e nel cifrato le 17 attese oltre 350 ms si presentano ai MiB 1, 17, …, 257, con zero settori letti e zero ritrasmissioni TCP del NAS. Altri 16 passi ai MiB 9, 25, …, 249 richiedono circa 79 ms. Il test misura la pipe di smbclient. Con una porta Gigabit e senza compressione, il tempo dei sette passi successivi implica che al primo traguardo di ogni gruppo da 8 MiB almeno 6,64 MiB successivi fossero già lato PC. La finestra client di 16 MiB è compatibile con il periodo. Il codice non impone una barriera rigida. [ETH-06](eth06-f6.md) mostra richieste sovrapposte e crediti residui in un'altra geometria. Dai traguardi non si separano tempo di READ, cifratura, consegna server e attesa di riordino del client. Mantenere firma e cifratura.

Per due flussi indipendenti READ-04B raggiunge 152,12 MiB/s con 512 KiB aggiuntivi per apertura. La consegna pendente da 320 KiB ciascuno arriva a 152,50 senza ulteriore anticipo nel modello ideale. Raffinando il passo a 4 KiB resta il calo a 12 ms fra le aperture, 151,64 / 106,52 / 151,55 MiB/s a 11 / 12 / 13 ms. Fra 11,300 e 12,934 ms entrambi i membri risultano liberi nel modello. Cambiano l'affinità e i salti, 0 / 135 / 0. Questa coincidenza è sensibile al rilascio del produttore e al costo del primo accesso. Evitare ritardi imposti ai lettori.

Con 6 ms/MiB di CPU, 10% di disturbo periodico e due passaggi su bus da 512 MiB/s, il modello scende a 141,82 senza anticipo aggiuntivo e 149,40 con anticipo. Con solo bus da 256 MiB/s e due passaggi il limite è già circa 127,6 in entrambi. Sono ipotesi distinte dal TX fisico ETH-06 da 152,898 MiB/s. L'allegato concorrenza include cache condivisa, velocità asimmetriche, lettore interattivo, streaming e carichi concorrenti. Nessuna promessa di capacità aggregata simultanea su RAID.

## Quale regolazione rimane utile?

- **Client Linux controllato.** Per letture lunghe, preferire una singola richiesta applicativa da 256 KiB dove disponibile. A lettore fisso, BDI256 è un'opzione sul client già verificata per ridurre le RPC. La modifica si estende agli utenti dello stesso BDI. La scheda di confronto già eseguita prevede mount e rsize invariati, valore iniziale registrato, ordine 128/256/256/128, stesso intervallo e verifica contenuti, ripristino esatto del valore iniziale e verifica finale. Confrontare separatamente cache calda e parziale, CPU, READ e pause. Escludere la modifica condivisa se non isolabile. Nessuna richiesta di ripetizione.
- **NAS e servizi.** Conservare due worker NFSD, passaggio di pagine, GROW512 e configurazione del trasporto. Nessuna estensione delle code, nuova copia o attivazione del secondo disco. Regolazioni generalizzate di TCP restano escluse secondo [TCP-CREDIT-03](tcp-credit-03.md). L'eventuale riapertura richiede un'attesa del produttore identificabile a richieste, cache e protezioni equivalenti.
- **SCHED-01.** Usare in futuro eventi di domanda già disponibili e distinguere intervalli condivisi da lettori indipendenti. La concessione si può negare sotto pressione, manutenzione o stato energetico incerto. Nessuna decisione per BIO, nessun polling. Nessun costo permanente aggiunto nella 1.91.

## Come verificare?

Dal [codice fissato](https://github.com/LoreXaI/Revival-OS/tree/18509dfcb3bd1058499be1a601deb9b006ad65d7/tools/kirkwood-sim/pipeline01) in tools/kirkwood-sim eseguire `python3 -B -m pipeline01.replay` con la storia Git dei due ingressi. I cinque riduttori pubblici sono descritti nel README. Per la riproduzione del guest servono la build privata e le console per il confronto esatto. La suite del simulatore ha superato 720 test e il controllo del campione. Per il ritorno usare ed3ebf46 nel simulatore. Nessun intervento di ripristino sul NAS.

- [Replay e calibrazione](evidence/pipeline-01/v1/replay.json), [lacune](evidence/pipeline-01/v1/cache.json), [estremi VM](evidence/pipeline-01/v1/boundaries.json), [servizi](evidence/pipeline-01/v1/services.json) e [concorrenza](evidence/pipeline-01/v1/concurrency.json).
- [ARM926 ordinario strumentato](evidence/pipeline-01/v1/guest.json), [variante di fase](evidence/pipeline-01/v1/guest-phase.json), [cache sintetica](evidence/pipeline-01/v1/guest-cache.json) e [oggetti Kirkwood](evidence/pipeline-01/v1/arm-object.json).
- [Manifesto](evidence/pipeline-01/v1/manifest.json) e [impronte](evidence/pipeline-01/v1/SHA256SUMS.txt). La riconciliazione delle conclusioni durevoli nella wiki di main resta ad A in fase d'integrazione autorizzata.
