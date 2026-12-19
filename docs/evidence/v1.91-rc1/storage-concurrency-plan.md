# Qualifica della concorrenza storage per Revival OS 1.91

La r3 è il riferimento di entrambe le campagne. La campagna SMB misura la continuità con client ordinari e limiti MD nativi. La campagna storage studia separatamente le code, la manutenzione e il comportamento del kernel. Il confronto integrato usa soltanto le modifiche che superano i rispettivi banchi. Ogni esito conserva il livello di evidenza, la revisione della root e il kernel provato. [Qualifica SMB](smb-server-qualification.md) · [Inventario fisico precedente](../storage-native/README.md)

La fotografia r3 sul TS-419P+ conferma `mq-deadline` sui due membri, profondità SATA 31, `nr_requests` 62, read-ahead di 128 KiB su membri e MD, `fifo_batch` 16, `read_expire` 500 ms e `write_expire` 5.000 ms. La coda MD non espone il selettore dello scheduler e i due membri non espongono `wbt_lat_usec`. `sync_io_depth` è assente. I limiti osservati sono 1.000 e 200.000 KiB/s ereditati. L’acquisizione legge i contatori e la configurazione già esposti dal kernel. [Snapshot del TS-419P+](storage-concurrency-data/r3-inventory.tsv)

## Perimetro per livello RAID

| Livello gestito | Comportamenti da qualificare | Evidenza fisica disponibile |
| --- | --- | --- |
| Disco singolo ext4 | Lettura, scrittura, SMART, standby, protezione termica e stabilità del mount | Fixture virtuale |
| RAID0 a 2, 3 o 4 membri | Lettura, scrittura, saturazione, standby e stabilità del mount. Nessuna verifica di ridondanza da ammettere | Fixture virtuale |
| RAID1 a 2, 3 o 4 membri | Check, disallineamento, sostituzione/recovery, resync, letture sui membri e concorrenza | TS-419P+ a due membri. Altre geometrie in fixture |
| RAID10 n2 a 4 membri | Check, resync, recovery, isolamento degli array e letture con membri e layout diversi | Qualificazione funzionale in ARM926 |
| RAID5 a 3 o 4 membri | Verifica di parità, degrado, recovery, ricostruzione e carico concorrente | Qualificazione funzionale in ARM926 |
| RAID6 a 4 membri | Come RAID5, incluse due assenze ammesse e differenti quantità di lavoro di ricostruzione | Qualificazione funzionale in ARM926 |

Verificare sia il volume primario sia i volumi aggiuntivi gestiti, includendo RAID1 con metadata 1.0 e 1.2. Applicare eventuali controlli in base alle funzionalità realmente esposte dall’array e all’azione attribuita. Le risorse fisiche condivise determinano la contesa anche fra volumi distinti. La capienza, il profilo dei dischi o il numero di membri fanno parte dell’identità della prova. [Livelli e volumi Revival](../storage-native/raid-recovery.md) · [Fixture dei livelli MD](../../../buildroot/full-system/storage-layout/test-native-raid-modes-qemu.py)

La r3 contiene ancora un requisito di topologia per la manutenzione preventiva. Richiede un RAID1 sano e gestito con due membri ATA distinti. Inoltre, gli inventari dei moduli contenuti nella root r3 comprendono MD e RAID1. Il catalogo del gestore rende disponibili gli altri livelli se il kernel espone la relativa personalità. I test su guest usano moduli di laboratorio abbinati a quel kernel. La qualifica della candidata deve verificare la disponibilità sulla root finale oltre alle operazioni MD, all’ammissione, all’identità di array e membri, alla sospensione e all’attribuzione degli esiti. Per disco singolo e RAID0 l’estensione riguarda i controlli dei membri e le protezioni, senza esporre un check di ridondanza. [Scheduler della r3](../../../buildroot/full-system/storage-maintenance/revival-storage-maintenance) · [Catalogo dei livelli](../../../buildroot/full-system/storage-layout/storage-layout.c)

