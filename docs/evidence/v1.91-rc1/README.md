# Revival OS 1.91-rc1 · Evidenze della candidata locale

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
