# Archiviazione e RAID

**Candidata 1.91** · [Verificare il registro BBL e predisporlo su un RAID1 compatibile](../testing/raid1-bbl-02.md) · [Come riconoscere una copia RAID1 incompleta dopo il recupero](../testing/raid1-bbl-01.md).

Il TS-419P+ con RC25 separa la [root e lo stato su USB](../architecture/boot-recovery.md) dai dati sui dischi SATA. Il profilo fisico qualificato usa il RAID1 QNAP a due membri con filesystem ext4. Revival riconosce l’array e il mount con più riscontri, fra cui generazione del dispositivo, identità MD, identità ext4 e mount effettivo. Il nome Linux del disco può cambiare. [Importazione RAID](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/revival-raid-startup) · [Identità del volume gestito](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/storage-policy/storage-topology.sh)

Per distinguere la rilevazione di un disco sul bus, l'avvio del motore e l'alimentazione della baia, consulta [BAY-01 · Avvio dei dischi](../testing/bay-01.md).

## Volume primario e volumi aggiuntivi

L’importazione del primario in sola lettura verifica l’array e monta ext4 con il replay del journal disabilitato. Il passaggio alla scrittura è una transizione esplicita. Il gestore controlla salute dell’array, identità del filesystem e stato del mount. I consumatori gestiti verificano il volume prima di accedere ai dati. Il primario resta il riferimento dello scheduler per i test SMART e il controllo periodico di coerenza del RAID. [Importazione in sola lettura](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/revival-raid-read-only) · [Transizione in scrittura](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/revival-raid-read-write) · [Scheduler di manutenzione](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/storage-maintenance/revival-storage-maintenance)

