# Catalogo TUF per i responsabili del progetto

**Stato** — Percorso collaudato con chiavi temporanee e GitHub simulato. La versione nel repository non incorpora una root di produzione. Non sono state generate chiavi definitive, abilitate automazioni o pubblicate firme durante la prova. Per l’attivazione serve la partecipazione del proprietario.

## Prima della cerimonia

Usare un checkout verificato, Python 3.12 e le dipendenze del Manager. Eseguire i comandi da `manager/`. Lo [strumento](../../tools/tuf_catalog.py) è separato dal desktop. Le variabili negli esempi indicano percorsi scelti dai custodi. Non mettere chiavi private o copie di sicurezza nel checkout, nelle directory della build o in GitHub. Su una destinazione di rete riservata trasferire solo copie già cifrate e verificate. Le chiavi di distribuzione sono indipendenti dalle identità dei dispositivi.

| Ruolo | Accesso | Validità iniziale dei metadati |
|---|---|---|
| root-1, root-2, root-3 | Tre custodi offline. Servono due firme distinte | 365 giorni |
| targets | Offline. Autorizza catalogo, release e ritiri | 90 giorni |
| snapshot | Firma la versione esatta dei targets | 14 giorni |
| timestamp | Attesta la freschezza dello snapshot | 3 giorni |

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

Senza `--approve` il terzo comando convalida i cinque file pubblici e stampa le impronte senza rete. Nessuna chiave privata deve arrivare al sistema di pubblicazione. Rendere disponibili gli asset controllati nei tag corrispondenti. Preparare separatamente la release tecnica pubblica `manager-catalog-v1`, configurata per permettere il rinnovo del timestamp. Verificare repository e operatore con la CLI GitHub. Separare le autorizzazioni di pubblicazione dalle chiavi di firma.

Solo dopo autorizzazione esplicita alla pubblicazione, ripetere il terzo comando con `--approve` seguito dallo SHA-256 approvato di `timestamp.json`. L’operazione confronta tag e asset con la vista GitHub pubblica, usa `gh` per controllare i conflitti della release tecnica e carica il timestamp per ultimo. Soltanto questo file può essere sostituito. La sostituzione GitHub non è atomica. In caso di interruzione verificare i digest remoti e riprendere dallo stesso staging immutato. Verificare una sincronizzazione pulita e una da cache precedente prima di annunciare la disponibilità.

## Manutenzione e incidenti

* Per rinnovare snapshot e timestamp riusare i targets ancora validi. Eseguire `finalize` con una versione superiore e ripetere i controlli. Un’eventuale automazione richiede ambiente isolato e protetto, ruoli separati, approvazione, controllo delle scadenze, accessi minimi e nessun segreto nei log. La CLI richiede un terminale per le passphrase. Nessuna firma automatica è configurata. Non trasferire root e targets in CI.
* Per ritirare una release pubblicare una revisione nuova con `withdrawn: true` e rimuovere eventuali autorizzazioni storiche. Dopo la sincronizzazione il Manager ricontrolla la revisione prima e dopo l’export. Un PC offline non apprende un ritiro finché non si ricollega.
* Per revocare una chiave preparare una nuova chiave del ruolo e aggiornare i file pubblici. Creare la root successiva senza saltare numeri. Firmarla con la soglia precedente e quella nuova, usando file intermedi separati. Aggiungere `--previous` con la root precedente approvata ai comandi che convalidano la nuova. Rinnovare i ruoli interessati e conservare tutte le root intermedie. Se la soglia precedente non è più disponibile, fermare la distribuzione e ripartire da una build del Manager autenticata indipendentemente.
* Il comando `python -m pytest -q tests/unit/test_tuf_publication.py` esegue la prova completa con segreti temporanei, copie cifrate, recupero, rotazione, pubblicazione simulata, verifica offline, ritiro e rifiuto di firme alterate. La prova non copre il servizio GitHub reale, la custodia fisica o l’operatività dei rinnovi.

## Replicare le copie cifrate senza sbloccarle sul PC di rete

In fase di generazione offline conservare separatamente il digest SHA-256 di ciascun file PKCS#8 cifrato. Il trasferimento successivo usa solo il file cifrato e la sua impronta. Su Linux predisporre due cartelle private esistenti, con permessi 0700, su filesystem distinti. Verificare che la condivisione attesa sia montata e limitata al proprietario. La conoscenza delle passphrase deve restare separata dai backup.

```sh
python tools/store_backup.py "$TRANSFER/root-1.pem" "$LOCAL" "$NETWORK"
```

Inserire l’impronta registrata offline. Ripetere per ogni ruolo. Lo strumento non chiede la passphrase, non sovrascrive i file e rilegge entrambe le destinazioni. Il nome della copia include il digest. Per il recupero usare il comando `recover` con il nome effettivo della copia e la chiave pubblica verificata su un canale indipendente. Provare il recupero sul sistema offline. Dopo una rotazione conservare la relazione tra versione, ruolo, chiave pubblica e digest. Disporre tre chiavi Root sullo stesso supporto sotto un unico proprietario non assicura separazione fisica o indipendenza tra custodi.
