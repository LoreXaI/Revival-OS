# SATA-00 · revisione del percorso critico e sonda di laboratorio

**Prima decisione per r4.** Conservare il percorso EDMA e le impostazioni del 7042. I [contatori aggregati](README.md) non separano il costo fisso di un IRQ dal lavoro necessario per completare ciascun comando. La [patch SATA-00](../../../../kernel/experiments/sata-mv/SATA-00-diagnostics.patch) permette di misurare queste parti con intervalli annidati. È esterna alla serie di produzione e disattivata per impostazione iniziale. È stata compilata e verificata offline. Mancano ancora misure temporali su silicio.

## Quali costi possono cambiare

Il [7042 sul banco](hardware.md) ha un solo HC, quattro porte e una linea INTx. I due membri del RAID1 condividono il lock ATA dell'host. Il SATA integrato non ha acquisito i pin. La [descrizione del driver](driver.md) ricostruisce registri, reset e limiti. I riferimenti seguenti usano v6.12.119 salvo indicazione diversa.

| Percorso normale con EDMA già attivo | Lavoro osservabile nel sorgente | Cosa cambia raggruppando gli IRQ |
| --- | --- | --- |
| Invio di un comando | Mapping DMA in libata, preparazione CRQB ed ePRD, barriera, aggiornamento del puntatore di ingresso con scrittura e rilettura | Il lavoro resta per comando |
| Ingresso IRQ con completamenti | Lock dell'host, lettura causa principale, filtro, costruzione della maschera HC e conferma con scrittura e rilettura | Meno ingressi possono evitare parte di questo costo |
| Porta con risposte | Lettura dell'indice prodotto, scansione dei CRPB, consegna a libata, aggiornamento dell'indice consumato con scrittura e rilettura | Due risposte della stessa porta possono condividere gli accessi agli indici. Due porte mantengono indici indipendenti |
| Singola risposta valida | Lettura di tag e stato, controllo, aggiornamento della maschera, completamento del comando, rilascio del mapping DMA se presente | Il lavoro per ciascuna risposta rimane e può concentrarsi in una sezione critica più lunga |

Sul ramo senza errori, per **un IRQ, un HC e una porta con risposte**, si contano nel driver una lettura della causa, una coppia scrittura/rilettura per la conferma HC, una lettura del produttore e una coppia scrittura/rilettura per il consumatore. Sono sei accessi MMIO espliciti, prima di considerare callback, costi del ponte e servizi esterni al driver. Ogni ulteriore porta EDMA servita aggiunge i suoi tre accessi agli indici. Nessuna di queste quantità fornisce direttamente un tempo CPU. [writelfl](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L829-L833) · [Invio](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L2298-L2325) · [Risposte, conferma HC e IRQ](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L2737-L3002)

### Ridondanze apparenti

