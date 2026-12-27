# Dischi e volumi nella proposta per 1.91

Esperimento `experimental/dashboard-191`, base candidata `fae71d4`. Riferimento per il metodo 1.1 in main `6e61704`. Il banco di questa verifica è Firefox con dati sintetici. Nessuna modifica a firmware, configurazione, dischi o servizio di monitoraggio del TS-419P+.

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

## Risorse e prove

La grafica legge la telemetria e l'inventario già acquisiti. Nessun nuovo timer, endpoint, controllo SMART o accesso ai dischi. Scaduto l'inventario, la panoramica torna alla telemetria e può perdere le informazioni di gestione. Gestione RAID verifica il proprio inventario prima delle azioni. Nessuna misura di CPU o sonno dei dischi sul silicio.

Riprodurre dalla radice con Firefox e geckodriver disponibili.

```sh
python3 -B ui/phase4/test-storage-bays.py --screenshots "$(mktemp -d)"
python3 -B ui/phase4/test-share-permissions.py
```

La seconda prova esercita su fixture separata permessi, ereditarietà, revoca, directory annidate, conflitti, gruppi e aree private. Non dimostra la condivisione del disco 3. La regressione sulle baie comprende 320, 390, 768 e 1280 px, zoom 200%, tastiera, cambio identità, due RAID sullo stesso disco, volume senza azioni, accesso e spazio libero, storico SMART e prima configurazione. Il confronto visivo privilegia il frontale selezionato e il dato di salute in alto. La barra di capacità è secondaria. SMART richiede ancora spazio per leggere i valori tecnici e la gestione conserva i passaggi di sicurezza del controller.

Per il ritorno ripristinare insieme gli asset della stessa revisione. Nessuna migrazione di dati. Prima dell'integrazione occorre verificare il pacchetto completo in ARM926 e i percorsi effettivamente abilitati sul profilo di destinazione.
