# Revival OS 1.91-rc1 · Evidenze della preview

## H3 con BBL e LCD · 30 dicembre 2026

La p1 installata [`bfbc1f3f`](../../../wiki/docs/testing/raid1-bbl-02.md) deriva da `2dbe2c52` e conserva il DTB SATA-01B nella NOR. [Distinta e ricevuta di avvio](../../../wiki/docs/testing/h3-191.md) · [Qualifica eSATA da completare](../../../wiki/docs/testing/sata-01-r.md#scheda). Le sezioni seguenti documentano avvii precedenti.

## Candidata 96 · 27 dicembre 2026

La candidata sperimentale avviata sul TS-419P+ usa H3 con riarmo NAPI condizionale, DTB SATA-01B, ext4 modulare e P4 riconciliata. [Riscontro di avvio e limiti](../../../wiki/docs/testing/p4.md) · [Changelog](../../../wiki/docs/changelog.md) · [Ricostruzione e ripiego](../../../kernel/candidate-191/README.md). La stessa etichetta 1.91-rc1 compare sulle anteprime storiche. Verificare sempre le impronte.

## TS-419P+ · Aggiornamento fisico del 18 dicembre 2026

Il NAS di riferimento è passato dalla 1.90 alla 1.91-rc1 tramite aggiornamento firmato, riavvio ordinato e scrittura da RootFS1. Il sistema è rimasto sulla candidata. I sorgenti pubblicati corrispondono al commit `c3604a7`. La root del dispositivo e i bundle firmati sono privati.

| Controllo | Risultato |
| --- | --- |
| Preparazione | Root di partenza identica alla 1.90 di riferimento. Salvata e confrontata la precedente preparazione. Verificato anche un bundle inverso firmato per il recupero. |
| Spazio su p2 | La riserva richiesta superava lo spazio disponibile. La ricompressione gzip da livello 1 a 9 nel solo assemblaggio locale ha ridotto il bundle da 82 063 872 a 75 161 088 byte. Manifest identico, firme ricontrollate. Nessuna modifica alle soglie del NAS. |
| Verifica residente | Firma, root di destinazione e recupero, layout e compatibilità Samba accettati. |
| Avvio | Nuovo boot, versione 1.91-rc1 e stato `installed`. SHA-256 dell’intera p1 uguale alla candidata e 11 file aggiornati su 11 conformi. |
| Archiviazione | GPT primaria e secondaria identiche prima e dopo. p2 montata in lettura e scrittura. RAID1 con due membri attivi, zero degradazione, contatore discrepanze a zero e zero errori ext4 rilevati su md0. |
| Servizi | SMB, NFS, rTorrent, web e SSH in esecuzione. Riavviati anche ReadyMedia e aMule, già attivi prima del ciclo con avvio automatico disabilitato. API aMule pronta. Preferenze conservate. |
| Osservazione | Presente il primo campione in RAM. Le metriche differenziali richiedono la finestra successiva. |

Il controllo del digest è avvenuto leggendo direttamente p1. Il riepilogo del soccorso in uso lasciava vuoto il campo `current` dopo il riavvio. La p2 contiene stato mutabile. Il confronto GPT riguarda le partizioni, non l’identità byte per byte dei dati di stato. Il contatore RAID riporta l’ultimo esito disponibile. In questa sessione non sono stati eseguiti un nuovo check completo, un rollback fisico o prove di prestazione sostenute.

## TS-419P+ · Baseline fisica 1.90

Il turno RAID del 15 dicembre 2026 è partito il 16 alle 04:56 CET durante un flusso DLNA e si è chiuso alle 18:46 CET con zero discrepanze. Il 18 dicembre lo stato residente riportava l’esito verificato e il RAID1 risultava integro. Le code dei membri usavano `mq-deadline`. I limiti MD ereditati erano 1.000 e 200.000 KiB/s. PSI e i controller cgroup v2 risultavano assenti nei percorsi standard. Queste letture riguardano il firmware 1.90 installato. [Piano delle prove fisiche](../../resource-priority-plan.md#fasi-e-criteri-di-chiusura)

## Firmware · Host e ARM926

| Prova | Risultato |
| --- | --- |
| Scheduler BusyBox, evidenza MD e arresto | Protezioni fresche, concorrenza per il lock, riprova del turno arretrato, riepilogo e rifiuto di un avvio durante recovery. Criteri di attribuzione mantenuti. |
| Osservatore | Replay host e ARM926 user-mode, sanitizzatori e verifica dei contatori in presenza di cambio dei membri, reset e campioni incompleti. [Rapporto](../storage-native/workload.md) |
| Check MD e copie ext4 | Check riuscito e 18 copie da 512 KiB verificate durante la scansione su membri virtuali. Limiti MD invariati. Ripristino del mount sysfs e rifiuto di avvii duplicati verificati. |
| Aggiornamento e recupero | La coppia esatta di root 1.90 → 1.91-rc1 è stata preparata con il verificatore SWUpdate della baseline e chiavi temporanee del banco. Installazione e rollback con confronto delle impronte, p2 e GPT immutati. |
| Dashboard | Firefox su fixture. Le risorse servite su HTTPS e mTLS in ARM926 coincidono con quelle compilate. Verificati accesso al campione con sessione, rifiuto del parametro sconosciuto e richiesta base. |
| Pacchetti e ReadyMedia | Firma, manifest e ciclo di vita su ARM926. Installazione, upgrade, rollback e conservazione dati verificati. Stream DLNA esistenti e nuovi durante check MD. Il pilota ha mostrato nice +15 nel figlio scanner e 0 nel server. |
| Segnali ReadyMedia | Il caso isolato al confine dell’attesa ha riprodotto il ritardo su SIGUSR2. La correzione con `pselect` è verificata insieme alle notifiche di stop e all’ereditarietà della priorità. |

Il candidato locale deriva dalla root 1.90 qualificata, con undici file aggiornati dalla sorgente. Contenuti scritti, permessi, revisione e impronte sono registrati nel banco privato. La fixture SWUpdate usa il mount persistente standard della root 1.90, tmpfs per il runtime e il solo envelope durante la verifica. La copia destinata al recupero usa il dossier separato.

I risultati verificano il comportamento funzionale in emulazione. Le misure di I/O da NAND/USB/RAID fisico, latenza durante trasferimenti sostenuti, memoria e risvegli della candidata dipendono dal successivo collaudo sul TS-419P+. La prova di downgrade applicativo prevede un bundle schema 1 compatibile per la 1.90. [Contratto di ritorno](../../contracts/workload-policy.md#ritorno-a-190)

## Desktop Manager 0.4.0

La suite su Linux ha superato **202 test**, incluse le quattro prove opzionali di assemblaggio e firma con gli archivi qualificati di Preview 2. Copre HTTPS locale, Qt in italiano e inglese, compatibilità del contratto dal firmware 1.90, proiezione delle dichiarazioni firmate e selezione del canale con cataloghi sintetici. L’anteprima pubblica e il supporto di un aggiornamento installabile richiedono le prove specifiche per le piattaforme e l’approvazione degli artefatti. [Candidata desktop](../../../manager/docs/candidate-0.4.md)

## Rev. tecnica r2 · Copertura delle attività

La r2 mantiene l’etichetta firmware `1.91-rc1`. Il tag pubblico della prima anteprima punta a `c3604a76bec6888ea292639c37f26b80ee9f90da`. La r2 è stata pubblicata da `candidate/1.91` come distribuzione preview separata, con una root privata di laboratorio assemblata a partire dalla root della prima anteprima. I risultati qui sotto distinguono il banco ARM926 dal TS-419P+ in servizio. [Identità e ordinamento](../../releases/v1.91-rc1.md#revisione-tecnica-r2) · [Inventario e prova fisica residua](../storage-native/workload.md#inventario-dei-percorsi)

| Ambito | Prima anteprima | Revisione r2 e verifica |
| --- | --- | --- |
| Servizi e app | Eredità ordinaria e priorità dei due profili gestiti | Helper comune per job isolati e audit di immagine. Nella root sono stati confrontati 29 ingressi SysV, 5 script manuali, 4 job cron e 7 CGI. Host e ARM926 hanno verificato eredità, isolamento, fallback e rilevamento degli ingressi di avvio fuori contratto. |
| Pacchetto nuovo | Semantica verificata sui profili ammessi | Fixture ARM926 con ID nuovo, firma temporanea e binding disponibile soltanto nella build di prova. Il gestore standard rifiuta quel payload. Verificati fork, exec, daemonizzazione, thread, nice ereditato, installazione, upgrade, restart, rollback e rimozione. Il motore Media ha aperto SQLite con i nice attesi 0, +15 e +17 nei rispettivi scenari. Nel jail ARM926 lo scanner e il server mantengono nice +15 e 0 con il pacchetto pilota. |
| SMART e MD | Finestra preferita, recupero arretrati, età di ammissione, registro verificato | La prova BusyBox copre il recupero del turno, i conflitti, le protezioni, la migrazione, il rilevamento dello standby e i PASS per membro. La fixture MD su Linux 6.12.119 ha coperto 18 copie ext4 verificate durante il check, con limiti immutati. Un esito privo di attribuzione è rimasto da verificare. Stop e recovery usano i gestori esistenti. |
| Osservazione | A fine tick, un lock conteso poteva lasciare solo dati di macchina | Topologia passiva disponibile anche sotto contesa quando verificata due volte. Il replay host e ARM926 verifica dati assenti, reset e generazioni. La fixture del pianificatore dimostra che la contesa conserva il blocco all’avvio e che il cambio di membro rende indisponibile la misura. |
| Dashboard | Stato dei turni, campione facoltativo e dichiarazione del pacchetto | Distingue motivi, attese, PASS del turno, storico, check/recovery e freschezza. Rendering dei profili ammessi basato sulla dichiarazione verificata dal NAS. Sono passati Firefox, sessioni legacy, schermo stretto e confronto byte per byte delle 42 risorse finali su HTTPS e mTLS in ARM926. |
| Manager | Prima versione della lettura residente | Stato dei turni e delle riprove, validazione della proiezione anche per nuovi profili e confronto prima dell’installazione. Lettura esplicita, logout e fallback su HTTP 400. Suite Linux con 230 prove superate, incluse quattro prove con archivi locali di Preview 2. Gli installer aggiornati sono disponibili con il [Manager 0.4.1](../../../manager/docs/candidate-0.4.md). La r2 è selezionabile come sorgente preview con una versione catalogo successiva, mentre l’aggiornamento automatico rimane disabilitato per questa distribuzione. |
| Dispositivo fisico | Aggiornamento e avvio già qualificati sulla prima anteprima | NAS nella prima 1.91-rc1, RAID1 `[UU]`, discrepanze e errori ext4 a zero nell’osservazione. I campioni passivi sono descritti nel [rapporto](../storage-native/workload.md#letture-passive-sulla-191-rc1-installata). Il collaudo fisico successivo è riportato sotto. |

Il digest SHA-256 della root ext4 r2 di laboratorio è `ff5282e7862c6026af68840c84be928f96247c22e06c9128f99469a1b7ad994e`. La root conserva le dimensioni, le identità dei filesystem e la versione della baseline. Il confronto della struttura e del contenuto di 1.583 voci ha isolato gli 11 file previsti. Controllati anche permessi, proprietari del delta ed `e2fsck -fn`. Il banco ARM926 ha preparato entrambe le immagini con SWUpdate e chiavi temporanee. Installazione e rollback fra queste due root esatte hanno preservato p2 e le due copie GPT. Una ricevuta locale lega commit, versione firmware, ID di distribuzione e digest degli artefatti.

Il ritorno a rc1 usa l’immagine di partenza identificata dal digest `4cb2b09a16a3ba3b0f9bbebf76e040e0f8f77fe89ace5b6297e69f9dc7e3ae1c` e la normale procedura di soccorso. Per tornare alla stabile 1.90 verificare prima la disponibilità dei bundle schema 1 compatibili. Il nuovo helper non richiede stato da migrare. [Procedura di ritorno](../../contracts/workload-policy.md#ritorno-a-190)

La revisione usa Linux MD e le precedenze delle protezioni esistenti. Le misure disponibili lasciano fuori dalla candidata profili dinamici, nuovi controller, priorità I/O IDLE predefinita e limiti MD locali. Il confronto fisico con servizi concorrenti e la verifica a riposo del costo incrementale restano condizioni per proporre un nuovo attuatore.


## TS-419P+ · Installazione fisica della r2, 19 dicembre 2026

Il sistema di partenza era la prima 1.91-rc1. Prima della scrittura è stata verificata la copia della preparazione precedente e generato il recupero firmato per la direzione inversa. La confezione locale usa gzip livello 9. Il NAS ha controllato le firme, la root di partenza, il layout e la compatibilità prima del riavvio ordinato. RootFS1 ha eseguito la scrittura.

| Verifica | Esito |
| --- | --- |
| Identità della distribuzione | `b47d1c1`, sorgente `source.tar` SHA-256 `f7c53654aa6fd8afb182d74a653db3e6d1eec262471238ded8a437be57fc001e` |
| Nuovo avvio | `installed`, SHA-256 integrale di p1 uguale alla root r2 riportata sopra. Tutti gli 11 file del delta corrispondono. Il campo `current` della ricevuta era vuoto, quindi fa fede la lettura di p1. |
| Layout | Primi 34 e ultimi 33 settori GPT identici. p2 di stato e volume dati montati in lettura e scrittura. |
| RAID e dati | RAID1 con entrambi i membri, nessun degrado, contatore discrepanze e contatore errori ext4 a zero. Il PASS del check è quello storico. |
| Servizi | SMB, NFS, rTorrent, dashboard e SSH attivi. Ripristinati ReadyMedia e aMule senza modificare la preferenza di avvio manuale. |
| HTTPS | GET della pagina iniziale con il certificato esatto tramite il contesto TLS del Manager su Python 3.12.14 e 3.14.4, HTTP 200. La verifica generica della CA su 3.14.4 ha rifiutato il certificato per assenza di Authority Key Identifier. Nessun accesso amministrativo simulato. |

Il banco ha ripetuto l’audit sui 59 ingressi registrati nella root estratta, il test di avvio e dei percorsi esclusi, i test di supervisione e pianificazione e la riproduzione dei contatori. Il rollback della coppia esatta resta verificato in ARM926. Non è stato eseguito sul dispositivo in servizio.

### Reattività HTTPS durante copie locali

**Domanda di prova.** Quanto tempo impiega la pagina di ingresso della dashboard ad arrivare al PC mentre il NAS copia un file sullo stesso RAID1? Il confronto riguarda un lavoro isolato, su un solo TS-419P+ con r2, 512 MiB di RAM e MD in stato `idle`. L'attività abituale dei servizi rimane abilitata. Il test è esplorativo e non definisce soglie per attivare regolazioni dinamiche.

**Procedura.** Verificare che il volume di prova sia montato in lettura e scrittura, i due membri siano attivi, il contatore errori ext4 sia a zero e lo spazio libero superi 10 GiB. Su un percorso di prova riservato creare un file sintetico di 640 MiB di zeri con blocchi da 1 MiB e sincronizzazione finale. Eseguire quattro repliche per modalità in ordine `A B C C B A A C B B C A`. Ricontrollare le protezioni e lo stato dell'array prima di ogni replica.

- A misura per otto secondi la pagina senza la copia sintetica.
- B avvia `/usr/libexec/revival-work-exec ordinary /bin/dd if=synthetic of=copy bs=1M count=640 iflag=direct conv=fsync`.
- C cambia unicamente `ordinary` in `background`. A un secondo dall'avvio leggere il campo 19 di `/proc/PID/stat` sul processo dd.
- Alla fine di ogni copia controllare SHA-256 dell'output rispetto alla sequenza nota e rimuovere la copia. Rimuovere anche il file sintetico alla fine. Le verifiche SHA-256 avvengono fra le repliche, fuori dalle finestre di misura.

Il PC Linux usa Python 3.12.14 e apre una nuova connessione HTTPS per ogni GET di `/` sulla porta 8443, con CA del dispositivo e indirizzo verificati. Dopo una richiesta di riscaldamento esclusa, attende 450 ms tra la fine di una richiesta e l'inizio della successiva. La durata include TLS e lettura della risposta, senza autenticazione o rendering. Le richieste iniziate nella finestra sono comprese anche se terminano appena dopo la copia. Un solo flusso di sonde per volta. Le durate lato PC usano un orologio monotono e i segnali di inizio e fine trasmessi su una sessione SSH.

**Lettura dei risultati.** L'ingresso usa I/O diretto. L'uscita è bufferizzata con fsync finale. Nessuno svuotamento forzato delle cache. Le coppie di contatori prima e dopo sono le somme dei settori di lettura e scrittura sui due dischi, in unità da 512 byte, e includono l'attività concorrente. I percentili sono calcolati sul gruppo di richieste riuscite con il metodo del rango più vicino per eccesso. La colonna di intervallo mostra minimo e massimo dei quattro p95 distinti. Durata e velocità sono mediane per copia. [Campioni e contatori](r2-copy-https.json)

| Scenario | HTTP 200 | Errori | Mediana ms | p95 ms | p99 ms | p95 per replica ms | Copia s | MiB/s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A · Pagina senza copia | 68 | 0 | 9.7 | 21.4 | 35.7 | 20.9–35.7 | — | — |
| B · Copia ordinaria | 172 | 0 | 14.5 | 47.3 | 63.6 | 43.8–49.0 | 20.45 | 31.30 |
| C · Copia in background | 205 | 0 | 14.0 | 37.9 | 69.7 | 32.9–49.3 | 24.18 | 26.49 |

**Esito.** Otto copie verificate su otto, per 5 GiB totali, e 445 risposte HTTP 200. I contatori fisici sono avanzati di almeno 640 MiB in lettura e 1.280 MiB in scrittura aggregata per copia. Il processo di copia ha mostrato nice 0 in B e +5 in C in tutte le repliche. Il campione passivo del NAS ha riportato entrambi i membri dell’array anche durante il carico. Terminata la prova, i file sintetici risultano rimossi, i sette servizi sono attivi, l’array è sano e il contatore errori ext4 è a zero.

**Interpretazione.** Da B a C il p95 aggregato scende di 9,4 ms (19,9%), ma il p99 sale di 6,1 ms e il massimo passa da 72,5 a 159,5 ms. La durata mediana della copia aumenta di 3,74 secondi (18,3%). Gli intervalli dei p95 delle repliche si sovrappongono. La misura conferma che il launcher applica la classe richiesta e che la copia progredisce. Non dimostra un vantaggio costante per l’utente. Conserviamo il comportamento ordinario come default e il background per lavori isolati che lo richiedono.

Le finestre includono l’attività dei servizi già avviati. Cambiamenti della cache, del carico e della collocazione fisica delle copie possono contribuire alla dispersione. Questa prova non isola letture e scritture, non misura il rendering della dashboard autenticata e non qualifica copie SMB/NFS/SFTP, streaming concorrente con un check MD reale, recheck dei download, profili dinamici o consumo a riposo.

### TS-419P+ · Finestra alternata di 10 minuti, 19 dicembre 2026

Il test fisico sulla r2 ha usato dati sintetici e client LAN. Il RAID1 è rimasto inattivo. La finestra costituisce il riferimento per ripetere lo stesso carico durante un turno ordinario di verifica RAID o di SMART. L'audit aggiornato controlla la presenza del tick condiviso dalle tre manutenzioni. Questa correzione appartiene alla build e alla CI.

| Fase | Durata | Richieste di telemetria autenticata | p50 | p95 |
| --- | ---: | ---: | ---: | ---: |
| DLNA e dashboard | 2 min | 40 | 433 ms | 873 ms |
| DLNA, copia SMB cifrata e File Manager | 4 min | 80 | 854 ms | 1.806 ms |
| DLNA e Download Station | 4 min | 80 | 415 ms | 1.002 ms |

Il client ha ricevuto e decodificato l'intero video sintetico da 644,6 MiB in 600,007 s. SHA-256 corrispondente. Durante la seconda fase una copia SMB da 644,6 MiB ha mantenuto 3,75 MiB/s con SHA-256 corrispondente. Elenco, creazione, rinomina e rimozione della cartella di prova sono riusciti. Una prova preliminare separata ha verificato la stessa copia SMB senza streaming a 3,42 MiB/s, prima di ricevere un HTTP 503 dal File Manager. Nella finestra alternata le operazioni registrate hanno restituito esito positivo.

Download Station ha scaricato 20 MiB e servito 28,7 MiB a due peer sintetici locali. I due file sono stati verificati con SHA-256 sul NAS. Il peer di upload ha verificato un ciclo completo di lettura. Il contatore del peer di download ha registrato 34 riconnessioni complessive e il tracciato non distingue quelle successive al completamento. Nei campioni ai confini delle fasi MemAvailable era compresa fra 427.548 e 429.844 KiB. La CPU totale attiva è stata dell'83,6% nella fase SMB e del 46,3% nella fase Download Station. I membri SATA erano a 26–27 °C. Nessuna degradazione RAID, discrepanza o errore ext4 osservato.

La pianificazione ordinaria è stata ripristinata prima dell'avvio della finestra e il turno RAID aggiuntivo non è partito. Dopo la prova sono stati rimossi la condivisione, i file e le due sessioni torrent, e l'accesso temporaneo è stato revocato. Il campione comprende una replica da 10 minuti, con richieste HTTPS di telemetria e riproduzione DLNA decodificata dal client. La campagna precedente misurava la pagina HTTPS e copie locali. I due banchi misurano operazioni differenti.

### TS-419P+ · Ripetizione con verifica RAID attiva sulla r2

Il carico alternato è stato ripetuto con il check MD avviato esplicitamente per la prova. Il primo tentativo ha perso l’attribuzione nell’osservatore appena dopo l’avvio MD. Il check ha continuato a lavorare. Durante il ripristino delle impostazioni di prova, Samba si è fermato e la protezione del montaggio ha rifiutato il riavvio richiesto a check in corso. È ripartito dopo che il check di prova è stato fermato. Al secondo tentativo Samba era già avviato e l'osservazione passiva ha permesso di misurare sei minuti con `sync_action=check`.

| Fase | p95 senza check | p95 con check | Campioni senza/con check |
| --- | ---: | ---: | ---: |
| DLNA e telemetria autenticata | 873 ms | 1.426 ms | 40 / 40 |
| DLNA, SMB cifrato, File Manager e telemetria autenticata | 1.806 ms | 3.135 ms | 80 / 79 |

La copia SMB ha ricevuto circa 480 MiB in 239 secondi di sovrapposizione con il check, pari a circa 2,0 MiB/s. La copia si è conclusa dopo l'interruzione del check con SHA-256 corrispondente. Il riferimento a RAID inattivo era 3,75 MiB/s per la copia completa. L’elenco del File Manager ha restituito tre volte HTTP 503 `volume_unavailable` in presenza del check. La terza fase DLNA e Download Station è iniziata dopo l’interruzione del check. Le misure coprono un confronto esplorativo su due finestre e non consentono di stimare il tempo di completamento del check o l'effetto di un diverso limite di velocità MD.

La prova è terminata con la cancellazione del solo check di test, con offset del check riportato al valore iniziale verificato. Il RAID1 è tornato sano e inattivo, con zero discrepanze osservate e zero errori ext4. I servizi e la pianificazione ordinaria sono stati ripristinati e i dati e gli accessi sintetici sono stati rimossi. Un’interruzione controllata non costituisce un esito di verifica del RAID.

## Revisione tecnica r3 · Qualificazione host e ARM926

| Area | Riscontro |
| --- | --- |
| Audit della rootfs | Quattro job riconosciuti nel profilo completo. Rifiutata sia l’assenza del solo tick di manutenzione sia l’assenza di tutti i job. Profilo minimale senza overlay accettato. |
| Osservatore MD | Un check completo con esito attribuito e 20 copie ext4 verificate durante l’avanzamento. Quattro cancellazioni di check propri con `sync_min` ripristinato a zero, nei quattro casi di mount sysfs. Un check subentrato e un check con richiesta scaduta sono proseguiti senza attribuzione. |
| Samba | Con check sano in corso, rifiutate prima dell'arresto le modifiche che richiedono riavvio. Connessioni esistenti e nuove hanno trasferito dati. A array inattivo, modifica e revoca si applicano. Con avvio fallito nel banco, ripristinata la condivisione precedente. |
| NFS e rTorrent | Fixture dei gestori con riavvio impedito. Processo e impostazioni correnti conservati. La rimozione dell’export NFS attivo e l’arresto di rTorrent restano disponibili. |
| File Manager | Riprodotto il 503 della r2 sul volume sano in `check`. La r3 consente letture e modifiche autorizzate durante `check` e nega l’accesso durante `repair`. Verificati permessi, contesa del lock e operazioni atomiche sul volume. |
| Dashboard | Passati in Firefox i test di impostazioni, permessi delle cartelle e login. |
| Immagine finale | Undici file aggiornati e controllo ext4 passato. La root assemblata ha superato l’audit e 15 verifiche HTTPS native. Preparazione SWUpdate firmata con chiavi di prova, installazione e ritorno alla r2 tramite soccorso ARM926. La GPT e la partizione di stato sono risultate identiche. |

L’osservatore abbina l’avvio del worker alla richiesta su `sync_action` e all’inizio di `sync_completed`. Se mancano evidenze coerenti all’avvio o al completamento, l’esito resta da verificare. Dopo un annullamento confermato, un offset ambiguo rimane intatto. Il kernel non assegna un identificativo atomico dell’operazione che permetta di escludere tutte le corse con comandi MD eseguiti direttamente da un altro processo privilegiato. [Linux MD](https://docs.kernel.org/6.12/admin-guide/md.html) · [Implementazione Linux 6.12.119](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/md.c)

La root r3 locale riusa l’immagine di laboratorio r2 e introduce il delta di servizi, osservatore e dashboard. Le prove ARM926 verificano il comportamento del software su un RAID1 virtuale. La campagna successiva sul TS-419P+ misura latenza, avanzamento MD e throughput dei servizi sulla r3 installata. [Confronto fisico dei limiti MD](md-check-limits.md) · [Controlli e condizioni di adozione](../storage-native/workload.md#condizioni-per-introdurre-controlli)

## TS-419P+ · Installazione fisica della r3, 19 dicembre 2026

Il candidato `a0293d6` è stato assemblato nel laboratorio locale e trasferito come bundle privato firmato, con la r2 come root di partenza e di recupero. SWUpdate ha riconosciuto le firme, le due root e la compatibilità della configurazione Samba. Dopo il riavvio ordinato, la SHA-256 integrale di p1 era `413d575b91b29f64b27ed91e7b89fe8dea033c3cdaa856d5dc831cda0cc590e6` e tutti gli undici file modificati corrispondevano. I primi 34 e gli ultimi 33 settori della GPT sono risultati identici.

La partizione di stato era disponibile e il RAID1 era sano, con zero discrepanze e zero errori ext4. Dashboard autenticata, SSH, SMB, NFS e rTorrent operativi. ReadyMedia e aMule sono stati riavviati con le preferenze di avvio manuale già presenti. Il bundle inverso firmato resta custodito localmente. Il ritorno alla r2 è stato provato su ARM926.

La prova successiva ha confrontato cinque limiti di velocità del check con SMB, NFS, DLNA e telemetria attivi. [Confronto fisico dei limiti MD](md-check-limits.md)

## Concorrenza SMB e storage dopo la r3

Il banco SMB confronta il comportamento del client ordinario con la riproduzione storica a timeout ridotto. La campagna storage parte dalla stessa root e usa un banco separato per distinguere il contributo di Linux MD e delle code a blocchi. Il metodo per misurare il costo per MiB si applica ai controlli sul NAS e ai futuri confronti con peer LAN. [Qualifica SMB](smb-server-qualification.md) · [Piano della concorrenza storage](storage-concurrency-plan.md) · [Qualifica delle geometrie in ARM926](storage-concurrency-qualification.md) · [Costo I/O e confronto LAN](io-cost-method.md)

Lo sviluppo successivo sulla base r3 estende le personalità MD e l’ammissione della manutenzione ai volumi registrati. [Contratto per volume, build e prove](storage-volume-maintenance.md)

Il laboratorio ha confrontato il check RAID a profondità 4 con il comportamento nativo in ARM926. La correzione della contabilità MD al tick zero ha un dossier e una fixture propri. [Confronto delle build MD](storage-md-depth4.md) · [Contabilità dei cloni MD](storage-md-accounting.md)

La r4 integra i volumi gestiti, le due modifiche MD e il nuovo registro delle patch del kernel. La qualificazione comprende tre immagini con moduli MD distinti e il recupero firmato verso la r3. [Qualificazione r4](storage-r4.md) · [Registro del kernel Revival](../../../kernel/README.md)

La candidata di sviluppo basata sulla r4 estende il recupero all’avvio ai volumi registrati con tutti i membri verificati. Il banco ARM926 verifica il percorso di recupero, il ripristino del mount e l’integrità dei dati sulle geometrie supportate. [Recupero automatico dopo un arresto imprevisto](storage-boot-recovery.md)
