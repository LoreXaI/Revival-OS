# Dischi e volumi nella proposta per 1.91

Esperimento [`experimental/dashboard-191`](https://github.com/LoreXaI/Revival-OS/tree/8b29e065118d6c5cbf47646b90be5228896f5d58), base candidata `fae71d4`. Riferimento per il metodo 1.1 in main `6e61704`. Il banco di questa verifica è Firefox con dati sintetici. Nessuna modifica a firmware, configurazione, dischi o servizio di monitoraggio del TS-419P+.

## Posso usare il disco nella baia 3 per una nuova condivisione?

Con un volume dati RAID1 già configurato e **un solo altro disco libero**, il controller non offre un volume indipendente su quel disco. La prova in Firefox seleziona la baia 3, apre SMART sullo stesso identificativo e torna a Esamina disco. Il controller simulato nega `single-ext4` con `existing_data_policy`. L'interfaccia spiega il vincolo e permette l'ispezione. La prova si arresta prima della scrittura.

* Nel [controller](../buildroot/full-system/storage-layout/storage-layout.c), `capability` richiede `can_write` per `single-ext4`. La preparazione ext4 da sola non registra una nuova radice. Il percorso `CREATE_ARRAY` richiede almeno due dischi liberi, strumenti disponibili, meno di due volumi aggiuntivi e le verifiche di geometria e stato. Il controller omette i profili aggiuntivi che non ammette.
* Anche quando un secondo RAID è montato, [Samba](../buildroot/full-system/access/revival-access.c) e [l'accesso file](../buildroot/full-system/access/revival-files.c) risolvono le cartelle sotto `/srv/revival/data`. Selezionare un altro volume non lo rende condivisibile. Il pulsante Permessi per cartella appare solo per Dati con accesso in scrittura confermato, su una sessione autorizzata.
* Per completare il percorso servono registrazione, montaggio e recupero del singolo volume e un contratto di condivisione legato al volume. Verificare revoca, proprietà, alias, aree private, riavvio e ritorno prima di abilitare l'accesso. Un collegamento simbolico non è una soluzione.
* Un inventario incompleto, un lavoro in corso, la protezione del volume o una temperatura da verificare possono invece bloccare temporaneamente le operazioni. Controllare il motivo corrente in Gestione RAID. Smontare Dati non rende disponibile un volume singolo indipendente.

## Cosa espone il pannello?

Confronto fra [modalità del controller](../buildroot/full-system/storage-layout/storage-layout.c), [gestione e piani](../ui/phase4/settings.js), [selezione](../ui/phase4/view-storage-recovery.js) e [manutenzione](../ui/phase4/view-storage-maintenance.js). Le modalità censite descrivono il codice della candidata. Il server determina l'insieme disponibile a ogni richiesta.

| Vista | Funzioni mantenute | Aggiunte e limiti |
| --- | --- | --- |
| Panoramica | Frontale o elenco, selezione da tastiera, membri e partizioni, dettagli RAID e filesystem | Spazio disponibile e totale dal mount univoco dello stesso MD. Nessuna stima dalla somma dei dischi. Stato di accesso anche per i volumi smontati. |
| Disco | SMART, storico, ispezione per ID, configurazione senza preselezionare dischi | Stato SMART e temperatura solo da letture recenti. Se un disco partecipa a più RAID si apre la gestione di ciascuno. L'identità dei dischi deve corrispondere prima di combinare baie fisiche e inventario. SATA e vano fisico restano distinti. |
| SMART | Diagnostica, attributi, storico e criteri di standby e protezione | Le prove SMART brevi ed estese passano dalla pianificazione. Nessun comando di avvio immediato aggiunto. |
| Gestione RAID | GPT, formattazione della partizione, disco ext4, coppia RAID1 e primo volume RAID1. Montaggio, smontaggio, formattazione e ricreazione del principale e degli aggiuntivi | La navigazione ai volumi registrati porta al titolo anche senza operazioni disponibili. Il piano e la conferma restano distinti. |
| Nuovo RAID | RAID0 e RAID1 da due a quattro membri, RAID5 da tre o quattro, RAID6 e RAID10 da quattro | Dieci profili secondo candidati e geometria. Formattazione rapida o approfondita e verifica supporto solo se permesse. |
| Recupero | Reintegro, assemblaggio degradato, preparazione, sostituzione e riconciliazione del ricambio | Conservati controllo della destinazione, lavori in corso e dispositivi esclusi. |
| Manutenzione | Turni SMART e verifica degli array con ridondanza, carico, esiti, rinvii e accesso alla pianificazione | Avvisi leggibili su 320 px anche con la scadenza. Il carico resta richiesto nella sola vista dedicata. |
| Eventi | Ricerca, gravità, presa visione per ID e svuotamento per revisione | I filtri sono locali. Nessuna azione sullo storico durante le prove visive. |

## Quale RAID1 a due dischi scegliere?

Per il primo spazio destinato a Esplora file e alle condivisioni serve **Crea il volume dati principale**. Il solo livello RAID1 descrive la ridondanza. Non stabilisce chi potrà montare il filesystem o pubblicare una cartella.

| Modalità | Preparazione sulla coppia selezionata | Esito dopo la verifica di ext4 |
| --- | --- | --- |
| `create-primary-raid1` | Partizione 3, metadati MD 1.0, due identità verificate. La radice di ext4 riceve proprietario e gruppo previsti per i dati e permessi 0755 | Controllo dei ruoli, arresto dell'array e registrazione del principale. Montare con `mount-managed` prima di configurare gli accessi. |
| `create-raid1-2` | Partizione 1, metadati MD 1.2, membri verificati rispetto al registro. Nome facoltativo e profilo di formattazione | Registrazione di un volume aggiuntivo, poi arresto dell'array. Montare con `mount-volume`. Non sostituisce Dati. |
| `raid1-pair` | Partizione 3, metadati MD 1.0. Preparazione di una coppia senza configurare il volume dati | Arresto dell'array. Nessuna registrazione come principale o aggiuntivo e nessun montaggio automatico. |

Tutti e tre scrivono sui supporti selezionati. A parità di settore logico, il membro più piccolo limita la capacità della coppia. La sincronizzazione iniziale precede la formattazione. Verificare l'esito finale prima di montare. Un lavoro parziale può avere già scritto sui dischi. La tabella deriva da `capability`, `choice_json`, `ext4_prepare`, `register_array` e `register_primary` in [storage-layout.c](../buildroot/full-system/storage-layout/storage-layout.c). La prova Firefox non crea fisicamente questi array.

### Come interpretare un'operazione assente

Per il volume principale servono anche il registro senza volumi aggiuntivi, gli strumenti di avvio e montaggio e l'assenza di interventi pendenti. Per i volumi registrati, `identity_unavailable` indica che il controller non conferma lo stato di montaggio. `managed_not_mounted` spiega perché non si può smontare un volume già smontato. Un recupero pendente o la presa in carico all'avvio possono bloccare le modifiche.

La lettura dell'inventario non carica moduli. `raid_personality_unavailable` segnala che il livello MD richiesto non è disponibile al controllo. Non prova l'assenza del modulo dal firmware. `thermal_readiness_required` può riguardare anche altre configurazioni e interventi sui volumi. La compatibilità geometrica richiede settori logici uguali tra i membri scelti.

Una scelta assente non equivale a una scelta negata con un motivo. `choice_json` omette i nuovi array aggiuntivi non ammessi. `volume_status` omette la ricreazione di un volume aggiuntivo quando riceve `managed_tools_unavailable`. Mostrare solo i motivi ricevuti per l'operazione pertinente. La disponibilità iniziale non sostituisce la verifica delle firme, delle identità e della revisione nel piano e alla conferma.

## Come leggere la diagnostica aggiuntiva?

[telemetry.c](../ui/phase4/telemetry.c) include le istantanee già pubblicate in `status.json`. Il browser non richiede altri campioni. Se una fonte è assente o un valore non è valido il pannello omette il relativo dato. Lo zero rimane visibile.

* [Salute dei dischi](../buildroot/full-system/storage-health-native/health.c) e [percorso delegato](../buildroot/full-system/revival-storage-health) pubblicano in `storage_health.disks[].energy` le acquisizioni SMART riuscite, i tentativi e i rinvii, i controlli dell'alimentazione e gli errori di applicazione del timer ATA. I rinvii non sono letture fallite. I contatori dipendono dallo stato locale del rilevatore e possono ripartire, per esempio cambiando disco.
* `storage_health.cpu_usage` riporta il tempo CPU cumulativo del monitor in tick e la frequenza di conteggio. Le tre voci distinguono controlli di alimentazione, letture SMART e residuo per cache e criteri. Il residuo per differenza può essere negativo. Non rappresentano la percentuale di occupazione della macchina.
* [Protezione](../buildroot/full-system/storage-protection/storage-protection.c) pubblica in `storage_protection` il momento della valutazione in secondi dall'avvio (`sample_uptime`) e il numero della generazione valutata (`evaluated_generation`). Per ogni array, `smart_failed_members` conta i membri il cui firmware segnala SMART fallito, distinti dai membri mancanti.
* [Pianificazione](../buildroot/full-system/storage-maintenance/revival-storage-maintenance) invia `jobs[].overdue_at` come istante UTC. È la soglia di ritardo, separata dalla fine della finestra preferita e dal prossimo tentativo. Il servizio applica due giorni al test breve, sette al test esteso e al controllo RAID. La vista usa la soglia trasmessa anche per i volumi aggiuntivi.

## Risorse e prove

La grafica legge la telemetria e l'inventario già acquisiti. Nessun nuovo timer, endpoint, controllo SMART o accesso ai dischi. Scaduto l'inventario, la panoramica torna alla telemetria e può perdere le informazioni di gestione. Gestione RAID verifica il proprio inventario prima delle azioni. Esplora file può riusare l’elenco datato dei dispositivi esterni al controller SATA. Il dato non attesta il trasporto, il montaggio o il diritto di accesso. Nessuna misura di CPU o sonno dei dischi sul silicio.

Riprodurre dalla radice con Firefox e geckodriver disponibili.

```sh
python3 -B ui/phase4/test-storage-bays.py --screenshots "$(mktemp -d)"
python3 -B ui/phase4/test-share-permissions.py
python3 -B ui/phase4/test-storage-counters.py --screenshots "$(mktemp -d)"
```

La terza prova verifica i contatori, anche lo zero e il residuo negativo, la soglia del pianificatore, l'assenza di richieste per inventario e carico all'apertura di SMART e la rimozione dei dati mancanti senza ricreare la scheda aperta. La seconda prova esercita su fixture separata permessi, ereditarietà, revoca, directory annidate, conflitti, gruppi e aree private. Non dimostra la condivisione del disco 3. La regressione sulle baie comprende 320, 390, 768 e 1280 px, zoom 200%, tastiera, cambio identità, due RAID sullo stesso disco, volume senza azioni, accesso e spazio libero, storico SMART e prima configurazione. La prova verifica anche gli avvisi lunghi e la ricerca degli eventi a 320 e 1280 px.

Il confronto visivo tra le due prove del frontale favorisce la seconda, con lo stato SMART vicino alla baia selezionata, l’alimentazione nei dati e lo spazio libero sotto il disegno. La vista SMART tiene affiancati due dischi ma richiede scorrimento per i dettagli tecnici. Gestione RAID distingue le schede interne, mentre l'intestazione degli altri dispositivi merita una riga dedicata. In Manutenzione l'avviso sulla finestra saltata si distingue dallo stato in corso. In Eventi la gravità è leggibile in una colonna dedicata, con il messaggio sotto sui telefoni.

Per il ritorno ripristinare insieme gli asset della stessa revisione. Nessuna migrazione di dati. Prima dell'integrazione occorre verificare il pacchetto completo in ARM926 e i percorsi effettivamente abilitati sul profilo di destinazione.
