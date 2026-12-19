# Prima installazione da QTS

Per preparare i file dal PC consulta [Revival OS Manager](manager.md). La [qualifica della 1.90](../testing/v1.90.md) riguarda il passaggio da un’installazione Revival già avviabile.

Questa pagina descrive il passaggio qualificato in laboratorio sul **QNAP TS-419P+** e i controlli necessari per ripeterlo. Gli strumenti pubblici permettono di assemblare una base servizi, la coppia kernel e RootFS1 e la USB con le proprie chiavi. Il percorso completo da QTS con queste immagini resta da qualificare sul dispositivo. [Kit di build e firma](https://github.com/LoreXaI/Revival-OS/blob/main/kit/README.md)

## Prima di intervenire sul dispositivo

Conserva a portata di mano le istruzioni per [tornare a QTS](qnap-recovery.md) e la [sequenza di prima installazione](https://github.com/LoreXaI/Revival-OS/blob/main/recovery/first-install/README.md).

- Scarica il kit generico LCD Net per TS-419P+ e verifica gli SHA-256. Usa il template per preparare offline la USB e la coppia kernel e soccorso con le chiavi del dispositivo. [Kit generico](https://github.com/LoreXaI/Revival-OS/releases/tag/v1.0-rc25-preview.2) · [Procedura guidata](https://github.com/LoreXaI/Revival-OS/blob/main/docs/releases/v1.0-rc25-preview.2.md)
- Identifica il modello esatto, la versione QTS e il layout di avvio in uso. Il banco ha acquisito QTS 4.3.3.2784 e ha eseguito il collaudo del primo avvio diretto a partire da QTS 4.0.1 ottenuto tramite recupero vendor. La ripetizione del passaggio da altre configurazioni QTS va verificata per il kit di distribuzione. [Note QNAP per QTS 4.3.3.2784](https://www.qnap.com/en-us/release-notes/qts/4.3.3.2784/20240619)
- Conserva copie verificate di dati, configurazione e riferimenti di avvio del proprio NAS. Prepara il recupero ufficiale con un altro PC e accesso fisico al dispositivo. La guida QNAP include espressamente il TS-419P+. [Recovery ufficiale QNAP per NAS ARM legacy](https://www.qnap.com/en/how-to/faq/article/nas-recovery-guide-for-legacy-arm-based-nas)
- Usa una coppia identificata di **kernel e RootFS1**, un supporto USB con **root `p1` e stato `p2`**, e moduli corrispondenti al kernel in avvio. Il kit va verificato contro il layout e i digest del manifest. Gli accessi amministrativi e le chiavi del dispositivo si preparano in fase di provisioning. [Avvio e layout](../architecture/boot-recovery.md) · [Creazione delle immagini](../testing/release.md)
- Nel banco QTS 4.0.1, confronta due copie indipendenti della NOR e la tabella MTD con la coppia di avvio assemblata. Il preflight calcola offline gli SHA-256 delle regioni modificate e di quelle da preservare. Prima del riavvio confronta le riletture fisiche con il rapporto che rispecchia il riempimento del programmatore. [Preflight NOR del kit](https://github.com/LoreXaI/Revival-OS/blob/main/kit/README.md#check-the-nor-footprint-offline)

## Le tappe dimostrate sul banco

La coppia di manutenzione RC11 è stata identificata in due riletture storiche concordi. Il programmatore ha riempito con `0x00` i 170 316 byte successivi alla uImage fino alla fine del settimo blocco. Il kit generico usa `0xff`. I digest attesi del prefisso, di `mtd1` e dell’intera NOR sono quindi diversi. Verifica il [modello di preflight](https://github.com/LoreXaI/Revival-OS/blob/main/recovery/nor-preflight/README.md) prima di confrontare le riletture.

| Fase | Riscontro richiesto |
| --- | --- |
| **QTS e recupero** | Il recupero vendor ha riportato a QTS 4.0.1. L'avvio e l'accesso amministrativo sono stati verificati con i vassoi estratti. |
| **Prima installazione persistente di Revival** | Il laboratorio ha programmato e riletto gli slot kernel `mtd1` e RootFS1 `mtd2`. Sono stati verificati U-Boot, ambiente, configurazione QNAP e RootFS2, conservati rispetto alla baseline. La preparazione dei due slot è una fase di installazione dedicata. |
| **Soccorso Revival** | Primo avvio ordinario senza USB operativa e senza dischi dati, con RootFS1 in RAM. Verificati SSH amministrativo e rilevamento dei controller. |
| **Avvio su USB** | Dopo le correzioni del profilo USB, verificati il passaggio automatico a Buildroot, il mount della root in sola lettura e l'accesso amministrativo. |
| **Adozione dei dati** | L'array preesistente si identifica e si verifica prima dell'accesso. Il RAID1 a due membri con ext4 è il caso fisico documentato. La scrittura segue una transizione esplicita, distinta dalla preparazione di nuovi dischi. [Storage e RAID](../domains/storage.md) |

Il pacchetto `.swu` della RC25 aggiorna una **installazione Revival già avviabile**. L'aggiornamento firmware QTS resta il percorso del vendor. L'avvio temporaneo di Revival via prompt U-Boot e TFTP è stato studiato come alternativa alla scrittura iniziale, con un perimetro fisico distinto dalla procedura dimostrata sopra. [Aggiornamenti e recupero](update-recovery.md)

## Primo avvio gestito

1. Dopo la verifica della NOR, accendi normalmente con USB e vassoi estratti. Controlla l’identità SSH e l’accesso al soccorso in RAM. Il tasto Reset è riservato alla procedura di ritorno a QTS.
2. A NAS completamente spento collega la USB di Revival. Accendi normalmente e verifica dalla dashboard l’avvio dalla USB, la partizione di stato, la temperatura e l’accesso amministrativo.
3. Usa **Spegni NAS** dalla dashboard per il passaggio successivo. Attendi lo spegnimento completo prima di inserire o estrarre USB e vassoi. Se usi **Prepara spegnimento**, attendi la conferma **Pronto per lo spegnimento manuale**. Indirizzo IP, LED e LCD indicano l’avvio del dispositivo. La conferma di spegnimento riguarda anche lo smontaggio dei volumi e l’arresto di MD.
4. Reinserisci i dischi nell’ordine registrato, a NAS spento. Accendi e verifica in dashboard modello, ruoli e stato del volume prima di abilitare la scrittura. Se il primario resta offline dopo un’interruzione, conserva i dischi e le informazioni diagnostiche e verifica il percorso di recupero. La creazione di un nuovo array e la formattazione vanno riservate ai supporti da inizializzare. [Archiviazione e RAID](../domains/storage.md)

## Cosa serve per distribuire le immagini

Gli strumenti e le istruzioni pubblici coprono la preparazione della coppia kernel e RootFS1, della USB, delle chiavi e dei checksum. Un firmware pronto da installare richiede il collaudo fisico delle immagini esatte. La prova deve partire dalla configurazione QTS dichiarata, avviare prima il soccorso e poi la root USB, verificare accessi e adozione del volume, eseguire aggiornamento e rollback e confermare il recupero fino a QTS. [Stato del kit e criteri di rilascio](../testing/release.md#stato-del-kit-pubblico)
