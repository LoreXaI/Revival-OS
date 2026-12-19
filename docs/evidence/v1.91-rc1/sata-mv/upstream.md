# Storia di `sata_mv` e correzioni applicabili alla r4

Sul [TS-419P+](../../storage-native/sata-block.md) le baie dipendono dal Marvell 88SX7042 PCIe (`11ab:7042`). Il Kirkwood 6282 ha anche un controller SATA integrato. Il modulo `sata_mv` supporta entrambi attraverso percorsi distinti. Nel boot r4 osservato è attivo solo il 7042. **Linux 6.12.119 della r4 include già la correzione di libata per i comandi rinviati dal 7042 e il supporto alla coalescenza degli interrupt.** Linux 6.18.68 mantiene lo stesso codice del driver per questi due meccanismi. Dalle modifiche esaminate non emerge una patch da riportare sulla r4 per accelerare le baie.

## Dal primo driver al 7042

| Periodo | Modifica documentata | Rilevanza per il TS-419P+ |
| --- | --- | --- |
| 2005 | Brett Russ introduce il driver per il 6081 in [PIO](https://github.com/torvalds/linux/commit/20f733e7d75a16bffc34842b7682c9247dd5f954) e poi in [DMA](https://github.com/torvalds/linux/commit/31961943e3110c5a1c36b1e0069c29f7c4380e51). Le prime versioni sono in [`drivers/scsi`](https://github.com/torvalds/linux/blob/v2.6.15/drivers/scsi/sata_mv.c). | I test originali riguardano un altro chip. |
| 2007 | Alla [HighPoint 2310](https://github.com/torvalds/linux/commit/e93f09dc2d49d8e98818a93ad17f3ede91533738) segue l’[ID Marvell 7042](https://github.com/torvalds/linux/commit/6a3d586d8e8a50e4cfd7f8c36d82a53c5614e05b) in v2.6.22. [`02a121da5a53`](https://github.com/torvalds/linux/commit/02a121da5a53d415b6596bc19cc6999d295d32a4), in [v2.6.24](https://github.com/torvalds/linux/blob/v2.6.24/drivers/ata/sata_mv.c), distingue i registri di causa e maschera degli interrupt PCIe da quelli PCI. | Il nucleo SATA è simile al 6042. Gli indirizzi di bus errati potevano bloccare il 7042. Le prove del fix erano su x86 e x86-64. Il [ramo PCIe](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L3799-L3835) è presente nella r4. Il messaggio sui metadati HighPoint riguarda gli ID TTI. |
| 2008 | [NCQ su Gen II e IIE](https://github.com/torvalds/linux/commit/138bfdd03f2c08cc62b6af3900fb7be1c696315b) e [supporto platform](https://github.com/torvalds/linux/commit/f351b2d638c3cb0b95adde3549b7bfaf3f991dfa) in v2.6.25, poi [NCQ sul SoC](https://github.com/torvalds/linux/commit/02c1f32f1c524d2a389989f2482121f7c7d9b164). | Il supporto alle code NCQ precede la configurazione delle soglie IRQ. |
| 2009 | Correzioni per [maschera MSI](https://github.com/torvalds/linux/commit/9d51af7bd2f1d730cb6eeeb9ff837e3441ad4e07), [accesso a registri assenti sul Kirkwood](https://github.com/torvalds/linux/commit/44c65d169c5d2e5c872581ebc65f12710d7c3b71) e [maschera IRQ durante avvio e arresto delle porte](https://github.com/torvalds/linux/commit/933cb8e5fcdebd4b666165e3f039f814d62b0e52). | La prima dipende dall’uso di MSI, la seconda interessa il SATA integrato, la terza riguarda anche il rilevamento a caldo. Nessuna delle tre stabilisce una soglia di coalescenza. |

### Quando diventano configurabili gli interrupt

Nel 2006 il driver [riconosceva gli interrupt aggregati](https://github.com/torvalds/linux/commit/615ab95342f6245026d8974b9724f7ea57d9a184) se il BIOS aveva lasciato attiva la funzione. Nel 2008 [`f9f7fe014fc7`](https://github.com/torvalds/linux/commit/f9f7fe014fc7197a5f36f9d9859cbb27c3bdd2ab) ne maschera tutti i bit. Tra [v2.6.29](https://github.com/torvalds/linux/blob/v2.6.29/drivers/ata/sata_mv.c) e [v2.6.30](https://github.com/torvalds/linux/blob/v2.6.30/drivers/ata/sata_mv.c), Mark Lord introduce le due modifiche decisive.

1. [`2b748a0a3448`](https://github.com/torvalds/linux/commit/2b748a0a344847fe6b924407bbe153e1878c9f09) aggiunge `irq_coalescing_io_count` e `irq_coalescing_usecs`. Con entrambe le soglie positive è sufficiente raggiungere il numero di comandi SATA completati oppure la scadenza del timer dopo un completamento. Uno zero disattiva la funzione. I parametri sono globali al driver e partono a zero.
2. [`6abf46782612`](https://github.com/torvalds/linux/commit/6abf4678261218938ccdac90767d34ce9937634f) permette di contare insieme otto porte su due gruppi hardware (HC) Gen II/IIE. Il 7042 ha quattro porte su un solo HC. Usa [le soglie di HC0](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L1060-L1122), condivise dalle baie. Anche il driver platform riceve i parametri globali se viene inizializzato.

Due hash possono confondere la datazione. [`cdf7da899d84`](https://github.com/torvalds/linux/commit/cdf7da899d840d47e075ff3bd761290653c68b77) corregge un indirizzo DMA su SuperH SH7709S. [`08abe18af1f7`](https://api.github.com/repos/torvalds/linux/commits/08abe18af1f78ee80c3c3a5ac47c3e0ae0beadf6) è un merge con un conflitto nel driver WiMAX. [Il file a quel punto della storia](https://github.com/torvalds/linux/blob/08abe18af1f78ee80c3c3a5ac47c3e0ae0beadf6/drivers/ata/sata_mv.c) contiene già le soglie. Per attribuirne l’introduzione vale il diff di `2b748a0a3448`.

## Correzioni del 2026 e rami stable

I tag indicano il passaggio osservato nel codice fra versioni consecutive. I link delle colonne stable puntano ai rispettivi backport, che hanno hash propri.

| Commit mainline | Primo tag mainline verificato | Serie 6.12 | Serie 6.18 | Effetto sulle baie |
| --- | --- | --- | --- | --- |
| [`ce4548807d2e`](https://github.com/torvalds/linux/commit/ce4548807d2e4ae48fd0dbe38865467369877913) | [v7.1](https://github.com/torvalds/linux/blob/v7.1/drivers/ata/libata-scsi.c) | [6.12.92](https://github.com/gregkh/linux/commit/f056f06e8068b02c3963a0630b3303638d799b46) | [6.18.34](https://github.com/gregkh/linux/commit/f207ebd5656e7eadb6b17e23ed763f4c3ac8637c) | Rilevante quando il driver rinvia un comando per l’intera porta. Presente in entrambi i kernel. |
| [`ef19a9cf0379`](https://github.com/torvalds/linux/commit/ef19a9cf037957fe3a35df8355c76ff0a63a0436) | [v7.2](https://github.com/torvalds/linux/blob/v7.2/drivers/ata/sata_mv.c) | [6.12.103](https://github.com/gregkh/linux/commit/1817d9db4c7700497a2c2ce45fd944a33ff0b61c) | [6.18.44](https://github.com/gregkh/linux/commit/a0f288ebe6d8ab78527bed2e331033255b9e065f) | Il [probe platform](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L4025-L4064) accetta una o due risorse per DT e schede legacy. Il 7042 viene enumerato via PCIe. |
| [`f658c7bd7880`](https://github.com/torvalds/linux/commit/f658c7bd7880ab642e3531f15a5df73fc0519f5f) | [v7.4-rc1](https://github.com/torvalds/linux/blob/v7.4-rc1/drivers/ata/sata_mv.c) | Assente in 6.12.119 e 6.12.122 | Assente in 6.18.68 | Abilita la presenza disco sui LED del SATA integrato. Nella r4 [`mv_soc_enable_leds()`](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L3384-L3390) ritorna subito. Il [lampeggio con NCQ](https://github.com/torvalds/linux/commit/000b344f4ca7828ee43940255c8bbb32e2c7dbec) è una funzione precedente e separata. |

### Perché il fix dei LED non risolve il conflitto con GE1

Nell’[inventario r4](hardware.md), GE1 occupa MPP21 e `f1080000.sata` resta senza driver anche se il nodo DT è abilitato e le due PHY sono associate. Le porte `ata1`–`ata4` risalgono tutte a `0000:01:00.0`. Il [core dei driver](https://github.com/gregkh/linux/blob/v6.12.119/drivers/base/dd.c#L694-L717) interrompe l’associazione su errore di `pinctrl_bind_pins()` prima di invocare il probe. Sul SoC fallisce quindi prima del controllo delle risorse di `ef19a9cf0379` e prima della [chiamata a `enable_leds`](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L3916-L3923). Inoltre, fra le [operazioni hardware](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L799-L823) il 7042 seleziona `mv6_enable_leds`, mentre `f658c7bd7880` modifica solo `mv_soc_enable_leds`.

### Perché conta il rinvio per porta

Dal [2009](https://github.com/torvalds/linux/commit/159a7ff7a13f9a02c75006f40c0561a3a81aefcd) `sata_mv` riserva il link con `ap->excl_link` per far passare un comando non NCQ quando si svuota la coda. Anche con un solo disco per porta, [`mv_qc_defer()`](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L1387-L1441) può restituire `ATA_DEFER_PORT`. La [gestione generica dei comandi non NCQ in attesa](https://github.com/torvalds/linux/commit/0ea84089dbf62a92dc7889c79e6b18fc89260808) poteva interferire con questa esclusività.

Dopo `ce4548807d2e`, [libata in 6.12.119](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/libata-scsi.c#L1865-L1931) e [in 6.18.68](https://github.com/gregkh/linux/blob/v6.18.68/drivers/ata/libata-scsi.c#L1853-L1919) libera il comando ATA e segnala `SCSI_MLQUEUE_HOST_BUSY` affinché SCSI lo ripresenti. La memorizzazione in `link->deferred_qc` resta disponibile per `ATA_DEFER_LINK` con comando non NCQ. La successiva [gestione dei timeout dei comandi in attesa](https://github.com/torvalds/linux/commit/2e1d2e65e773d67dab163127f11a47dab0fbca9f) è anch’essa presente in [6.12](https://github.com/gregkh/linux/commit/f97c48ff71036aeff3cffc70a51635bd35bf62be) e [6.18](https://github.com/gregkh/linux/commit/4c8d7595a10a630bc7ab8b017ca88944f92b39b0). Queste correzioni riguardano l’avanzamento dei comandi e il recupero errori. Non misurano il costo degli IRQ.

## Verifica sui sorgenti e limiti

Il confronto SHA-256 dei file locali in `drivers/ata/` con i tag stable ha dato corrispondenza completa. I prefissi riportati permettono di riconoscere le copie confrontate.

| Tag | `sata_mv.c` | `libata-scsi.c` |
| --- | --- | --- |
| [v6.12.119](https://github.com/gregkh/linux/tree/v6.12.119/drivers/ata) | `a66456a982c5907c` | `7171b8855fc74c89` |
| [v6.18.68](https://github.com/gregkh/linux/tree/v6.18.68/drivers/ata) | `a7c5769e144e0f47` | `c708aaa1afd3da58` |

Il diff completo di `sata_mv.c` tra i due tag cambia solo tre inizializzatori per l’allocazione circolare dei tag, la configurazione SCSI e la rimozione del driver platform. In [6.12.122](https://github.com/gregkh/linux/blob/v6.12.122/drivers/ata/sata_mv.c) il file coincide ancora con quello della r4. Cambia [`libata-scsi.c`](https://github.com/gregkh/linux/blob/v6.12.122/drivers/ata/libata-scsi.c), con `ata_scsi_qc_issue()` invariata.

In [v7.4-rc7](https://github.com/torvalds/linux/blob/v7.4-rc7/drivers/ata/sata_mv.c) sono ancora identiche alla r4 le funzioni `mv_set_irq_coalescing`, `mv_set_main_irq_mask`, `mv_interrupt`, `mv_host_intr`, `mv_process_crpb_entries` e `mv_qc_defer`. Nel frattempo upstream ha modificato la gestione di [IRQ platform](https://github.com/torvalds/linux/commit/692a9643058cb2be676756238f778b97588ee51c), [clock](https://github.com/torvalds/linux/commit/427ac6f5ff7607da32862f2918ca6e4bd32252f0) e [allocazioni](https://github.com/torvalds/linux/commit/4dd10fbbeb9c33709edc89916e19c03c780a0751).

Il confronto è statico e circoscritto ai tag indicati. Le differenze di block layer, SCSI, MD e configurazione possono modificare il comportamento complessivo. La cronologia da sola non stabilisce se aggregare i completamenti riduca il carico della CPU o aumenti la latenza dei client sulla r4.

[Indice dello studio SATA](README.md)
