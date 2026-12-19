# Aggiornare o recuperare il sistema

Il [collaudo RC25 → 1.90](../testing/v1.90.md) ha verificato l’aggiornamento su hardware. Per la preparazione sul PC consulta [Revival OS Manager](manager.md) e usa gli input della versione desiderata.

Revival mantiene distinti immagine di sistema, configurazione persistente e volume dati. L'applicazione di un aggiornamento firmato e il successivo avvio sono due passaggi da verificare. I pacchetti applicativi usano il proprio registro delle versioni e possono essere aggiornati separatamente.

## Caricare un aggiornamento in Revival

Per aggiornare un TS-419P+ che usa già il profilo Revival LCD Net, scarica il template della preview. Il kit usa un'immagine offline della USB di destinazione, la root candidata, la root attualmente installata come rollback e le chiavi corrispondenti agli ancoraggi fidati già configurati. [Kit generico](https://github.com/LoreXaI/Revival-OS/releases/tag/v1.0-rc25-preview.2) · [Preparazione e firma dell’aggiornamento](https://github.com/LoreXaI/Revival-OS/blob/main/docs/releases/v1.0-rc25-preview.2.md#update-an-existing-revival-lcd-net-installation)

1. Identifica versione, destinazione e impronta SHA-256 del bundle per il profilo previsto. La verifica della firma si svolge con le chiavi fidate del sistema.
2. Nel pannello amministrativo apri **Sistema → Aggiornamenti e pacchetti → Aggiorna il sistema**. Seleziona il file `.swu` e usa **Verifica l’immagine di sistema**. Attendi che il pannello confermi la preparazione del bundle.
3. Usa **Riavvia in manutenzione** per avviare l'applicazione. Dopo il riavvio ordinato controlla la versione, lo stato dell'installazione e l'accesso amministrativo.
4. Dopo l’installazione o il ripristino usa **Verifica il rientro dei servizi** nelle versioni che offrono il controllo. Ripetilo se il volume dati si monta più tardi. Controlla anche membri RAID, eventuali errori del filesystem, impostazioni e sessioni delle applicazioni.

### Come leggere i riscontri dell’aggiornamento

Prima dell’invio occorre spazio libero su `p2` per due volte la dimensione del file più 16 MiB. Se il pannello segnala un blocco, correggi la causa e usa **Ricontrolla i requisiti**. La preparazione pronta consente di controllare la compatibilità Samba delle due immagini. Il NAS ripete il controllo sotto lock esclusivo al momento di registrare il riavvio. Se la preparazione è incompleta o è stata sostituita, eliminala e verifica nuovamente il file. Se il riavvio fallisce con richiesta ancora salvata, l’aggiornamento può partire all’avvio successivo.

Con il verificatore aggiornato su `p1`, il kernel e i primi 16 caratteri SHA-256 distinguono le immagini anche quando la versione visualizzata coincide. La verifica iniziale confronta la root montata con il rollback firmato. Il riepilogo è associato alla preparazione e identifica la root in uso solo nello stesso avvio. Il comando di stato evita di rileggere `p1` e gli archivi compressi.

Per identificare la root in uso dopo la scrittura occorre anche il soccorso RootFS1 aggiornato. Dopo aver riletto e verificato la partizione, il writer passa una ricevuta valida per il solo avvio corrente. Un aggiornamento della sola `p1` lascia invariato il soccorso. Con componenti precedenti o dopo un ulteriore riavvio l’identità può mancare anche se l’esito dell’operazione è disponibile. La conferma della prova resta legata alla disponibilità del pannello amministrativo o di SSH.

Il controllo dei servizi esegue una sola lettura su richiesta per ciascuna fonte, fino a dieci richieste in sequenza entro 20 secondi. Mostra il volume dati, l’accesso amministrativo e lo stato osservato accanto alla configurazione di avvio di Samba, NFS, rTorrent e delle applicazioni supportate. Un servizio con avvio automatico disabilitato può essere attivo manualmente. Queste letture sono indipendenti dalla conferma della prova.

