# Pacchetti applicativi opzionali Revival

Per la protezione dei dati e il collaudo di ogni profilo si applica il [contratto delle aree private](PRIVATE-AREAS.md).

L'immagine di sistema installa `revival-apps`, il verificatore SWUpdate separato e, quando fornita al build, la chiave pubblica RSA del firmatario. La configurazione e la chiave fidata risiedono nella root immutabile. La chiave privata resta sul PC del firmatario. L'assenza del verificatore o della chiave rende indisponibile l'installazione e lascia accessibile il resto della distribuzione.

Il primo profilo supportato è `offline-fixture-v1`. Il manifest identifica nome, ID, release numerica a tre componenti, ABI e dipendenza `revival-app-api-v1`. Il payload è un singolo eseguibile ARM EABI5 soft-float statico, fino a 16 MiB. Il builder e il manager richiedono la dichiarazione v5TE o v5TEJ in `.ARM.attributes`. La verifica ELF del manager controlla anche header, flag, segmenti, entry point e assenza di interprete o dipendenze dinamiche. Il collaudo ARM926 esercita le istruzioni della fixture compilata.

Il profilo `amule-headless-v1` usa l’ID `amule` e l’ABI ARMv5 glibc. Sostituisce `app.elf` con `app.cpio.gz` nella stessa busta SWUpdate. Il manager verifica prima la firma, poi l’albero di file e gli ELF. Accetta solo file regolari sotto le directory previste, senza riferimenti esterni, e limita l’archivio espanso a 48 MiB. La materializzazione scrive l’albero root-owned in RAM. Le mutazioni del registro e una nuova materializzazione richiedono il servizio fermo. [Pacchetto aMule](../../../apps/amule/README.md)

Il profilo `readymedia-v1` riutilizza lo stesso formato per l'ID `media`. Accetta `bin/minidlnad`, librerie ARMv5 e licenze. Aggiornamento, rollback e disinstallazione richiedono che il daemon sia fermo. Lo stato persistente sotto `apps/data/media` sopravvive alla rimozione. [Revival Media](../../../apps/media/README.md)

## Classe di lavoro in 1.91

Il builder continua a produrre lo schema 1 quando si omettono le opzioni di priorità. Lo schema 2 conserva i sette campi esistenti, le ABI e le dipendenze API. Aggiunge un solo oggetto firmato, ad esempio `"work":{"default":"ordinary","workloads":{"scanner":"background"}}`. Per richiederlo si aggiunge `--workload scanner=background` a una build con `--id media --tree ...`. La classe predefinita si dichiara con `--work-class ordinary` o `--work-class background`.

| Dichiarazione | Comportamento |
| --- | --- |
| Schema 1 o `ordinary` | Conserva il nice e la priorità I/O ereditati. |
| `background` come default del servizio | Il launcher, già privo dei privilegi di root, porta il proprio nice ad almeno +5 prima di exec. La richiesta coinvolge il daemon Media e quindi anche HTTP, oppure aMuled e le invocazioni di amuleapi, inclusa l'impostazione della password. La configurazione BusyBox resta ordinaria. |
| Default `ordinary` e `scanner=background` | Solo il figlio scanner del [motore Media aggiornato](../../../apps/media/README.md) anticipa la richiesta nativa di nice +15 a prima dell'apertura di SQLite. Il processo HTTP conserva il proprio nice. |
| `offline-fixture-v1` | La fixture è priva di launcher di servizio. Il builder e il manager accettano solo lo schema 1. |

`workloads` è obbligatorio e di norma vale `{}`. Solo Media ammette la chiave `scanner`. Le uniche classi valide sono `ordinary` e `background`. Una classe uguale al default è ridondante e conserva il comportamento di servizio. Il manager rifiuta una richiesta che alzi la priorità rispetto al default, valori numerici, classi protette, chiavi sconosciute e duplicati. Nessun campo imposta policy realtime, priorità I/O esplicite, limiti RAID o parametri di sistema. Il launcher conserva un nice ereditato maggiore di +5. Un errore del kernel lascia proseguire il servizio con la priorità disponibile.

