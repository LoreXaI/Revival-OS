# Aree private sul volume dati

**Candidata sperimentale 1.91.** Verificata sul TS-419P+ con SMB3 cifrato. La funzione è opzionale e resta fuori dalla stabile. Il [riepilogo delle concessioni](accounts.md) è aggiornabile separatamente. La sua installazione non attiva le aree private.

## Quale accesso viene concesso

L'unità di autorizzazione è un gruppo Linux gestito con GID stabile. Per accedere via SMB occorrono un account Linux attivo collegato a Samba, l'appartenenza corrente al gruppo e la pubblicazione esplicita dell'area. Per un'area personale occorre un gruppo con un solo membro. Aggiungere un secondo membro gli permette di leggere anche i dati precedenti del gruppo. L'UID sui nuovi file identifica l'autore Linux. Il proprietario di un file non riceve per questo un'eccezione alla revoca della condivisione.

| Percorso | Identità e decisione |
|---|---|
| Condivisioni Samba preesistenti | Le regole ordinarie rimangono in vigore, compreso l'uso dell'identità condivisa dove previsto. |
| Condivisione privata | SMB cifrato, elenco esplicito degli utenti, UID dell'autore e gruppo tecnico di attraversamento. Il gruppo collaborativo viene ereditato dalla directory con setgid. |
| Esplora file | Il catalogo delle radici esclude i privati. Il ruolo amministrativo amplia le radici ordinarie. L'operazione sul filesystem avviene nel processo con privilegi ridotti. |
| NFS | L'export ordinario dell'intero RAID conserva la propria configurazione. Il nome dell'ingresso protetto può comparire nell'elenco della radice. L'anonimo del servizio non deve poterlo attraversare. |
| Servizi e pacchetti | L'identità di servizio non deve avere il gruppo tecnico, i gruppi dei dati privati, descrittori già aperti sulle aree o una vista alternativa del contenuto. |
| Amministrazione di sistema | Il titolare di accesso privilegiato al sistema operativo e il codice che gestisce il volume sono parte della base fidata. Queste regole non cifrano i dati a riposo e non proteggono da un amministratore di sistema con privilegi completi. |

Una condivisione superiore può conservare il diritto di scrittura. Non basta quindi togliere il diritto di lettura sul figlio. Occorre anche impedire la sostituzione del punto di ingresso. Il controllo si applica al percorso reale, indipendentemente da come il client visualizza i nomi.

## Vincoli del filesystem

La destinazione è l'ext4 esistente di MD, senza secondo mount né disco aggiuntivo. La configurazione risolta H3 esaminata ha impronta SHA-256 `e6f1dd0846f208efe38330dc95c6bc0ce3b46c450e68a847b108ae424d547d06`. Ha ext4 come modulo, senza `CONFIG_EXT4_FS_POSIX_ACL`, `CONFIG_TMPFS_POSIX_ACL`, `CONFIG_NFSD_V3_ACL` e `CONFIG_BLK_DEV_LOOP`. Un ext4 su file in RAM non è disponibile con questa build. Il kernel ARM926 di prova ha supporto ACL. Per questo la prova controlla l'assenza di ACL di accesso e predefinite sulle directory gestite. Una versione futura potrà valutare ACL per concessioni più fini dopo aver verificato ereditarietà, maschere, revoca e ritorno a un kernel che non le interpreta.

| Oggetto nuovo relativo alla radice dati | Proprietario | Modo | Funzione |
|---|---|---|---|
| `.revival:private` | `root:_rvprivate` | `0710` | Il GID 457 consente il transito senza elenco. Il flag immutabile ext4 protegge la voce anche dalla rimozione attraverso il padre. |
| `.revival:private/areas` | `root:root` | `0711` | Contenitore amministrato internamente. |
| `areas/g<GID>` | `root:<gruppo>` | `2770` | L'appartenenza supplementare autorizza il gruppo a operare nel sottoalbero. |
| Nuove sottodirectory e file via SMB | `<autore>:<gruppo>` | `2770` e `0660` | Ereditarietà del GID, senza accesso agli altri utenti. |

Il gruppo tecnico è vuoto per costruzione. Solo le condivisioni private ricevono `force group = _rvprivate`. Non si aggiungono membri permanenti e non si forza l'utente di servizio sulle aree. Il servizio non offre la modifica delle ACL Windows su questa pubblicazione. Oltre ai modi Unix, la protezione richiede il flag immutabile e gli attributi estesi `trusted.*` di ext4. Un nome prevedibile o un UID corretto da soli non autorizzano l'adozione di una directory.

## Preparazione e gestione

