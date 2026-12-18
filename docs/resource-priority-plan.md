# Priorità delle attività di sistema · 1.91

Il lavoro sperimentale è partito da 1.90 e ha raggiunto la prima distribuzione 1.91-rc1. La revisione tecnica r2 continua sullo stesso ramo con etichetta firmware 1.91-rc1. [Inventario e prove](evidence/storage-native/workload.md) · [Identità della distribuzione](releases/v1.91-rc1.md#revisione-tecnica-r2) La manutenzione mantiene una sola coda con esito verificabile. Il ciclo di avvio delle applicazioni applica le dichiarazioni dei pacchetti compatibili. Il coordinamento avviene nei punti in cui Revival conosce il lavoro, le sue dipendenze e il proprietario dell’operazione.

## Evidenze di partenza

- Il check fisico del turno del 15 dicembre 2026 è partito il 16 alle 04:56 CET durante lo streaming DLNA. Linux MD e il registro Revival attestano il completamento alle 18:46 CET, con zero discrepanze. Il confronto controllato con trasferimenti sostenuti resta da fare.
- Il TS-419P+ in servizio monta Linux 6.12.119. Le code dei due dischi SATA usano `mq-deadline`. I limiti osservati di MD sono 1.000 e 200.000 KiB/s, entrambi ereditati. PSI e i controller cgroup v2 risultano assenti dai percorsi standard. La configurazione compatta conservata nelle evidenze della piattaforma ha tali opzioni disabilitate.
- Nel banco ARM926 la priorità I/O IDLE ha ridotto il p95 del lettore da 395 a 66 ms, mentre il lavoro di fondo è passato in una prova da 4 a 11 s. Il banco ReadyMedia fisico ha prodotto effetti misti sul p95, sul p99 e sulla durata dello scanner. L’adozione predefinita richiede un beneficio fisico ripetibile. [Rapporto I/O applicativo](evidence/storage-native/application-ioprio.md)
- QNAP usa una priorità operativa per le operazioni RAID. TrueNAS raccomanda di separare i self-test SMART dallo scrub. `mdcheck` offre un precedente per le scansioni per finestre con ripresa. Linux MD dispone già di limiti per array e riconosce I/O concorrente. [QTS](https://docs.qnap.com/operating-system/qts/5.2.x/en-us/storage-global-settings-AB743D00.html) · [TrueNAS](https://www.truenas.com/docs/scale/25.04/scaletutorials/dataprotection/smarttestsscale/) · [mdcheck](https://kernel.googlesource.com/pub/scm/utils/mdadm/mdadm/+/refs/heads/master/misc/mdcheck) · [Linux MD](https://docs.kernel.org/6.12/admin-guide/md.html)

## Responsabilità e precedenze

Le sei classi definiscono precedenze e responsabilità. La classe di un lavoro riguarda l’operazione effettiva. Ogni risorsa usa la propria interfaccia Linux.

| Classe | Lavori | Responsabile e meccanismo |
| --- | --- | --- |
| P0 | Protezione termica e hardware, emergenze, arresto sicuro | Guardian, sensori e protezione storage esistenti. Precedenza a ogni profilo. |
| P1 | Recupero RAID, rebuild, sostituzione, assemblaggio e ripristino | Linux MD e operazioni storage esistenti. Controllo dell’identità e lock di topologia. |
| P2 | SMB, NFS, SFTP, HTTPS, streaming, dashboard e trasferimenti ordinari | Gestori dei servizi esistenti. Avvio, richieste e protocolli nel percorso ordinario. |
| P3 | Monitoraggio SMART passivo, stato, temperature di routine e diagnostica | Cache e campionatori esistenti. Dati di protezione disponibili anche durante una scansione. |
| P4 | Check RAID e self-test SMART | Scheduler, osservatore MD e firmware ATA. Carico, arretrati, copertura e attribuzione esistenti. |
| P5 | Indicizzazione, miniature, elaborazioni e verifiche applicative differibili | Entry point affidabili con lavoro isolabile. Priorità CPU relativa e valutazione separata dell’I/O. |

P2 e P5 possono coesistere nella stessa applicazione. ReadyMedia può assegnare una priorità allo scanner separato lasciando allo streamer la propria. Il recheck di rTorrent e l’hashing aMule richiedono emittenti I/O e confini di lavoro provati prima di applicare una priorità temporanea. Processi esterni al ciclo dei pacchetti e kernel thread conservano i meccanismi dei loro servizi.

### Regole di concorrenza

| Operazioni su risorse condivise | Decisione |
| --- | --- |
| Streaming e trasferimenti ordinari durante il check RAID | Compatibili durante uno stato sano. Linux MD arbitra l’I/O. Misurare connessioni già aperte e nuove, letture e scritture. |
| Self-test SMART e check RAID | Un solo lavoro sul primario, compresi i test esterni osservati. Preservare il PASS di un membro quando rimane da controllare l’altro. |
| Indicizzazione completa o recheck applicativo e check RAID | Valutare il carico dei worker e applicare le ammissioni già qualificate. Misurare il servizio e la durata del lavoro prima di aggiungere esclusioni. |
| Recovery, rebuild, sostituzione o emergenza con manutenzione preventiva | Recupero e protezioni hanno precedenza. Per ogni azione che modifica lo stato verificare identità, proprietà e protezioni al momento della decisione. |
| Risorse fisiche indipendenti | Usare l’identità dei membri. I vincoli comuni di CPU, RAM e protezione restano di macchina. Il pianificatore attuale copre il primario supportato. |

Il turno ha una data, una finestra preferita, un’età, un motivo di rinvio e un esito verificato. L’età favorisce una riprova del lavoro arretrato; la disponibilità reale dei dischi e le protezioni restano vincolanti. La dashboard espone l’arretrato e il motivo. I criteri di attribuzione restano validi anche in presenza di azioni MD esterne e dopo perdita dello stato di osservazione.

## Architettura scelta

**Estendere lo scheduler e il ciclo applicativo esistenti.** Usare il tick esistente per pubblicare un campione passivo in RAM, il watcher MD per l’evidenza di completamento, i launcher applicativi per l’ereditarietà. L’osservazione legge contatori del kernel e riutilizza la topologia nota. Il piano di ammissione e l’esito verificato conservano il loro contratto e registro. La dashboard usa la telemetria già ricevuta.

La cadenza attuale di cinque minuti è adatta alle decisioni di ammissione e all’osservazione media. Un controllo rapido di QoS richiederebbe una fonte di eventi qualificata e la misura del ritardo che si vuole correggere. Prima scelta per quel caso è un attuatore nativo o un evento nel proprietario del lavoro. Un demone separato ha senso solo se il banco mostra un requisito temporale che tali percorsi non rispettano e un costo accettabile sul Kirkwood.

### Osservazione e attuatori

| Risorsa | Candidata 1.91-rc1 | Condizione per la promozione |
| --- | --- | --- |
| CPU | Campioni cumulativi. Priorità solo riducibile per pacchetti che dichiarano lavoro di fondo in un processo delimitato. | Verificare figli, isolamento dei servizi e progresso P5 sotto carico. |
| I/O applicativo | Osservazione separata dal controllo. Le policy qualificate dei singoli servizi mantengono il proprio contratto. | Classe IDLE solo sui veri emittenti, con risultati fisici su latenza, avanzamento e durata. |
| I/O Linux MD | Limiti ereditati dal sistema. Il pannello può esporre la velocità campionata del check. | A/B con I/O realmente conteso. Se il beneficio è ripetibile, limite locale al check, minimo di progresso osservato, ripristino verificato anche dopo errore e riavvio. |
| RAM | Memoria disponibile e PSI dove già esposto. | Intervenire sulle ammissioni P5 solo dopo misure di pressione e impatto. Eventuali controller richiedono verifica di reclaim, writeback e overhead. |
| Rete | Contatori già esistenti come evidenza di carico, protezioni e ammissioni esistenti. | Limiti solo tramite opzioni native di un lavoro identificato e con vantaggio ripetibile per i servizi. |
| Temperatura | Fonti di protezione esistenti, con verifica di freschezza. | Le protezioni mantengono la precedenza e la responsabilità. |

La saturazione dei membri durante un check è compatibile con un NAS poco usato. Il campione distingue pressione e attività di manutenzione senza attribuire la contesa a un servizio quando mancano dati causali. Per una futura politica Idle/Normal/Busy/Critical servono più campioni coerenti, isteresi, tempi minimi di permanenza, un limite alle modifiche e prove di progresso. In 1.91-rc1 i campioni sono informativi.

### Contratto applicativo

Il manifest firmato versione 2 aggiunge una dichiarazione tipizzata per il carico ordinario o di fondo. La validazione compete al gestore già responsabile per ABI, profilo, firma e ciclo di vita. Il valore ordinario conserva le priorità ereditate. Il percorso Buildroot standard usa l’ereditarietà di init. Il launcher per i job isolati e i profili dei pacchetti ammessi riusano la stessa definizione delle classi. Le dichiarazioni dei worker passano per una corrispondenza esplicita con punti di avvio fidati. Il pacchetto può cedere priorità, mentre classi protette, controller, comandi e privilegi appartengono al sistema.

Le installazioni che usano il manifest precedente continuano a usare i propri launcher e priorità. Installazione, aggiornamento e rollback spostano i metadati insieme al payload. Disinstallazione e rifiuto di un bundle devono lasciare i dati dell’utente e l’eventuale versione attiva nello stato previsto dal gestore. Il pilota ReadyMedia conserva la separazione fra traffico DLNA e scanner. Un worker che condivide processo e code di un servizio interattivo richiede una qualifica indipendente.

### Piattaforme e profili

Il contratto delle applicazioni è indipendente dai controller. Il TS-419P+ usa la modalità nativa minimale. Sulle piattaforme che espongono cgroup v2, verificare gli effetti dei controller nella topologia reale, l’eredità dei figli, la terminazione dei processi e la pulizia dopo aggiornamento. Il supporto di un file di controllo va qualificato con lo scheduler a blocchi, con filesystems e con I/O accodato e writeback. PSI viene utilizzato come fonte se già disponibile. [cgroup v2](https://docs.kernel.org/6.12/admin-guide/cgroup-v2.html) · [PSI](https://docs.kernel.org/6.12/accounting/psi.html)

Balanced è il comportamento di riferimento. Service First e Maintenance First diventano opzioni della dashboard quando una differenza di comportamento è verificata fisicamente. L’interfaccia mostrerà il limite effettivamente applicato, una decisione con il suo motivo, l’avanzamento e un’eventuale stima basata su una velocità sufficientemente stabile. La politica deve conservare priorità di protezione e recupero in ogni profilo.

## Fasi e criteri di chiusura

| Fase | Lavoro e consegna | Criteri |
| --- | --- | --- |
| M0 · Inventario | Mappare schedulazioni, fan e protezioni, supervision, pacchetti, kernel, MD e I/O applicativo. Confrontare 1.90 con il NAS e con le fixture. | Proprietario unico per ciascuna azione, comandi attivi e capacità effettive identificati. |
| M1 · Contratto | Fissare classi, identità delle risorse e compatibilità della dichiarazione firmata. Verificare sorgenti e configurazioni native. | Il manifest può soltanto cedere priorità. Manifest legacy e pacchetti non supportati hanno un percorso definito. |
| M2 · Ammissione | Riesaminare lock, precondizioni, conflitti, recovery, rinnovo dei turni e proprietà MD/SMART. | Avvio e rollback conservano i registri. Errori o eventi esterni non producono un falso PASS. Un turno differito resta riconoscibile. |
| M3 · Osservazione | Integrare campione e pannello nel tick e nella telemetria esistenti. Verificare baseline con sorgenti, browser e ARM926. | Nessun nuovo ciclo persistente. Snapshot atomico, limiti dimensionali, dato scaduto o indefinito riconosciuto, assenza di letture sui membri. |
| M4 · Misure fisiche | A/B su file sintetici, connessioni attive e nuove, servizi in isolamento e sotto concorrenza. Campioni bilanciati, checksum e repliche. | Registrare p95/p99, throughput, avanzamento e durata del check, CPU totale/MiB, memoria, I/O fisico e risvegli. Confrontare effetti e dispersione. |
| M5 · Attuazione | Attivare selettivamente il meccanismo più piccolo che risolve il problema misurato e verificare i fallback. | Nessun falso attributo o risultato. Progresso sotto carico sostenuto, limite rimosso dopo stop/errore/riavvio, servizi verificati e protezioni prioritarie. |
| M6 · Operatività | Profili e stima solo per attuatori comprovati. Collaudo installazione, aggiornamento e rollback con candidati identificati da SHA-256. | Review incrociata, matrice documentata, rapporti distinti per host, ARM926 e dispositivo fisico. |

Per M4 utilizzare un flusso DLNA e copie SMB/NFS/SFTP prolungate con working set maggiore della RAM e contatori disco comprovati. Confrontare servizio isolato, servizio con check nativo e, solo se il primo confronto evidenzia un costo, servizio con limite locale. Controllare anche check isolato, backlog SMART, indicizzazione e procedure di shutdown. Usare emulazione per sostituzione, blocchi di protezione, interruzione, ripresa e passaggio a recovery. Su hardware, le prove modificative richiedono volumi di prova e un perimetro di collaudo concordato.

1. Stabilire prima della prova una soglia di latenza del servizio e un tempo massimo per il turno sotto carico rappresentativo. Usare almeno quattro repliche bilanciate per modalità e distinguere cache, I/O fisico e carichi concorrenti. Pubblicare distribuzione, ordine e parametri del banco.
2. Verificare che aumenti l’avanzamento durante i periodi liberi e che, con contesa sostenuta, resti misurabile. Un progresso assente o insufficiente deve essere visibile come attesa o ritardo, conservando il turno e il suo motivo. Separare blocchi di protezione e saturazione delle risorse.
3. Esercitare perdita del campionatore, crash durante un cambio di profilo, azioni MD esterne e sostituzione dei membri. L’attuatore può ripristinare il limite che ha effettivamente acquisito solo con identità verificata e con il contratto di proprietà stabilito. Conservare limiti amministrativi preesistenti.
4. Rieseguire la matrice su almeno una piattaforma dotata dei controller che si intende usare. Una proprietà verificata in ARM926 o su un’altra combinazione di filesystem e coda resta attribuita al suo banco.

La ripresa per segmenti può ridurre il costo di NAS spesso spenti. Prima dell’adozione deve garantire identità di array e membri, intervalli senza buchi, conservazione delle discrepanze quando il contatore MD viene azzerato e comprensione dell’ownership dopo riavvio. Le prove 1.90rc2 hanno qualificato la catena continua e la riprova del turno. La revisione r2 verifica queste garanzie sul percorso attuale e conserva i limiti MD nativi. [Audit manutenzioni](evidence/storage-native/maintenance-audit.md)
