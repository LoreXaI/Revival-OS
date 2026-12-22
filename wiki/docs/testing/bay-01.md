# BAY-01 · Come si avviano i dischi sul TS-419P+?

**Verifica documentale del 22 dicembre 2026.** Il kernel QNAP 2.6.33.2 conservato nella NOR introduce due attese di cinque secondi nell'inizializzazione SCSI. Nel percorso PCI del driver Revival 6.12.119 manca quella sequenza fissa. Il ritardo software, da solo, non determina quando ciascuna baia riceva tensione o quando parta il motore.

## Da dove vengono i dieci secondi

Due copie storiche della stessa partizione kernel coincidono. Entrambi i CRC della uImage sono validi. L'analisi statica del ciclo di inizializzazione mostra che il driver attende prima di controllare la maschera delle porte. Per quattro iterazioni si ottiene questo contributo nominale, escluso il tempo impiegato dalle altre operazioni.

| Indice del ciclo | Attesa aggiunta | Attesa accumulata |
|---:|---:|---:|
| 0 | 0 s | 0 s |
| 1 | 0 s | 0 s |
| 2 | 5 s | 5 s |
| 3 | 5 s | 10 s |

Il ramo di attesa non contiene un comando GPIO di accensione. Restano da identificare il circuito di abilitazione, l'eventuale intervento di U-Boot o del PIC e la corrispondenza tra indici logici e baie frontali. Il [recupero QNAP](../flows/first-install.md) documenta QTS 4.0.1 a vassoi estratti. Il diverso inventario QTS 4.3.3 con Linux 3.4.6 identifica il controller 88SX7042, ma non dimostra che quel kernel esegua le stesse pause.

## Revival OS 1.91

Il confronto con la copia locale dell'immagine sperimentale P1 conferma che i tre script di avvio RAID, salute storage e spegnimento coincidono con quelli della candidata alla revisione indicata nel manifesto.

- **Avvio.** [S37](https://github.com/LoreXaI/Revival-OS/blob/5344b79185b401789551d58f9d736167f8036b97/buildroot/full-system/revival-raid-startup#L170-L233) controlla la protezione termica e carica prima `pci_mvebu`, poi `sata_mv`. Ogni caricamento ha un timeout nominale di 8 s. Solo dopo inizia la finestra di 20 s per individuare i membri RAID. Il driver del Marvell 88SX7042 inizializza il controller e attiva l'host. In assenza della scansione parallela, libata può comunque far attendere una porta finché termina la scansione precedente.
- **Standby e risveglio.** [Il servizio di salute](https://github.com/LoreXaI/Revival-OS/blob/5344b79185b401789551d58f9d736167f8036b97/buildroot/full-system/revival-storage-health#L122-L203) applica la politica del timer ATA al disco attivo e rispetta lo standby. Il motore può arrestarsi e ripartire con alimentazione continua.
- **Riavvio e spegnimento.** [La procedura ordinata](https://github.com/LoreXaI/Revival-OS/blob/5344b79185b401789551d58f9d736167f8036b97/buildroot/full-system/revival-orderly-power#L217-L283) arresta i servizi, smonta i volumi, verifica l'arresto MD, sincronizza e controlla la quiete. Il riavvio richiama il kernel. Lo spegnimento automatico richiede al PIC lo spegnimento dello chassis. Per stabilire se e quando il singolo disco abbia completato il flush della cache e arrestato il motore servono osservazioni del percorso effettivamente eseguito.

## Che cosa resta da misurare

La verifica proposta impiega lo stesso disco di prova da 3,5 pollici nelle baie **2 → 4 → 3**, isolato dai volumi utente. Per ogni avvio occorre associare posizione fisica, identità del disco, controller e porta. Il nome Linux e la posizione nell'array possono cambiare.

| Fase | Riscontri da correlare sulla stessa linea temporale |
|---|---|
| Accensione a freddo e riavvio software | Tensioni di 5 V e 12 V, corrente di spunto, comparsa del link e identificazione del disco |
| Standby e risveglio | Stato ATA, continuità dell'alimentazione, spunto alla prima richiesta |
| Lettura e scrittura sostenute, test SMART esteso | Stabilità elettrica, temperatura, primo errore ATA, eventuali reset del link |
| Spegnimento ordinato e riaccensione | Ultimo I/O, esito di flush e arresto, comando al PIC, caduta delle tensioni e variazioni SMART |

Confrontare, se disponibili, le variazioni di `Power_Cycle_Count`, `Start_Stop_Count`, `Power-Off_Retract_Count` e `UDMA_CRC_Error_Count` secondo la documentazione del disco. I valori mancanti restano ignoti. Nessuna prova fisica aggiuntiva è stata eseguita per questa analisi. Le evidenze disponibili non isolano un guasto del MOSFET né una causa firmware.

[Estratto verificabile](evidence/bay-01/v1/observations.json) · [Manifesto e metodo](evidence/bay-01/v1/manifest.json) · [Impronte SHA-256](evidence/bay-01/v1/SHA256SUMS.txt) · [Origini dell'avvio e NOR](boot-nor.md) · [Archiviazione e RAID](../domains/storage.md)
