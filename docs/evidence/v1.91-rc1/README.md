# Revival OS 1.91-rc1 · Evidenze della preview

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