I volumi aggiuntivi hanno registrazioni persistenti, identità proprie e stati di mount indipendenti. Il gestore riconosce RAID0, RAID1, RAID10, RAID5 e RAID6 con le configurazioni di membri previste dal profilo. Le operazioni selettive su volumi aggiuntivi hanno copertura su dischi virtuali, inclusi isolamento dal primario, ripristino dei mount e verifica delle identità. Il registro di qualifica fisica della RC25 riguarda il RAID1 a due membri. [Registro dei volumi](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/storage-layout/storage-volumes) · [Prove dei volumi aggiuntivi in QEMU](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/storage-layout/test-storage-volumes-qemu.py) · [Prove dei livelli MD in QEMU](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/storage-layout/test-native-raid-modes-qemu.py) · [Evidenze RC25](https://github.com/LoreXaI/Revival-OS/blob/main/docs/evidence/v1.0-rc25/README.md)

## Recupero automatico all’avvio

La candidata 1.91 basata sulla r4 ripristina automaticamente i volumi completi già registrati quando la configurazione ne prevede il montaggio. Il percorso copre il RAID1 primario a due membri, RAID0 e RAID1 a due, tre o quattro membri, RAID5 a tre o quattro membri, RAID6 e RAID10 a quattro membri. La qualificazione di questo automatismo usa dischi virtuali in ARM926.

In **Archiviazione → Volumi e RAID** controlla il volume, la fase del recupero e lo stato del montaggio. Quando Linux MD fornisce misure coerenti, la dashboard mostra la percentuale e il tempo residuo stimato per la risincronizzazione o la ricostruzione. Il replay del journal, il montaggio e il rientro dei servizi vengono mostrati come fasi successive quando si applicano.

Se un membro atteso viene rilevato in ritardo, Revival rivaluta l’importazione. Se manca ancora un membro o i metadati non concordano, il recupero si ferma e la dashboard indica il motivo. **Dischi e SMART** permette di verificare la baia. Per un RAID degradato il collegamento a **Preparazione dischi** porta alle azioni disponibili per i membri superstiti verificati. [Arresto imprevisto e ripristino](../architecture/boot-recovery.md#arresto-imprevisto-e-pannello-frontale)

## Recupero RAID

In **Archiviazione → Preparazione dischi**, **Recupero RAID** mostra le azioni pertinenti al volume e allo stato corrente. **Verifica assemblaggio** controlla i superstiti di un array fermo. L’anteprima indica quanti membri sono presenti. Dopo la conferma l’array viene assemblato in sola lettura e il filesystem rimane smontato.

Per un array attivo con un solo membro mancante, seleziona il ricambio. **Verifica preparazione** propone una GPT e una partizione sul disco senza firme. **Verifica nuovo membro** propone la ricostruzione sulla partizione di ricambio. Ogni passo mostra la destinazione e richiede una conferma. In presenza del disco originale puoi usare **Verifica reintegro** dalla scheda dell’array.

Il pulsante **?** in **Recupero RAID** spiega come scegliere il ricambio. Il piano verifica che i settori logici abbiano la stessa dimensione e che la partizione raggiunga almeno la dimensione della più piccola tra le partizioni superstiti verificate. Per un disco vuoto conta lo spazio utilizzabile dopo le riserve GPT e l’allineamento. In caso di incompatibilità accertata il piano riporta le due dimensioni in byte. Se i dischi cambiano, rileggi l’inventario e prepara un nuovo piano. [Verifica del ricambio](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/storage-layout/storage-raid-replace)

Lo stato di Linux MD mostra l’avanzamento. Se la sostituzione resta pendente, **Verifica sostituzione** rivaluta i metadati e l’intento registrato. A ricostruzione conclusa i volumi aggiuntivi smontati tornano disponibili con **Monta volume**. Il primario smontato torna disponibile attraverso il normale avvio con le identità aggiornate. **Ricrea il RAID** crea un nuovo array e cancella i dati del volume indicato. **Verifica RAID** è il controllo di coerenza programmabile. [Perimetro e prove di recupero](https://github.com/LoreXaI/Revival-OS/blob/main/docs/evidence/storage-native/raid-recovery.md) · [Avvio e ripristino](../architecture/boot-recovery.md)

## SMART, standby ed eventi

La [diagnostica preventiva](preventive-storage.md) descrive come Revival unisce i segnali del disco alla ridondanza residua per valutare l'impatto sul volume e sui servizi.

**Dischi e SMART** mostra stato di alimentazione, ultima temperatura, attributi disponibili e informazioni diagnostiche. Il campionatore verifica il modo energetico ATA prima di leggere SMART, così gli attributi di un disco in standby confermato restano disponibili dalla cache. La pagina distingue un dato in cache da un’acquisizione recente. I contatori e le tendenze aiutano a riconoscere degrado, errori del collegamento e guasti già segnalati dal firmware. [Campionatore storage](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/revival-storage-health) · [Decodifica SMART](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/storage-policy/storage-smart-decode.awk)

**Standby dischi** consente di mantenere l’impostazione del firmware, disattivare il timer o richiedere 30, 60, 90 o 120 minuti. Revival applica la configurazione ai membri in rotazione di un RAID gestito sano e inattivo. Per un disco già in standby attende il normale risveglio. La dashboard distingue il timer impostato dal passaggio allo standby effettivamente osservato. La [policy termica](thermal.md) usa queste informazioni per decidere quando aggiornare le temperature e come regolare la ventola. [Dominio Standby dischi](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/config/domains/energy.json) · [Campionatore storage](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/revival-storage-health)

**Eventi storage** raccoglie transizioni RAID, esiti SMART, timeout SCSI, errori ext4 e avvisi di spazio. Il registro tiene fino a 48 eventi e il pannello mostra i 32 più recenti. Svuotare lo storico richiede la revisione visualizzata e lascia consultabili gli avvisi attivi e lo storico SMART. I test SMART programmati e il controllo di coerenza sono disattivati nelle impostazioni di partenza. [Registro ed eventi storage](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/storage-events/README.md) · [Impostazioni di manutenzione](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/storage-policy/defaults.tsv)

## Capacità native nella RC25

Sui due WD20EARX con firmware `51.0AB51`, l'IDENTIFY memorizzato da libata riporta read look-ahead e write cache attivi. APM, AAM e SCT Error Recovery Control risultano assenti su queste unità. Il Marvell 88SX7042 usa `sata_mv`, due link a 3,0 Gb/s e NCQ a profondità 31. `mq-deadline` è attivo sui singoli dischi. Sul device MD sono disponibili parametri come il read-ahead, con il selettore dell'elevator assente. [Inventario e decisioni dell'audit](https://github.com/LoreXaI/Revival-OS/tree/main/docs/evidence/storage-native)

Il RAID1 può servire una scansione prevalentemente da un membro. Prima di attribuire una lentezza a SATA o al filesystem conviene distinguere attesa dei dischi, cache e lavoro dell'applicazione. Le impostazioni correnti di queueing, read-ahead, writeback e manutenzione restano il riferimento. L'audit definisce come provare una modifica mirata se emerge contesa misurabile. [Prestazioni e perimetro delle prove](../testing/performance.md#audit-delle-capacita-native-dello-storage)

## Qualificazione comunitaria

Il primo profilo informativo riguarda il WD20EARX-00PASB0 con firmware `51.0AB51`, osservato su due unità. Elenca capacità ATA dichiarate e stati registrati da libata. Il rapporto del banco conserva layout RAID, collegamento SATA e prestazioni della configurazione effettiva. Un contributo può aggiungere osservazioni ed evidenze riproducibili anche da un'altra distribuzione Linux. Il profilo serve a documentare l'hardware, mentre la configurazione RC25 resta gestita dalle policy esistenti. [Addendum di fattibilità e profilo](https://github.com/LoreXaI/Revival-OS/blob/main/docs/evidence/storage-native/community-qualification.md)

[Discovery](https://github.com/LoreXaI/Revival-OS/tree/main/kit/storage-discovery) genera un rapporto JSON in sola lettura sul NAS o su un PC Linux. È stato verificato su RC25 e Ubuntu. Il formato usa alias locali alla raccolta e consente di aggiungere modello e firmware dopo aver scelto di includerli.
