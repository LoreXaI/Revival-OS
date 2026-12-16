# Catalogo TUF per i responsabili del progetto

**Stato al 16 dicembre 2026** — Il [catalogo ufficiale](https://github.com/LoreXaI/Revival-OS/releases/tag/manager-catalog-v1) è stato pubblicato con le quattro revisioni iniziali a 1. La Root v1 inclusa nel Manager 0.3.1 ha impronta SHA-256 `5bd6d6ae0a9aff9f43cd786394c0d67f9bb72469d07d26ee669640a8cde1b43e`. La 0.3.0 non acquisisce il bootstrap da remoto. Verificate le firme e il download della 1.90 online e da cache. Il primo controllo remoto del monitor è riuscito. Consultare lo stato corrente prima di valutare la scadenza. La prima pubblicazione manuale non prova la continuità del rinnovo automatico. Il [laboratorio pubblico separato](https://github.com/LoreXaI/revival-tuf-lab/releases/tag/manager-catalog-v1) contiene solo dati sintetici. Non copiarne la Root. Verificare sempre le identità già custodite prima di generare qualunque chiave.

## Quando interviene il proprietario

| Evento | Azione |
|---|---|
| Commit, PR, push, prova desktop | Nessuna. Il rinnovo è esterno alla CI e alla firma Windows. |
| Ogni giorno a servizio attivo | Nessuna. Il servizio rinnova Snapshot e Timestamp sullo stesso identico Targets. |
| Nuova release o ritiro | Esaminare il delta e firmare offline i Targets esatti. Il consenso vale solo per quei byte. |
| Avviso Root o Targets | Programmare la sessione offline con anticipo, anche senza nuove release. Per Root servono due chiavi. |
| Incidente | Sospendere il timer, conservare lo stato e seguire il recupero sotto. |

### Percorso guidato locale

Da `manager/`, in un ambiente verificato con il pacchetto installato, eseguire solo il passo necessario. Le variabili indicano percorsi scelti localmente. Non immettere segreti in shell o in chat. Per chiavi già custodite usare i percorsi effettivi. Gli archivi cifrati esterni vanno prima recuperati secondo la loro procedura.

```sh
python tools/tuf_catalog.py wizard key "$ROLE" "$OWNER" "$BACKUP_A" "$BACKUP_B" "$PUBLIC"
python tools/tuf_catalog.py wizard root "$PUBLIC" "$ROOT_KEY"
python tools/tuf_catalog.py wizard targets "$ROOT" "$ROOT_SHA" "$CATALOG" "$ASSETS" "$REPOSITORY" "$TARGETS_KEY" "$SIGNED" --current "$CURRENT"
```

- **Chiave**. Postazione offline POSIX, cartelle esistenti private (0700), originale e due copie su tre filesystem differenti. Ripetere dopo un’interruzione. Il controllo confronta le copie e prova entrambi i recuperi. Solo per un ruolo mancante e autorizzato aggiungere `--create`. Se manca l’originale e ci sono copie, usare `recover`. Confermare separatamente che i supporti siano fisicamente indipendenti.
- **Root**. Per una Root già firmata verificare impronta e soglia senza ripartire dalla generazione. Per una prima proposta autorizzata ripetere il comando con la seconda chiave distinta. Per rinnovare senza ruotare aggiungere `--current "$ROOT" --sha256 "$ROOT_SHA"` e, dalla seconda versione della Root corrente, `--previous` con il predecessore. Un proprietario può custodire più chiavi separate. Questo non garantisce indipendenza tra persone.
- **Targets**. `CURRENT` contiene i Targets correnti e il catalogo verificato. Solo per il primo catalogo sostituire `--current "$CURRENT"` con `--first`. Usare `-` al posto di `"$CATALOG"` per il rinnovo offline a contenuto invariato e revisione crescente. Verificare anche i cambiamenti di canale, modello, qualifica, elenco asset e ritiri. Consegnare solo i due file pubblici e l’impronta Targets verificata.

## Comandi di riferimento per la cerimonia

Usare un checkout verificato, Python 3.12 e le dipendenze del Manager. Eseguire i comandi da `manager/`. Lo [strumento](../../tools/tuf_catalog.py) è separato dal desktop. Le variabili negli esempi indicano percorsi scelti dai custodi. Non mettere chiavi private o copie di sicurezza nel checkout, nelle directory della build o in GitHub. Su una destinazione di rete riservata trasferire solo copie già cifrate e verificate. Le chiavi di distribuzione sono indipendenti dalle identità dei dispositivi.

| Ruolo | Accesso | Validità iniziale dei metadati |
|---|---|---|
| root-1, root-2, root-3 | Tre chiavi offline. Servono due firme distinte | 365 giorni |
| targets | Offline. Autorizza catalogo, release e ritiri | 365 giorni |
| snapshot | Firma la versione esatta dei targets | 30 giorni |
| timestamp | Attesta la freschezza dello snapshot | 14 giorni |

Programmare i rinnovi prima delle rispettive scadenze. Il timestamp è il vincolo più breve anche per il recupero offline con catalogo. Conservare separatamente supporti di recupero già preparati.

## Generazione guidata, copie e ripristino

Ogni custode opera separatamente sul proprio sistema. Preparare una cartella privata esistente e due destinazioni di backup esistenti, protette, fisicamente indipendenti e separate dalla postazione. Su Windows verificare anche gli ACL. Lo strumento verifica che siano directory distinte. La separazione fisica rimane responsabilità del custode.

```sh
python tools/tuf_catalog.py keygen root-1 "$OWNER" "$BACKUP_A" --second-backup "$BACKUP_B"
```

Ripetere per ciascun ruolo nella tabella con custodi e supporti appropriati. Confermare il nome richiesto e inserire due volte una passphrase robusta e unica, almeno 16 byte. Il programma usa input nascosto senza fallback in chiaro. Scrive una chiave Ed25519 cifrata in PKCS#8, la corrispondente chiave pubblica `.pub` presso il custode e una o due copie dello stesso file cifrato. Rilegge ogni copia, confronta i byte, decifra e confronta la chiave pubblica derivata. Conservare separatamente passphrase e copie. Condividere solo i file `.pub` e verificare gli identificatori pubblici tramite un canale indipendente.

I file esistenti non vengono sovrascritti. Un’interruzione può lasciare copie incomplete. Verificare i supporti prima di ripetere una generazione. Provare il recupero in uno spazio isolato con un file di destinazione nuovo e la chiave pubblica già verificata.

```sh
python tools/tuf_catalog.py recover "$BACKUP_A/root-1.pem" "$PUBLIC/root-1.pub" "$RESTORE/root-1.pem"
```

Ripetere la prova anche per il secondo backup. In caso di perdita di tutte le copie o della passphrase ruotare il ruolo mediante una root autorizzata. Evitare recuperi che riducano la soglia.

## Root e bootstrap pubblico

Raccogliere solo i sei file pubblici in `$PUBLIC`. Controllare nomi e identificatori. Il primo custode prepara la proposta. I due custodi firmano in sequenza su postazioni separate. Trasferire solo la proposta e le firme pubbliche. Ciascun custode esamina ruoli, chiavi, soglia, versione e scadenza, quindi conferma lo SHA-256 esatto del proprio input. Calcolarlo con `sha256sum` o `Get-FileHash`.

```sh
python tools/tuf_catalog.py new-root "$PUBLIC" 1 "$WORK/candidate.json"
python tools/tuf_catalog.py sign-root "$WORK/candidate.json" "$OWNER_ONE/root-1.pem" "$WORK/one.json"
python tools/tuf_catalog.py sign-root "$WORK/one.json" "$OWNER_TWO/root-2.pem" "$WORK/1.root.json"
```

Dopo l’approvazione indipendente del file finale, impostare `ROOT` al suo percorso e `ROOT_SHA` all’impronta approvata. Il comando seguente crea un file Python esclusivamente pubblico fuori dal checkout.

```sh
python tools/tuf_catalog.py bootstrap "$WORK/bootstrap.py" --root "$ROOT" --sha256 "$ROOT_SHA"
```

**Compatibilità storica**. Il firmware 1.90 è una distribuzione sorgente con pin storico. Il proprietario ha autorizzato solo `v1.90` come legacy nella prima revisione. Il Manager 0.3.0 non ha un pin in questa baseline. Nessuna delle due release ha un asset `source.tar` nel formato richiesto per una nuova release completa. Non sostituire i file originali e non confondere gli archivi dinamici GitHub con il risultato di git archive. Non usare il template RC25 come firmware 1.90.

**Prima distribuzione**. Concordare un canale indipendente già autenticato per comunicare l’impronta della Root e dei pacchetti della nuova build, per esempio una consegna diretta verificata dal proprietario. Il checksum su GitHub da solo non basta. Controllare i byte della Root inclusi nei pacchetti e verificare sync e download su installazione pulita. La firma Windows e la firma individuale del NAS sono indipendenti.

Solo con autorizzazione esplicita, dopo il collaudo del repository e del rinnovo, sottoporre il file a revisione come sostituzione di `src/revival_manager/catalog/bootstrap.py` in una nuova build del Manager. Verificare impronta e contenuto della build distribuita. Copiare una root nella cache, inviarla via API o cambiare un’impostazione non attiva la fiducia.

## Firma offline e rilascio

1. Preparare i file secondo lo [schema v1](../../src/revival_manager/catalog/release-v1.schema.json) e la [procedura firmware](../../../docs/releasing.md). Ogni tag attivo richiede i suoi asset in `$ASSETS/TAG/`, inclusi `source.tar` prodotto con `git archive --format=tar COMMIT` e ogni checksum pubblicato. Il tag deve risolvere al commit firmato. Evitare nomi riservati, duplicati per maiuscole e `kit.json`. Per il Manager usare il prefisso `manager-`. Riservare `manager-catalog-v1` al trasporto TUF.
2. Specificare il contratto 1, modello TS-419P+, profilo `ts419pplus`, ABI `armv5`, ricetta `ts419pplus-kit-v1`. Per il firmware serve una qualificazione `build` con scope `host` o `physical` che includa l’ID sorgente in `requires`. Con `compile: false` includere anche l’ID dell’unico kit e indicare `build_environment.kernel_release`. Con `compile: true` il Manager prepara il descrittore per la build da sorgenti. Nessuna stringa del manifest viene eseguita.
3. Il catalogo è completo a ogni revisione. Aumentare `metadata_version` anche per i rinnovi di targets. In `legacy_tags` elencare esclusivamente i tag storici che possono continuare a usare i digest incorporati. Nessun tag può apparire sia qui sia in `releases`. Senza questa lista i vecchi pin restano consultabili e il download è disabilitato dopo l’attivazione. I tag nuovi richiedono metadati e corrispondenza completa degli asset GitHub.
4. Approvare il contenuto, le evidenze e le licenze. Sul sistema offline del custode targets eseguire il primo comando. Trasferire solo i due file pubblici risultanti all’ambiente di firma snapshot e timestamp. Il secondo comando usa una versione crescente condivisa tra snapshot e timestamp. Usare nuove directory di output.

```sh
python tools/tuf_catalog.py targets "$CATALOG" "$ASSETS" "$REPOSITORY" "$TARGETS_KEY" "$SIGNED" --root "$ROOT" --sha256 "$ROOT_SHA"
python tools/tuf_catalog.py finalize "$SIGNED" 1 "$SNAPSHOT_KEY" "$TIMESTAMP_KEY" "$STAGE" --root "$ROOT" --sha256 "$ROOT_SHA"
python tools/tuf_catalog.py publish "$STAGE" --root "$ROOT" --sha256 "$ROOT_SHA"
```

Senza `--approve` il terzo comando convalida i cinque file pubblici e stampa le impronte senza rete. Nessuna chiave privata deve arrivare al sistema di pubblicazione. Rendere disponibili gli asset controllati nei tag corrispondenti. Preparare separatamente la release tecnica pubblica `manager-catalog-v1`, configurata per permettere il rinnovo del timestamp. Verificare repository e operatore con la CLI GitHub. L’operatore manuale deve poter aggiornare anche il registro del repository privato. Separare le autorizzazioni di pubblicazione dalle chiavi di firma.

Solo dopo autorizzazione esplicita alla pubblicazione, ripetere il terzo comando con `--state "$STATE"` e `--approve` seguito dallo SHA-256 approvato di `timestamp.json`. L’operazione confronta tag e asset con la vista GitHub pubblica, usa `gh` per controllare i conflitti della release tecnica e carica il timestamp per ultimo. Soltanto questo file può essere sostituito. La sostituzione GitHub non è atomica. In caso di interruzione verificare i digest remoti e riprendere dallo stesso staging immutato. Verificare una sincronizzazione pulita e una da cache precedente prima di annunciare la disponibilità.

## Rinnovo gestito senza server personali

**Stato** — I [modelli Actions](../../tools/managed/) sono destinati esclusivamente al repository amministrativo privato. Il profilo di durata dei metadati in tabella è approvato. Le operazioni ordinarie usano GitHub Actions senza server personali. Le scadenze dei file già firmati restano quelle originali. La validità più lunga riduce gli interventi offline e aumenta il periodo in cui un catalogo precedente può essere ancora accettato. Non modifica la vita delle chiavi.

### Attivazione una tantum

1. **Isolamento**. Solo il proprietario amministra il repository privato dedicato. Importare in `main` una revisione verificata delle sole dipendenze amministrative e dei moduli necessari del Manager, conservando i percorsi `manager/tools` e `manager/src`. Copiare i due workflow come `.github/workflows/tuf-renew.yml` e `.github/workflows/tuf-monitor.yml`, il lock come `requirements.txt` alla radice. Usare i rami separati `ops-state` e `ops-health` per lo stato. Nessun aggiornamento dal ramo di sviluppo, PR esterna, fork o runner condiviso. Riesaminare codice, workflow e hash prima di ogni aggiornamento. Il piano GitHub del laboratorio non offre ruleset privati. Il confine di fiducia comprende quindi chiunque possa modificare il repository amministrativo. Verificare utenti, applicazioni, permessi, minuti e disponibilità dei segreti protetti prima di autorizzare il servizio.
2. **Prova**. Avviare entrambi i workflow in modalità `lab`. Il canale usa solo `config/lab.root.json`, legge la release sintetica, verifica il catalogo e registra lo stato di prova. Nessuna firma o scrittura sul progetto. La chiave privata del laboratorio non serve. Per la produzione approvare separatamente la prima pubblicazione e controllare i digest su un canale indipendente.
3. **Controllo**. Inserire in `config/1.root.json` la prima Root pubblica ufficiale verificata e in `config/monitor.json` i campi `sha256` (impronta di quella Root) e `timestamp_days` (14). Abilitare le issue private e le notifiche alle menzioni. I due interruttori `TUF_MONITOR_ENABLED` e `TUF_RENEW_ENABLED` possono essere predisposti a `true` senza avviare runner finché manca `TUF_BOOTSTRAP_SHA256`. Per la prima attivazione disattivare temporaneamente `TUF_RENEW_ENABLED`. Solo dopo il consenso e la pubblicazione iniziale manuale impostare `TUF_BOOTSTRAP_SHA256` all’impronta della prima Root verificata indipendentemente. Il job verifica la corrispondenza con i file pubblici prima di usare le credenziali online. Verificare il monitor e il recapito del primo avviso prima di riattivare il rinnovo.
4. **Rinnovo**. In `config/root.json` collocare la Root pubblica corrente e, dalla seconda versione, in `config/previous.root.json` il predecessore. In `config/policy.json` salvare il modello sotto. Sostituire le impronte con 64 caratteri esadecimali minuscoli della sessione autorizzata. L’impronta del timestamp vincola il primo avvio. In seguito il job confronta lo stato già verificato.
5. **Credenziali**. Solo dopo autorizzazione, il proprietario inserisce direttamente nei segreti dell’ambiente `tuf-online` le due PKCS#8 cifrate `SNAPSHOT_PEM`, `TIMESTAMP_PEM` e le rispettive passphrase distinte `SNAPSHOT_PASS`, `TIMESTAMP_PASS`, byte esatti senza newline aggiunto. Se il piano non permette l’isolamento approvato, fermarsi prima del trasferimento. Nessun valore in Git, chat, input workflow, log o artefatti. Root e Targets restano sempre offline. Solo lo step di rinnovo usa i due ruoli online sul runner effimero. Una compromissione di quel contesto permette l’uso di entrambi.
6. **Pubblicazione**. Usare un segreto separato e revocabile `TUF_PUBLISHER`, con accesso al solo repository ufficiale e permesso Contents in scrittura. Il permesso GitHub eccede il singolo asset. Il codice limita la scrittura alla release tecnica e rifiuta modifiche allo storico. Il token automatico di Actions opera solo nel repository amministrativo. Controllare scadenza e sostituzione del token del provider, idealmente nella sessione annuale. Dopo approvazione impostare `enabled` a `true` e `TUF_RENEW_ENABLED=true`. Verificare una prima esecuzione e poi il primo ciclo realmente schedulato prima di distribuire il nuovo Manager.

```json
{
  "repository": "LoreXaI/Revival-OS",
  "enabled": false,
  "root_sha256": "<impronta Root approvata>",
  "initial_timestamp_sha256": "<impronta timestamp iniziale approvato>",
  "snapshot_days": 30,
  "timestamp_days": 14
}
```

### Operazioni ordinarie

- **Ogni giorno alle 04:17 UTC**. Un solo job, tre tentativi al massimo con attese di 30 e 90 secondi. Controlla firme, scadenze, tag, digest e versioni senza scaricare il firmware. Conserva sul ramo `ops-state` in `renewal.json` lo stato verificato e le sole prove pubbliche necessarie alla ripresa. Registra il candidato prima della prima scrittura esterna. Aggiorna Snapshot e infine Timestamp. La sostituzione GitHub non è atomica. Il job verifica sia un client nuovo sia la cache precedente e conserva il candidato in caso di errore. Pianificare una migrazione prima del [limite di asset per release](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases), con margine già a 900 file.
- **Ogni sei ore**. Il monitor legge la catena pubblica indipendentemente dal job di rinnovo. Vedere `health.json` sul ramo `ops-health` per versioni, scadenze, impronte e ultimo controllo. Apre una sola issue privata per incidente, con promemoria dopo 48 ore, aggiornamento in caso di variazione e chiusura al ripristino. Soglie di avviso dopo 48 ore senza rinnovo, a sette giorni dalla scadenza Timestamp e urgenti a tre. Per Root e Targets avvisi a 60, 30 e 7 giorni. I due workflow condividono la disponibilità e la quota di GitHub Actions. Se l’intero servizio si ferma, anche gli avvisi possono mancare.
- **Nuova release o ritiro**. Disattivare `TUF_RENEW_ENABLED`, attendere che ogni esecuzione sia terminata e verificare `pending: null`. Nessun altro writer durante la pubblicazione. L’operatore può usare `finalize-online "$SIGNED" "$VERSION" "$STAGE" --root "$ROOT" --sha256 "$ROOT_SHA" --approved-targets "$TARGETS_SHA"` in un ambiente separato con le sole credenziali online nella directory temporanea protetta `CREDENTIALS_DIRECTORY` (file `snapshot.pem`, `snapshot.pass`, `timestamp.pem` e `timestamp.pass`). Verifica e conserva i byte approvati. Nessun upload in questa fase. Segue il normale `publish` autorizzato con un’unica directory di lock condivisa tra le sessioni manuali. Prima dell’upload il comando prenota anche il registro sul ramo `ops-state` con l’impronta approvata. Se la pubblicazione si interrompe, solo lo stesso candidato può riprendere la prenotazione. Dopo il controllo pubblico riattivare il rinnovo. Il job segue i nuovi Targets pubblici validi.
- **Recupero**. Per un guasto temporaneo verificare la causa e rilanciare il workflow di rinnovo in modalità `production` con gli stessi vincoli. Non cancellare lo stato né ricaricare il timestamp a mano. Per conflitti, ruoli scaduti o perdita dello stato sospendere il rinnovo, riconciliare pubblicazione e autorità e seguire il percorso offline. Non alterare l’orologio o le verifiche di scadenza. Il NAS già installato continua ad avviarsi e rimangono disponibili i supporti di recupero preparati.

## Manutenzione e incidenti

* Per ritirare una release pubblicare una revisione nuova con `withdrawn: true` e rimuovere eventuali autorizzazioni storiche. Dopo la sincronizzazione il Manager ricontrolla la revisione prima e dopo l’export. Un PC offline non apprende un ritiro finché non si ricollega.
* Per revocare una chiave preparare una nuova chiave del ruolo e aggiornare i file pubblici. Creare la root successiva senza saltare numeri. Firmarla con la soglia precedente e quella nuova, usando file intermedi separati. Aggiungere `--previous` con la root precedente approvata ai comandi che convalidano la nuova. Rinnovare i ruoli interessati e conservare tutte le root intermedie. Se la soglia precedente non è più disponibile, fermare la distribuzione e ripartire da una build del Manager autenticata indipendentemente.
* Il comando `python -m pytest -q tests/unit/test_tuf_publication.py` esegue la prova completa con segreti temporanei, copie cifrate, recupero, rotazione, pubblicazione simulata, verifica offline, ritiro e rifiuto di firme alterate. La prova non copre il servizio GitHub reale, la custodia fisica o l’operatività dei rinnovi.

## Verifiche di attivazione

| Prova | Evidenza e limite |
|---|---|
| T01–T03 | Fixture isolate per soglie, firme, scadenze, tag, digest e rinnovo non interattivo. |
| T04–T05 | Due rinnovi su GitHub di laboratorio con timer locale, fino alla revisione 3. Verificate ripresa, immutabilità dei Targets e sincronizzazione nuova e da cache. Interferenze e ritiro riprodotti su fixture. |
| T06–T07 | Workflow gestiti provati in modalità laboratorio, con lettura pubblica e persistenza su rami separati. Allarme e ripristino simulati. Verificare permessi del publisher, rinnovo schedulato completo e consegna notifiche in produzione. |
| T08 | Procedura guidata provata con supporti simulati. Separazione fisica da confermare dal proprietario. |
| T09–T10 | Prima sincronizzazione e download legacy verificati. Su fixture lo stesso client riceve una nuova release dopo la firma Targets senza nuovi pin. |
| T11–T12 | Nessun trigger su push o PR. Verificare questo documento e le scadenze reali alla prima attivazione. |

Per ripetere i test mirati usare `python -m pytest -q tests/unit/test_tuf*.py tests/unit/test*catalog*.py` da `manager/`. La disponibilità del laboratorio non garantisce il rinnovo continuativo del canale ufficiale.

## Replicare le copie cifrate senza sbloccarle sul PC di rete

In fase di generazione offline conservare separatamente il digest SHA-256 di ciascun file PKCS#8 cifrato. Il trasferimento successivo usa solo il file cifrato e la sua impronta. Su Linux predisporre due cartelle private esistenti, con permessi 0700, su filesystem distinti. Verificare che la condivisione attesa sia montata e limitata al proprietario. La conoscenza delle passphrase deve restare separata dai backup.

```sh
python tools/store_backup.py "$TRANSFER/root-1.pem" "$LOCAL" "$NETWORK"
```

Inserire l’impronta registrata offline. Ripetere per ogni ruolo. Lo strumento non chiede la passphrase, non sovrascrive i file e rilegge entrambe le destinazioni. Il nome della copia include il digest. Per il recupero usare il comando `recover` con il nome effettivo della copia e la chiave pubblica verificata su un canale indipendente. Provare il recupero sul sistema offline. Dopo una rotazione conservare la relazione tra versione, ruolo, chiave pubblica e digest. Disporre tre chiavi Root sullo stesso supporto sotto un unico proprietario non assicura separazione fisica o indipendenza tra custodi.