Per un pacchetto applicativo `.swu` usa la sezione **Installa un pacchetto applicativo** nella stessa pagina, quindi **Verifica il pacchetto** e **Installa pacchetto**. Gli aggiornamenti del sistema e i pacchetti usano verifiche e procedure di attivazione distinte. [Controlli del pannello](https://github.com/LoreXaI/Revival-OS/blob/main/ui/phase4/observer.html) · [Gestore dei pacchetti](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/apps/README.md)

## Scegliere il percorso di recupero

Per il [ritorno a QTS](qnap-recovery.md) prepara il Live CD QNAP sul PC. Per il [soccorso Revival in RAM](https://github.com/LoreXaI/Revival-OS/blob/main/recovery/rescue/README.md) verifica quali partizioni e chiavi sono associate a RootFS1.

| Stato del NAS | Percorso | Che cosa recupera |
| --- | --- | --- |
| Aggiornamento completato, Revival è avviato e l'interfaccia amministrativa risponde | Per tornare alla versione precedente serve un bundle di recupero firmato per la root attualmente installata. Si carica come aggiornamento e si procede con il riavvio ordinato. | La precedente root Revival su `p1`. I dati su `p2` e SATA hanno un ciclo di ripristino separato. |
| Prova dell'avvio ancora in sospeso dopo un aggiornamento | Da RootFS1 usa il recupero associato al bundle della prova. | L'immagine di rollback associata alla candidata. |
| La root USB manca o è inservibile, mentre kernel e RootFS1 Revival si avviano | A NAS spento, avvia normalmente senza il supporto USB. Usa il soccorso RootFS1 e i suoi accessi predisposti. Nel banco a vassoi estratti questo percorso è stato ripetuto senza premere Reset. | Un ambiente in RAM per diagnosi e recupero. Per ripristinare `p1` serve il supporto atteso e un'immagine compatibile verificata. |
| Revival si avvia e il problema riguarda solo un'applicazione | Usa il ripristino del singolo pacchetto in **Aggiornamenti e pacchetti** con il servizio fermo. | La versione precedente dell'applicazione gestita, con i suoi dati persistenti. |
| Serve tornare a QTS, oppure la coppia kernel/soccorso Revival è indisponibile | Se U-Boot e la modalità di recupero vendor rispondono, segui la procedura QNAP per lo specifico TS-419P+, con Reset durante l'accensione e vassoi rimossi a NAS spento. | Il firmware QNAP di recupero. Sul banco ha riportato a QTS 4.0.1. Verifica prima l'avvio di QTS a vassoi estratti e poi procedi con la configurazione e il ripristino dati previsti dal vendor. |

Il **Reset di configurazione a QTS già avviato** agisce sulle impostazioni. Il **Reset durante l'accensione** può attivare il recovery firmware. Per gli effetti su accessi, gruppi e condivisioni fai riferimento al manuale della versione QTS in uso. Il soccorso Revival dipende dalla coppia NOR funzionante. Il recovery QNAP dipende dal loader e dalla sua modalità di rete. Se nessuno dei due risponde, il recupero richiede una diagnosi separata. [Guida ufficiale recovery QNAP ARM](https://www.qnap.com/en/how-to/faq/article/nas-recovery-guide-for-legacy-arm-based-nas) · [Manuale QTS 4.3.x sul reset](https://docs.qnap.com/operating-system/qts/4.3.x/en-us/GUID-DA141015-AF3D-45EC-A771-B6BC6B0C7FA1.html)

La [qualificazione RC25](../testing/rc25.md) distingue l'aggiornamento verificato sul TS-419P+ dalla prova di installazione e rollback delle immagini esatte in ARM926/QEMU.

Le immagini qualificate per il NAS di laboratorio sono riferimenti documentali. Per preparare un'immagine distribuibile, consulta [rilascio e licenze](../testing/release.md). [Implementazione SWUpdate](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/swupdate/README.md)
