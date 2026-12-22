# Avvio e ripristino

Il profilo RC25 qualificato parte da U-Boot originale. Il loader consegna il controllo al kernel Linux per il TS-419P+ e a RootFS1, un ambiente di soccorso in RAM. RootFS1 verifica il supporto USB previsto e prepara il passaggio a Buildroot. Se manca una root riconoscibile o la verifica fallisce, il soccorso rimane disponibile. [Assemblaggio di RootFS1](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/direct-rootfs1/pack.py) · [Selezione della root USB](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/direct-rootfs1/usb-root)

```text
U-Boot originale
  └─ Linux su NOR (mtd1) + RootFS1 su NOR (mtd2), caricato in RAM
      ├─ USB assente o root rifiutata → ambiente di soccorso
      └─ USB verificata → switch_root → Buildroot su p1
                            ├─ p2 → configurazione, stato, pacchetti
                            └─ SATA → volumi dati, dopo verifica e adozione
```

Il primo passaggio da QTS richiede la coppia per la flash interna NOR e il supporto USB corrispondente. Una volta avviato Revival, il bundle SWUpdate aggiorna la root USB. Un cambio di kernel si gestisce come una nuova coppia di avvio da qualificare con i propri moduli. [Prima installazione da QTS](../flows/first-install.md) · [Manutenzione del kernel](kernel-maintenance.md)

## Supporto USB e dati

La [ricostruzione delle origini dell'avvio](../testing/boot-nor.md) documenta il passaggio dal bootstrap in RAM all'uso di RootFS1 e spiega perché la procedura conserva l'ottavo blocco di `mtd1`.

RootFS1 verifica che la partizione candidata abbia l’identità ext4 attesa e appartenga a un dispositivo USB. Verifica anche la presenza di `init` e dell’indice dei moduli del kernel in esecuzione. La root viene montata in sola lettura, con il replay del journal disabilitato. Dopo l’avvio di Buildroot, il gestore dello stato associa `p2` al dispositivo da cui è montata `p1` e verifica identità e opzioni di mount prima di consentire scritture persistenti. I volumi SATA entrano in gioco più avanti, attraverso la configurazione [storage](../domains/storage.md). [Controlli della root USB](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/direct-rootfs1/usb-root) · [Controlli dello stato persistente](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/revival-state)

## Aggiornamento firmato

1. Il sistema in esecuzione prepara il bundle sulla partizione di stato. SWUpdate verifica il contenitore firmato e i digest dei payload dichiarati. Il gestore dell’aggiornamento registra la richiesta per il riavvio ordinato. [Verificatore SWUpdate](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/swupdate/README.md) · [Gestore aggiornamenti](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/revival-system-update)
2. Nel soccorso, un manifest Ed25519 lega le immagini candidata e di ripristino alla piattaforma, al layout GPT e alle identità delle partizioni. Il writer verifica la destinazione e, durante l’installazione, la root di partenza. Scrive `p1` e verifica l’immagine riletta. La scrittura dell’immagine di sistema interessa solo `p1`. [Verifica del manifest e scrittura](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/usb-release-rescue.c)
3. La root aggiornata avvia un periodo di prova legato al boot corrente. Il servizio conferma l’avvio quando è pronto un listener amministrativo. Se l’installazione fallisce, il soccorso tenta il ripristino dell’immagine associata al bundle. Una prova in sospeso mantiene disponibile il recupero da RootFS1. [Stato del soccorso](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/direct-rootfs1/maintenance-state) · [Installazione e rollback](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/direct-rootfs1/maintenance-worker) · [Conferma di avvio](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/S99revival-system-update)

## Qualificazione RC25

Sul TS-419P+ la prova dell’ultima immagine ha verificato l’aggiornamento, il digest della root riletta, il riavvio ordinato e il ritorno dei servizi. Il ciclo delle due immagini firmate, con installazione e rollback e confronto byte per byte di `p2` e GPT, è documentato separatamente in ARM926 QEMU. Le immagini di laboratorio sono legate al provisioning del banco. I criteri per preparare immagini distribuibili sono raccolti nella documentazione di rilascio. [Evidenze RC25](https://github.com/LoreXaI/Revival-OS/blob/main/docs/evidence/v1.0-rc25/README.md) · [Prova di recupero in QEMU](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/test-usb-release-rescue-qemu.py) · [Preparazione delle release](https://github.com/LoreXaI/Revival-OS/blob/main/docs/releasing.md)

## Arresto imprevisto e pannello frontale

L’importazione RC25 richiede due membri RAID1 concordi e puliti. Nella candidata 1.91 basata sulla r4, il recupero all’avvio può importare in sola lettura un volume completo già registrato, anche quando lo spegnimento ha lasciato MD o ext4 da recuperare. Revival verifica identità, ruoli e generazione dei membri e applica le protezioni storage prima di abilitare la scrittura. Linux MD esegue la risincronizzazione dove prevista. A operazione conclusa, ext4 può riprodurre il solo journal. Revival rimonta il volume e ripristina i servizi previsti dalla configurazione. Il primario richiede l’avvio in scrittura già abilitato. Una manutenzione interrotta continua a seguire il proprio registro. [Geometrie e stato in dashboard](../domains/storage.md#recupero-automatico-allavvio) · [Qualificazione ARM926](https://github.com/LoreXaI/Revival-OS/blob/candidate/1.91/docs/evidence/v1.91-rc1/storage-boot-recovery.md)

La [procedura amministrativa di recupero](../domains/storage.md#recupero-raid) consente di assemblare un RAID degradato già registrato quando i superstiti e i loro superblocchi sono verificabili. Il filesystem resta smontato. Quando esiste un intento di sostituzione, il backend lo confronta con le identità e i ruoli effettivi prima di completare il registro o riprendere la stessa ricostruzione. Il RAID5 o RAID6 con parità sporca e membri assenti resta indisponibile per questo percorso.

La presa visione proposta usa **Enter e Select** insieme sul display. È indipendente dal ripristino. Sul TS‑419P+ la spia **Status** è verde/rossa, **LAN** è ambra e **USB** è blu. La spia ambra **eSATA** ha un simbolo distinto. Il dettaglio del recupero appartiene al display e alla dashboard. L’accensione al ritorno della rete elettrica si qualifica separatamente dal rientro dei servizi dopo il boot. [Specifiche QNAP TS‑419P+](https://www.qnap.com/en-us/product/ts-419p%2B/specs/hardware)
