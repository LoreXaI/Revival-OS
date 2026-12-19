# TS-419P+ · controller SATA e porte nella r4

**I due membri del RAID1 di prova condividono il controller PCIe.** In tutte e tre le [prove fisiche A, D e B](../storage-r4.md) il percorso sysfs di entrambi passa dal ponte `0000:00:01.0` e dalla funzione `0000:01:00.0`. La numerazione delle baie frontali rimane da verificare. Nell’avvio osservato il controller SATA integrato rimane senza driver per un conflitto con GE1. Il cablaggio delle prese eSATA richiede un riscontro dedicato.

## Riscontro in servizio

L’[inventario in sola lettura](inventory.tsv) fornito dal banco dopo le prove identifica Linux `6.12.119-lcd-lab-revival-direct-services`. La fotografia descrive un singolo avvio. Il driver è `sata_mv` su `11ab:7042` per entrambi i membri.

| Partizione in questo avvio | Percorso | Velocità corrente | Profondità SCSI | NCQ nel log |
|---|---|---:|---:|---:|
| `sdb3` | `ata1/host1`, link1 | 3,0 Gb/s | 31 | 31/32 |
| `sdc3` | `ata2/host2`, link2 | 3,0 Gb/s | 31 | 31/32 |

I campi `sata_spd_limit` e `hw_sata_spd_limit` restituiscono `<unknown>` su entrambi i link. La velocità corrente è leggibile. L’inventario riporta una sola riga IRQ visibile per il driver, **35, mvebu-INTx, 0, Level, sata_mv[0000:01:00.0]**, e i tre parametri a zero. Il filtro del log conta quattro messaggi di link, zero reset e zero errori. Il conteggio dipende dal filtro e dalla porzione di log disponibile. Quattro messaggi non dimostrano quattro dischi. Su entrambi i membri `ncq_prio_enable=0` indica che la [priorità NCQ](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/libata-sata.c#L1046-L1092) è disabilitata. NCQ resta attivo.

**Tutte le porte ATA registrate, da ata1 ad ata4, discendono dal 7042.** Il nodo `f1080000.sata` è `okay` nel DT attivo ma manca il collegamento sysfs `driver`. I dispositivi `f1082000.sata-phy` e `f1084000.sata-phy` risultano entrambi `okay` e associati a `phy-mvebu-sata`. L’associazione dei PHY da sola non rende disponibili le porte del SoC. Il log attribuisce PIN21 a `f1076000.ethernet-controller`, registra il rifiuto della richiesta di `f1080000.sata` con `-EINVAL` e il ripristino delle impostazioni da parte di pinctrl.

## Confronto con gli archivi

| Origine | Riscontro | Limite |
|---|---|---|
| r4, registri di origine delle tre prove | Primo ramo `ata1/host1/…/block/sdb`, secondo `ata2/host2/…/block/sdc` sotto la stessa funzione PCIe | La riga d’origine identifica i percorsi dei membri. Non contiene ID PCI, revisione, stato degli altri link, modalità IRQ o parametri del modulo. |
| [Inventario r3](../storage-concurrency-data/r3-inventory.tsv#L16-L36) | Entrambi i membri hanno `queue_depth=31`, `nr_requests=62` e `mq-deadline` | Profondità SCSI e budget di richieste del livello a blocchi descrivono limiti distinti. Nessuno dei due misura i comandi in volo. |
| [Collaudi storici e inventario RC25](../../storage-native/sata-block.md#L5-L21) | 88SX7042 `11ab:7042` rev. 02, PCIe Gen1 ×1, quattro porte registrate. Con due HDD, due link a 3,0 Gb/s e NCQ `31/32`. Conflitto MPP21 sul SATA integrato. | La revisione e le velocità negoziate provengono dai collaudi precedenti. |
| [Interrupt RC25](../../storage-native/followup.md#L65-L77) | Una riga `sata_mv`, INTx, `msi=0`, `irq_coalescing_io_count=0`, `irq_coalescing_usecs=0` | Il campionatore r4 raggruppa le righe SATA, ATA e AHCI in `storage`. Dal totale non si ricavano numero IRQ e ripartizione per porta. |

Per r4 sono stati riletti offline i tre registri `watch-origin` (riga 1 per variante, prodotta da `md-watch.sh` righe 42–46, 404–405 e 445) e il classificatore `md-sample.sh` righe 143–146 e 195–196. Si riportano solo i segmenti hardware dei percorsi. Le lettere dei dischi dipendono anche dall’ordine di scoperta della USB. Un cambio di lettera o di host SCSI da solo non segnala uno spostamento fisico.

## Due percorsi serviti dallo stesso modulo

QNAP specifica [Marvell 6282 e quattro alloggiamenti SATA II](https://www.qnap.com/en-us/product/ts-419p%2B/specs/hardware) e [due porte eSATA](https://www.qnap.com/en/product/ts-419p%2B). Il conteggio è compatibile con i due controller. Le fonti esaminate non identificano il cablaggio di ciascuna presa eSATA né l’ordine dei quattro vassoi.

- **PCIe.** Il ponte `pcie@1,0` corrisponde alla porta PCIe 0. Il driver identifica `11ab:7042` come `chip_7042`, Gen-IIE con cut-through, un gruppo di quattro porte e un IRQ per l’host. Le operazioni dei due membri attraversano lo stesso collegamento. A 2,5 GT/s ×1 la codifica 8b/10b lascia 2 Gbit/s, ossia 250 MB/s per direzione prima delle intestazioni PCIe. Il dato vale per il collegamento aggregato. I 3,0 Gb/s di ciascun link SATA indicano la velocità di segnalazione sul lato disco. [Identificazione](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L4296-L4297) · [Flag](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L3799-L3800) · [Porte e IRQ](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L4378-L4437)
- **SoC.** Il dispositivo di piattaforma `f1080000.sata` è il nodo `sata@80000` sul bus a `0xf1000000`. Il driver legge `nr-ports=2`, usa `chip_soc` e riceve un interrupt di piattaforma proprio. Entrambi i percorsi offrono NCQ, con 32 slot EDMA e limite SCSI 31 per porta. La capacità effettiva dipende anche dal disco e dal recupero errori. Il modulo registra prima il driver PCI, poi quello di piattaforma. Un caricamento riuscito non certifica che entrambi abbiano acquisito i dispositivi. [Probe SoC](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L4014-L4158) · [Profili](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L776-L787) · [Registrazione](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L4462-L4476)

Il [log Debian ARM dell’11 agosto 2020](https://www.mail-archive.com/debian-arm@lists.debian.org/msg22093.html) mostra un altro TS-419P+ con Linux 4.19.0-10-marvell. A 2,855 s compare il 7042 sul medesimo percorso, limitato a ×1 pur dichiarando capacità ×4. A 3,962–4,185 s il PCIe ottiene INTx, `ata1…4`, host 0–3 e IRQ Linux 40. A 4,304–4,383 s il SoC ottiene `ata5…6`, host 4–5 e IRQ Linux 35. A 4,516–5,794 s tutti e sei i link risultano inattivi. Il confronto dimostra la possibilità di enumerare i due host sul modello. L’IRQ 35 identifica il SoC in quel log e il PCIe nell’avvio Revival osservato.

## Device Tree e conflitto con GE1

La decompilazione con `dtc -q -I dtb -O dts` del DTB del kit ricostruito e della copia di laboratorio con indirizzi sintetici mostra le medesime proprietà rilevanti. Il riscontro in servizio conferma gli stati dei tre nodi SATA. Non è stato confrontato l’intero DTB della NOR.

| Righe DTS decompilato | Proprietà rilevanti |
|---|---|
| 64–95 | Host PCIe e porta 0 abilitati. La mappa INTx usa un dominio figlio. Gli ingressi 9 e 44 del ponte indicano INTx ed errore. |
| 136–140, 501–510 | GE1 attivo con gruppo comprendente MPP20–23. |
| 172–181, 521–540, 578–590 | `marvell,orion-sata` attivo con due PHY, due clock, interrupt hardware 21 e gruppi `pmx-sata0` e `pmx-sata1`. |

Il [DTS TS-419/6282](https://github.com/gregkh/linux/blob/v6.12.119/arch/arm/boot/dts/marvell/kirkwood-ts419-6282.dts#L10-L19) eredita dal [TS-219](https://github.com/gregkh/linux/blob/v6.12.119/arch/arm/boot/dts/marvell/kirkwood-ts219.dtsi#L82-L112) il SATA e la prima porta PCIe. Il [TS-419](https://github.com/gregkh/linux/blob/v6.12.119/arch/arm/boot/dts/marvell/kirkwood-ts419.dtsi#L64-L70) abilita anche GE1. Gli interrupt hardware del DT e i numeri virtuali Linux appartengono a domini distinti.

Su [MPP20–23](https://github.com/gregkh/linux/blob/v6.12.119/drivers/pinctrl/mvebu/pinctrl-kirkwood.c#L155-L190) GE1 usa TXD0–3. SATA richiede rispettivamente attività porta 1, attività porta 0, presenza porta 1 e presenza porta 0. Sono segnali ausiliari. Con MPP21 già acquisito da GE1 come nel log, [pinmux](https://github.com/gregkh/linux/blob/v6.12.119/drivers/pinctrl/pinmux.c#L113-L145) restituisce `-EINVAL`. Il [core pinctrl](https://github.com/gregkh/linux/blob/v6.12.119/drivers/base/pinctrl.c#L90-L104) propaga questo errore e [interrompe l’associazione prima del probe](https://github.com/gregkh/linux/blob/v6.12.119/drivers/base/dd.c#L694-L697). Questo spiega l’assenza di porte SATA integrate anche con i due PHY associati. Il conflitto riguarda il controller del SoC. Modificare i gruppi alla cieca rischia di interrompere la seconda Ethernet.

## Dal caricamento ai parametri attivi

La [r4](../storage-r4.md#L7-L16) mantiene il kernel LCD in NOR e aggiorna la root USB. Il [gruppo iniziale USB](../../../../buildroot/full-system/direct-rootfs1/pack.py#L117-L123) esclude PCIe, libata e SATA. Per la root B, verificata con l’impronta pubblicata e letta offline con `debugfs`, [S37](../../../../buildroot/full-system/storage-layout/S37revival-sata#L12-L23) carica `pci_mvebu`, `sata_mv` e `sd_mod` senza opzioni SATA. Anche [l’avvio RAID](../../../../buildroot/full-system/revival-raid-startup#L156-L157) richiama PCIe e SATA senza opzioni. Nella stessa immagine `/etc/modprobe.d` è vuota e `/etc/modprobe.conf` è assente. Le due copie LCD di `sata_mv.ko` dichiarano sia l’alias PCI del 7042 sia quello OF `marvell,orion-sata`.

Le configurazioni ricostruite LCD Lab e LCD Net mostrano `CONFIG_CMDLINE_FORCE=y` senza opzioni SATA (righe 352–355), `PCI_MVEBU=m`, `ATA=m`, `SATA_MV=m` (775/776, 1071/1072, 1102/1103) e `CONFIG_PCI_MSI` disabilitato (751/752). GE1 dispone del driver Ethernet integrato nel kernel (1297/1299). La configurazione LCD Lab di laboratorio coincide su questi punti. Restano i [limiti della ricostruzione della NOR](../storage-raid-modules.md#L14-L18).

- I [tre parametri](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L71-L84) sono interi globali del modulo, inizialmente a zero e leggibili in sysfs. La fotografia conferma questi valori. Con una delle [soglie a zero](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L1060-L1081) il coalescing è disattivato.
- Il [probe PCI](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L4427-L4437) tenta di attivare MSI solo se il parametro è diverso da zero e lo usa solo dopo un esito positivo. Nei profili ricostruiti [la funzione restituisce `-ENOSYS`](https://github.com/gregkh/linux/blob/v6.12.119/include/linux/pci.h#L1735-L1742). Il solo parametro non può abilitare MSI su queste build. `IRQF_SHARED` permette la condivisione della linea. Le quattro porte del 7042 usano lo stesso handler e il conteggio va preso una sola volta.

## Come confermare la mappa in sicurezza

Il [gestore dei dischi](../../../../buildroot/full-system/storage-layout/storage-layout.c#L373-L405) esclude USB e cerca un antenato [PCI 11ab:7042 con driver sata_mv](../../../../buildroot/full-system/storage-layout/storage-layout.c#L282-L291). La [politica per dischi aggiuntivi](../../../../buildroot/full-system/storage-policy/storage-topology.sh#L64-L82) applica lo stesso controllo. Il [servizio di salute](../../../../buildroot/full-system/revival-storage-health#L705-L717) espone `ata_port` e lascia `bay` a `null`. Conservare questa distinzione.

1. Per ogni avvio seguire i collegamenti sysfs dai membri MD ai dischi, alla porta e al controller. Registrare insieme driver, ID PCI, porta locale e IRQ. [Libata](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/libata-transport.c#L214-L215) espone `port_no` a partire da 1 sul controller. [Il nome ataN](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/libata-transport.c#L294) deriva da `print_id`.
2. Negli avvii successivi cercare `f1080000.sata` sotto `/sys/bus/platform/devices`, il suo collegamento `driver`, le porte figlie, lo stato DT e gli eventuali errori di pinctrl. Confrontare con la riga IRQ completa, senza dedurre il cablaggio dal solo stato `okay`.
3. Per associare le posizioni fisiche serve uno schema della revisione oppure un banco isolato con supporto dedicato, un connettore per avvio a freddo e assemblaggio automatico escluso. Ripetere la verifica per tutte le posizioni. Lasciare in sede i membri in servizio, senza prove di estrazione, reset, ricaricamento del modulo o modifiche al pinmux.

[Indice dello studio SATA](README.md)
