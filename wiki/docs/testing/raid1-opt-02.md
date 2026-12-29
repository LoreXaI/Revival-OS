# Quale composizione RAID1 conviene sul Kirkwood?

**Qualificazione sperimentale in corso sulla 96, Linux 6.12.119, TS-419P+.** REF resta il riferimento e la via di rientro. Le prove precedenti hanno misurato un vantaggio nel check isolato. Restano da verificare la ripetibilità e il progresso dei servizi a pari velocità di manutenzione.

| Profilo | Confronto | Core MD | Scorta facoltativa | MiB/s storici | ms CPU/MiB storici |
|---|---|---|---|---:|---:|
| REF | originale | 96 | no | 35,98 | 27,79 |
| C4 | quattro parole in C | 96 | no | 70,24 | 14,21 |
| LDMIA | caricamenti multipli ARM | 96 | no | 78,04 | 12,77 |
| LDMIA-R | ARM | R | no | — | — |
| LDMIA-U | ARM | 96 | sì | — | — |
| LDMIA-R-U | ARM | R | sì | — | — |
| C4-R | C | R | no | — | — |

Una finestra per profilo in [OPT-01](raid1-opt-01.md), regioni diverse. La [prova del lettore](raid1-opt-01-drenaggi.md) distingue cessione e disponibilità del destinatario. [R-ML-01](https://github.com/LoreXaI/Revival-OS/blob/877b5ef9f40f741ed0ed07fb0ba9ff4078f9bb2d/wiki/docs/testing/r-ml-01.md) e [R-ML-02](https://github.com/LoreXaI/Revival-OS/blob/bfaff82c86a7f30978f093dc150697c92462238e/wiki/docs/testing/r-ml-02.md) motivano la prova di interazione. Nel guest a velocità comparabile con immagini in RAM il lettore guadagnava il 3,44–3,66% e il p95 migliorava dell’8,56–11,87%. I massimi discordavano. L’associazione delle pause di circa 16 ms al flush iniziale dei metadati sul backend virtuale richiede verifica sul Marvell. Timer, persistenza e regolatore restano intatti.

## Che cosa cambia nei moduli?

Due costruzioni H3 hanno restituito lo stesso [manifesto dei sette profili](evidence/raid1-opt-02/v1/modules.json). REF, C4 e LDMIA coincidono con i moduli della prima campagna. Si riscontra la coppia delle note GNU caricate dopo l’avvio su p1 firmata. Il solo file nel filesystem lascia ambigua la versione in esecuzione. R modifica `md-mod.ko`, U modifica `raid1.ko`. Restano fissi i blocchi di 64 KiB, la soglia 4 della 0009 e la barriera interna 32. La dimensione delle letture completate può cambiare per effetto delle fusioni.

R dà al produttore una sola occasione di cedere il core dopo un drenaggio per contesa. Una lettura SMB servita da RAM può lasciare inattivo il rilevatore del volume. Per discriminare R serve anche un lettore su disco. U conserva fino a 32 oggetti in più, circa 8 MiB oltre alle strutture, fino alla chiusura del pool. La crescita può essere parziale e il recupero di memoria può ritardare l’annullamento. Occorre distinguere modulo caricato, ingresso nel ramo e riuso effettivo.

[Piano e criteri congelati](https://github.com/LoreXaI/Revival-OS/blob/8e5b74e/tools/raid1-opt-02/PLAN.md) · [Codice di costruzione](https://github.com/LoreXaI/Revival-OS/blob/130ec87/tools/raid1-opt-02/build.py) · [Registro delle campagne](https://github.com/LoreXaI/Revival-OS/blob/9b23c442/wiki/docs/testing/laboratorio.md)

## Il collegamento consente payload PCIe di 256 byte?

**Pista chiusa su questa scheda.** Entrambi i membri raggiungono il 7042 attraverso la stessa porta radice. Il limite dichiarato dalla porta è 128 B. Il collegamento negoziato è 2,5 GT/s ×1. Il dato descrive il collegamento, senza misurarne la saturazione.

| Dispositivo | Revisione | DevCap grezzo | MPSS supportato | DevCtl grezzo | MPS impostato | MRRS |
|---|---|---|---:|---|---:|---:|
| Kirkwood 11ab:6282, 00:01.0 | 00 | `0x00008000` | 128 B | `0x2000` | 128 B | 512 B |
| Marvell 11ab:7042, 01:00.0 | 02 | `0x00000081` | 256 B | `0x2000` | 128 B | 512 B |

Nel [rilievo passivo REF](evidence/raid1-opt-02/v1/pcie.json) entrambe le capability iniziano a 0x60. Applicare `128 << codice` ai bit 2–0 di DevCap e ai bit 7–5 di DevCtl. I bit 14–12 di DevCtl specificano separatamente la dimensione massima di una richiesta di lettura. I 256 KiB osservati a livello blocco hanno unità e significato diversi.

In Linux 6.12.119 [pci-mvebu.c](https://github.com/gregkh/linux/blob/v6.12.119/drivers/pci/controller/pci-mvebu.c#L628-L634) legge DevCap e DevCtl dal controller. [probe.c](https://github.com/gregkh/linux/blob/v6.12.119/drivers/pci/probe.c#L1586) ricava MPSS e [pcie_set_mps](https://github.com/gregkh/linux/blob/v6.12.119/drivers/pci/pci.c#L6089-L6106) rifiuta il superamento del limite del dispositivo. Il [rapporto Debian 855017](https://bugs.debian.org/855017) riporta gli stessi payload su un TS-419P II con porta rev. 01. Il riscontro locale sulla rev. 00 decide la chiusura. Nessuna scrittura PCIe e nessuna prova a 256 B prevista. Riaprire soltanto con evidenza di un percorso integralmente capace di 256 B.

[Provenienza e riproduzione](evidence/raid1-opt-02/v1/manifest.json) · [Impronte](evidence/raid1-opt-02/v1/SHA256SUMS.txt) · [Indice dei collaudi](index.md)

## Quali controlli hanno superato le sette composizioni?

Le [54 esecuzioni ARM926](evidence/raid1-opt-02/v2/report.json) comprendono 7 avvii funzionali, 12 configurazioni, 8 guasti transitori, 4 scritture dirette sincrone, 4 buffered con fsync, 4 prove SMB e NFS, 1 controllo della scorta e 14 confronti nei due ordini. Qui R cambia il kernel del guest. Sul NAS cambia il modulo MD. La compatibilità funzionale del guest va affiancata alla verifica della coppia H3 realmente caricata.

* Discordanze su 512 settori e coda da 8, riparazione, interruzione, ripresa e recupero hanno conservato gli esiti attesi. Nei guasti iniettati su ciascun membro i successivi check sono risultati puliti.
* Il modello host ha esercitato 4.482 guasti di allocazione. Nel guest a crescita parziale il pool ha prestato 996 volte dalla scorta e usato 27 volte la via ordinaria. Il conteggio è tornato a zero a fine ciclo. La prova non garantisce una latenza massima di recupero memoria sul Kirkwood.
* A velocità libera U aggiunta a LDMIA-R ha ridotto il costo da 22 a 16 e da 20 a 17 tick. Il p95 del lettore è migliorato del 14,2% e 13,7%, con massimi rispettivamente +1,6% e −10,8%. A velocità effettive appaiate entro il 3%, prossime a 19 MiB/s con limite nominale 16, i tick sono passati da 20 a 14 e da 17 a 19. Il vantaggio CPU sotto limite non si ripete in entrambi gli ordini.

[Campioni sintetici](evidence/raid1-opt-02/v2/samples.json) · [Impronte del guest](evidence/raid1-opt-02/v2/guest.sha256.txt) · [Riproduzione e limiti](https://github.com/LoreXaI/Revival-OS/blob/1811b76/tools/raid1-opt-02/guest/README.md)

Il [collaudo del programma di aggiornamento](evidence/raid1-opt-02/v2/usb-check.json) ha verificato separatamente i quattro passaggi LDMIA → LDMIA-R → LDMIA-R-U → LDMIA-U → C4. Ogni prova ARM926 ha ripristinato il proprio punto di partenza. Otto scritture rilette, p2 e GPT invariati, quattro firme errate e otto casi con p2 montata respinti. La verifica operativa della personalità caricata rimane specifica di ciascun avvio fisico.

## Quanto si ripete il riferimento sul NAS?

Il [check isolato REF](evidence/raid1-opt-02/v2/ref-solo-01.json) è ammesso. In 48,29 s ha coperto 1.679,06 MiB a **34,77 MiB/s** e **28,77 ms CPU/MiB**. CPU occupata al 100%, iowait nullo. Rispetto a PHY-01 la velocità scende del 3,35% circa e il costo sale del 3,51%. Due osservazioni non stimano tutta la variabilità. Mancano i tick distinti dei worker MD.

| Membro | Letture | Fusioni | Settori da 512 B | KiB/lettura | Tempo pesato in ms | Profondità media |
|---|---:|---:|---:|---:|---:|---:|
| 0 | 13.289 | 13.575 | 3.438.592 | 129,38 | 29.545 | 0,612 |
| 1 | 13.283 | 13.581 | 3.438.592 | 129,44 | 31.206 | 0,646 |

I 26.560 IRQ storage condivisi corrispondono a 550,01/s e 15,82/MiB. Il check è stato interrotto intenzionalmente dopo la finestra, con rilascio confermato e due riscontri in quiete.

## Quanto tempo richiede il censimento?

**REF mixed-01 resta esclusa dalla qualifica.** Il [recupero retrospettivo](evidence/raid1-opt-02/v2/retro.json) conserva separatamente i riscontri verificabili. Nell’archivio privato sono sigillati 19 file del custode e 40 del client più i due manifesti. I 51.380.224 byte del file ricevuto, identificati anche dal descrittore originale, sono stati copiati e riletti. SHA-256 uguale al riferimento. I 49 READ QD1 da 1 MiB e il record finale sono completi. Primo MiB ricevuto a 154,22 ms, prima consegna a 154,63 ms. Durata 8,007 s, 6,119 MiB/s. Fra le 48 consegne successive la mediana è 150,71 ms, il p95 278,24 ms e il massimo 311,05 ms alla READ 46. Sette intervalli superano 200 ms. Nessun p99 stimato.

1. Il censimento iniziale dura 5,451 s. Segue il controllo MD di 4,743 s. Ogni censimento lancia una nuova connessione SSH, con multiplexing disabilitato. La chiamata serializza anche verifiche di processi, share, cifratura, descrittori e socket.
2. Il primo errore arriva **8,026117 s dopo END**. Il limite operativo del censimento è il minimo fra 8 s e il tempo residuo. La scadenza comprende apertura SSH, comando, risposta e chiusura. Il controllo si interrompe durante lo scambio, prima di interpretare la risposta. Restano 10,253 s nel budget applicativo. Il secondo estremo di processo e TCP manca. Non si può confermare la continuità del worker e del socket né calcolare le ritrasmissioni. È una perdita di prova delle condizioni sperimentali. L’integrità dei byte è verificata indipendentemente.
3. Durante la finestra del timeout rispondono ancora otto richieste IRQ e due di salute sui canali già aperti. Il diverso ciclo di vita dei canali impedisce di attribuire il ritardo al solo scheduler o al trasporto. Il controllo esterno successivo si interrompe separatamente per sostituzione della prova di protezione, codice 74. Il rientro di emergenza ha rimosso le risorse. Una replica richiede regressioni sulla scadenza e sulla lettura coerente senza deroghe alle condizioni di protezione.
4. I campioni che delimitano il GET circoscrivono fra 2.312 e 2.747 gli IRQ Ethernet globali. I due dischi non registrano flush nella finestra esterna di circa 97,15 s che include il GET. Nel tratto successivo fino alla prima quiete aumentano entrambi di 4 flush e 4 settori scritti ciascuno, con volume logico invariato. Il tratto include anche l’annullamento. Nessun nesso causale dimostrato e nessuna velocità MD sincrona al solo GET ricostruibile.

Il [dettaglio delle operazioni seriali](https://github.com/LoreXaI/Revival-OS/blob/880c486/tools/raid1-opt-02/CENSUS.md) ricostruisce almeno 76 invocazioni di utility sul percorso completo. Il numero dipende dalla posizione dei descrittori e dai processi osservati. Le sostituzioni di comando possono sovrapporsi alle esecuzioni esterne. Per questo il numero di fork effettivi resta indeterminato.

Nei [precedenti verificati](evidence/raid1-opt-02/v2/precedents.json), mixed96-04 ha un censimento iniziale di 5,231 s e una verifica MD successiva di 4,854 s. In mixed96-05, i 10,708 s fra END e fine trasporto includono 5,893 s di censimento e 4,720 s di verifica MD. Nella parentesi TCP più ampia il PC passa da 3 a 13 ritrasmissioni, il NAS resta a zero. Il massimo dei 37 censimenti completati in 20 finestre ETH-06 esaminate è 3,564 s. Il riferimento a 3,401 s resta da ricondurre al tipo di telemetria originale.

[Manifesto del lotto](evidence/raid1-opt-02/v2/manifest.json) · [Impronte](evidence/raid1-opt-02/v2/SHA256SUMS.txt) · [Riduttori e comandi di verifica](https://github.com/LoreXaI/Revival-OS/blob/d5f0506/tools/raid1-opt-02/README.md)

## LDMIA conferma il vantaggio sul confronto originale?

Sì, nel [check libero della replica](evidence/raid1-opt-02/v3/ldmia-solo-01.json). Dopo il riavvio il primo controllo dei servizi è terminato con errore. Sullo stesso boot il controllo successivo ha confermato installazione, entrambe le note dei moduli, protezioni e ripristino di ReadyMedia ad avvio manuale. Il check ha coperto 3.561,5 MiB in 50,15 s con **71,02 MiB/s** e **14,08 ms CPU/MiB**. Rispetto alla replica REF la capacità cresce del 104,2% e il costo globale per MiB scende del 51,1%. Il core resta occupato al 99,94%. Mancano i tempi separati dei worker.

I due membri riportano 13.391 e 13.386 letture, 43.620 e 43.617 fusioni. Le medie di **272,45 e 272,52 KiB** superano quattro unità da 64 KiB. La profondità pesata è 2,47 e 2,49. I 26.559 IRQ storage condivisi corrispondono a 529,59/s e 7,46/MiB. Il numero totale di IRQ quasi uguale a REF accompagna una dose logica più che doppia. La sovrapposizione delle due regioni di progresso è di appena 154,06 MiB, senza intervalli di campionamento interi comuni. L'effetto specifico delle fusioni rimane indeterminato.

La velocità è inferiore del 9,0% alla LDMIA di OPT-01. In questa replica gli otto intervalli vanno da 56,87 a 82,41 MiB/s. Nei due più lenti si registrano rispettivamente 116 e 103 tick utente. Il contatore globale non identifica i processi responsabili. Il vantaggio incrementale su C4 richiede il confronto in ordine inverso.

## L’attesa amministrativa compare anche prima del GET?

**Sì. LDMIA mixed-02 è esclusa prima del GET.** Il [censimento cronometrato](evidence/raid1-opt-02/v3/ldmia-mixed-02.rpc.json) si è concluso correttamente in 7,940 s su 8. Il processo locale parte in 0,292 ms. Dalla chiusura dell’ingresso locale a EDGE trascorrono 7,340 s, poi 258 ms fino a MAP1, 261 ms fino a MAP2 e 78 ms fino a complete. La chiusura dello standard output segue in meno di 1 ms. Il successivo controllo MD con client connesso scade dopo circa altri 7 s. Nessuna osservazione POST del censimento o di throughput. Custodia rilasciata e due riscontri in quiete.

Durante il PRE si completano otto richieste IRQ e due di salute. Con l’ipotesi di scarto costante dei clock, l’intersezione dei loro vincoli temporali ha ampiezza 12,85 ms. Rispetto all’inizio di PRE, i timbri di avanzamento MD vicini a −0,99, +5,64 e +12,90 s delimitano intervalli da 46,72 e 40,32 MiB/s, preceduti da 56,61 MiB/s. Il check prosegue e rallenta nelle finestre sovrapposte. Il trasferimento dei dati SMB non è necessario perché si osservino attese amministrative lunghe.

I controlli MD esterni riusciti prima e dopo richiedono 5,460 e 5,109 s. Fra le due letture di uptime del rispettivo campione passano solo 100 e 50 ms. Il primo intervallo comprende circa 3,36–3,38 s prima della prima lettura e 1,98–2,00 s dopo la seconda. Restano da separare avvio SSH, verifiche remote esterne al campione e ritorno. Il limite POST è ora 10 s con 15 s di riserva, ma qui non è stato esercitato. Le nuove letture di uptime sfruttano l’awk già attivo, senza nuovi processi o collegamenti.

[Manifesto della replica](evidence/raid1-opt-02/v3/manifest.json) · [Impronte](evidence/raid1-opt-02/v3/SHA256SUMS.txt) · [Metodo di allineamento e riduttore](https://github.com/LoreXaI/Revival-OS/blob/04bd465/tools/raid1-opt-02/README.md)

## Quanto pesa la regione attraversata?

Il [confronto per intervalli interi](evidence/raid1-opt-02/v4/comparisons.json) riusa le misure di [LDMIA](evidence/raid1-opt-02/v4/LDMIA-opt01.json) e [C4](evidence/raid1-opt-02/v4/C4-opt01.json) di OPT-01 oltre alle due repliche. Nella regione di 3.459,125 MiB comune alle due LDMIA la replica raggiunge 69,58 MiB/s contro 77,14. Su 3.418,25 MiB comuni fra LDMIA della replica e C4 storica, i rispettivi intervalli interni danno 69,58 e 73,00 MiB/s. Nella prima campagna il confronto interno dava 76,87 e 70,24. Cambiano anche la durata e i bordi inclusi. Non ci sono due bordi esattamente coincidenti. Limitare la regione conserva la dispersione fra avvii. Il solo risultato migliore del primo turno non basta per preferire l’assembly.

## Perché il rilascio del limite richiede il controllo del checkpoint?

L'[esperimento sintetico riproducibile](evidence/raid1-opt-02/v4/cap.zip) verifica in ARM926 i limiti 16.384 e 32.768 KiB/s con superblocco sysfs in sola lettura e due configurazioni dei flag del mount. Dopo l’interruzione di un check richiesto, Linux conserva l’avanzamento in `sync_min`. In 4/4 controlli che hanno scritto direttamente `idle` il limite è rimasto locale e il ripristino automatico è stato giustamente rifiutato. Un azzeramento indiscriminato potrebbe sovrascrivere un checkpoint altrui.

Con l’osservatore nativo della 96, `restore_minimum` verifica il proprio checkpoint e il descrittore dell’array prima di riportarlo a zero. In 4/4 prove il successivo rilascio ha ripristinato `200000 (system)`, identità del mount e flag. Altre 8/8 prove sintetiche hanno recuperato l’interruzione forzata dello scrittore prima o dopo la scrittura. Il protocollo di custodia della fixture e quello del NAS vanno distinti. La prova completa sul dispositivo richiede anche il rientro indipendente a perdita del controller. Nessun dato di queste prove virtuali entra nel confronto dei tempi fisici.

Estrarre i sei file nella stessa directory ed eseguire `python3 -B cap-replay.py.txt`. Il [manifesto](evidence/raid1-opt-02/v4/manifest.json) e le [impronte](evidence/raid1-opt-02/v4/SHA256SUMS.txt) collegano le due verifiche ai [comandi di riproduzione](https://github.com/LoreXaI/Revival-OS/blob/45c6e2e/tools/raid1-opt-02/README.md).

## Una lettura diretta implica assenza di scritture sui membri?

Il [pilota sintetico QD1](evidence/raid1-opt-02/v4/qd1.zip) legge otto volte il primo blocco di 4 KiB via descrittore in sola lettura. In entrambi i guest il volume registra 64 settori letti. Due identità disco errate sono respinte. Il primo guest registra anche un settore scritto e un flush in più per membro, di origine non determinata. Nel controllo in quiete non ci sono scritture, discard o flush. Il solo modo di apertura del descrittore non qualifica l'intera finestra. Estrarre e verificare con `python3 -B qd1-replay.py.txt`.

## Che cosa cambia quando si riutilizzano le pagine?

Nel check isolato, con R già presente, U aumenta la velocità dell’11,65% e riduce i ms CPU/MiB del 13,31%. Aumentano le richieste completate e gli IRQ per MiB. Il risparmio osservato convive quindi con una minore aggregazione. Una sola finestra ammessa per avvio lascia aperta la ripetibilità.

| Composizione | MiB/s | ms CPU/MiB | KiB/lettura | Letture + fusioni/MiB sui due membri | IRQ storage/MiB |
|---|---:|---:|---:|---:|---:|
| REF | 34,77 | 28,77 | 129,41 | 31,999 | 15,82 |
| LDMIA | 71,02 | 14,08 | 272,48 | 32,013 | 7,46 |
| [LDMIA-R](evidence/raid1-opt-02/v5/r-solo-02.json) | 71,18 | 14,05 | 282,03 | 32,020 | 7,20 |
| [LDMIA-R-U](evidence/raid1-opt-02/v5/ru-solo-03.json) | 79,47 | 12,18 | 202,56 | 31,992 | 10,03 |

Nei [tratti interni alla regione comune](evidence/raid1-opt-02/v5/regions-ru.json) R e R-U restano a 285,29 e 200,63 KiB. Gli estremi campionati differiscono. Su ciascun membro la riduzione è visibile in tutti gli otto intervalli completi R-U rispetto a tutti gli otto di R. Gli intervalli consecutivi condividono il boot e i campioni ai bordi. Sul primo membro la coda media pesata sale da 2,36 a 4,79. Gli IRQ sono condivisi. MemAvailable raggiunge un minimo di 444736 e 442952 KiB. A fine turno la differenza dall'ultimo campione iniziale vale −7328 e −148 KiB rispettivamente. La memoria disponibile globale comprende altri consumatori. Mancano contatori fisici dei prelievi dal pool e della pressione dovuta al riuso.

Il primo tentativo R si ferma prima del check durante la verifica di quiete. Il primo R-U si interrompe durante l'assestamento per la verifica di protezione. Nel secondo R-U la verifica di identità interrompe il check dopo sette campioni. La [riduzione esclusa](evidence/raid1-opt-02/v5/ru-excluded.json) conserva sei intervalli su 36,27 s, 213,98 KiB per lettura e 32,020 ingressi stimati/MiB, tra 31,896 e 32,132 per intervallo. La chiusura è verificata. Il tempo resta escluso dalla comparativa. Non si può ricostruire il singolo predicato fallito dai messaggi aggregati.

### Perché le fusioni possono cambiare a parità di volume?

Il [CSV con i campioni riproducibili](evidence/raid1-opt-02/v5/disk.zip) usa l’ordine dei dispositivi padre e il riduttore `raid1-opt-01/aggregation.py`. I contatori suggeriscono circa 16 ingressi da 64 KiB per membro e per MiB logico. È una verifica contabile. Una fusione viene conteggiata quando avviene, i settori all’avanzamento della richiesta e una lettura al completamento. I residui in settori del prefisso sono −1792 per lato e nella serie completa R-U −2560 per lato. Sono conservati senza correzioni. In Linux 6.12.119 `part_stat_add` riporta anche al padre i contatori della partizione, mentre `part_stat_local_inc/dec` agisce sul singolo oggetto. Perciò tutti gli zeri di `stat[8]` del padre lasciano sconosciuti i lavori pendenti sulla partizione e i BIO ancora nel plug.

* **Cadenza.** In `drivers/md/md.c` il plug copre il ciclo di `md_do_sync`. Una sospensione può svuotarlo in `sched_submit_work`. La soglia quattro della 0009 riguarda il controllo di contesa, distinta dalla profondità RAID1 di 32. In `block/blk-mq.c` la fusione nel plug e quella nello scheduler precedono l'aggiunta di una nuova richiesta. Il controllo dei 128 KiB in `blk_add_rq_to_plug` lascia possibili letture più grandi. Una diversa cadenza di alimentazione è compatibile con i dati. I campioni distano diversi secondi e non misurano i singoli svuotamenti.
* **Segmenti.** In `drivers/md/raid1.c` il BIO pieno usa sedici chiamate a `__bio_add_page` con offset zero su pagine da 4 KiB. In `block/bio.c` ciascuna aggiunge una voce. `bio_may_need_split` in `block/blk.h` porta il BIO multivettore a `bio_split_rw_at` in `block/blk-merge.c`, che conta ciascun vettore di pagina. Senza split, `ll_new_hw_segment` somma quindi 16 segmenti per BIO indipendentemente dalla contiguità fisica. A parità di limiti, il solo cambio di pagine non anticipa questo limite. Il driver `sata_mv` prevede 128 voci SCSI e confine DMA a 64 KiB. I limiti effettivi della coda vanno distinti dai valori di sorgente. In seguito `__blk_bios_map_sg` prova la coalescenza al confine tra BIO. Per quattro BIO interi sono possibili al massimo tre accorpamenti su 64 voci in quel passaggio. Restano aperti gli effetti indiretti sui tempi di mapping, DMA e completamento.

Per separare le due ipotesi servono, a parità di carico, gli istanti di submit e unplug, il motivo di mancata fusione, il conteggio segmenti prima del merge e quello mappato. Queste tracce mancano nelle acquisizioni ordinarie. Nessun cambiamento alle sonde fisiche per questa analisi.

### Lettore diretto e limiti del trasferimento

Nel [guest senza check](evidence/raid1-opt-02/v5/load96.zip) e nel [guest con check R-U](evidence/raid1-opt-02/v5/owned96.zip) passano 128 letture cadenzate e 1024 continue, QD1 da 4 KiB sul primo blocco. Con check, zero scritture, discard e flush durante le letture. Fra termine e primo idle si osservano due scritture, due settori e due flush per membro in ciascun turno. Il core MD è integrato nel guest e modulare sul NAS. La lettura ripetuta dello stesso settore misura una geometria specifica e non rappresenta una copia sequenziale SMB. Il tentativo fisico R-U con lettore continuo si interrompe sul trasporto SSH prima del primo campione applicativo. Fra ultimo controllo iniziale e ultimo idle il volume mantiene 6096 letture e 50300 settori letti. Annullamento e rilascio verificati, nessuna latenza del lettore ricavabile.

[Manifesto](evidence/raid1-opt-02/v5/manifest.json) · [Impronte](evidence/raid1-opt-02/v5/SHA256SUMS.txt) · [Procedura di replay](https://github.com/LoreXaI/Revival-OS/blob/29e69d6/tools/raid1-opt-02/README.md)

## Quali opportunità restano aperte?

Aggiornamento locale del [registro di main](https://github.com/LoreXaI/Revival-OS/blob/9b23c44/wiki/docs/testing/opportunita.md) per il ramo sperimentale.

| Voce | Evidenza | Decisione successiva |
|---|---|---|
| RAID-CMP | LDMIA dimezza il costo per MiB rispetto a REF in due campagne. Il margine su C4 è sensibile al turno. | Confrontare C4 a ordine invertito. A parità entro la dispersione preferire C. |
| RAID-POOL | Le prove di U distinguono crescita completa, parziale e rifiutata. Restano il costo della memoria e il recupero sotto pressione. | Confrontare a parità di R, verificare restituzione e costo dei servizi. |
| R | La cessione condizionata cambia il core MD. Una sorgente RAM non assicura richieste ordinarie sul volume. | Separare la continuità SMB dall’effetto sul lettore diretto. Verificare anche la progressione dello scrittore. |
| Osservazione amministrativa | La connessione SSH nuova e le scansioni seriali possono superare il budget prima del GET. | Distinguere fasi di avvio e comando, verificare eventuale riuso del canale preservando identità e veti. |
