# Quale lavoro possiamo evitare sulla 1.91?

**1 gennaio 2027 · [Decisioni RC2](laboratorio.md#rc2).** Priorità a RAID1-READ-03. DIAG-V3 è differita. SMART e OPT-04 Policy sono inclusi nella candidata. Le valutazioni seguenti restano il riferimento storico.

**Candidata 1.91 · TS-419P+ · 30 dicembre 2026.** [LDMIA-U](laboratorio.md#raid1-191), [CTR e MC-14](laboratorio.md#opt-01) sono integrati. Il limite SMB READ resta **8 MiB** e il precaricamento rTorrent resta spento. Dopo [SCHED-00](laboratorio.md#sched-00) si conserva il regolatore attuale. La continuità dei servizi richiede ancora un confronto simultaneo valido. La [stabile 1.90](v1.90.md) è invariata.

Il [censimento ARMv5](costi-armv5.md) collega le istruzioni della 96 alle modifiche integrate e alle prove che ne isolano il costo. Il [registro delle campagne](laboratorio.md) documenta i risultati. Qui si sceglie la prossima prova secondo il [Metodo 1.1](metodo-laboratorio.md#dallevidenza-allintervento-minimo). Le quattro viste distinguono [modifiche formulabili](#formulabili), [confronti differiti](#pronte), [misure mancanti](#misure) e [decisioni già prese](#decisioni). I codici riportano allo stesso intervento nella [mappa delle 66 verifiche PHY-01 e delle 23 ipotesi DEP e DOM](evidence/opportunita/v1/incrocio.tsv).

Per lo stato successivo a queste prove vedere [H3 installata](laboratorio.md#h3-191). N256, supervisore C e LCD a eventi sono integrati. RAID1-READ conferma MD128 come riferimento.

**Come leggere le tabelle.** Le impronte p1 distinguono tre composizioni con la stessa versione visibile. La [96][p4] dei [due turni PHY-01][phy] usa `b4a5403a` e configurazione H3 `e6f1dd08`. Il confronto SMB è avvenuto su `2e6dee83` con LDMIA-U e librerie isolate. L’[installazione OPT-01][opt] ha portato la p1 a `f831bdda`. I tempi guest ARM926, le sensibilità del simulatore e i valori fisici del Feroceon hanno ambiti distinti. [DIAG][diag] resta qualificata offline sul riferimento precedente. Prima di usarla per la nuova 1.91 verificare che serva davvero una sonda e che coincidano moduli, funzioni e punti osservati.

## In quale ordine investire le prossime prove? {#ordine}

La graduatoria ordina le **decisioni ancora aperte** per impatto osservato, costo della prova più breve e rischio. I numeri esprimono priorità di ricerca. La prima riga indica il dato mancante per la manutenzione. Le altre indicano quando riprendere una pista. Le voci già decise restano reperibili per codice nella [sezione D](#decisioni) e negli [archivi](consolidamento-02.md#archivi).

| Priorità | Opportunità e stato | Beneficio da verificare | Costo, dipendenze e criterio di arresto |
| ---: | --- | --- | --- |
| 1 | [MD02 · SCHED-00](#regolatore) · decisione parziale | Restituire capacità alle applicazioni durante il check, mantenendo progresso e sicurezza del RAID. | Alto. Confrontare prima il nativo sotto carico e a velocità effettiva comparabile. Se i servizi reggono, conservare il nativo. |
| 2 | [APP01](#pronte) e [S1-PIPE](costi-armv5.md#s1-pipe) · differite | Ridurre le pause SMB. A 1 MiB il massimo cala ma anche la banda. A profondità maggiore l’effetto dell’anticipo resta ipotetico. | Medio. Separare taglia, crediti e profondità. Riaprire con pause ripetute e misure dei due estremi. Per le ritrasmissioni attendere ASYM-01. |
| 3 | [NFSv3 a 256 KiB](laboratorio.md#opt-02-phy) · integrata nella candidata | Quattro READ per MiB invece di sedici. Più banda da RAM nei due ordini. | Misurare la trasferibilità a disco e in concorrenza. I 512 KiB sono differiti per il maggiore tempo al primo MiB. |
| 4 | [DOM-01/02](#pronte) · sperimentali promettenti | In guest quasi dimezzate le letture per certe scansioni. | Alto sul NAS. Servono un file sintetico isolato e una seconda utenza. Misurare spreco e code prima di MC-13 o AICH-FD. |
| 5 | [FM-UID, UI-LEN](#formulabili) e [VFS-BUF](costi-armv5.md#vfs-buf) · proposte locali | Evitare chiamate, scansioni di stringhe o suddivisioni di copie. | Basso in fixture ARM. Prima contare le occorrenze nel profilo interessato. Richiedere stessi byte, permessi e gestione degli errori. |

**Stato delle alternative.** Una prova *qualificata e disponibile* si può riusare entro le sue condizioni. *Integrata* identifica la scelta nella candidata. Una proposta *superata* ha un successore già adottato. *Esclusa* indica un criterio mancato nel profilo provato. Una pista *differita* richiede prima il dato o il contesto indicato.

## A · Quali modifiche sono già formulabili? {#formulabili}

### RAID-CMP · che cosa deve decidere RAID1? {#pagine}

In [`process_checks()`][raid] interessa sapere se le copie differiscono. Nel check isolato di PHY-01 si misurano **35,976 MiB/s per 47,87 s**, core occupato al 100%, iowait nullo e profondità media sotto uno per membro. I 27,79 ms CPU/MiB comprendono il sistema intero. Il [precedente del 2018](https://lkml.rescloud.iu.edu/1810.1/02253.html) riporta una quota profilata attorno al 50% scesa al 4–10% su [x86-64](https://lkml.rescloud.iu.edu/1810.1/02893.html). La [discussione sulla generalità](https://lkml.rescloud.iu.edu/1810.1/02683.html) e la [modifica Linux del 2021](https://github.com/torvalds/linux/commit/291d47ccad191322524d77e0769dadcc8a811630) suggeriscono di verificare la configurazione prima di trasferire la stima.

Su ARMv5TE manca `HAVE_EFFICIENT_UNALIGNED_ACCESS`. Il [percorso generico](https://github.com/gregkh/linux/blob/v6.12.119/lib/string.c#L654-L687) esegue due `LDRB` per byte uguale. La 96 originale e la DIAG storica hanno lo stesso `raid1.ko`, SHA-256 `017fd7f2…`. [S5 e S7][diag] osservano completamenti, risvegli e intervalli sul core. Dentro uno stesso intervallo possono cadere più confronti, allocazioni e altri lavori. Nessuno dei due gruppi delimita la funzione.

**Controprova del compilatore.** Con il comando Kbuild della 96 l’oggetto originale ricostruito è identico byte per byte. Su copie isolate del sorgente abbiamo cambiato soltanto il predicato di disuguaglianza. Gli offset seguenti sono relativi a `.text` nell’oggetto ARM, prima del collegamento.

| Variante | Chiamate `R_ARM_CALL` | Decisione |
| --- | --- | --- |
| Originale | `+57e8 memcmp` | Nessuna chiamata a `bcmp`. |
| [`bitmap_equal`](https://github.com/gregkh/linux/blob/v6.12.119/include/linux/bitmap.h#L376-L384) | `+5818 memcmp` | Con 32.768 bit costanti il wrapper torna al confronto generico. Scartare questa formulazione sulla 96. |
| [`__bitmap_equal`](https://github.com/gregkh/linux/blob/v6.12.119/lib/bitmap.c#L37-L51) | `+57f8 __bitmap_equal` e `+5810 memcmp` | La prima strada usa parole da 32 bit. Rimane il ripiego. |

**Ipotesi iniziale sulla 96.** Nel ramo già riservato a `MD_RECOVERY_REQUESTED`, dopo una lettura riuscita e solo con `MD_RECOVERY_CHECK` e `page_len[j] == PAGE_SIZE`, usare `!__bitmap_equal(p, q, PAGE_SIZE * 8)` sui due indirizzi di pagina allineati. La negazione mantiene il significato di «diversi». In ogni altro caso conservare `memcmp(p, q, page_len[j])`. Il solo bit REQUESTED include anche repair. Lasciare intatti ordine delle pagine, uscita alla prima differenza, contatore, selezione della copia, errori, recupero e riscritture previste da Linux. Nella variante C a quattro parole, confrontare quattro parole senza segno per giro con uscita al primo gruppo diverso, conservando lo stesso ripiego e contratto di aliasing. Le copie di prova non sono moduli installati.

**Limite e prova.** Nella fixture di C una pagina identica richiede 32.778 posizioni di istruzione ARM nel riferimento, 7.194 nella primitiva, 5.393 nel ciclo C a quattro parole e 2.314 in LDMIA. Sono conteggi statici lungo il percorso, inclusi predicati, senza conversione in cicli. I 690 casi di decisione sintetici precedono la prova dell’intero sottosistema.

**MEM-04C · riscontro fisico in RAM.** B ha eseguito una sola volta il [test di C][ram] sul Feroceon della 96. Le due routine di riferimento coincidono con i corpi macchina di vmlinux. Sono validi i 4.611 controlli per metodo (4.099 prima e 512 dopo) e tutti i 160 campioni da 4 MiB logici, senza fault, mantenendo i 115 cambi involontari. Dischi in standby, nessun check. L’[estratto degli 80 campioni primari](evidence/opportunita/v1/ram1.txt) conserva gli ordini originali. Il [riscontro completo][ram] comprende anche i due estremi di residenza.

| Metodo | CPU processo in ms/MiB, 16 pagine per lato | Conseguenza |
| --- | ---: | --- |
| Riferimento a byte | 11,537–11,589 | Confrontare sempre la stessa disposizione. |
| `__bitmap_equal` | 3,131–3,165 | Controllo kernel più semplice. |
| C a una parola | 2,500–2,512 | Controllo del costo del ciclo. |
| C a quattro parole | 2,130–2,182 | Alternativa portabile qualificata nel check storico a 70,24 MiB/s e 14,21 ms CPU/MiB. Regione diversa, senza replica nella seconda serie. |
| ARM LDMIA | 1,635–1,639 | Migliore risultato locale. Confronto adottato nella 0010 dopo le verifiche di sistema. |

Intervalli fra le mediane di quattro passaggi per distanza virtuale di 16, 17, 256 e 257 pagine. La mediana dei rapporti appaiati per distanza è 0,270–0,274 per bitmap rispetto al riferimento, 0,518–0,523 per LDMIA rispetto a bitmap. C a quattro parole e ARM superano entrambi il criterio preliminare del 10% rispetto a bitmap senza inversioni sulle due coppie. Con 256 pagine per lato bitmap richiede 5,94–6,44 ms/MiB. La distanza di un MiB e quella maggiorata di una pagina non riproducono il grande salto TCG. Evitare di scegliere una colorazione della cache su quella base.

Il margine locale di circa 8,4 ms/MiB per bitmap varrebbe circa 30 punti di core a 35,976 MiB/s **solo se** costo, residenza e numero di confronti coincidessero col microbenchmark. Per ottenere punti percentuali usare la differenza in ms/MiB × MiB/s ÷ 10. Questa sensibilità non stima la quota CPU osservata nel check. I margini delle alternative non si sommano.

**Decisione.** [RAID1-OPT-02](https://github.com/LoreXaI/Revival-OS/blob/11f62d77d875f4bd9d5f309120771cd2bef9480f/wiki/docs/testing/raid1-opt-02.md) conserva i controlli funzionali e le misure di capacità. Il confronto LDMIA sulle pagine intere allineate vale solo per check. Il percorso generico resta per repair e lunghezze parziali. I costi globali comprendono anche le variazioni di aggregazione delle letture. Il controllo isolato non attribuisce una quota esatta alla sola primitiva.

**Trasferibilità.** [RAID10](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid10.c#L2421) offre un altro confronto di uguaglianza. Il [comando di build][build] lo richiede come modulo anche se la configurazione di base lo omette. Il modulo presente nella p1 contiene `+880c memcmp`. Rinviare fino a una misura RAID10 dedicata. KSM usa anche l’ordinamento delle pagine. ZRAM verifica uniformità, XOR calcola parità e la routine Feroceon copia pagine. Riutilizzabili le idee di caricamento, senza sostituire globalmente `memcmp` né introdurre hash come prova di uguaglianza.

### RAID-POOL · quante pagine vengono preparate? {#pool}

**Dimensionamento sulla 96.** In [`setup_conf`][raidpool] due membri danno quattro slot inclusi i sostituti. Per check richiesto [`r1buf_pool_alloc`](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid1.c#L145-L203) prepara quattro BIO e 16 pagine per ciascuno. Con pagine da 4 KiB sono 256 KiB di capacità per elemento e 8 MiB iniziali nei 32 elementi. Questo conteggio non misura traffico verso i dischi.

[`mempool_alloc`](https://github.com/gregkh/linux/blob/v6.12.119/mm/mempool.c#L404-L445) prova prima un’allocazione fresca. Se la scorta è piena il rilascio libera l’elemento. A regime, con unità complete da 64 KiB e tentativi freschi sempre riusciti, sono possibili **16 × 4 × 16 = 1.024 allocazioni di pagina per MiB** logico più i rilasci. La presenza delle chiamate nell’ELF è verificata. Frequenza reale e costo rimangono ignoti.

**Decisione.** Il [guest](https://github.com/LoreXaI/Revival-OS/blob/877b5ef9f40f741ed0ed07fb0ba9ff4078f9bb2d/wiki/docs/testing/r-ml-01.md) ha confermato il costo delle nuove allocazioni. La [0011](https://github.com/LoreXaI/Revival-OS/blob/a8ee03e11eb2261b8072eaa66cfa91dcbaca3073/wiki/docs/testing/raid1-191.md) conserva la riserva originale e usa solo l'eccedenza, fino a circa 8 MiB di pagine in più per array idoneo. In assenza di eccedenza vale il percorso ordinario. La frequenza esatta dei riusi sul NAS e i tempi sotto forte pressione restano aperti. Nella [replica sul NAS][raid2] il riuso porta il check da 71,02 a 76,58 MiB/s e riduce il costo globale da 14,08 a 12,85 ms CPU/MiB. Con la cessione R attiva si passa da 71,18 a 79,47 MiB/s e da 14,05 a 12,18 ms CPU/MiB. Regioni e finestre differenti limitano l’attribuzione causale. Il riuso ordinario di oggetti e BIO ha una [decisione separata](#decisioni).

### Dove si ripete lavoro nelle applicazioni?

Modifiche locali a pacchetto o p1. Il comportamento iniziale resta il confronto e il ripiego. La [distinta degli ELF](evidence/opportunita/v1/riscontri.json) collega le osservazioni alla p1. La presenza di codice non stabilisce la frequenza d’uso.

| ID e percorso | Evidenza e intervento minimo | Prova, limite e decisione |
| --- | --- | --- |
| MC-14 · [rTorrent][rt] · integrata | Nella libtorrent 0.13.8 della 96 il salto a `0x6fad8` evitava di ripetere `LDRB`. La [correzione][mc14] legge a intervalli di 4 KiB dall’offset corrente, controlla il residuo prima di avanzare e conserva l’ultimo byte. | [Verificati][opt] 13 casi di disposizione in emulazione. Su 1 MiB si passa da 2 a 256 pagine allineate o 257 disallineate. Tipo 0 invariato. Un’eventuale attivazione richiederebbe misure su peer, fault, CPU, abbandono e recheck. |
| MC-13 · [ReadyMedia][media] | `upnphttp.c`, dopo continuità video accertata applicare SEQUENTIAL al file aperto per quella risposta. Preservare `sendfile`, pipe e ripiego read/write. Su host, dopo 1 MiB, 320 pagine residenti contro 288. | Dopo DOM-01 provare ARM e dischi, Range contigui e disgiunti, HEAD, seek, client lento e interruzione. Escludere per spreco di settori, p95 o tempo totale peggiori. La residenza da sola non è un beneficio. |
| AICH-FD · [aMule][aich] | `CHashingTask::Entry` percorre un file in ordine. Un suggerimento per apertura solo nelle ricostruzioni AICH separate di file noti evita di predire le scelte dei peer. | Verificare frequenza e stabilità del descrittore. Bilanciare `fd()/Unlock()` anche in errore. Confrontare hash, arresto, carico e ritardo del prossimo compito urgente. Archiviare se raro. |
| FM-UID · [Esplora file][files] | `revival_files_list → append_entry → can_change` chiama `geteuid` per voce scrivibile. Leggerlo una volta dopo il confinamento solo per directory sticky. Su 64 voci idonee fino a 63 o 64 chiamate evitabili. | In ARM confrontare permessi per proprietario ed estraneo, link, revoca e risposta identica. Conservare lock, fd, stat e controlli per voce. Non memorizzare decisioni fra richieste. Bassa priorità finché il tempo per pagina non cambia. |
| UI-LEN · [dashboard][ui] | `cache_read` conosce già la lunghezza validata. Restituirla a `snapshot` evita `strlen`, fino a 60 KiB riletti per risposta, 62 nella manutenzione. | Confrontare corpo e CPU in ARM, inclusi file tronchi, NUL, sostituzioni e dati obsoleti. Conservare tutti i controlli e il ritmo dell’osservatore. Scartare se il risparmio è trascurabile. |
| S1-BUF · [Samba][tx] | In `tx_read` misurare prima il costo di 49 coppie malloc/free da 122.912 B con READ 1 MiB. Se rilevante provare un’area privata sotto mutex. | Nessun risparmio sull’azzeramento. Verificare fork, annullamento, memoria residente e concorrenza. Escludere se l’allocatore riusa già o se resta stato sensibile. |

### Quali altre opportunità emergono dagli ELF?

| ID e classe | Lavoro evitabile e stato | Destinazione |
| --- | --- | --- |
| [S1-CTR](costi-armv5.md#s1-ctr) · integrata | Il ciclo riusa il prefisso preparato una volta per lotto. Nel GET cifrato da RAM, CPU worker/MiB −5,68% e −9,89%. | Conservare Direct120 e READ da 8 MiB. [IOV120](#raccolta) interviene su una copia distinta. |
| [VFS-BUF](costi-armv5.md#vfs-buf) · applicazione | Evitare fino a 256 suddivisioni aggiuntive per MiB con destinazione opportunamente allineata. | C controlla offset e CPU prima di intervenire sul lettore. |
| [VFS-NAME](costi-armv5.md#vfs-name) · kernel | Ricerca dello slash a parole. Frequenza per voce, beneficio ignoto. | Rinviare fino a un costo significativo nelle enumerazioni. |
| [R6-PQ](costi-armv5.md#r6-pq) · kernel | Confronti completi e doppio calcolo di P. Selezione del generatore da verificare separatamente. | Solo su RAID6 sintetico. Nessuna proiezione sul RAID1 del NAS. |
| [RT-SCGI](costi-armv5.md#rt-scgi) · applicazione | Evitare una copia del corpo per risposta XML. | A misura prima i volumi del piano di controllo. |
| [MEDIA-IDX](costi-armv5.md#media-idx) · pacchetto | Un aggiornamento di indice in meno nell’inserimento sintetico. | Controllo host favorevole. C verifica schema, query e scritture sul motore ARM. |
| [TX-HDR](costi-armv5.md#tx-hdr) · driver | Riutilizzare due valori invarianti per segmento TSO. | Bassa priorità finché non è isolato il costo residuo. |

## B · Quali confronti restano differiti? {#pronte}

Questi confronti hanno un riferimento, una variante e una misura discriminante. Restano separati dalla verifica del comportamento ordinario sotto manutenzione.

### APP01 · quale continuità compra il limite SMB?

**Decisione per la 1.91.** Nei due confronti PHY-01, la banda a 1 MiB vale il 97,19% e l’85,05% del riferimento da 8 MiB. Solo il primo supera il 95% richiesto. Con CTR nel [guest ARM926][optc] si perdono il 12,62% e il 9,95% di banda a fronte di massimi inferiori. Nel guest la profondità passa da 2 a 16. I sei GET sul NAS di [OPT-01][opt] mantengono lo stesso limite da 8 MiB e confrontano le librerie. APP01 rimane differita a una questione di continuità in SCHED-01.

**Configurazione nativa.** [Primo turno e inverso][phy], Direct120, CCM, 49 MiB da RAM, una READ in volo. Nel primo turno i massimi sono 629,68 ms a 8 MiB e 106,93 e 96,89 ms a 1 MiB. Quarta finestra esclusa per PENDING durante il campione. Nel secondo, ordine 1/8/8/1, i massimi sono 101,56 / 659,28 / 678,71 / 299,08 ms. Il miglioramento è **84,60% e 55,93%**, il costo di banda **2,81% e 14,95%**. Nella prima coppia zero ritrasmissioni NAS, nella seconda 155 e 260. Fallisce la previsione congiunta di almeno 95% della banda in entrambe. Il [modello transfer96][transfer] sovrastima il rapporto di banda di 1,65 e 13,79 punti.

Nella [r3][perf] sotto check e NFS libero si osservavano anche 0,86 MiB/s SMB. Il limite da 256 KiB aveva ridotto le pause con NFS controllato e dato timeout con NFS libero. Mantenere questo controesempio nel confronto.

**Se si riapre il confronto**, riusare [configurazione e prove GET/PUT ARM][f6]. Cambiare soltanto `smb2 max read` da 8 a 1 MiB e ripristinarlo, verificando limite negoziato, dimensioni effettive, profondità e crediti. Confrontare in ordine bilanciato con client ordinari, RAM e disco, riproduzione, scritture, NFS libero e concorrente lento. Contare prima consegna, intervalli successivi, tempo per 8 MiB utili, CPU, throughput, drenaggio e integrità. Richiedere continuità ripetibile e almeno il 95% del riferimento nelle coppie comparabili, senza danni al concorrente. Tenere separate copia Windows da 4 GB e Linux da 4.097 MiB. Un veto SD1 esclude la finestra dalla qualifica. Conservare separatamente integrità, tempi verificabili, completezza della telemetria e ripristino. PENDING durante lettura e DIAG_FUTURE nel rinnovo lungo richiedono diagnosi distinte.

### DOM-01 e DOM-02 · quanto conviene leggere in anticipo?

- **DOM-01, configurazione per descrittore.** [MEM-04][mem] e [riesame delle fasi][domanda] su otto scansioni guest riportano 8.196 → 4.104 letture, CPU del processo −8,32% nella scansione e −5,35% sul lavoro intero. Il p95 peggiora in quattro confronti su otto con le finestre iniziali. Alla futura qualifica su disco usare lo stesso lettore, controlli A/A poi ABBA NORMAL e `POSIX_FADV_SEQUENTIAL` su apertura indipendente, mai un duplicato. Chiudere il fd alla fine. Su 128 MiB documentare residenza iniziale, dose, hash, settori, anticipazione inutilizzata, operazioni ai membri, CPU globale/MiB e pressione. Aggiungere secondo lettore, servizio periodico e infine check. Accettare solo un guadagno finale ripetibile senza spostare latenza su altri. Nessuno svuotamento globale della cache.
- **DOM-02/03/06/07, geometria.** Alla riapertura confrontare chiamate da 128, 256, 512 e 1.024 KiB, poi a consumo fisso da 128 KiB confrontare WILLNEED limitato, RANDOM con anticipo esplicito e NORMAL. Il [kernel](https://github.com/gregkh/linux/blob/v6.12.119/mm/readahead.c#L522-L576) può già allargare NORMAL oltre 32 pagine, fino al limite I/O pertinente. SEQUENTIAL porta il riferimento a 64. Sulla 96 le [code][code] ammettono 1.280 KiB, 128 segmenti da massimo 64 KiB. A pagine disperse allineate 512 KiB occupano già 128 segmenti, a offset 512 B coinvolgono 129 pagine. Verificare split e merge effettivi. `buddyinfo` non identifica le pagine del BIO.
- **Controllo MEM-04C.** Nel [prefisso guest di 16 MiB][mc], 129 contro 65 letture nelle due serie con chiamate da 128 KiB. L’amplificazione sale da circa 1,008 a 1,016. Con due file distinti, SEQUENTIAL migliora la banda aggregata del 5,7% e il massimo del concorrente del 4% in mediana. Con file condiviso il massimo del concorrente peggiora del 2,4%. L’anticipo da 1 MiB davanti al lettore peggiora il massimo in tutte le sei coppie singole. Confrontare allocazioni, settori e attese a dose completa. Separare il costo della verifica dati variando la distanza virtuale anche a zero letture storage. Conservare digest e verifica finale indipendente. Non estrapolare i tempi di confronto di TCG.
- **DOM-04/05/08, riuso.** Variare memoria e volume distinto separatamente, intervalli comuni e disgiunti, lettura intera e abbandono. Una cache privata da quattro oggetti ha ridotto 64 pread a 4 e appena aumentato la banda dello 0,72%. Con cinque oggetti servivano già 28 letture. Preferire la page cache. Richiedere meno riletture senza espulsioni o dati obsoleti prima di proporre nuove copie o un controllo adattivo.

### S1-CBC · che cosa costa una READ più piccola? {#raccolta}

[ETH-06 F6][f6] e [codice S1][tx] consentono di isolare un costo. Per 49 MiB di risposte singole idonee, passare da sei READ da 8 più una da 1 a 49 da 1 aggiunge 42 primi lotti. Direct120 raccoglie 122.816 B per primo lotto. Sono **5.158.272 B in più** e altri **5.162.304 B da azzerare**, con 846 → 882 operazioni CBC più ECB. Il modello non spiega da solo i 50 e 80 ms aggiuntivi del worker.

La variante applicativa IOV120 può evitare 6.017.984 B raccolti a 1 MiB. Restano 102.772.208 B di copia interna AF_ALG nel modello. Il singolo GET storico è inconcludente. Solo se il costo supera la variabilità A/A, confrontare con Direct120 alla stessa READ, stessi allineamenti, provider e crediti. Prima guest per errori e interoperabilità, poi B per costo globale, latenza e servizio concorrente. Conservare azzeramento, ripiego prima dell’invio e scarto dopo avvio. Tornare a Direct se manca un vantaggio netto. Rinviare IOV132 e First128 perché cambiano anche la geometria.

## C · Quale misura manca e chi può recuperarla? {#misure}

### MD02 · quando riaprire il regolatore? {#regolatore}

**SCHED-00 · mantenere il nativo.** I [tre turni fisici](laboratorio.md#sched-00) non hanno prodotto tempi SMB durante il check. Il primo intervento riguarda l'acquisitore. Il prototipo conserva le scadenze e il veto su tempo non crescente. Dopo una prima risposta IRQ tardiva lascia almeno 50 ms prima della richiesta successiva. Superati 12 test ereditati e otto verifiche specifiche, resta la prova fisica. Solo dopo un confronto valido valutare se serva una modifica del firmware.

**Quanto margine ci si può attendere?** Il [check libero][raid2] con LDMIA-U costa 12,85 ms CPU/MiB contro i 28,77 della replica REF, ma occupa ancora il 98,44% del core. A costo costante 32 MiB/s corrisponderebbero a circa il 41,1% del core. È una sensibilità lineare. Servono velocità realizzata, distribuzione delle raffiche e avanzamento simultaneo dei servizi per verificare quanto di quel margine sia utilizzabile. Un GET separato e il GET REF escluso dalla qualifica mista non rispondono alla domanda.

1. **Riferimento fisico.** Conservare soglia 4 della 0009 e unità MD di 64 KiB. Distinguere il controllo di ammissione dal comportamento quando un servizio arriva dopo l’inizio del check e quando termina. Partire da SMB cifrato con CTR e limite ordinario di 8 MiB. Tenere separati dati in RAM, letture su disco e scritture. Per R conta la domanda sul volume, che può mancare in RAM. Confrontare prima a velocità libera, poi a progresso MD comparabile. Misurare anche lavoro utile per servizio, CPU globale, pause, memoria, risvegli e recupero alla fine del carico. Una media su 5 s può nascondere stalli brevi.
2. **A e B, solo in sessione diagnostica autorizzata.** Controlli OFF/ON/OFF, almeno quattro cicli pertinenti. S5.6 e coppie S5.7/8 separano limite (1) e checkpoint (3). Conservare dimensione array, riferimenti temporali, emissioni e completamenti, risveglio e ritorno sul core in S7. Solo se il tetto nativo non interviene valutare tetti temporanei 8 e 16 MiB/s con custodia. Una firma indotta a 8 non spiega il comportamento nativo.
3. **C, discriminante.** In [SIM-08][sim8] B05 presenta picchi alla soglia di 150 ms alle READ 7, 15, 23, 31, 39 e 47, intervalli 0,967–1,009 s. Alla soglia di 200 ms manca la 31 in B05. B04 a 200 ms presenta picchi alle 10, 18, 26, 34, 42 e un massimo aggiuntivo alla 45. Sfasare l’avvio e cambiare ritmo. A 512 KiB, 1 e 2 MiB un evento ogni 8 MiB ricorre rispettivamente ogni 16, 8 e 4 richieste. Confrontare con otto richieste fisse, un secondo, avanzamento MD e attività periodiche. Riservare serie indipendenti.
4. **Campagna kernel solo se motivata.** A parità di dose, tetto effettivo e profondità, confrontare nativo, poi calcolo a tick con 100 ms e riporto frazionario ispirato ad ALSA. In [SIM-08 v2][sim8] il riporto porta le pause da 218,26 a 176,45 e da 240,79 a 156,86 ms. MD passa da 32,70–33,29 a circa 32,09 MiB/s. I ritorni vuoti passano da 3/31 a 0/241. I risvegli totali aumentano, CPU e durata dello scrittore cambiano segno. Lo scrittore finisce prima del GET. La banda del GET varia da 7,866 a 7,066 e da 7,232 a 7,551 MiB/s. Applicando il precedente limite del 5% su entrambe le bande, la prima terna fallirebbe. Il controllo adattivo ispirato a DRBD resta simulato.

Se il limite non interviene durante le pause, chiudere quella spiegazione per il profilo osservato. Se la firma si ripete, richiedere avanzamento RAID entro la tolleranza predefinita del confronto (5% nel guest), miglioramento del servizio e tenuta di scritture, CPU e tempo complessivo. Preservare recovery, repair, reshape e annullamento. Conservare LDMIA-U per isolare il contributo di ciascuna eventuale variazione di ritmo.

### Quali costi di storage e di servizio mancano?

| ID e tipo | Evidenza e intervento possibile | Discriminante e responsabile |
| --- | --- | --- |
| F1.4 · NFSv3 · integrata | Il [launcher iniziale][nfs] usa due worker. Rispetto ai 64 KiB di [S1V1][nfsproof], [OPT-02-PHY](laboratorio.md#opt-02-phy) riduce le READ da 512 a 128 per 32 MiB e le WRITE da 17 a 5 per 1 MiB e 37 byte. | Confermare durata e costo CPU con volume isolato e altro servizio attivo. Mantenere sync, squash ed export. |
| Anticipo MD · escluso come impostazione globale | A 256 KiB si dimezzano letture e IRQ del 7042 nel sequenziale fisico. Nel guest due lettori brevi anticipano 512 KiB in più del riferimento. | Riaprire solo per una scelta selettiva a costo contenuto, con arresti precoci e lettori concorrenti. Conservare 128 KiB sul volume e le code originali sui dischi. |
| MD04/05 · geometrie di check | I [campioni fisici][raid2] danno 129,41 KiB per lettura in REF, 272,48 con LDMIA e 217,04 con LDMIA-U. Con LDMIA-U si osservano 9,33 IRQ storage/MiB. Le fusioni cambiano anche a unità logica costante. | Tenere distinti 64 KiB logici, controllo di 128 KiB, soglia 4, profondità interna 32 e NCQ. I soli contatori non separano il ritmo di svuotamento del plug dalla disposizione delle pagine fisiche. |
| SATA-00 · hardware e diagnostica | 29.006 letture, 28.998 IRQ storage in 47,87 s. Nel successivo bordo passivo sulla 96 `irq_coalescing_io_count`, `irq_coalescing_usecs` e `msi` sono tutti zero. Nei precedenti A–E calano ingressi in 48/96 confronti PCIe simulati, sempre con p99 peggiore in quei casi. | A richiede ingresso/uscita del gestore, progressivo, porta, drenaggi e costo per comando. S5 da sola non identifica i lotti. I membri sono sul 7042. L’IRQ storage aggregato non ripartisce i completamenti per porta. Nessuna attivazione. |
| MC-15 · applicazione | [aMule][prod] preferisce già letture contigue per meno di tre richieste e meno di 50 ms. Anticipare solo intervalli contigui già in coda sul medesimo file. | C misura consumo, abbandono, memoria per peer, blocchi riusati e ritardo di altri peer. Escludere su letture disperse. Lasciare intatti limiti e validazione degli offset. |
| F1.2 · HTTP e HTTPS | Il [percorso statico][paths] usa già sendfile dove ammesso. In ARM926 l’anticipo di MD recupera buona parte dell’aggregazione della pipe maggiorata. | Nessun cambiamento globale. Per TLS distinguere letture, copia, cifratura e attese. Riaprire soltanto con un vantaggio indipendente per il servizio. |
| F1.2 · SFTP | `internal-sftp` riusa il buffer. Provare prima READ client 32/64 KiB a pari credito in byte. | C misura CPU per richiesta e sessione, latenza e banda, a chroot, cifrario e permessi fissi. Archiviare se cambia solo la domanda del client. |

Sul [7042][sata] due risposte ravvicinate su porte diverse possono condividere ingresso e conferma comune. Restano MMIO per porta, lavoro per comando e sincronizzazioni. Risparmiare metà di 605,766 ingressi/s richiederebbe **33,016 µs netti per ingresso evitato** per liberare un punto di core. I 235 passi comuni emulati lo rendono poco plausibile per il solo codice. Mancano attese PCIe e perturbazione della cache. Misurare anche p95 e interruzioni del servizio a pari progresso, con controllo del costo delle sonde. La CPU data la scoperta delle risposte, non il loro istante di produzione hardware.

### Quando ha senso intervenire sul produttore TCP?

| ID e tipo | Che cosa sappiamo | Prossima decisione |
| --- | --- | --- |
| NET08–13 · diagnosi | [A, B, C, D e B2][retx]. Coda da 376 B con dati esauriti, credito esaurito con 1.448 B, buchi interni, chiusura senza payload in 50/112 GET HTTP guest. Le geometrie 912/376/752 B e i tagli dei frame non identificano la causa. | A correla sequenze, ACK/SACK/DSACK, TLP, RTO, credito, dati pronti e FIN. In C i buchi della READ 47 sono distinti dalla pausa della 30. B2 ammette più cronologie per 526 repliche, 35 fuori ordine e un RTO. Mancano i tempi della READ 42. Nessuna modifica ACK su soli totali. |
| NET01–07/22 · rete | [SIM-07C][sim7c] e PHY-01. Cambiano i segmenti di ritorno Ryzen/i3 nei due ordini, zero repliche al ritmo imposto, CPU con segno inverso. GE0 più GE1 provati solo in alcuni ordini. | B confronta simultaneo, sfalsato e uscita diversa, poi diretto a estremi costanti se disponibile. Contare PAUSE e scarti solo dove osservabili. Distinguere costo del ricevitore, rete e NAS. |
| NET15/16/24 · driver | [ETH-06][eth] distingue allocazioni, copie, linearizzazioni, descrittori e IRQ. Errori medi 7,04% IRQ e 6,57% poll in quattro finestre consumate. | A usa S1/S2 solo se occorre legare lotti, map/unmap, ritorno di proprietà e riarmo. Tenere separati MAC, driver e modello CPU. Richiedere frequenza e costo residuo prima di modificare buffer o anelli. |
| MEM12/13 · socket | [MEM-04B][memb] migliora da 41/66 a 62/66 previsioni nel guest. A MSS 1.448 si osservano 5+5+22, 768 B iniziali per skb nel profilo ARM926. | S3/S4 devono verificare addebito, backlog dopo 16 allocazioni, credito, parziali e timer sulla 96. A valuta una diversa cadenza del produttore solo se il beneficio sopravvive al drenaggio e a un ricevitore diverso. |
| NET26/APP03 · coordinamento | [SIM-07][sim7] non trova un aumento aggregato in 448 riduzioni dell’offerta. Gli inizi dei plateau a 28 e 47 MiB/s sono simulati. | B confronta salita/discesa, domanda libera e limitata con progressi simultanei e drenaggio. C separa lavoro indotto dalle repliche e stabilizzazione da congestione. Cercare inversione ripetibile, senza affamare alcun servizio. |

## D · Quali decisioni conservare? {#decisioni}

| ID e stato | Perché conservare la decisione | Condizione di riapertura |
| --- | --- | --- |
| RAID-CMP e RAID-POOL · integrate | 0010 e 0011 per il [check idoneo](#pool). C4 resta qualificata e disponibile per confronto storico. BITMAP è superata nel profilo ARM. | Regressione su integrità, annullamento, memoria o servizio concorrente. Verificare sotto pressione la crescita con `GFP_KERNEL`. |
| RAID-OBJ e RAID-BIOCACHE · escluse | Nel [guest su 128 MiB][optc], per il RAID1 ordinario OBJ porta le chiamate di allocazione degli oggetti da 11.443 a 176. BIOCACHE porta quelle per cloni e BIO dei membri da 11.443 e 15.786 a 0 e 16. | Il risparmio CPU globale non si ripete nei due ordini. Richiedere un beneficio di sistema prima di riconsiderare la complessità delle due cache. |
| S1-CTR e MC-14 · integrate | [OPT-01][opt]. Banda SMB +7,31% e +12,98% a parità di READ. MC-14 corregge il ciclo opzionale, spento nel profilo ordinario. | [U4 e U8](costi-armv5.md#s1-ctr) escluse rispettivamente in TX e nel servizio. Riaprire solo con un profilo diverso e vantaggio ripetibile. |
| PCIe 256 B · esclusa | [Porta radice Kirkwood rev. 00][raid2] capace di 128 B, 7042 rev. 02 di 256 B. Entrambi configurati a 128 B, MRRS 512 B. | Nessun aumento supportato su questo percorso. La capacità del collegamento non misura il suo utilizzo. |
| P4 / SYS01–03 · [integrata nella 96][p4] | Supervisione storage, rinnovo delle protezioni, ext4 modulare con `forced_shutdown` e consumatore, SATA-01B e recupero dei risvegli attraverso `unknown` entro 75 s. Avvio verificato. | Verificare separatamente eSATA, baie, LED e coerenza SD1 sotto copia lunga. Mai eliminare controlli di sicurezza per guadagnare tempo. |
| MD04 · integrata | [Serie 0008/0009][serie], accounting e controllo di contesa ARM a 4 × 128 settori sul check RAID1. Il confronto con 6.18.68 separa evoluzione upstream e correzione locale. | Solo a parità di contabilità e lavoro completato. Evitare di confondere questa soglia con i 32 elementi del pool o NCQ 31. |
| F2 / NET17/23 · integrata | [Riarmo H3][napi] solo dopo completamento accettato, percorso comune GE0/1. Un rifiuto GE0 su 1.372 poll, nessuno su 946 GE1 nella prova storica. Riconnessione e rinnovo listener separati. | Verificare un rifiuto reale GE1, OOM, arresto e riapertura se cambia il percorso. Il cavo ricollegato non prova cambio lease con tutti i servizi. |
| [MEM-01][mem] · archiviata | Cinque avvii, controlli con deriva malgrado 15 RX e 15 download integri. Le 345 sequenze coperte da R1 nella simulazione M1 non misurano il servizio. | Per riconsiderare Page Pool o mapping persistente servono controllo stabile, tempi di possesso, distribuzione dei frame e sincronizzazioni DMA preservate. |
| F6 / MEM04 · sperimentali sospese | [95][f6], sei finestre valide, 05/06/09 escluse, 10–12 mai avviate. R1 riduce CPU locale ma aggiunge 1,37 s globali nel confronto RX. Riciclo TX limitato a 837 depositi su 5.352, 4.515 fclone esclusi. | Distribuzione dei rilasci diversa e beneficio globale in misto. Niente selettore adattivo su sole simulazioni. |
| NET14 · esclusa | Nessun esaurimento in 3.376 poll RX. TSO spento a domanda libera interrotto per IRQ. Riferimento a ritmo fisso con deriva CPU 18,92% oltre il limite. | Nuovo esaurimento o collo di bottiglia isolato. Conservare TSO/GSO/GRO e budget 64/64/64. |
| MEM05/06/15 · integrata e parziale | [MEM-02 e QK-01][qk], BUS-01 e [S1][s1]. Direct e riuso socket entro messaggio già disponibili. Nella prova storica worker −6,83%, globale +0,88%. Il solo riallineamento vince 3/6. | S6 separi CPU, copie, richieste, accodamento, DMA e attesa. Verificare provider effettivo. Il modello non deve occupare CESA per una normale READ NFS. |
| MEM07/08 · [MEM-03][xor] differita | XOR QD2 dà +0,262% a 16 KiB con inversione e +4,8265% a 256 KiB. 0011 cambia il percorso, il segno dei tempi dipende dalla sonda. MV_XOR presente, Async TX DMA disabilitato. | Solo con parità identica, costo di mapping e polling separato, concorrente e integrità preservati. La parità XOR non sostituisce il confronto RAID1. |
| MEM14 · esclusa come regola generale | [RAM TX][memb]. In due confronti il produttore risparmia circa il 28–31% di CPU, il sistema 0–1,64%. LOWAT 64 KiB riduce il massimo addebitato da 620.792 a 322.620 B ma aumenta CPU del produttore dell’11,71%. | Conservare autotuning. Riprendere solo con pressione misurata e guadagno netto a drenaggio completo. |
| MEM16 · percorsi già disponibili | [ChaCha20][perf] in HTTPS e SFTP, [AICH][aich] con trasformazione per thread e ripiego, [hash pezzi][piece] e [metadati][rt]. Storicamente HTTPS 6,35 → 14,67 MiB/s, AICH+MD4 26,44 → 41,49. | Rimisurare sul profilo attuale solo con collo di bottiglia attribuito. Conservare cifratura, autenticazione, verifica della prima foglia e ripiego. Separare upload, download, magnet e recheck. |
| MD07 / DEP-02/03 / DOM-09 · differita | Scanner ReadyMedia distinto dallo streaming. IDLE generalizzato può allungare la scansione. BE4 e BE7 condividono la classe mq-deadline, ma una priorità completa diversa può impedire merge. | Contare solo richieste simultanee, adiacenti, sullo stesso membro e altrimenti fondibili. Un totale basso di fusioni non dimostra un filtro costoso. |
| NET26 / MEM11 · esclusa come politica globale | Nessun vantaggio aggregato nelle 448 riduzioni simulate. L’espulsione indiscriminata può distruggere riuso. Ridurre flush può cambiare la persistenza. | Richiedere inversione fisica ripetibile e garanzie identiche. Nessuna modifica generale a offerta, writeback o priorità. |

## Cosa resta a SCHED-01? {#dipendenze}

La [classificazione dei servizi][sched] distingue chi genera domanda da chi completa il lavoro. Il [registro DEP][dep] e il [registro DOM][dom] restano le fonti per le singole ipotesi. La [mappa offline](evidence/opportunita/v1/incrocio.tsv) mantiene gli ID, la domanda e la destinazione anche per prove chiuse. L’autorizzazione di MEM-04C ha superato la nota di attesa nella fotografia iniziale del quaderno.

| Dipendenza | Cosa provare localmente prima | Problema residuo e discriminante |
| --- | --- | --- |
| DEP-01/04/07 · delega | Distinguere thread richiedente, worker condiviso e completamento. Il clone RAID1 ordinario conserva `bi_ioprio`. Il check usa `bio_reset` e `submit_bio_noacct`. | Verificare la previsione NONE lungo BIO e richiesta membro prima di valutare una priorità selettiva. Sulla 96 nice e politica CPU non attestano ioprio. Separare lavoro ordinario e `R1BIO_IsSync` anche sullo stesso worker. |
| DEP-05/06 · [barriere][barriere] | A parità di credito, considerare ammissione prima della barriera. Separare blocchi sullo stesso indice e su indici diversi. | Misurare attesa delle scritture, tempo di possesso, avanzamento e annullamento. Non sospendere il titolare di una barriera necessaria ad altri. |
| DEP-08 · [journal][journal] | Identificare transazione comune, writeback partito, commit e flush. Conservare `fsync` ed errori. | Separare produttore e JBD2. Verificare chi attende il medesimo commit. Il nice di un singolo processo non assegna il costo della dipendenza condivisa. |
| DEP-09/10 · [completamenti][completamenti] | Ridurre raccolte e lavoro del produttore. IRQ CESA osservato FIFO 50, writeback nice −20, worker RAID1, Samba e ksoftirqd nice 0. | In S7 distinguere risveglio, ingresso sul core e dipendenza effettiva. Nel guest il worker RAID1 è pronto 131/131 fuori GET e 101/103 durante, Samba 0/131 e 103/103. Un secondo task non distingue la contesa applicativa. Anche tre task sono un’ipotesi dipendente dal carico. |
| DEP-11/12 · DOM-10/11 | Confrontare migliore regola fissa per produttore, sola osservazione, decisione senza attuazione, poi coordinamento. Usare [precedenti][precedenti] come controlli. | Misurare costo di osservazione, equità, arretrato e recupero a parità di dose. Se la regola locale basta, fermarsi. Solo una domanda sostenuta oltre la capacità residua giustificherebbe valutare la distribuzione su Revival Cluster. |

**Percorso proposto.** A separa eliminazione (FM-UID, UI-LEN), aggregazione (RPC e BIO), accelerazione (RAID-CMP), anticipazione (DOM-01), regolazione (MD02) e coordinamento. C conserva i replay e usa il guest per confutare le varianti isolate. B mantiene l’esclusiva delle prove fisiche, verifica condizioni iniziali, integrità e rientro. Il registro non avvia carichi né autorizza installazioni.

- **Storage.** Confrontare la 1.91 integrata e il riferimento alla stessa velocità effettiva di manutenzione. Separare le misure a saturazione e conservare il riferimento misto originale. La cessione condizionata R resta nel quaderno SCHED-01.
- **Servizi.** Per SCHED-00 tenere il profilo ordinario. DOM-01, APP01 e S1-PIPE restano separati. Per HTTP, NFS e la successiva diagnosi ASYM-01 usare i [riscontri OPT-02-PHY](laboratorio.md#opt-02-phy). Per la [riserva RX](https://github.com/LoreXaI/Revival-OS/blob/7cf2268a02cbd27cb829e5e99c4ca2e4e2d7a9d7/wiki/docs/testing/asym01-rx.md) il confronto successivo proposto riguarda RX128, 160 e 256. Nessuna regolazione Ethernet nella candidata.
- **Integrazione.** Prima confronti singoli in entrambi gli ordini e controlli A/A, poi solo le finaliste insieme, con ritorno al riferimento e serie riservata. Un aumento di banda ottenuto sottraendo lavoro a un altro servizio richiede di rivedere la scelta. Restano condivisi il core, i motori, la cache, i commit e le scadenze. SCHED-01 resta ricerca documentale.

## Come controllare le conclusioni senza il banco? {#fonti}

I riferimenti di [OPT-01](laboratorio.md#opt-01) e degli [archivi](consolidamento-02.md#archivi) completano la fotografia iniziale della 96. Gli estratti seguenti mantengono le ipotesi e le priorità della revisione originaria.

[Incrocio dei registri](evidence/opportunita/v1/incrocio.tsv) · [Dati e riscontri sugli oggetti](evidence/opportunita/v1/riscontri.json) · [Riproduzione delle tre compilazioni](evidence/opportunita/v1/confronto.py.txt) · [Manifesto e fonti](evidence/opportunita/v1/manifest.json) · [Impronte](evidence/opportunita/v1/SHA256SUMS.txt)

Per RAM1 verificare `sha256sum -c SHA256SUMS.txt` nella cartella degli allegati. Ogni riga numerica riporta nell’ordine passaggio, configurazione, pagine per lato, distanza in pagine, metodo, ns trascorsi, ns CPU, fault minori e maggiori, cambi volontari e involontari. Dividere i ns CPU per 4.000.000 per ottenere ms/MiB. I codici sono 0 riferimento, 1 C a una parola, 2 C a quattro parole, 3 bitmap diretto e 4 LDMIA. Confrontare prima a parità di passaggio e configurazione. Il manifesto distingue le verifiche pubbliche da quelle che richiedono gli artefatti conservati in laboratorio.

[aich]: https://github.com/LoreXaI/Revival-OS/blob/c2d0cab569d378afee69eaf8322e2450eb82db93/apps/amule/aich-leaf.h
[barriere]: https://github.com/LoreXaI/Revival-OS/blob/2c5585bb816f90dec302f9b84b1b4df672c7a446/wiki/docs/testing/sched01-raid.md
[build]: https://github.com/LoreXaI/Revival-OS/blob/c2d0cab569d378afee69eaf8322e2450eb82db93/kernel/candidate-191/build.sh
[code]: https://github.com/LoreXaI/Revival-OS/blob/295f13f24b0ab5d30ae929c0906ff4b455eb888c/wiki/docs/testing/evidence/phy01/resume-v1/queues.json
[completamenti]: https://github.com/LoreXaI/Revival-OS/blob/2c5585bb816f90dec302f9b84b1b4df672c7a446/wiki/docs/testing/sched01-completamenti.md
[dep]: https://github.com/LoreXaI/Revival-OS/blob/2c5585bb816f90dec302f9b84b1b4df672c7a446/wiki/docs/testing/sched01-dipendenze.md
[diag]: https://github.com/LoreXaI/Revival-OS/blob/01728f3fee48c6d4e506a11a4c54e12a95b4410a/wiki/docs/testing/phy01-diag.md
[dom]: https://github.com/LoreXaI/Revival-OS/blob/2c5585bb816f90dec302f9b84b1b4df672c7a446/wiki/docs/testing/sched01-mem04c.md
[domanda]: https://github.com/LoreXaI/Revival-OS/blob/2c5585bb816f90dec302f9b84b1b4df672c7a446/wiki/docs/testing/sched01-domanda.md
[eth]: https://github.com/LoreXaI/Revival-OS/blob/295f13f24b0ab5d30ae929c0906ff4b455eb888c/wiki/docs/testing/eth06-coverage.md
[f6]: https://github.com/LoreXaI/Revival-OS/blob/295f13f24b0ab5d30ae929c0906ff4b455eb888c/wiki/docs/testing/eth06-f6.md
[files]: https://github.com/LoreXaI/Revival-OS/blob/c2d0cab569d378afee69eaf8322e2450eb82db93/buildroot/full-system/access/file-operations.c
[journal]: https://github.com/LoreXaI/Revival-OS/blob/2c5585bb816f90dec302f9b84b1b4df672c7a446/wiki/docs/testing/sched01-filesystem.md
[mc]: https://github.com/LoreXaI/Revival-OS/blob/295f13f24b0ab5d30ae929c0906ff4b455eb888c/wiki/docs/testing/mem04c.md
[media]: https://github.com/LoreXaI/Revival-OS/blob/c2d0cab569d378afee69eaf8322e2450eb82db93/apps/media/engine-patches/0025-http-byte-ranges.patch
[mem]: https://github.com/LoreXaI/Revival-OS/blob/295f13f24b0ab5d30ae929c0906ff4b455eb888c/wiki/docs/testing/mem04.md
[memb]: https://github.com/LoreXaI/Revival-OS/blob/295f13f24b0ab5d30ae929c0906ff4b455eb888c/wiki/docs/testing/mem04b.md
[napi]: https://github.com/LoreXaI/Revival-OS/blob/c2d0cab569d378afee69eaf8322e2450eb82db93/kernel/candidate-191/0002-napi-rearm.patch
[nfs]: https://github.com/LoreXaI/Revival-OS/blob/c2d0cab569d378afee69eaf8322e2450eb82db93/buildroot/full-system/revival-nfs-read-only
[p4]: https://github.com/LoreXaI/Revival-OS/blob/c2d0cab569d378afee69eaf8322e2450eb82db93/wiki/docs/testing/p4.md
[paths]: https://github.com/LoreXaI/Revival-OS/blob/295f13f24b0ab5d30ae929c0906ff4b455eb888c/tools/kirkwood-sim/qk01/eth06/F6-PERCORSI.md
[perf]: https://github.com/LoreXaI/Revival-OS/blob/c2d0cab569d378afee69eaf8322e2450eb82db93/wiki/docs/testing/performance.md
[phy]: https://github.com/LoreXaI/Revival-OS/blob/295f13f24b0ab5d30ae929c0906ff4b455eb888c/wiki/docs/testing/phy01.md
[piece]: https://github.com/LoreXaI/Revival-OS/blob/c2d0cab569d378afee69eaf8322e2450eb82db93/apps/rtorrent/cesa/revival-cesa-piece.h
[precedenti]: https://github.com/LoreXaI/Revival-OS/blob/2c5585bb816f90dec302f9b84b1b4df672c7a446/wiki/docs/testing/sched01-precedenti.md
[prod]: https://github.com/LoreXaI/Revival-OS/blob/2c5585bb816f90dec302f9b84b1b4df672c7a446/wiki/docs/testing/sched01-produttori.md
[qk]: https://github.com/LoreXaI/Revival-OS/blob/295f13f24b0ab5d30ae929c0906ff4b455eb888c/wiki/docs/testing/qk01.md
[raid]: https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid1.c#L2300-L2335
[raidpool]: https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid1.c#L3132
[ram]: https://github.com/LoreXaI/Revival-OS/blob/295f13f24b0ab5d30ae929c0906ff4b455eb888c/wiki/docs/testing/mem04c-ram1.md
[retx]: https://github.com/LoreXaI/Revival-OS/blob/295f13f24b0ab5d30ae929c0906ff4b455eb888c/wiki/docs/testing/ritrasmissioni.md
[rt]: https://github.com/LoreXaI/Revival-OS/blob/c2d0cab569d378afee69eaf8322e2450eb82db93/wiki/docs/testing/rtorrent.md
[s1]: https://github.com/LoreXaI/Revival-OS/blob/c2d0cab569d378afee69eaf8322e2450eb82db93/wiki/docs/testing/samba-s1.md
[sata]: https://github.com/LoreXaI/Revival-OS/blob/295f13f24b0ab5d30ae929c0906ff4b455eb888c/wiki/docs/testing/phy01-sonde.md
[sched]: https://github.com/LoreXaI/Revival-OS/blob/2c5585bb816f90dec302f9b84b1b4df672c7a446/wiki/docs/testing/sched01.md
[serie]: https://github.com/LoreXaI/Revival-OS/blob/c2d0cab569d378afee69eaf8322e2450eb82db93/kernel/patches/6.12/series
[sim7]: https://github.com/LoreXaI/Revival-OS/blob/295f13f24b0ab5d30ae929c0906ff4b455eb888c/wiki/docs/testing/sim07.md
[sim7c]: https://github.com/LoreXaI/Revival-OS/blob/295f13f24b0ab5d30ae929c0906ff4b455eb888c/wiki/docs/testing/sim07c.md
[sim8]: https://github.com/LoreXaI/Revival-OS/blob/295f13f24b0ab5d30ae929c0906ff4b455eb888c/wiki/docs/testing/sim08.md
[transfer]: https://github.com/LoreXaI/Revival-OS/blob/295f13f24b0ab5d30ae929c0906ff4b455eb888c/tools/kirkwood-sim/transfer96/README.md
[tx]: https://github.com/LoreXaI/Revival-OS/blob/c2d0cab569d378afee69eaf8322e2450eb82db93/buildroot/full-system/samba-s1/tx.c
[ui]: https://github.com/LoreXaI/Revival-OS/blob/c2d0cab569d378afee69eaf8322e2450eb82db93/ui/phase4/telemetry.c
[xor]: https://github.com/LoreXaI/Revival-OS/blob/295f13f24b0ab5d30ae929c0906ff4b455eb888c/wiki/docs/testing/mem03-close.md
[opt]: https://github.com/LoreXaI/Revival-OS/blob/4734d020ddaf403c74d56a5a42178eb82eaf291a/wiki/docs/testing/opt-01.md
[optc]: https://github.com/LoreXaI/Revival-OS/blob/88904b0a9c84b3db9324d6f8a63d82f862e3bf7b/wiki/docs/testing/opt-01-c.md
[nfsproof]: https://github.com/LoreXaI/Revival-OS/blob/88904b0a9c84b3db9324d6f8a63d82f862e3bf7b/wiki/docs/testing/evidence/opt-01-c/s1-v1/manifest.json#L116
[mc14]: https://github.com/LoreXaI/Revival-OS/blob/4734d020ddaf403c74d56a5a42178eb82eaf291a/apps/rtorrent/cesa/chunk-preload.patch
[raid2]: https://github.com/LoreXaI/Revival-OS/blob/11f62d77d875f4bd9d5f309120771cd2bef9480f/wiki/docs/testing/raid1-opt-02.md