Il gestore in r3 verifica la presenza della personalità in `/proc/mdstat` prima di esporre la creazione. Il collaudo del pacchetto deve quindi verificare i moduli e le relative dipendenze nell’ABI effettiva, il caricamento prima dell’inventario e il riconoscimento a freddo, oltre a creazione, assemblaggio e recupero. Il percorso corrente di aggiornamento di p1 e il soccorso richiedono l’ABI del kernel installato. Una migrazione a 6.18 deve coprire kernel, moduli, boot e rollback; la build Versatile PB è un banco funzionale separato. [Kit kernel](../../../kit/build-kernel.sh) · [Verifiche di aggiornamento](../../../buildroot/full-system/usb-release-update.py) · [Percorso di soccorso](../../../buildroot/full-system/usb-release-rescue.c)

## Sequenza

1. **Riferimento r3.** Acquisire in sola lettura kernel, driver, scheduler, code, parametri MD e VM, mount, contatori, profilo energetico e responsabilità dei processi già esistenti. Separare inventario storico, configurazione corrente e capacità dichiarate.
2. **Serie upstream.** Verificare insieme il calcolo di `is_mddev_idle()`, `sync_io_depth` e le dipendenze del block layer. Separare su guest lo stesso kernel con profondità diverse dal confronto fra versioni del kernel. Misurare i controlli emersi da 6.16 su una 6.18 identificata. Un eventuale backport alla 6.12 richiede la mappa delle dipendenze e un confronto sulla stessa base, prima di ogni proposta d’integrazione. [Profondità MD upstream](https://github.com/torvalds/linux/commit/03720d82d730d49f517b7ae04a4a4b6a90f5082a) · [Rilevamento della contesa](https://github.com/torvalds/linux/commit/e5797ae7033f39ae5fea49223337762c84ea08a0) · [Serie integrata in Linux 6.16](https://github.com/torvalds/linux/commit/cf724e5e4161f3b1de59163a4f39ba59379f52a4)
3. **Prove native.** Usare sul riferimento un solo parametro per volta. Iniziare da `fifo_batch` sullo scheduler dei membri quando la latenza riproduce il problema, e da `sync_io_depth` nel kernel sperimentale. Esaminare in seguito scadenze, NCQ, read-ahead e WBT nei soli carichi che possono beneficiarne. Documentare i controlli assenti e l’effettiva propagazione nelle code. La valutazione della scrittura include ext4, pagine sporche, pressione della RAM e risvegli. [Scheduler deadline](https://docs.kernel.org/6.12/block/deadline-iosched.html) · [Parametri delle code](https://docs.kernel.org/6.12/block/queue-sysfs.html)
4. **Regressioni funzionali.** Svolgere su dischi virtuali o dedicati i casi con discrepanza, membro guasto o sostituito, riavvio, annullamento, errore di accesso e operazione subentrata. Esercitare le transizioni fra check, repair, resync e recovery ove supportate. Usare le fixture Revival, i test mirati di mdadm e i gruppi blktests pertinenti. [Test mdadm](https://github.com/md-raid-utilities/mdadm/tree/main/tests) · [blktests](https://github.com/linux-blktests/blktests)
5. **Misure fisiche autorizzate.** Svolgere le letture e le scritture solo sulle fixture approvate nel RAID1 sano e senza cambiare la geometria. Le prove con sostituzioni, modifiche del firmware del disco o alterazioni della ridondanza richiedono un banco separato. Prima di ogni finestra verificare configurazione attiva e piano di rollback. Il riferimento B richiede una contesa riproducibile, non soltanto un valore elevato di I/O sul dispositivo.
6. **Integrazione e review.** Confrontare la r3 con i soli finalisti, con SMB/NFS e DLNA, telemetria, servizi attivi, e lavoro MD realmente in progresso. La proposta di candidata include benefici, rinunce, precedenze e upgrade/rollback. Una review indipendente verifica entrambi i rapporti, i dati, la decisione per profilo RAID e la corrispondenza fra piano e prove. La promozione stabile segue la qualifica dell’immagine effettivamente costruita.

## Gate e metriche comuni

| Gate | Prova |
| --- | --- |
| Continuità dei servizi | Tempi al primo byte, p50/p95 delle richieste, pause massime e tempo di ogni servizio senza progresso. Una copia completa richiede SHA-256 integrale |
| Avanzamento della manutenzione | Incrementi di `sync_completed`, durata, copertura e risultato attribuiti. Le finestre interrotte misurano il progresso parziale |
| Contesa | CPU user/system/iowait/IRQ, RAM, richieste e byte sui membri, latenza delle code, temperature. Separare cache del file, I/O fisico e aggregato MD |
| Ripetibilità | Riferimento e variante alternati, più repliche per carico e per lettura/scrittura. Registrare carichi, parte del disco, cache, generazione, stato iniziale e ripristino |
| Integrità e recovery | Stato del filesystem e dei dischi, protezioni, priorità di rebuild, rollback e condizioni di attribuzione coerenti. La variante non deve ritardare un recovery per favorire un servizio |
| Costo nel normale utilizzo | Throughput sequenziale, reattività, RAM, CPU per MiB, quiete e risvegli. File più grandi della RAM per la campagna fisica |

Il controllo nativo `sync_io_depth` usa il numero di settori logici di sincronizzazione nel ramo che reagisce all’attività concorrente. Il valore 32 corrisponde a una soglia di 2 MiB logici per RAID1/10 e 128 KiB per RAID4/5/6 nel codice iniziale. Il meccanismo può attendere lo svuotamento dell’I/O di sincronizzazione accumulato. La soglia non è la profondità hardware SATA e opera in un ramo distinto dal limite di velocità. Includere il valore upstream predefinito e ridurlo progressivamente solo nei carichi che attraversano quel ramo. [Implementazione Linux 6.18](https://github.com/torvalds/linux/blob/v6.18/drivers/md/md.c)

## Confronti minimi prima di una modifica al kernel

| Confronto | Domanda |
| --- | --- |
| 6.12.119 nativo e con massimo temporaneo a 8 MiB/s | Quanto tempo di attesa si recupera riducendo la banda e quanto lavoro MD viene rinviato? |
| 6.18.68, default 32 e varianti 16, 8, 4, 2, 1 | Quanto cambia la contesa al variare della soglia sullo stesso kernel? Provare inizialmente 32, 4 e 1 per delineare il campo |
| Stesso kernel con e senza la serie MD, se portabile | Quale parte della variazione dipende dal nuovo rilevamento o dalla profondità? |
| RAID1 e RAID10 contro RAID5 e RAID6, in fixture | La soglia di lavoro logico interviene nelle personalità e nei layout che Revival deve gestire? |
| Volume singolo e RAID0, a parità di carico ordinario | Rimangono disponibili i controlli dei membri e le operazioni comuni senza offrire una verifica di ridondanza? |

Il controllo della profondità entra in gioco quando la velocità supera il minimo, resta entro il massimo, MD rileva I/O ordinario e il lavoro di sincronizzazione attivo raggiunge o supera la soglia. Se le richieste in corso restano fuori da queste condizioni una modifica del valore può risultare indistinguibile. Oltre il massimo vale il controllo di velocità del kernel. Campionare insieme I/O in corso, progresso, attese e l’intervallo nel quale le condizioni erano soddisfatte. Conservare il bitmap tradizionale nel confronto e registrare posizione e tratti saltati. [Sorgente 6.12.119](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/md.c) · [Sorgente 6.18.68](https://github.com/gregkh/linux/blob/v6.18.68/drivers/md/md.c)

La serie Linux 6.16 coinvolge i contatori del block layer e dm-raid. Applicare il singolo commit dell’attributo alla 6.12 conserverebbe il vecchio rilevamento di contesa. Il dry-run del diff netto upstream sulla 6.12.119 ha trovato conflitti in quattro file. Qualificare 6.18.68 in ARM926 come riferimento della funzionalità prima di investire in un backport. L’eventuale backport richiede anche il controllo dei fix successivi e dell’intero delta dei contatori. [Dossier della serie MD](storage-md-upstream.md) · [Correzione successiva in 6.16](https://github.com/torvalds/linux/commit/c007062188d8e402c294117db53a24b2bed2b83f)

## Contratto della futura candidata

| Area | Condizione di integrazione |
| --- | --- |
| Continuità SMB | Integrare un limite server soltanto se supera la dispersione delle repliche, soddisfa le soglie di costo e continuità con client ordinari e conserva il recupero della configurazione |
| Policy MD | Conservare i valori nativi dove manca un beneficio. Per eventuali valori locali provare origine `system` e `local`, scadenza, ripristino, smontaggio, reboot, perdita di identità e intervento amministrativo concorrente |
| Identità del lavoro | Associare ogni turno al volume, all’identità e alla generazione dell’array e al set dei membri. Il cambio di dischi invalida l’evidenza precedente. Recuperare un esito dopo riavvio soltanto quando attribuibile |
| Risorse condivise | Ricavare i conflitti dai membri fisici effettivi. Conservare il lavoro arretrato e distinguere indisponibilità sicura da semplice carico, senza far dipendere la manutenzione da un client |
| Ripristino | Dare precedenza a degrado, recovery, rebuild e protezioni termiche. Nessun aggiornamento dello stato sysfs dopo perdita dell’identità o sostituzione amministrativa del valore. Mantenere visibile un esito incerto |
| Copertura | Verificare le personalità nella root finale e qualificare tutti i layout disponibili in ARM926. Il RAID1 a due membri ha anche una prova fisica. Per gli altri layout la qualifica funzionale in emulazione è il criterio di supporto. Prestazioni e comportamento energetico fisico restano documentati esclusivamente per il banco effettivo |

Il primo progetto da esaminare per i turni segmentati è `mdcheck`. Offre spunti per separare avvio, prosecuzione e finestra, mentre Revival deve conservare il proprio requisito di attribuzione di ogni fine turno. Debian su QNAP serve come riferimento di piattaforma, OpenMediaVault per la separazione fra amministrazione del volume e strato MD, QTS per la presentazione della priorità all’utente. Nessuno di questi riferimenti documenta un valore già qualificato per le code del TS-419P+. [mdadm mdcheck](https://github.com/md-raid-utilities/mdadm/blob/main/misc/mdcheck) · [Debian su QNAP Kirkwood](https://www.cyrius.com/debian/kirkwood/qnap/ts-41x/) · [OpenMediaVault MD](https://github.com/openmediavault/openmediavault-docs/blob/master/plugins/available/md.rst) · [Impostazioni QTS](https://docs.qnap.com/operating-system/qts/5.2.x/en-us/storage-global-settings-AB743D00.html)

### Proposta da qualificare a partire dalla r3

1. **Pacchetti e capacità.** Preparare nello stesso ABI 6.12.119 le personalità previste e la chiusura delle dipendenze. Verificare che il backend possa rilevare l’effettiva disponibilità a boot freddo e che creazione, assemblaggio e ripresa rendano disponibile la personalità prima di validare l’operazione. Riutilizzare il gestore esistente e mantenere senza effetti l’inventario passivo della dashboard. Qualificare recovery e rollback della root esatta.
2. **Manutenzione per volume.** Rimuovere la dipendenza dalla coppia primaria nel gestore dei turni mediante identità e capacità già note al backend. Condividere il rilevamento dei dischi ATA con il campionatore. Associare SMART ai dischi effettivi e check agli array ridondanti. Conservare scadenze, stato, esiti attribuiti e precedenze dopo riconfigurazione o riavvio. La migrazione del journal deve mantenere i dati della coppia esistente e tollerare il ritorno alla r3.
3. **Regolazione.** Mantenere i limiti MD nativi come base comune. Proseguire con profondità 4 come primo finalista di laboratorio. La differenza fra 6.12 e 6.18 resta un intervento di piattaforma da confrontare con l’eventuale backport, includendo il comportamento sotto recovery e l’ABI di distribuzione. Per Samba conservare il massimo READ della r3 durante lo screening dei limiti intermedi.
4. **Criterio di supporto.** Esercitare le operazioni residenti e il ciclo di vita per le geometrie previste in ARM926, con la prova fisica sulla coppia RAID1. Presentare la copertura nella documentazione di rilascio, così che i test dei beta tester possano aggiungere evidenze fisiche senza trasformarsi in un prerequisito per il supporto funzionale.
