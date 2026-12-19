# Come lavora sata_mv sul TS-419P+ con r4

**Sul [banco r4](hardware.md) è operativo solo il 7042 PCIe.** Le quattro porte `ata1`–`ata4` appartengono a `0000:01:00.0` e condividono l'IRQ 35 INTx. I due membri del RAID1 su `ata1` e `ata2` hanno link a 3,0 Gb/s e NCQ con limite di 31 comandi per porta. I tre parametri del modulo sono a zero. La coalescenza è quindi disattivata.

Il nodo SATA integrato di Kirkwood è abilitato nel Device Tree. GE1 occupa MPP21 e il kernel fallisce la configurazione dei pin per `f1080000.sata`. I due PHY hanno un driver, ma il controller resta senza driver associato. Le sezioni sul SoC descrivono il percorso previsto dal codice, inclusi il suo IRQ e il suo contatore indipendenti, qualora si completasse l'inizializzazione.

La [profondità 4 del check MD di r4](../storage-md-depth4.md) regola il lavoro emesso dal RAID. Lascia invariati sia il limite ATA sia la segnalazione degli interrupt.

## Versioni e perimetro

Il confronto copre i file locali `drivers/ata/sata_mv.c` del kit 6.12.119, della [ricostruzione r4](../storage-r4.md) e dell'albero 6.18.68. I primi due coincidono byte per byte. I numeri di riga del driver qui sotto valgono per entrambi i tag. I riferimenti a libata seguono v6.12.119, salvo indicazione diversa.

