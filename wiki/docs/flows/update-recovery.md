# Aggiornare o recuperare il sistema

Revival mantiene distinti immagine di sistema, configurazione persistente e volume dati. L'applicazione di un aggiornamento firmato e il successivo avvio sono due passaggi da verificare. I pacchetti applicativi usano il proprio registro delle versioni e possono essere aggiornati separatamente.

## Caricare un aggiornamento in Revival

Per aggiornare un TS-419P+ che usa già il profilo Revival LCD Net, scarica il template della preview. Il kit usa un'immagine offline della USB di destinazione, la root candidata, la root attualmente installata come rollback e le chiavi corrispondenti agli ancoraggi fidati già configurati. [Kit generico](https://github.com/LoreXaI/Revival-OS/releases/tag/v1.0-rc25-preview.2) · [Preparazione e firma dell’aggiornamento](https://github.com/LoreXaI/Revival-OS/blob/main/docs/releases/v1.0-rc25-preview.2.md#update-an-existing-revival-lcd-net-installation)

1. Identifica versione, destinazione e impronta SHA-256 del bundle per il profilo previsto. La verifica della firma si svolge con le chiavi fidate del sistema.
2. Nel pannello amministrativo apri **Sistema → Aggiornamenti e pacchetti → Aggiornamento della root di sistema**. Seleziona il file `.swu` di sistema e usa **Prepara e verifica la root**. Attendi che il pannello confermi la preparazione del bundle.
3. Usa **Riavvia in manutenzione** per avviare l'applicazione. Dopo il riavvio ordinato controlla la versione, lo stato dell'installazione e l'accesso amministrativo.
4. Verifica configurazione e servizi che usavi prima del riavvio. Per lo storage controlla disponibilità dei volumi, membri RAID ed eventuali errori del filesystem. Per le applicazioni controlla che impostazioni e sessioni attese siano ancora disponibili.

Per un pacchetto applicativo `.swu` usa la sezione **Installa un pacchetto applicativo** nella stessa pagina, quindi **Verifica il pacchetto** e **Installa pacchetto**. Gli aggiornamenti del sistema e i pacchetti usano verifiche e procedure di attivazione distinte. [Controlli del pannello](https://github.com/LoreXaI/Revival-OS/blob/main/ui/phase4/observer.html) · [Gestore dei pacchetti](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/apps/README.md)

## Scegliere il percorso di recupero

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