1. Verificare in laboratorio che il firmware finale contenga un solo gruppo tecnico, nessun membro e nessun account con quel gruppo primario. Verificare la radice del volume effettivamente montato, i permessi di attraversamento, le opzioni e la disponibilità degli attributi estesi. Se manca un prerequisito, lasciare indisponibile la funzione. Non cambiare i permessi della radice esistente.
2. La preparazione iniziale è un'operazione esplicita sotto i blocchi di transizione del volume e dei servizi. Il comando sperimentale `prepare-private` del coordinatore RAID non è un'operazione di avvio, di lettura del pannello o di creazione automatica al rilevamento del disco. Verificare che non vi siano scrittori né accessi concorrenti prima della predisposizione.
3. La procedura crea solo oggetti nuovi. Rifiuta una destinazione preesistente, registra attributi su descrittori controllati, pubblica senza sostituzione e verifica identità di mount, inode e sigilli. Una creazione interrotta richiede una verifica amministrativa. Nessuna cancellazione automatica per nome, importazione di cartelle esistenti o modifica ricorsiva.
4. In **Permessi per cartella** scegliere il gruppo e la concessione. Il server ricontrolla revisione, nome e GID. Un cambio concorrente richiede di rileggere il catalogo. Il limite di sei aree tiene conto del budget di risposta dell'interfaccia. La disattivazione conserva il contenuto e la registrazione. Non libera uno slot.
5. Prima di considerare effettiva una revoca, verificare sia una sessione già connessa sia una nuova connessione. La disattivazione non cancella le copie già lette da un client. La sola lettura del volume prevale sulla scrittura concessa.

## Creazione interrotta e recupero

La policy privata risiede in `samba/private-areas-v1.json` sulla partizione di stato. Il file appartiene a root, con modo `0600`. La sostituzione atomica avviene sotto blocco con sincronizzazione del file e della directory. La configurazione ordinaria continua a usare `shares.json`. Un catalogo privato illeggibile al caricamento rende indisponibili le sole aree private e impedisce modifiche alla loro policy. Per le sessioni già aperte verificare anche la cessazione del servizio precedente. Una modifica esterna del catalogo non è un meccanismo di revoca.

| Punto di interruzione | Comportamento e decisione |
|---|---|
| Prima del nome finale della radice | Fermare la procedura e inventariare gli eventuali oggetti temporanei. Non adottare o rimuovere una directory in base al nome. |
| Dopo la rinomina della radice, prima del flag immutabile | L’operatore può valutare `reconcile-private` sotto gli stessi blocchi di alimentazione, RAID e servizi. Servono un volume verificato, nessun catalogo, solo il contenitore vuoto, identità, modi e due sigilli concordi. Nessun recupero automatico. |
| Prima della pubblicazione di un gruppo | Il server salva l’intenzione in stato disattivato. La ripresa verifica identità e sigillo. Lo spazio temporaneo è privato di root. Un oggetto ambiguo richiede verifica manuale. |
| Intenzione rimasta senza oggetti | **Annulla creazione** richiede la revisione corrente e il nome e GID registrati. È disponibile anche dopo il ritiro del gruppo. Il server deve verificare su volume scrivibile l’assenza di entrambi i percorsi, temporaneo e finale. Non elimina file sul RAID. |
| Conflitto al ritorno da un altro firmware | La pubblicazione ordinaria resta attiva. L’area privata in conflitto è sospesa. Verificare nome e gruppo prima di eliminare il conflitto, perché la policy salvata può tornare operativa. |

La disattivazione conserva i dati. Un ritorno alla partizione di sistema precedente conserva lo stato su p2 e sul RAID, compresi i sigilli e gli identificativi. Salvare separatamente dati, metadati e stato amministrativo. La semplice copia dei contenuti non basta a ricostruire il vincolo al gruppo. Conservare il GID tecnico anche nella pianificazione di futuri aggiornamenti.

## Qualifica offline

La prova ARM926 usa una copia della radice della dashboard e due membri RAID1 sintetici. Il coordinatore RAID reale verifica i blocchi di alimentazione, startup e servizio multimediale. Il segnale termico è simulato. Il test di scrittura avvia Samba con una configurazione di laboratorio scrivibile e verifica l’UID e il gruppo sul file risultante. Non qualifica il passaggio a scrittura della scheda fisica.