`inspect` e `materialize` espongono la richiesta firmata nel campo facoltativo `declared_work`. Il firmware autorizza solo le combinazioni previste per i due profili gestiti e richiede il relativo launcher di sistema. La materializzazione verificata pubblica, quando serve, un marcatore di sola lettura `.background` insieme alla versione sotto `payload`. Il manager scrive soltanto `service` oppure `scanner`. I launcher leggono il file dalla copia montata in sola lettura e ricostruiscono l'ambiente di esecuzione. Il nice effettivo si verifica sul processo in esecuzione (campo 19 di `/proc/PID/stat`). La dichiarazione da sola non prova l'applicazione della priorità, in particolare con motori precedenti.

La lista dei profili ammessi resta nel verificatore. Per un nuovo profilo gestito, dopo la review di identità, formato, ABI e isolamento, il firmware associa al launcher la capacità di servizio. `admit_work` traduce la dichiarazione in uno dei tre esiti fissi senza conoscere l'ID. La pubblicazione del marcatore avviene solo dopo le verifiche di firma e albero. Il launcher chiama [app_apply_work](app-work.h) nel processo dedicato dopo il cambio di credenziali. Il limite CPU del servizio è condiviso con i [lavori isolati del firmware](../workload/work-class.h). L'opzione scanner richiede un confine verificato nel motore Media. Non si applica ai worker condivisi di aMule o rTorrent.

**Ritorno a un firmware precedente.** Prima del downgrade fermare il servizio e usare `revival-apps rollback ID` se la versione precedente è in schema 1. Il vecchio manager rifiuta un bundle in schema 2 anche durante la materializzazione. Il registro rimane in schema 1, quindi è possibile tornare a un bundle conservato in schema 1 anche dopo il downgrade. In assenza di una versione compatibile conservata, predisporre prima un pacchetto firmato in schema 1 di versione superiore, oppure reinstallare dopo la rimozione una versione compatibile almeno pari al massimo registrato. La rimozione conserva i dati ma elimina entrambe le versioni del pacchetto.

## Comandi

```sh
revival-apps list
revival-apps inspect < applicazione.swu
revival-apps install < applicazione.swu
revival-apps rollback ID
revival-apps uninstall ID
```

Il browser e il broker condividono questi comandi e passano al verificatore i byte su stdin. La CLI root accetta anche il nome di un file locale regolare come argomento di `inspect` o `install`. Il limite CLI del bundle è 64 MiB. Il caricamento web è limitato a 8 MiB. Il manager riserva spazio su p2 per gli altri dati di sistema.

`inspect` restituisce nome, versione candidata, versione attuale, versione precedente, ABI, profilo e dipendenze. `list` riporta lo stato dell'archivio per un massimo di 32 ID. Il risultato `installed` indica la selezione di una versione attiva nello stato persistente. Le operazioni web non avviano processi.

## Verifica e persistenza

- Il bundle SWU contiene, in ordine, `sw-description`, `sw-description.sig`, `manifest.json` e il payload del profilo in formato CPIO CRC. Revival ricostruisce e confronta la descrizione canonica con i due digest del contenuto. Scarta membri aggiuntivi, percorsi arbitrari e descrizioni con handler diversi da `dummy`.
- SWUpdate verifica in modalità `-c` con configurazione fissa, librerie private e chiave pubblica esterna al bundle. I socket temporanei e il workspace rimangono in una directory privata di p2. L'overlay non avvia un demone SWUpdate e il manager non esegue script del firmatario.
- Il manager conserva bundle e registro sotto `/var/lib/revival-state/apps` con lock esclusivo durante le modifiche, copia verificata nello staging e pubblicazione atomica del registro dopo la sincronizzazione del pacchetto. Il rollback ricontrolla firma, ID e versione dell'artefatto precedente prima di renderlo di nuovo corrente.
- Una disinstallazione rimuove le versioni del pacchetto e conserva le impostazioni sotto `apps/data/ID`. Il registro conserva anche la versione più alta installata. È possibile reinstallare quella stessa versione dopo una disinstallazione. Una versione inferiore richiede il rollback esplicito a un artefatto già conservato.

## Consegna a un launcher del sistema

`revival-apps materialize ID` è riservato alla console root o a un launcher fidato, fuori dal broker web. Verifica nuovamente il bundle corrente e pubblica il singolo ELF autenticato sotto `/run/revival-apps/ID/app.elf`, con modo `0555` e directory possedute da root. Ammette fino a 16 MiB di payload volatile e richiede un runtime tmpfs già eseguibile, `nosuid,nodev`. Il flag `noexec` di p2 rimane applicato. Aggiornamento, rollback e disinstallazione invalidano l'eventuale copia in RAM. Un nuovo avvio del NAS richiede una nuova materializzazione.

