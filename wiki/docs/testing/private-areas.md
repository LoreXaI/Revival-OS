# Aree private sul volume dati

Esperimento sul ramo `experimental/accounts-1.91`. Il [riepilogo delle concessioni](accounts.md) è aggiornabile separatamente. La sua installazione non attiva le aree private.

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

Il picco di memoria residente finale dei processi di prova è compreso fra 4.020 e 4.108 KiB e include il programma di prova. Non misura la RAM incrementale sul NAS. Mancano ancora il costo di pubblicazione su H3 e l’impatto su CPU, memoria e prestazioni dei servizi a domanda appaiata. Nessun nuovo processo residente.

[Esiti e limiti](evidence/private-areas/v1/checks.json) · [Misure CPU e memoria](evidence/private-areas/v1/cost.tsv) · [Provenienza e riproduzione](evidence/private-areas/v1/manifest.json) · [Impronte](evidence/private-areas/v1/SHA256SUMS.txt)

## Decisione sperimentale

Prima dell’accettazione servono immagine completa riproducibile, installazione e ritorno in guest, verifica indipendente e un turno fisico separato. Per la prova su H3 verificare il volume già scrivibile e gestito, lo stato dei servizi, la disponibilità delle identità, l’assenza di alias e di sessioni e la possibilità di rientro. Usare una sola area, un gruppo e due account dedicati. Verificare il controllo ordinario, la revoca, la permanenza degli oggetti dopo la disattivazione e la corrispondenza delle policy preesistenti. Non estendere i diritti dei servizi o degli utenti ordinari per completare una prova.