| Percorso | Evidenza e limite |
|---|---|
| Samba | Accesso cifrato di un membro, sostituzione del membro, verifica con sessione già aperta e nuova sessione, disattivazione e riavvio a freddo. Il controllo sul padre scrivibile include la rinomina e rimozione di una directory ordinaria. |
| Aggiornamento e ritorno | A guest spento cambia solo la partizione di sistema. La versione precedente può riscrivere, rimuovere e ricreare la configurazione delle pubblicazioni ordinarie, anche usando lo stesso nome. Il file privato deve restare inaccessibile dalla pubblicazione ordinaria. Alla risoluzione del conflitto se ne confronta il contenuto. |
| Esplora file | Controllo sul percorso ordinario per un amministratore della dashboard e un membro collegato. Entrambi esclusi dall’area privata. |
| SFTP e NFSv3 | Due prove distinte su strutture sintetiche equivalenti. SFTP sull’intero volume esclude anche l’autore senza gruppo tecnico. Il server NFS nel guest usa un unico export con `all_squash` e identità 1000:1000. Il nome è visibile, lettura del file ed elenco interno sono negati. |
| Applicazioni | Prova di accesso con identità di servizio e verifica del launcher, compresi chiusura dei descrittori e mantenimento del solo blocco multimediale previsto. Il [contratto dei pacchetti](https://github.com/LoreXaI/Revival-OS/blob/dc10323db91f74748edb7784e5eeec8dced5c940/buildroot/full-system/apps/PRIVATE-AREAS.md) vale anche per nuovi profili. Restano da verificare i processi completi e i percorsi pubblicati dai singoli servizi. |

La regressione ordinaria comprende dieci controlli con l’immagine di partenza e i componenti aggiornati. La prova principale delle aree comprende tredici controlli. Una prova aggiuntiva su copia separata forza l’uscita del solo programma di laboratorio dopo la rinomina esclusiva della radice e prima del flag immutabile. La seconda preparazione viene rifiutata. Il comando esplicito di recupero completa la protezione. Nella stessa copia il firmware precedente riusa il nome privato come nome della primaria. Al ritorno, la primaria continua a funzionare e il contenuto privato rimane escluso. L’iniezione del guasto non fa parte dell’immagine H3.

Un secondo profilo di dieci controlli usa due soli account di prova collegati a Samba con concessione tramite gruppi e un gruppo dedicato. L’opzione `--private-groups-only` verifica il diniego sulla principale per entrambi, la scrittura privata del membro, la revoca a sessione aperta, il trasferimento dell’accesso, la disattivazione e il ritiro dei due collegamenti SMB. Le due build della partizione di sistema coincidono. Il controllo indipendente ha confrontato gli undici file modificati con il materiale della build e la base già qualificata.

I test host con ASan e UBSan controllano il catalogo, i sigilli, i guasti di sincronizzazione, il recupero del flag immutabile e il rifiuto di mount ambigui. Il browser usa risposte sintetiche per distinguere indisponibilità, conflitto e annullamento. La prova con configurazione ampia occupa 31.020 dei 32.768 byte disponibili per la risposta.

### Costo misurato sull’host

Mediane di cinque serie di 100 chiamate, in microsecondi di CPU per chiamata. Le identità e la disponibilità del volume sono simulate. Ogni riga riguarda la sola costruzione del frammento di configurazione o della risposta JSON.

| Aree | Utenti | Configurazione | JSON |
|---:|---:|---:|---:|
| 0 | 1 | 0,15 | 0,54 |
| 1 | 1 | 0,86 | 6,65 |
| 6 | 32 | 86,16 | 112,38 |

Il picco di memoria residente finale dei processi di prova è compreso fra 4.020 e 4.108 KiB e include il programma di prova. Non misura la RAM incrementale sul NAS. Le misure su H3 sono riportate sotto, con un perimetro diverso. La funzione non aggiunge processi residenti.

[Esiti e limiti](evidence/private-areas/v1/checks.json) · [Misure CPU e memoria](evidence/private-areas/v1/cost.tsv) · [Provenienza e riproduzione](evidence/private-areas/v1/manifest.json) · [Impronte](evidence/private-areas/v1/SHA256SUMS.txt)

## Qualifica fisica sul TS-419P+

**Esito positivo per il percorso SMB privato su H3 e RAID1 esistente.** Il gruppo di prova era l'unico titolare di una nuova area. I due account Linux dedicati potevano ricevere diritti solo tramite gruppi. Nessuno dei due aveva una concessione sulla principale. Nessuna modifica ricorsiva ai dati ordinari, nessun cambio delle regole delle altre condivisioni.

### Installazione e servizio

La partizione di sistema è stata costruita due volte con lo stesso digest. Il soccorso ARM926 ha installato e ripristinato le immagini esatte, conservando GPT e p2. Sul NAS è stato eseguito il solo aggiornamento ordinario di andata, con un riavvio. Dopo l’archiviazione verificata del precedente lotto concluso, p2 aveva 176.384 KiB disponibili su 163.663 richiesti. Il kernel H3 e GPT sono rimasti invariati.

Il primo confronto dei file in uso si è fermato su `/etc/group`. La partizione coincideva integralmente con l’immagine. Dieci file erano identici anche in esecuzione. Per l’undicesimo, `S36revival-accounts` pubblica una vista in sola lettura. Il riscontro indipendente ha verificato il prefisso di sistema, le righe gestite, la revisione e l’unicità del GID 457 senza membri né utenti primari. L’esito iniziale è conservato. Non è stato ripetuto l’aggiornamento.

La prima predisposizione richiede una finestra di servizio. Rilevare le modalità correnti, verificare salute e attività dei membri, assenza di client e scrittori e disponibilità del ritorno. Sospendere ordinatamente i servizi interessati e prevedere il loro ripristino locale anche alla perdita del collegamento. Verificare che siano davvero fermi prima di predisporre l’area. Per NFS si controllano processi RPC, thread del server, stato di gestione ed export. Al ritorno verificare anche la modalità effettiva di ogni servizio.

| Arresto conservato | Riscontro |
|---|---|
| Prima dell’aggiornamento | I dischi erano passati in standby. La lettura rapida SMART ha restituito un esito positivo senza riattivarli. Dopo la lettura separata dei superblocchi MD di entrambi i membri sono stati attesi dati di salute aggiornati. Nessun cambio alla politica energetica. |
| Durante la prima pausa dei servizi | Il controllo iniziale dopo lo stop NFS ha restituito 25. I servizi sono tornati nelle modalità precedenti. Nessuna area o identità creata. La prova successiva ha usato i controlli nativi con attesa limitata e marcatori distinti. La causa esatta del primo residuo resta indeterminata. |

### Matrice e chiusura

| Prova fisica | Osservazione |
|---|---|
| Identità e isolamento | Diniego sulla principale per entrambi, diniego sull’area per il non membro. |
| Scrittura e lettura SMB3 cifrate | Un solo file sintetico di 65.536 byte. Digest concorde, UID Linux dell’autore, GID collaborativo ereditato, modo `0660`. |
| Passaggio in sola lettura | Lettura integra e scrittura negata. |
| Trasferimento dell’appartenenza | Il primo membro ha perso accesso sulla connessione già aperta e al nuovo collegamento. Il secondo ha letto gli stessi byte senza poterli modificare. Il test copre una nuova apertura del file sul collegamento preesistente. |
| Disattivazione | Pubblicazione disattivata, entrambi i login SMB revocati, entrambi gli account Linux bloccati, gruppo svuotato. Confronto delle policy ordinarie e delle altre identità superato. |

Le 19 fasi comprendono nove verifiche funzionali e sei operazioni di chiusura riuscite. Sul RAID rimangono la radice protetta immutabile, l’area disattivata e il file con digest invariato. Si conservano catalogo e identificativi. Il riscontro conclusivo ha trovato RAID1 `[UU]` inattivo, Samba S1 e NFS in lettura e scrittura, rTorrent in esecuzione e nessun client ordinario rilevato.

### Risorse e limiti

Il turno funzionale ha richiesto 163,97 s. La preparazione con arresto, ritorno e controllo dei servizi ha occupato 22,00 s. La richiesta di pubblicazione in scrittura ha impiegato 10,11 s, quella in sola lettura 7,56 s, il trasferimento del membro 4,76 s e la disattivazione 8,53 s. Sono tempi osservati dal coordinatore. La misura del trasferimento include anche la gestione del gruppo. La fase 13 include le fasi 11 e 12 e non va sommata a queste. La durata dell’indisponibilità effettiva del servizio non è isolata.

I contatori di sistema registrano 14.041 tick occupati su 16.397, esclusa l’attesa di I/O. La RAM disponibile passa da 478.260 a 478.968 KiB e la memoria residente del processo principale Samba da 13.548 a 13.540 KiB. I due estremi attraversano riavvii dei servizi. Comprendono il lavoro del sistema e dei controlli, senza un riferimento appaiato. Non permettono di stimare picchi o costo incrementale della funzione.

**Prima della stabile** restano il confronto a carico appaiato dei servizi, la verifica delle applicazioni complete e la copertura dei percorsi effettivamente abilitati sul profilo di distribuzione. Sul ferro sono state verificate le modalità di NFS e rTorrent al ritorno. I controlli di accesso NFS, SFTP ed Esplora file, le prove di guasto, il ritorno alla versione precedente e il riavvio con un’area già popolata restano attestati nei guest. L’attivazione della funzione richiede sempre una predisposizione esplicita.

[Controlli e arresti](evidence/private-areas/h3-v1/checks.json) · [Tempi e risorse](evidence/private-areas/h3-v1/turn.json) · [Provenienza](evidence/private-areas/h3-v1/manifest.json) · [Impronte](evidence/private-areas/h3-v1/SHA256SUMS.txt)