Il launcher aMule usa questo comando e verifica la versione dalla directory `/run/revival-apps/amule/payload`. Usa un account dedicato, stato persistente e accesso alla sola sottodirectory del volume dati approvata. [Runtime aMule](../../../apps/amule/README.md)

Quando un'applicazione pubblica un file già scritto, conviene esporre temporanei e destinazione sotto un unico mount nel namespace del servizio, se l'area autorizzata, gli account Linux e le ACL lo consentono. Una rinomina conserva l'inode ed evita la seconda scrittura. Due bind dello stesso filesystem hanno ID di mount distinti e possono richiedere una copia. Le configurazioni che richiedono quella separazione conservano l'isolamento e usano una copia che diventa visibile a pubblicazione completata.

## Costruzione

```sh
python3 make-bundle.py --id fixture-app --name "Applicazione di prova" \
  --version 1.0.0 --elf fixture-armv5.elf --key /percorso/chiave-privata.pem \
  --output fixture-app-1.0.0.swu
```

`install-app-manager.sh` installa il manager nella root in staging. Usa il compilatore ARM dell'observer con gli header OpenSSL e la stessa Jansson, opzionalmente indicata da `REVIVAL_CONFIG_JANSSON`. `REVIVAL_APP_SIGNER` seleziona la chiave pubblica RSA generica di almeno 2048 bit per l'immagine.

`test-app-manager.py` esercita il ciclo con il verificatore ARM reale sotto QEMU user. Copre pacchetti incompatibili, firma errata, troncamento, handler estranei, corruzione del rollback, anti-downgrade, materializzazione del payload ARM926, invalidazione della copia volatile e conservazione dei dati dell'app. Il test delle classi usa una fixture ARM sintetica o un albero Media fornito con `--media-tree PAYLOAD`. Verifica anche richieste illecite firmate, lock del servizio, nice del launcher e ritorno allo schema 1.

### Prova riproducibile su host Linux e QEMU user

Dalla radice del repository utilizzare un compilatore ARMv5TE glibc, il verificatore SWUpdate ARM con le sue librerie e la sua root di riferimento, e una Jansson per **host** in `include` e `lib/libjansson.a`. Il test crea chiavi effimere. Le opzioni `--media-tree` e `--amule-tree` sono facoltative.

```sh
python3 buildroot/full-system/apps/test-app-manager.py \
  --arm-cc "$ARM_CC" --qemu "$QEMU_ARM" --sysroot "$SYSROOT" \
  --swupdate "$SWUPDATE_ARM" --swupdate-lib "$SWUPDATE_LIB" --jansson "$HOST_JANSSON" \
  --media-tree "$MEDIA_TREE" --amule-tree "$AMULE_TREE"
```

La prova compila due gestori host. Quello con i vincoli standard rifiuta entrambe le versioni firmate con ID casuale. Solo la seconda compilazione lega il formato `readymedia-v1` a quell'ID tramite `APP_MEDIA_ID`. Il payload sintetico segue il ciclo installazione, materializzazione, aggiornamento, arresto, riavvio, rollback e rimozione. Il [launcher di prova](test-work-launch.c) esegue il codice comune senza privilegi e passa con exec al [programma firmato](test-work-tree.c) in QEMU. Il programma misura il nice nel servizio, nel figlio con nuova sessione, nel nipote e in un thread. Un fratello host resta attivo per il confronto. Si verificano anche la firma, le chiavi duplicate, il rifiuto della priorità, la syscall assente, l'errore di exec e il riavvio dopo un crash. Senza QEMU il test usa una replica host del programma. Il banco esclude i mount e la jail del dispositivo.

Nel controllo locale della candidata 1.91, il nice ha seguito la sequenza 0, +5, 0 nei discendenti, con genitore e fratello a 0. Per la misura prima di SQLite usare la [prova del motore Media](../../../apps/media/README.md#experimental-scanner-priority).

[Formato e verifica SWUpdate](https://sbabic.github.io/swupdate/2024.12/signed_images.html) · [Specifiche attributi ELF ARM](https://github.com/ARM-software/abi-aa/blob/main/addenda32/addenda32.rst)
