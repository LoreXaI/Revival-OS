# Architettura

Revival OS 1.0-rc25 è la prima base sorgente pubblica per il QNAP TS-419P+. Il profilo hardware usa Linux 6.12.119 su Marvell Kirkwood e un ambiente utente ARMv5 costruito con Buildroot 2025.02.20. Il profilo ARM926 per QEMU riproduce i flussi software, mentre le periferiche specifiche del NAS richiedono il banco fisico. [Profilo TS-419P+](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/configs/revival_services_ts419_armv5_defconfig) · [Build di sistema](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/README.md)

| Componente | Responsabilità |
| --- | --- |
| Avvio e soccorso | U-Boot avvia il kernel Revival e l’ambiente RootFS1 in RAM. RootFS1 seleziona la root USB e gestisce aggiornamento e recupero. |
| Sistema su USB, `p1` | La root ext4 in sola lettura contiene Buildroot, moduli, programmi di sistema, pannello e servizi. |
| Stato su USB, `p2` | La seconda partizione ext4 dello stesso supporto conserva impostazioni, stato degli aggiornamenti e pacchetti applicativi gestiti. |
| Dischi SATA | Linux MD ed ext4 gestiscono i volumi dati. I servizi accedono ai volumi e alle cartelle ammessi dalla configurazione. |
| Stato di esecuzione | Le cache in RAM espongono telemetria, eventi e identità dei mount attivi. Lo stato selezionato viene salvato su `p2`. |

La separazione fra `p1`, `p2` e i dischi SATA permette di sostituire l’immagine di sistema mantenendo configurazione e dati. Le operazioni privilegiate passano da componenti nativi con controlli appropriati al dominio. Il pannello e la CLI `revivalctl` condividono il gestore delle configurazioni per le funzioni che espongono entrambi. [Assemblaggio della root](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/build-ext4-root.sh) · [Verifica della partizione di stato](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/revival-state) · [Gestore delle configurazioni](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/config/revivalctl.c)

- [Avvio e ripristino](boot-recovery.md) segue il passaggio da RootFS1 alla root USB e il ciclo dell’aggiornamento firmato.
- [Origini dell'avvio e programmazione NOR](../testing/boot-nor.md) ricostruisce il primo bootstrap, le prove kexec e la scelta dei sette blocchi.
- [Archiviazione e RAID](../domains/storage.md) descrive volume primario, volumi aggiuntivi, SMART e registro eventi.
- [Ventola e protezione termica](../domains/thermal.md) descrive la curva adattiva, la finestra ATA e le condizioni di protezione.
- [Collaudi](../testing/index.md) distingue riscontri fisici, prove emulabili ed evidenze di rilascio.