| Sorgente | SHA-256 di sata_mv.c |
| --- | --- |
| [v6.12.119](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c) | `a66456a982c5907c7fb01edac26da8555cdc0bf0c3777ccac7eb7183540f8577` |
| [v6.18.68](https://github.com/gregkh/linux/blob/v6.18.68/drivers/ata/sata_mv.c) | `a7c5769e144e0f473da0a2b2c978f5cae34efae56779954ed2a34fa296c0a3ff` |

La versione dichiarata è 1.28 in entrambi. Il diff completo riguarda tre adattamenti di interfaccia. In [mv6_sht, righe 668–677](https://github.com/gregkh/linux/blob/v6.18.68/drivers/ata/sata_mv.c#L668-L677) l'allocazione ciclica dei tag passa da `BLK_TAG_ALLOC_RR` a `tag_alloc_policy_rr = true` e la callback `device_configure` diventa `sdev_configure` con il corrispondente nome libata. Nel [driver platform, righe 4256–4265](https://github.com/gregkh/linux/blob/v6.18.68/drivers/ata/sata_mv.c#L4256-L4265) `remove_new` diventa `remove`. EDMA, IRQ, parametri, PHY e reset hanno lo stesso codice. Il confronto non dimostra equivalenza delle prestazioni dell'intero kernel.

La configurazione ricostruita `6.12.119-revival-direct-services` ha `CONFIG_MACH_KIRKWOOD=y`, `CONFIG_ATA=m`, `CONFIG_SATA_MV=m`, `CONFIG_SATA_PMP=y`, `CONFIG_PREEMPT_NONE=y`, `CONFIG_HZ=100` e `CONFIG_PCI_MSI` disabilitato. Il kernel rilevato sul NAS è invece `6.12.119-lcd-lab-revival-direct-services`. La modalità INTx e i parametri a zero risultano dalla lettura del banco. La configurazione della build locale da sola non identifica il binario in NOR.

## Due ingressi nello stesso driver

| Aspetto | Marvell 7042 | SATA di Kirkwood, percorso potenziale |
| --- | --- | --- |
| Identificazione | PCI `11ab:7042`, `chip_7042`, quattro porte | Device Tree `marvell,orion-sata`, `chip_soc`, due porte da `nr-ports` |
| Risorse | BAR0, richiesta di maschera DMA a 64 bit, bus mastering | Risorsa MMIO, clock, PHY per porta, finestre MBUS verso DRAM quando disponibili |
| Operazioni hardware | `mv6xxx_ops`, flag PCIe e cut-through | `mv_soc_ops` oppure `mv_soc_65n_ops` secondo la lettura di `PHYCFG_OFS` sulla porta 0 |
| Con EDMA attivo | Cache di quattro richieste, early completion e cut-through | Cache di quattro richieste, gestione collettiva del lampeggio LED in NCQ |
| IRQ | `pdev->irq` in modalità tradizionale sulla build r4 | IRQ ricavato dal Device Tree |

Entrambi i profili usano la generazione **IIE** del driver, `mv_iie_ops` ereditato da `mv6_ops`, lo stesso template SCSI `mv6_sht` e un solo blocco host controller (HC) ciascuno. I flag comprendono SATA, polling PIO, NCQ, port multiplier e notifiche asincrone. L'eventuale commutazione per FIS richiede sia un moltiplicatore collegato sia NCQ. Il codice che esclude NCQ dietro un moltiplicatore Gen II è disattivato in `mv_iie_ops`. Il numero di porte del driver indica capacità, senza identificare il cablaggio delle baie.

Fonti del driver nelle righe [145–160](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L145-L160), [699–824](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L699-L824), [1511–1628](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L1511-L1628), [3799–3874](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L3799-L3874), [4011–4158](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L4011-L4158) e [4296–4438](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L4296-L4438). Le due porte integrate sono abilitate nel [file comune delle schede](https://github.com/gregkh/linux/blob/v6.12.119/arch/arm/boot/dts/marvell/kirkwood-ts219.dtsi#L82-L87).

## Dalla richiesta al disco

1. Libata crea [un host SCSI per porta](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/libata-scsi.c#L4757-L4789). Per le letture e scritture, [ata_build_rw_tf](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/libata-core.c#L738-L801) costruisce il comando ATA. Con NCQ abilitato usa READ o WRITE FPDMA QUEUED, LBA48 e il tag hardware. Una scrittura FUA supportata può restare su questo percorso.
2. [mv_qc_defer](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L1387-L1440) ammette più comandi contemporanei sulla porta quando EDMA e NCQ sono attivi e arriva un altro comando NCQ. Una richiesta ordinaria fuori coda prenota il link esclusivo e attende che le operazioni precedenti finiscano. Con `ATA_DEFER_PORT`, [libata restituisce SCSI_MLQUEUE_HOST_BUSY](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/libata-scsi.c#L1865-L1931) per il reinserimento in coda. La prenotazione riguarda quella porta. I comandi interni di libata hanno [un percorso separato](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/libata-core.c#L1540-L1608).
3. [mv_qc_prep_iie](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L2100-L2158) compila il blocco richiesta CRQB con tag, direzione, registri ATA e indirizzo della tabella dei segmenti DMA. L'indice circolare indica dove scrivere la richiesta. Il tag identifica il comando anche se i completamenti arrivano in ordine diverso.
4. [mv_qc_issue](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L2298-L2385) avvia il motore se necessario, incrementa l'indice modulo 32 e scrive il puntatore di ingresso. A protocollo invariato riusa EDMA. Al cambio fra DMA normale e NCQ lo ferma e ne riprogramma modalità, puntatori e interrupt ([righe 1132–1153](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L1132-L1153)).

| Operazione ATA effettivamente emessa | Trattamento |
| --- | --- |
| Letture e scritture NCQ | EDMA con più tag in volo |
| DMA ordinario, escluso DSM | EDMA senza NCQ, un comando per volta secondo la politica di libata |
| FLUSH CACHE o FLUSH CACHE EXT | Protocollo senza dati, arresto EDMA e polling SFF |
| IDENTIFY o SMART READ DATA in PIO, CHECK POWER MODE senza dati | Accesso esclusivo alla porta, arresto EDMA se attivo, polling con IRQ di errore abilitato |
| DATA SET MANAGEMENT classico, incluso TRIM quando disponibile | Escluso esplicitamente dal CRQB, usa il DMA tradizionale BMDMA |

Conta il protocollo tradotto, anche per ATA pass-through. Il supporto NCQ ordinario da solo non abilita TRIM in coda. Qui manca `ATA_FLAG_FPDMA_AUX`, richiesto da libata per configurare NCQ SEND/RECEIVE. Il percorso speciale `mv_qc_issue_fis` per READ LOG EXT riguarda Gen II. [FLUSH](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/libata-scsi.c#L1317-L1332) · [Scelta del DSM](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/libata-scsi.c#L3689-L3706) · [Abilitazione delle estensioni NCQ](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/libata-core.c#L2424-L2438) · [Passaggio BMDMA a SFF](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/libata-sff.c#L2645-L2670)

Un campionamento che interroga davvero il firmware può quindi far svuotare la coda e richiedere un successivo riavvio EDMA. Una lettura di attributi già in cache evita quel passaggio. Per isolare il fenomeno conviene registrare quando avvengono le interrogazioni e i flush durante la prova, mantenendo le garanzie di persistenza.

## Limiti indipendenti

| Risorsa | Come si ricava il limite |
| --- | --- |
| Anelli EDMA per porta | 32 CRQB da 32 byte e 32 risposte CRPB da 8 byte, allineati rispettivamente a 1.024 e 256 byte. Gli indici usano cinque bit. |
| Comandi SCSI | `can_queue = MV_MAX_Q_DEPTH - 1` dà 31. Con NCQ supportato, la profondità iniziale è il minimo fra 31, capacità IDENTIFY e `ATA_MAX_QUEUE` (32). Senza NCQ parte da uno. |
| Tabelle DMA Gen IIE | Per ciascuno dei 32 tag, 256 descrittori ePRD da 16 byte. Anelli e tabelle richiedono 132.352 byte per porta, prima degli altri costi di allocazione. |
| Segmenti | `sg_tablesize = 128` lascia spazio per le divisioni ai confini di 64 KiB. `dma_boundary = 0xffff`. I 16 bit della lunghezza codificano 64 KiB come zero. |
| Settori | Il template usa `ATA_MAX_SECTORS_LBA48 = 65535`. Capacità del dispositivo, eccezioni, limiti DMA e strato a blocchi possono ridurre il trasferimento. Per conoscere il limite operativo servono anche `max_hw_sectors_kb`, `max_sectors_kb`, `max_segments` e `max_segment_size` della coda del disco. |

Il messaggio `slots 32` all'avvio descrive gli anelli. La profondità configurata non misura l'occupazione. Portare `device/queue_depth` da un valore maggiore di uno a **1** imposta anche `ATA_DFLAG_NCQ_OFF`. Il confronto fra 1 e 31 cambia quindi il protocollo. Un carico con una sola richiesta in corso e NCQ lasciato attivo misura un caso diverso. Il callback libata rifiuta con `-EINVAL` valori superiori al massimo consentito.

[Costanti e anelli](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L132-L146) · [Limiti del template](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L657-L677) · [Allocazione e segmenti](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L1669-L1785) · [Settori](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/libata-core.c#L3135-L3164) · [Configurazione iniziale](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/libata-scsi.c#L1076-L1137) · [Cambio di profondità v6.12.119](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/libata-sata.c#L1283-L1323) e [v6.18.68](https://github.com/gregkh/linux/blob/v6.18.68/drivers/ata/libata-sata.c#L1283-L1323)

## Interrupt, completamenti e registri

Gli offset sono quelli usati dal codice. Su PCIe la base logica è BAR0 e HC0 inizia a BAR0 + `0x20000`. Sul SoC il driver sottrae `0x20000` alla base della risorsa mappata, quindi HC0 coincide con l'inizio della risorsa. Per entrambi, la porta locale *p*, numerata da zero, inizia a HC0 + `0x2000 × (p + 1)`. I riferimenti sono [righe 122–130](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L122-L130), [righe 205–249](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L205-L249), [304–413](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L304-L413), [863–879](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L863-L879) e [4086–4092](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L4086-L4092).

| Base | Offset esadecimale | Uso |
| --- | --- | --- |
| BAR0 7042 | `1d60 / 1d64` | Causa e abilitazione principali. Errori PCIe separati in `1900 / 1910` |
| HC0 Kirkwood | `20 / 24` | Causa e abilitazione principali |
| HC0 entrambi | `0c / 10 / 14` | Numero di completamenti, cicli del timer, conferma delle cause HC |
| Porta | `00 / 08 / 0c` | Configurazione EDMA, causa e maschera degli errori |
| Porta | `10 / 14 / 18` | Base alta, ingresso e uscita richieste. Indice traslato di 5 bit |
| Porta | `1c / 20 / 24` | Base alta, ingresso e uscita risposte. Indice traslato di 3 bit |
| Porta | `28 / 30` | Comando EDMA (abilita, disabilita, reset) e stato (cache vuota, motore inattivo) |
| Porta | `300 / 304 / 308 / 350 / 364` | SStatus, SError, SControl, SActive e causa IRQ FIS |

`mv_interrupt` prende il lock dell'host, legge la causa principale e la filtra con la maschera software. Scarta una lettura tutta a uno e dà priorità agli errori del bus PCIe. Per ciascuna porta il bit `2p` indica errore, `2p+1` completamento. `mv_host_intr` conferma sul registro HC le cause interessate. `mv_port_intr` elabora prima le risposte EDMA, poi gli errori o il percorso BMDMA.

`mv_process_crpb_entries` legge una volta l'indice prodotto dall'hardware e percorre tutte le risposte disponibili fino a quel punto. Per ogni risposta valida prende i cinque bit bassi del tag e accumula la maschera dei completamenti riusciti. Passa a `ata_qc_complete_multiple` la nuova maschera attiva, calcolata per XOR, quindi aggiorna l'uscita dell'anello. **Un IRQ può completare più richieste anche con coalescenza spenta.** Il conteggio della linea condivisibile (`IRQF_SHARED`) può includere altre cause. [Gestione del driver](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L2737-L3002) · [Completamento libata](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/libata-sata.c#L757-L796)

## Coalescenza e MSI

I [tre parametri](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L66-L84) sono interi globali inizializzati a zero, leggibili in `/sys/module/sata_mv/parameters/` e in sola lettura. Ogni host inizializzato dal modulo riceve la stessa coppia di soglie. [S37revival-sata](../../../../buildroot/full-system/storage-layout/S37revival-sata) carica il modulo senza argomenti espliciti. Le soglie vengono programmate da `mv_init_host` al probe e alla reinizializzazione in resume. Un nuovo `modprobe` su un modulo già caricato non le aggiorna. La rimozione coinvolgerebbe tutti i dischi gestiti, inclusi i membri del RAID1.

* `msi` richiede MSI al probe PCI solo se diverso da zero. Con la configurazione r4 [pci_enable_msi restituisce -ENOSYS](https://github.com/gregkh/linux/blob/v6.12.119/include/linux/pci.h#L1734-L1740). Il parametro resta visibile e il driver prosegue sull'IRQ tradizionale. Il percorso platform non lo consulta.
* `irq_coalescing_io_count` conta completamenti aggregati per HC. `irq_coalescing_usecs` indica il tempo nominale in microsecondi. **Se una delle due soglie è zero, il driver azzera entrambe.** Se sono positive, la segnalazione avviene al raggiungimento della prima soglia fra conteggio e tempo.
* Il driver limita il conteggio a 255 e calcola i cicli con un prodotto unsigned a 32 bit per 150, poi limita il risultato a `0xffffff`. Il fattore è fisso nel sorgente, indipendente da `HZ`. I tempi indicati sono nominali e richiedono riscontro fisico su ciascun controller.

| Conteggio richiesto | µs richiesti | Conteggio scritto | Cicli scritti |
| ---: | ---: | ---: | ---: |
| 0 | 50 | 0 | 0 |
| 4 | 0 | 0 | 0 |
| 4 | 50 | 4 | 7.500 |
| 255 | 111.848 | 255 | 16.777.200 |
| 256 | 111.849 | 255 | 16.777.215 |

I valori estremi mostrano perché la saturazione non basta a validare l'input. Gli interi negativi diventano unsigned all'ingresso della funzione. A 28.633.116 µs il prodotto supera i 32 bit e restano **104 cicli** prima del confronto. Questi casi servono solo alla prova offline.

In entrambi i profili `n_ports <= 4`, quindi il ramo globale per due HC resta escluso. Il bit 8 abilita la coalescenza HC0. La copia software della maschera conserva i bit DONE attivi per interpretare le cause, mentre `mv_write_main_irq_mask` li elimina dal valore scritto all'hardware lasciando abilitati gli errori. Considerando solo i bit delle prime due porte EDMA attive e quello di coalescenza, `0x10f` in memoria diventa `0x105` nel registro. [Programmazione](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L992-L1120) · [Inizializzazione](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L3886-L3959)

A bassa concorrenza può intervenire quasi sempre il timer. Due dischi con 31 comandi ciascuno possono tenere al massimo 62 comandi normali contemporanei. Una soglia di 255 supera anche i 124 possibili su quattro porte dirette. Se serve l'IRQ per rifornire la coda, il conteggio da solo non sblocca quel lotto. La coppia 4 e 50 µs serve solo da esempio aritmetico.

## Errori e ripartenza

* [mv_err_intr](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L2602-L2735) legge e cancella SError. Con il bit di trasporto 8 su IIE acquisisce la causa FIS prima di azzerare le cause EDMA. Una sola notifica asincrona può terminare qui. Per la diagnosi servono insieme `edma_err_cause`, `pp_flags`, eventuale `fis_cause`, SError e il comando coinvolto.
* Un puro errore del dispositivo ferma EDMA e maschera la porta mantenendo possibile la diagnosi PIO. Libata può [leggere il log NCQ 10h](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/libata-sata.c#L1636-L1682) per identificare il tag. Parità, disconnessione o SError possono causare il congelamento della porta. Un [errore PCIe](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L2914-L2952) può invece congelare tutti i link del 7042 che non risultano offline.
* Al probe, il 7042 [ferma il master e applica il reset globale](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L3228-L3281). Il ramo per Kirkwood [ripristina ciascun canale e i registri HC](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L3406-L3457). Nel recupero per porta, [mv_reset_channel e mv_hardreset](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L3517-L3650) tentano di disabilitare EDMA, impostano Gen2, applicano reset e COMRESET, attendono 25 µs e richiamano le correzioni PHY. Segue `sata_link_hardreset`. Con link online, `-EAGAIN` richiede a libata un [soft reset successivo](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/libata-eh.c#L2828-L2848).
* Dal quinto tentativo con `SStatus == 0x121` nel ramo di ritentativo, il driver forza 1,5 Gb/s e può estendere la scadenza di un secondo. Separatamente, libata può [disabilitare NCQ o ridurre la velocità dopo errori ripetuti](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/libata-eh.c#L1831-L1939). Dopo un incidente occorre rileggere i dati del collegamento e controllare il log prima di confrontare le prestazioni.

## Impatto sul singolo core e verifica offline

L'invio SCSI prende [il lock con IRQ locali disabilitati](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/libata-scsi.c#L4657-L4681). Le porte dello stesso host [condividono quel lock](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/libata-core.c#L5575-L5582). Durante un cambio di modalità [mv_stop_edma](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L1155-L1218) può attendere in ciclo attivo 3.000 volte per 5 µs cercando cache vuota e motore inattivo, quindi fino a 10.000 volte per 10 µs cercando conferma dello stop. Sono budget di attesa nominali di 15 e 100 ms, oltre ai tempi MMIO. Il primo ciclo può esaurirsi in silenzio. Il secondo può produrre `Unable to stop eDMA`. Questi limiti non stimano la latenza abituale di SMART né implicano che tutto il polling PIO trattenga il lock.

Sul singolo core le raffiche di completamenti competono con rete, MD e servizi. Per giudicare la coalescenza occorre confrontare delta IRQ per host, richieste completate dai dischi fisici, CPU in IRQ e softirq, throughput utile e p95/p99 a carico uguale. Un calo di IRQ/s accompagnato da meno I/O o più latenza può peggiorare il servizio. Il codice da solo non giustifica modifiche ai valori r4.

[test_thresholds.py](test_thresholds.py) verifica gli SHA-256, estrae le funzioni C del driver che impostano soglie e maschere, le compila con `cc` in una directory temporanea e sostituisce le scritture MMIO con accessi in RAM. Con `K612` e `K618` impostate alle radici dei due alberi, dalla cartella di questa nota si esegue

```sh
python3 test_thresholds.py "$K612/drivers/ata/sata_mv.c" "$K618/drivers/ata/sata_mv.c"
```

Per ciascun tag sono passati dieci casi con due porte simulate e dieci con quattro. La prova verifica i valori programmati, la scrittura di conferma della causa HC e la distinzione fra maschere software e hardware. Non simula il clock del chip, la consegna IRQ, il DMA reale o la latenza sul NAS.

[Indice dello studio SATA](README.md)