* Il driver già evita una lettura separata per decidere quali porte confermare. `writelfl` rilegge comunque dopo la scrittura per far arrivare le scritture PCI in sospeso. I registri di configurazione che ammettono una copia locale hanno già [un aggiornamento condizionale e le eccezioni per gli errata](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L915-L959). Eliminare conferme o riletture richiederebbe una garanzia specifica del 7042 sull'ordine degli accessi.
* `mv_process_crpb_entries` passa a libata `active XOR done`. Libata ricostruisce i completamenti per XOR, controlla le transizioni illegali e gestisce il tag interno rappresentato come tag hardware zero. La doppia operazione ha una funzione precisa nel contratto fra driver e libata. Il driver può consumare una risposta con errore senza includerla nei successi. [Conversione del tag](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/libata-core.c#L5040-L5061) · [Validazione e completamento multiplo](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/libata-sata.c#L757-L796)
* Il sorgente dichiara [un campo tmstmp nel CRPB](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L490-L494). Il percorso di completamento non lo interpreta. Senza conferma di validità, unità, origine, riavvolgimento e sincronizzazione fra porte, SATA-00 usa il tempo monotono del kernel. Risposte ricevute nello stesso lotto restano indistinguibili temporalmente.
* In v6.18.68 [AHCI](https://github.com/gregkh/linux/blob/v6.18.68/drivers/ata/libahci.c#L1880-L1906) e [sata_sil24](https://github.com/gregkh/linux/blob/v6.18.68/drivers/ata/sata_sil24.c#L1099-L1138) ricavano dal dispositivo una maschera di comandi attivi e controllano il ritorno negativo di `ata_qc_complete_multiple`. `sata_mv` lo ignora dopo aver ricostruito la maschera dai CRPB. Una transizione illegale segnalata da libata invalida la prova e merita diagnosi separata. Il diverso ordine di conferma degli interrupt in [AHCI](https://github.com/gregkh/linux/blob/v6.18.68/drivers/ata/libahci.c#L2023-L2060) dipende dal suo registro a livello. Il confronto non giustifica trapianti di codice.

### DMA, lock e comandi di gestione

Gli anelli e le tabelle dei descrittori sono allocati da [pool DMA](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L3962-L3979). Il driver suddivide i segmenti al confine di 64 KiB e [pubblica i descrittori con mb()](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L1750-L1785). I dati del comando seguono invece il mapping streaming. Libata usa il numero di segmenti restituito da `dma_map_sg` e conserva il numero originale per `dma_unmap_sg`. Il percorso è presente in [v6.12.119](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/libata-core.c#L4756-L4808) e [v6.18.68](https://github.com/gregkh/linux/blob/v6.18.68/drivers/ata/libata-core.c#L4882-L4934). Sugli accessi non coerenti, le [routine ARM](https://github.com/gregkh/linux/blob/v6.12.119/arch/arm/mm/dma-mapping.c#L679-L714) eseguono manutenzione delle cache secondo la direzione. La barriera sui descrittori e la sincronizzazione del contenuto dei buffer proteggono oggetti diversi.

Il [mapping e la preparazione](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/libata-core.c#L5075-L5135) precedono la callback di invio. Il [rilascio del mapping](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/libata-core.c#L4854-L4876) può invece ricadere nel completamento sotto IRQ. Confrontare tempi per lotto a parità di byte, direzione e numero di richieste. Una differenza di dimensione media può modificare i costi senza variazioni di IRQ/s.

Sul singolo core, un passaggio da NCQ a SMART PIO, CHECK POWER MODE o FLUSH può prima attendere lo svuotamento della porta, poi [fermare EDMA in attesa attiva](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L1155-L1218) con IRQ locali disabilitati nel percorso di invio. Le ripetizioni nominali di 15 e 100 ms sono limiti dei cicli, non campioni di durata. L'attesa precedente al reinserimento SCSI e quella successiva del firmware rimangono fuori dalla callback. I contatori consentono di confrontare finestre con e senza richieste di gestione, senza attribuire uno stop a uno specifico opcode. Anche recupero errori e passaggi DMA/NCQ possono produrre stop.

La configurazione LCD esaminata ha `CONFIG_PCI_MSI` disabilitato. `msi=1` non abilita MSI. Anche in una build compatibile [mv_interrupt](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L2968-L3002) maschera e ripristina le interruzioni nel ramo MSI. Il driver mantiene lo stesso lock e un solo handler per host. Il costo di questa alternativa richiederebbe un altro banco.

## Contratto di SATA-00

L'opzione di caricamento `diag=1` abilita la raccolta. Con `diag=0` rimangono la struttura dati, la callback di passaggio, le diramazioni e il file sysfs. La misura del costo della sonda richiede quindi tre condizioni distinte, modulo originale, patch disattivata e patch attiva a coalescenza invariata. Verificare anche la parità del carico utile, degli errori e della latenza del servizio.

L'attributo in sola lettura `/sys/class/scsi_host/hostN/mv_diag` appartiene al template `mv6_sht`. Associare ogni host SCSI alla porta e al BDF tramite sysfs. Le righe iniziali sono `version 1`, `enabled 1` e `port p`, con indice locale da zero. Ogni riga temporale contiene nell'ordine **numero, somma in ns, massimo in ns e dieci frequenze**. I limiti superiori inclusi sono 5, 10, 20, 50, 100, 250, 500, 1.000 e 10.000 µs, con ultima classe oltre 10.000 µs.

| Riga | Intervallo o evento |
| --- | --- |
| `irq_ns` | Per host ATA, dalla presa del lock in `mv_interrupt` fino a dopo l'eventuale ripristino MSI, solo per chiamate gestite. Include errori e operazioni annidate. Esclude attesa del lock, registrazione finale e parte generica del kernel |
| `host_gap_ns` | Tra gli inizi così definiti di due IRQ con almeno un lotto CRPB non vuoto su qualsiasi porta. Un IRQ che serve due porte conta una volta |
| `service_ns` | Per porta, da subito prima della lettura dell'indice CRPB alla fine dell'aggiornamento dell'indice consumato, solo per lotti non vuoti. Include libata e possibili risposte con errore |
| `gap_ns` | Tra inizi di due servizi non vuoti della stessa porta |
| `issue_ns` | Durata di `mv_qc_issue`, compresa la programmazione del motore e l'eventuale stop. Esclude classificazione, preparazione, mapping e attesa in coda |
| `stop_ns` | Da prima della disattivazione software fino alla riconfigurazione in `mv_stop_edma` quando EDMA risultava attivo. Include eventuali timeout. Esclude chiamate dirette a `mv_stop_edma_engine` durante reset e porte con moltiplicatore collegato |
| `depth` | 33 frequenze da 0 a 32 tag attivi all'ingresso della callback, incluso il comando in emissione. Campionamento per invio, non media temporale |
| `batch` | 33 frequenze da 0 a 32 risposte consumate, calcolate modulo 32. Solo lotti non vuoti, perciò le classi 0 e 32 rimangono vuote |
| `cmd` | Sei totali di tentativi di invio. NCQ dati, DMA normale incluso DSM, SMART, CHECK POWER MODE, FLUSH o FLUSH EXT, altro. I tre gruppi di opcode espliciti hanno precedenza sul protocollo |

**Ciclo di vita.** [ata_host_start](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/libata-core.c#L5903-L5933) esegue [mv_port_start](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L1669-L1719) prima di [registrare gli host SCSI](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/libata-core.c#L6064-L6083). L'allocazione privata della porta dura quanto il dispositivo. Una porta senza disco mantiene i suoi contatori. La lettura restituisce `-ENODEV` per una porta fittizia o senza struttura privata e `-ENOMEM` se manca memoria per la copia. Durante la rimozione [libata ritira l'host SCSI](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/libata-core.c#L6294-L6318) prima del rilascio delle risorse gestite dal dispositivo. Il campionamento degli stop esclude le porte con moltiplicatore. Nella gestione differita di un errore FBS, [libata rilascia il lock](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/libata-eh.c#L742-L752) prima di chiamare il gestore che può [congelare di nuovo la porta](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L2400-L2424). Questa esclusione agisce sul solo contatore. La patch è mirata al template e al lock condiviso di questo driver su 6.12.119. La portabilità ad altre versioni, configurazioni SMP o driver con lock distinti per porta richiede una nuova verifica.

Le prime due righe temporali sono replicate su tutte le porte dello stesso controller. Usare **una sola porta di riferimento per controller** per queste righe. Le letture di porte diverse non sono simultanee. La copia dei contatori a 64 bit avviene sotto il lock esistente, la formattazione dopo il rilascio. Nel percorso I/O la patch non aggiunge allocazioni, accessi MMIO o log. Usa `ktime_get_ns()`, senza dedurre dalla scala in ns la risoluzione reale. Gli istogrammi e la lettura dell'orologio aggiungono lavoro sotto lock.

Per una finestra sottrarre contatori, somme e frequenze di due letture della stessa istanza. Verificare che ogni somma delle frequenze coincida con il numero di eventi, che `sum(depth) = sum(cmd) = count(issue_ns)` e `sum(batch) = count(service_ns)`. Un massimo cumulativo preesistente non è sottraibile. Il primo intervallo può partire prima della finestra e comprendere periodi inattivi. Scartare confronti con cambio di istanza, reset, recupero, errori o contatori incoerenti. Un totale degli intervalli annidati farebbe doppio conteggio. Le distribuzioni aggregate non permettono di ricostruire la sequenza individuale né la durata integrale con IRQ disabilitati.

## Compilazione e ritorno alla baseline

Dalla radice del repository, con `SRC` al sorgente 6.12.119, `KOBJ` alla build LCD preparata con `Module.symvers` e `CROSS_COMPILE` al prefisso assoluto della toolchain ARM, questa prova opera su copie. Richiede un percorso di lavoro senza spazi.

```sh
set -eu
patch_file="$PWD/kernel/experiments/sata-mv/SATA-00-diagnostics.patch"
lab=$(mktemp -d)
mkdir -p "$lab/tree/drivers/ata" "$lab/base" "$lab/diag"
cp "$SRC/drivers/ata/sata_mv.c" "$lab/tree/drivers/ata/"
cp "$SRC/drivers/ata/sata_mv.c" "$lab/base/"
patch -d "$lab/tree" -p1 --fuzz=0 < "$patch_file"
cp "$lab/tree/drivers/ata/sata_mv.c" "$lab/diag/"
for profile in base diag
do
    printf 'obj-m := sata_mv.o\n' > "$lab/$profile/Makefile"
    make -C "$KOBJ" M="$lab/$profile" ARCH=arm CROSS_COMPILE="$CROSS_COMPILE" W=1 modules
    "${CROSS_COMPILE}size" "$lab/$profile/sata_mv.ko"
    "${CROSS_COMPILE}readelf" -p .modinfo "$lab/$profile/sata_mv.ko" | grep vermagic
done
patch -d "$lab/tree" -R -p1 --fuzz=0 < "$patch_file"
cmp "$SRC/drivers/ata/sata_mv.c" "$lab/tree/drivers/ata/sata_mv.c"
```

Con GCC Bootlin 13.3.0 il confronto esterno ha prodotto due moduli ARMv5TE con `vermagic=6.12.119-lcd-lab-revival-direct-services ARMv5 p2v8`. Il controllo degli import del modulo diagnostico contro `Module.symvers` non ha rilevato simboli mancanti. La patch e l'inversione sono passate con fuzz zero e il sorgente ripristinato coincide byte per byte. SHA-256 della patch provata `eabb87134c368d674c4105423f72e0c7f23c4acd2716014c269f3279f70fa58d`.

| Modulo esterno | Byte file | text | data | bss |
| --- | ---: | ---: | ---: | ---: |
| Controllo | 38.184 | 21.235 | 1.328 | 16 |
| SATA-00 | 41.548 | 23.197 | 1.360 | 16 |

Una verifica locale delle funzioni C estratte di conteggio e formattazione ha coperto ciascun limite e il nanosecondo successivo. Con tutti i contatori a `U64_MAX` il testo simulato occupava 3.247 byte, entro i 4.096 della pagina. Questa prova non esercita concorrenza, hardware, gestione del ciclo di vita sysfs o clock ARM.

Sul profilo LCD `CONFIG_MODULE_UNLOAD` è disabilitato. Per la futura qualifica su sistema separato, predisporre prima l'avvio della root originale. Il rientro avviene riavviando quella root e verificando identità del modulo originale, assenza di `mv_diag`, soglie, stato dei link e integrità del RAID. Nessuna sostituzione a caldo del modulo che gestisce i membri.
