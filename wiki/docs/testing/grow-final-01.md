# GROW-FINAL-01 · Conviene rinnovare a metà finestra?

**[GROW-PHY-01 · E256-M16 installata e consolidata nella candidata](grow-threshold-01.md#grow-phy-01)** · Misure fisiche H3, confronto con G512 e limiti del simulatore.

**[GROW-FINAL-02 · Serve ancora il credito da 16 MiB?](grow-final-02.md)** · Controprove senza credito, costo delle anteprime e scelta per la 1.91.

**Selezione iniziale di E256 semplice.** E256 anticipa il rinnovo di 128 KiB mantenendo invii da 512 KiB. Costa 100 byte di testo ARM e nessun nuovo stato per apertura. Il recupero R corregge un'inversione precisa, ma il vantaggio si perde in altre geometrie. Con memoria contesa anche E256-R può smettere di crescere.

Esperimento del ramo `experimental/kirkwood-sim` su Linux 6.12.119 H3, [GROW512 della candidata 48dbb568](https://github.com/LoreXaI/Revival-OS/blob/48dbb568ffedd322ef8634f4c25f8de92a6c4c49/wiki/docs/testing/grow512-191.md), p1 RC2 `67d1d758`. Metodo 1.1 di main `0be6f890`. Riuso di [READ-04B](raid1-read-04.md#04b-conviene-modificare-md), [PIPELINE-01](pipeline-01.md), [ALIGN-01](align-01.md) e [ALIGN-01B](align-01b.md). Nessuna nuova acquisizione fisica, modifica alla candidata, alla stabile o al NAS.

## Cosa riceve A?

Applicare **una** differenza sulla sorgente che contiene già GROW512. L'unico file interessato è `mm/readahead.c`. I tre delta sono autonomi e reversibili.

| Variante | Residuo KiB | Recupero | Testo oggetto ARM in B | Salti condizionali statici | Posizioni A32 in più per MiB ordinato | zImage in B |
|---|---:|---|---:|---:|---:|---:|
| G512 installata | 128 | no | 3.420 | 84 | 0 | 1.653.584 |
| [G512-R](https://github.com/LoreXaI/Revival-OS/blob/3263b2957362411da149776d043202ad5465bbdb/tools/kirkwood-sim/growfinal/patches/G512-R.patch) | 128 | sì | 4.028 | 106 | 22,74 | 1.653.864 |
| **[E256](https://github.com/LoreXaI/Revival-OS/blob/3263b2957362411da149776d043202ad5465bbdb/tools/kirkwood-sim/growfinal/patches/E256.patch)** | 256 | no | 3.520 | 88 | 22,14 | 1.653.368 |
| [E256-R](https://github.com/LoreXaI/Revival-OS/blob/3263b2957362411da149776d043202ad5465bbdb/tools/kirkwood-sim/growfinal/patches/E256-R.patch) | 256 | sì | 4.120 | 109 | 34,51 | 1.654.200 |

[Procedura di applicazione, build e ritorno](https://github.com/LoreXaI/Revival-OS/blob/3263b2957362411da149776d043202ad5465bbdb/tools/kirkwood-sim/growfinal/README.md) e [conteggio statico dei percorsi](https://github.com/LoreXaI/Revival-OS/blob/3263b2957362411da149776d043202ad5465bbdb/tools/kirkwood-sim/growfinal/COST.md). Oggetti ricompilati separatamente e confrontati con quelli del collegamento H3. Base ricostruita dal tar, poi ricompilazione incrementale di ciascuna alternativa dopo ritorno alla stessa sorgente. Invariati configurazione, `Module.symvers`, 50 moduli, 44 B di dati e BSS nullo dell'oggetto. Nessuna sonda, struttura per lettore, dipendenza client, attività a riposo o modifica MD, rete ed energia nelle patch.

La zImage di ritorno coincide byte per byte con G512 (`2443398e…`). Quella E256 è `f03074dec7220a6fe8e605f8b54f8feda15289781773047c2752eaed00ce1400`. Gli artefatti privati in `out/lab-results/grow-final-01/target` sono immagini kernel nude. Prima di ogni passaggio fisico A deve aggiornare il controllo 128/32 del confezionatore per la chiamata 128/64, verificare gli identificativi della nuova coppia, il margine del contenitore e il ritorno alla coppia installata G512 `7d079896` con p1 invariata. Il vecchio ritorno H3 `ec53dde3` resta distinto. Nessuna firma o prova del writer in questo turno.

## Come cambiano ammissione e rinnovo?

**E256.** Restano necessari 128 avanzamenti validi da 32 pagine e il credito di 4.096 pagine. Alla prima concessione ordinata, pagina 4.128, restano 32 pagine del tratto nativo. Entrambe le versioni emettono da 4.160. E256 marca 4.224 invece di 4.256. Il credito 4.128 indica un residuo di 64 pagine. Il successivo invio parte in entrambi i casi da 4.288. Il passo rimane 128 pagine. La soglia EOF di E256 è 192 pagine anche al primo invio, prudente di 32 pagine su quel solo passaggio rispetto a G512.

Con veto al secondo marcatore E256 riallinea lo stato prima dell'incremento Linux di 32 pagine. Il percorso nativo riprende a 4.288 con credito zero e torna a crescere a 8.384 in entrambe le versioni. Il riallineamento richiede il marcatore atteso con la forma prevista. Su marcatore mancante, inatteso, writeback o congestione restano possibili il recupero ordinario e una nuova richiesta sincrona. Nessun bit viene imposto alle pagine già residenti.

**R.** Nel caso 79/80 il miss sincrono a 2.560 trova inizio e posizione precedente a 2.528, credito 2.496. Due bit bassi dello stesso campo sospendono il credito finché arrivano il marcatore corto a 2.591 e quello tardivo a 2.528 nelle geometrie ammesse. Nessun credito sul tratto incerto. L'ordine inverso degli eventi è coperto anche nel test scalare. Il recupero vale solo prima della maturazione, non scavalca i controlli per emettere un invio e non generalizza agli arretramenti arbitrari di `prev_pos`. Il prototipo da 516 B è diventato +608 B su G512 con le verifiche di forma e le uscite anticipate. I marcatori sono indizi per l'anticipo, senza nuova sincronizzazione dei worker.

## Risultati delle quattro configurazioni

Le colonne seguono sempre lo stesso ordine. Le concessioni sono decisioni osservate. Le operazioni del simulatore, le BIO ext4 e le letture dei membri sono grandezze distinte.

| Verifica | G512 | G512-R | E256 | E256-R |
|---|---:|---:|---:|---:|
| ARM926 NFS 20 MiB in ordine, 160 READ, concessioni | 8 | 8 | 8 | 8 |
| Scambio 79/80, concessioni | 0 | 8 | 0 | 8 |
| Stesso scambio, letture membri / settori | 162 / 41.216 | 141 / 41.984 | 162 / 41.216 | 141 / 41.984 |
| Scambi 17/18 e 79/80, concessioni | 0 | 7 | 0 | 7 |
| Scambio 133/134 dopo maturazione | 1 | 1 | 8 | 8 |
| Cache a fasce da 32 pagine, concessioni / letture | 8 / 146 | 8 / 146 | 2 / 146 | 2 / 146 |
| Cache a fasce da 128 pagine, concessioni | 2 | 2 | 2 | 2 |
| Pressione, allocazione anonima di 211 MiB, concessioni su 40 MiB | 18 | 47 | 15 | 23 |
| Simulazione 264 MiB con inversione, MiB/s integrali | 68,9571 | 68,2209 | 80,6635 | 80,1958 |
| Stessa simulazione, ultimi 232 MiB | 67,1808 | 67,1808 | 79,7082 | 79,7082 |
| Operazioni simulate / coda KiB | 686 / 256 | 628 / 512 | 686 / 256 | 628 / 512 |
| CPU simulata ms/MiB | 8,4193 | 8,4083 | 8,4193 | 8,4083 |

A 20 MiB, 79 differito fino alla fine, salto di due blocchi o una seconda apertura che popola il prossimo marcatore lasciano tutte le varianti a zero. La seconda apertura lontana ne lascia otto. Dopo maturazione lo scambio 133/134 è già tollerato da E256 semplice per la posizione diversa del marcatore. R non è necessario in quel caso. Con cache parziale sono residenti 384 pagine su 5.120, verificate con `mincore` da pagina 4.352 in fasce alternate. A passo 32 E256 incontra una richiesta sincrona a 4.448 dopo il marcatore previsto a 4.352 già residente. Pur con meno concessioni legge 38.144 settori contro 38.400. Le BIO della preparazione sono separate nella riduzione e non entrano nella matrice dei conteggi utili.

### Cosa succede oltre la RAM del guest?

Sedici avvii ARM926 complessivi, quattro per variante. Per ciascuna, 34 dosi di discriminazione, cinque sul file lungo, quattro con tracciamento delle decisioni sul file lungo e un avvio separato Virtio-SCSI per MD. File lungo da 272 MiB, 264 utili, RAM 256 MiB. NFSv3 TCP in loopback, due worker, N256 e `FADV_RANDOM` sul solo client per isolare le chiamate. Cache del client e del server competono per la medesima RAM. Le sonde per 40 MiB non osservano i file lunghi. Il secondo insieme di avvii lunghi registra le decisioni senza tracciare ogni BIO.

| File lungo tracciato, concessioni totali / dal MiB 117 incluso | G512 | G512-R | E256 | E256-R |
|---|---:|---:|---:|---:|
| Locale 128 | 496 / 294 | 496 / 294 | 465 / 263 | 496 / 294 |
| NFS 128 ordinato | 231 / 29 | 220 / 18 | 215 / 15 | 188 / 0 |
| NFS 128 inversione | 245 / 77 | 213 / 11 | 183 / 15 | 211 / 25 |
| NFS 256 ordinato | 209 / 15 | 251 / 69 | 235 / 33 | 320 / 118 |

Nella lettura ordinata NFS 128, tutte e quattro entrano a 4.128 con una sola inizializzazione osservata e due worker. Con E256-R il primo rientro sincrono a credito maturo cade a pagina 28.077, prima del marcatore 28.160. La richiesta residua è di tre pagine. Seguono altri ingressi sincroni. Con E256 il primo avviene a 29.610 prima di 29.696, con G512 a 33.601 prima di 33.696. Nelle quattro dosi si osservano da 7.397 a 8.997 pagine scandite in reclaim diretto e da 72.181 a 73.999 da kswapd. Questi contatori globali non identificano la causa della mancanza di ciascuna pagina. Una singola esecuzione per geometria non ordina le varianti in presenza di reclaim.

Con scambio 79/80 la prima concessione lunga è effettivamente 6.688 senza R e 4.192 con R. Il vantaggio iniziale non garantisce continuità. Anche la differenza locale fra 635 e 733 letture membri per G512 ed E256 tracciati cambia segno nell'avvio senza traccia lunga, 734 contro 634. La previsione di 627 operazioni richiede crescita persistente e condizioni di aggregazione compatibili.

Nel guest a 20 MiB le due dosi controllate per variante danno 160 e 80 READ a parità di byte. Nella serie lunga senza traccia delle decisioni lo scambio produce 2.112–2.116 READ e la dose da 256 KiB ne produce 1.058. Verificati corpo totale e assenza di ritrasmissioni RPC. Sono dati diversi dalle chiamate applicative e dalle geometrie del client fisico. I tempi includono confronto dei byte, attività del client e latenza emulata. La [matrice](evidence/grow-final-01/v1/matrix.json) conserva banda integrale e a regime, p99 dopo il primo MiB, massimo, CPU globale e contatori. Le [serie](evidence/grow-final-01/v1/guest.json) conservano anche i singoli intervalli, le decisioni e le impronte delle console.

### Quali protezioni sono state verificate?

* In locale, 128 KiB buffered e 128/256 KiB via sendfile con drenaggio immediato o accodamento danno otto concessioni su 20 MiB. Il buffered a 256 KiB con geometria già ampia resta a zero. Nel tratto 15,5–19 MiB del locale 128 si osservano sei BIO da 32 pagine e sei da 128 in tutti i casi.
* A 512 KiB e 16 MiB nessuna crescita. A 16 MiB + 256 KiB una sola. Verificati offset 4 e 128 KiB, EOF, seek, riapertura, reset del consiglio, pressione, lettore da 32 blocchi brevi, descrittore con scrittura sullo stesso file, mapping condiviso scrivibile e troncamento a 18 MiB con ripristino e verifica integrale a 40 MiB. Il test di scrittura mantiene il descrittore aperto dopo una scrittura degli stessi dati. Non caratterizza flussi di modifiche arbitrarie.
* [Guardie scalari](evidence/grow-final-01/v1/guards.json) sul codice compilato host, 36 combinazioni di pressione per variante e 127 livelli di credito nelle due R, comprese forme scorrette. Distinti il veto iniettato nel solo guest e il reclaim osservato con memoria impegnata. Conservato il veto con `ra_pages` ridotto dopo errore.
* [Prove MD](evidence/grow-final-01/v1/md.json) e [procedura](https://github.com/LoreXaI/Revival-OS/blob/3263b2957362411da149776d043202ad5465bbdb/tools/kirkwood-sim/growfinal/md.md). EIO singolo effettivo in lettura diretta, retry, errore di scrittura sul ricambio, BBL popolata, sostituzione, verifica delle copie, riassemblaggio ed e2fsck. Il retry può tornare sullo stesso membro. Separatamente, file buffered con digest corretto nei cinque stati sano, check, degradato, ricostruzione e ripristino. Nella finestra osservata 6/0/0/0/6 concessioni e 12/28/28/28/12 BIO in ogni versione. Quindici omissioni di testimoni respinte per avvio MD. Nessun errore iniettato direttamente in una BIO speculativa.

## Il beneficio è trasferibile?

[Modello e controesempi](https://github.com/LoreXaI/Revival-OS/blob/3263b2957362411da149776d043202ad5465bbdb/tools/kirkwood-sim/growfinal/MODEL.md) con [risultati riproducibili](evidence/grow-final-01/v1/model.json). Su 4.096 ambienti ALIGN a parità di READ 128, profondità due e due worker, il delta mediano E256 è **+6,4549 MiB/s**, minimo zero, 3.876 guadagni oltre 0,01 e nessuna perdita oltre 0,01. Mediane di 627 operazioni e 9,0844 ms/MiB per entrambi, prima del costo del codice aggiunto. Minimi nulli nei quattro gruppi di robustezza a lettore unico. A 256 KiB il guadagno mediano è zero. Su 769 tagli il residuo medio sale da 351,38 a 477,88 KiB, massimo da 576 a 704. L'esposizione logica massima passa da 1.216 a 1.280 KiB.

Con l'inversione della tabella, 50 µs ipotetici per operazione e stessa domanda, R vale −0,7362 MiB/s, E +11,7065 e la combinazione +11,2388. L'interazione è +0,2684. Aggiungere R a E risparmia 58 operazioni, ma costa 0,4677 MiB/s e 256 KiB di coda nella fase considerata. Il modello impone il primo ingresso, senza riprodurre le successive perdite dei marcatori. Il calendario medio aveva sottostimato il p99 di tutte le 15 dosi fisiche ALIGN. Non viene usato come soglia di accettazione.

**Il rischio decisivo è il secondo lettore.** A 12 ms in `1-0-skew`, G512 ed E256 restano a 31,82 MiB/s con 1.123 salti. La regressione archiviata riguarda W256. In `2-320-short` E256 perde oltre lo 0,1% aggregato in 13 fasi su 61, peggiore −1,71%. A 480 ms il MiB del secondo lettore richiede 82,46 anziché 25,65 ms. Il segno cambia con la fase ordinata osservata in ARM. A 500 ms dopo inversione passa da 25,18 con E256 a 82,46 con E256-R. In `1-0-short` a 484 ms passa da 31,96 a 124,05 ms anche con aggregato migliore.

* NFS è il caso più discriminante quando il client genera davvero READ da 128 KiB. Restano distinti i 2.112 e 1.056 RPC osservati sulla candidata con geometrie client diverse. Nessuna regolazione client fa parte della proposta.
* HTTP e ReadyMedia possono beneficiare di un percorso sendfile su file idoneo. Il calendario HTTP a fase zero cambia solo da 97,40 a 97,52 MiB/s. La prova di splice non riproduce le decisioni dei singoli servizi.
* HTTPS, SMB firmato o cifrato, SFTP e lettori interni possono raggiungere lo stesso codice attraverso letture buffered. Cifratura, firma, credito, dimensione effettiva, cache e consiglio di accesso possono annullare il vantaggio. Nessuna misura di servizio con E256 sul NAS. A cache calda e senza I/O non si attribuiscono miglioramenti a GROW.

## Scheda minima per A e B

**Una sola alternativa, E256 contro G512.** Dopo la revisione di A, B usa lo stesso client Linux ordinario, stessa porta e montaggio NFS N256, due worker, BDI client 128 KiB, letture applicative da 128 KiB, MD128. Confermare coppia kernel, p1, stato RAID e contenuto. Dischi già attivi per attività ordinaria, nessun keep-alive o rilascio globale di cache. Usare intervalli freddi equivalenti di 264 MiB con margine da EOF, primo offset di riferimento 1 GiB, nuova apertura e integrità controllata. Conservare l'ordine dei tratti e il carico di fondo.

1. Prima della transizione ripetere su G512 due volte il profilo singolo e quello con secondo lettore da 1 MiB su altro file a 480 e 500 ms. Fissare per indicatore e per fase la dispersione A/A come massimo scarto assoluto osservato, almeno la risoluzione di misura. Se questa incertezza rende indecidibile il vantaggio, conservare G512. Due osservazioni servono a scartare effetti grossolani e non definiscono un intervallo di confidenza.
2. E256 nelle sole stesse condizioni, due passaggi in ordine inverso. Confrontare byte e READ effettive, settori e operazioni per MiB, CPU globale per MiB, banda integrale e dopo 32 MiB, primo MiB del secondo, p99 e massimo per MiB e aggregato. Conservare le pause ambientali di circa 400 ms anche nel risultato integrale. Se disponibili, usare i contatori separati dei due membri. Cambi nella copertura della cache o nelle READ invalidano la sola inferenza correlata.
3. Ammissione e rinnovo sono verificati direttamente nelle tracce ARM. Sul target senza sonde cercare, a settori confrontabili, aggregazione conservata e maggiore continuità dopo la soglia. I contatori aggregati non dimostrano l'indice del marcatore. Senza evidenza di crescita utile non promuovere. Richiedere beneficio di regime o continuità oltre la dispersione in entrambi gli ordini senza perdita ripetibile oltre dispersione di banda integrale, CPU, aggregazione o servizio del secondo. Interrompere su errore di integrità, RAID o servizio. Su esito incerto o negativo rientrare alla coppia G512 verificata e riattestare p1, RAID, servizi e file.

## Replay e provenienza

[Codice e comandi](https://github.com/LoreXaI/Revival-OS/blob/3263b2957362411da149776d043202ad5465bbdb/tools/kirkwood-sim/growfinal/README.md) · [Oggetti ARM, differenze e impronte](evidence/grow-final-01/v1/arm.json) · [Percorsi A32](evidence/grow-final-01/v1/cost.json) · [Manifesto](evidence/grow-final-01/v1/manifest.json) · [SHA-256](evidence/grow-final-01/v1/SHA256SUMS.txt). Verifica pubblica da `tools/kirkwood-sim` con `python3 -B -m unittest growfinal.test_model growfinal.test_delivery`. I log completi e i binari richiedono il deposito privato. Trasferimento delle conclusioni durevoli a main a cura di A alla decisione di integrazione.
