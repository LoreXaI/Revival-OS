# La memoria cambia il p95 o cambia la fase che lo determina?

**SCHED-01 · Seconda lettura dei grezzi MEM-04.** Si distinguono due regimi di residenza dei dati. La separazione perfetta del p95 per taglia del guest si osserva sulla sessione intera con gli intervalli fra le fasi. **A 192 MiB due dei quattro peggioramenti hanno il rango decisivo prima di applicare SEQUENTIAL.** A 96 MiB migliora sempre la scansione, ma peggiora sempre il p95 del riuso immediatamente successivo. Il beneficio per un secondo servizio rimane da dimostrare.

[Scansioni e metodo](sched01-domanda.md) · [160 fasi](evidence/sched01/dom-v1/fasi.tsv) · [Inventario MEM-04C](sched01-mem04c.md) · [Quaderno](sched01.md#domanda)

## Quale insieme di pagine può restare in RAM?

**Osservazione.** La domanda logica di 208 MiB tocca 152 MiB distinti di dati, 24 del file condiviso e 128 della scansione. Gli ultimi 8 sono già compresi. Il file di scrittura separato è stato espulso prima delle prove di lettura. Il codice, il kernel, gli osservatori e le altre strutture occupano memoria aggiuntiva. Per il confronto seguente si usano le otto finestre N e S per taglia, senza swap attivo.

| Indicatore | 96 MiB nominali | 192 MiB nominali |
|---|---:|---:|
| MemTotal effettivo | 89.536 KiB, 87,4375 MiB | 186.976 KiB, 182,59375 MiB |
| 152 MiB / MemTotal | 1,738 | 0,832 |
| MemAvailable prima del primo accesso, KiB | 77.872–81.768 | 157.204–158.156 |
| 152 MiB / MemAvailable iniziale | 1,904–1,999 | 0,984–0,990 |
| MemFree subito dopo la scansione, KiB | 1.496–6.424 | 20.264–25.076 |
| MemAvailable allo stesso bordo, KiB | 81.212–81.532 | 171.892–176.704 |
| Cached allo stesso bordo, KiB | 77.960–82.880 | 156.104 |
| Pagine residenti del file da 128 MiB dopo la scansione | 13.566–20.510 su 32.768 | 32.768 su 32.768 |

**Lettura del codice.** [MemAvailable](https://docs.kernel.org/6.12/filesystems/proc.html) comprende una stima delle pagine recuperabili e tiene conto di [riserve e soglie delle zone](https://github.com/gregkh/linux/blob/v6.12.119/mm/show_mem.c#L32-L73). Può crescere mentre MemFree diminuisce. Per il rapporto iniziale si usa il bordo prima del file freddo, così le pagine del test non rientrano già nella stima. [mincore](https://github.com/gregkh/linux/blob/v6.12.119/mm/mincore.c#L52-L88) rileva pagine aggiornate al momento della fotografia. Il lettore conta le pagine per file e conserva il totale, senza bitmap di posizione.

**Discriminante più forte della sola quantità di RAM.** Il file da 24 MiB è residente per intero prima della scansione in entrambe le taglie. A 96 MiB, con due accessi precedenti (`early`), `Active(file)` prima della scansione vale 25.176–25.184 KiB e dopo restano tutte le 6.144 pagine del file. Con un accesso (`later`), il contatore vale 600–608 KiB e dopo non ne resta nessuna. Nel primo caso il riuso richiede zero letture del dispositivo. Nel secondo richiede 192 letture e 49.152 settori in ciascuna delle quattro finestre. A 192 MiB persino in `later`, con appena 224 KiB attivi prima della scansione, il file rimane intero e il riuso non legge dal disco.

Il risultato è coerente con [l'attivazione dopo accessi ripetuti](https://github.com/gregkh/linux/blob/v6.12.119/mm/swap.c#L448-L492) nel percorso classico, con LRU_GEN disabilitato. `Active(file)` è globale. L'identità delle singole pagine promosse resta sconosciuta. La perdita di residenza è misurata. Mancano nel guest `pgscan`, `pgsteal`, refault, stall di allocazione e cronologia del reclaim diretto o di kswapd.

## Dove cade il rango che determina il p95? {#rango}

Il p95 di 208 passi è l'11º valore più alto, rango 198 crescente. La tabella mostra il valore N → S in ms per passo da 1 MiB. Gli indici delle coppie sono quelli originali, da zero. La fase indicata riguarda il rango di S nella sessione con bordi, con numero del MiB interno da uno. L'ultima colonna ricalcola il percentile dall'inizio della scansione sino alla coda, sui soli passi interni. Restano 160 passi in `early` e 184 in `later`.

| RAM e ordine | N → S | Sessione con bordi | Fase di S al rango 198 | Scansione sola | Da scansione a fine senza bordi |
|---|---|---|---|---|---|
| 96 early | 0 → 1 | 12,100 → 9,830 | Scansione 77 | 11,368 → 9,830 | 10,137 → 9,799 |
| 96 early | 7 → 6 | 10,593 → 9,835 | Scansione 74 | 10,593 → 9,810 | 10,475 → 9,795 |
| 96 later | 0 → 1 | 12,818 → 11,277 | Riuso 13 | 12,818 → 10,238 | 11,524 → 10,408 |
| 96 later | 7 → 6 | 11,157 → 9,694 | Riuso 8 | 11,157 → 9,257 | 9,730 → 9,335 |
| 192 early | 0 → 1 | 7,823 → 8,226 | Scansione 38 | 7,720 → 8,202 | 7,649 → 7,980 |
| 192 early | 7 → 6 | 7,781 → 8,202 | Freddo 21 | 7,635 → 7,067 | 7,576 → 6,929 |
| 192 later | 0 → 1 | 7,680 → 7,694 | Freddo 4 | 7,555 → 6,972 | 7,531 → 6,937 |
| 192 later | 7 → 6 | 7,573 → 8,039 | Scansione 118 | 7,573 → 7,968 | 7,537 → 7,503 |

**Controllo temporale.** Nella seconda coppia `early/192` il p95 dei primi 24 MiB passa da 8,095 a 11,968 ms. Sedici dei 24 passi interni di S superano già il p95 interno di tutta la sessione N. L'avviso sul file da 128 MiB arriva dopo. La configurazione della scansione corrente non può aver prodotto quel ritardo precedente. Rimangono effetti dell'ordine, stato ereditato e variabilità del banco virtuale. Il rango identifica un'osservazione, il suo spostamento dipende dall'intera distribuzione.

**Effetto dei bordi.** In tutte le 16 sessioni N/S i quattro passi che incorporano le transizioni fra fasi sono esattamente i quattro maggiori. L'extra per passaggio è 40,090–54,752 ms a 96 MiB e 40,243–63,337 ms a 192 MiB. Il p95 con bordi è quindi il settimo maggiore fra gli altri 204 passi. Finché rimangono in testa, le differenze di durata fra le quattro transizioni non possono da sole cambiarne il valore. Reintegrare il primo passo interno di ciascuna fase senza l'extra riporta il confronto all'undicesimo maggiore su 208. Restano possibili effetti indiretti del campionamento. Mancano prove equivalenti a sonde spente.

| Quante volte peggiora S su quattro coppie? | 96 MiB | 192 MiB |
|---|---:|---:|
| Sessione completa con bordi | 0 | 4 |
| Sessione completa senza bordi | 0 | 3 |
| Dalla scansione inclusa, con soli bordi successivi | 0 | 2 |
| Dalla scansione inclusa, senza bordi | 0 | 1 |
| Scansione da 128 MiB isolata | 0 | 2 |
| Riuso da 24 MiB isolato | 4 | 2 |
| Ultimi 8 MiB isolati | 3 | 2 |

**Riuso e coda.** A 96 MiB le variazioni di p95 del riuso sono +0,035 e +0,054 ms in `early`, +1,222 e +0,048 ms in `later`. I settori di riuso restano identici entro ogni coppia. In `later` la scansione più veloce lascia il riuso come tratto critico. A 192 MiB, negli 88 passi interni più lenti delle otto sessioni, 53 appartengono alla scansione, 34 alla lettura fredda e uno alla fase calda. Nessuno al riuso o alla coda. A 96 MiB la ripartizione è 74 scansione, 5 freddo e 9 riuso. In entrambi i gruppi la coda finale legge zero settori. Su otto passi il p95 della coda coincide col massimo. Valutare i piccoli scarti con repliche indipendenti.

**Cronologia interna.** Dividendo retrospettivamente la scansione in metà da 64 MiB, a 96 MiB il p95 della seconda metà è superiore alla prima in 8/8 finestre. Nella seconda metà S migliora su N in 4/4, nella prima in 3/4. A 192 MiB la seconda metà migliora con S in 2/4. Il confine da 64 MiB è una suddivisione descrittiva. Nessun contatore consente di assegnare a quel MiB un evento di recupero memoria.

## Che cosa potrebbe generare le letture eccedenti?

- **Residui iniziali.** In tutte le 32 scansioni `mincore` comunica zero pagine aggiornate di `scan` prima dell'apertura e sdb legge il volume intero. Questo indebolisce una spiegazione basata su hit iniziali. Le pagine residenti del file condiviso competono per memoria, appartengono a un altro inode.
- **Storia dentro la scansione.** Nel [percorso di readahead](https://github.com/gregkh/linux/blob/v6.12.119/mm/readahead.c#L232-L298) incontrare una pagina già inserita può chiudere un gruppo contiguo. Un fallimento di allocazione può accorciarlo. Il [marcatore asincrono](https://github.com/gregkh/linux/blob/v6.12.119/mm/readahead.c#L612-L677) e la ricerca del prossimo spazio vuoto determinano dove riprendere. L'apertura nuova esclude l'eredità diretta della finestra del descrittore precedente. Servirebbero offset, ampiezza richiesta ed effettiva, motivo di arresto e posizione del marcatore.
- **Forma dei BIO.** I confini osservati degli [extent](sched01-domanda.md#scansioni) sono allineati. Un lotto spostato potrebbe comunque attraversarli. Verificare chiusure di BIO per discontinuità, aggiunta fallita di folio e split del block layer. Nel guest è compilato [SYM53C8XX](https://github.com/gregkh/linux/blob/v6.12.119/drivers/scsi/sym53c8xx_2/sym_glue.c#L1400), con [limite sorgente di 96 segmenti](https://github.com/gregkh/linux/blob/v6.12.119/drivers/scsi/sym53c8xx_2/sym53c8xx.h#L96). Una finestra ideale di 64 pagine allineate con un segmento per pagina resta sotto quel limite. I vincoli effettivi della coda non furono acquisiti. La sola dispersione di 64 pagine in 64 segmenti è una spiegazione debole per quel limite.
- **Memoria e rumore.** Tutti gli scarti positivi dalle divisioni ideali per N, S e R si concentrano a 96 MiB. I due S da 515 e 517 completamenti finiscono con 1.516 e 1.496 KiB liberi. Ma N in `early` arriva a 1.532 KiB liberi con un'altra geometria e S nello stesso avvio scende a 1.880 KiB con esattamente 512 completamenti. Servono allocazioni e limiti nell'istante di formazione. Le fotografie ai bordi e i settori aggregati non identificano la causa.

## Come verificare una soglia sulla 96? {#soglia}

**Ipotesi per MEM-04C, da autorizzare.** Confrontare separatamente dati distinti / MemTotal e dati distinti / MemAvailable prima del primo accesso, oltre alla distanza di riuso del file da proteggere. Variare la scansione a RAM fissa, poi la RAM a file fissi. Riservare una combinazione a rapporto simile ma scala differente. Variare separatamente numero di accessi precedenti e frazione condivisa. Se la transizione segue il riuso o le pagine attive a rapporto costante, un'unica soglia di occupazione è insufficiente. Misurare separatamente residenza, settori riletti e p95. Due sole taglie non localizzano una soglia.

**Archivio fisico H3.** Nella [fotografia da 512 MiB nominali](https://github.com/LoreXaI/Revival-OS/blob/fa55848/wiki/docs/testing/evidence/mem04/v1/memory.json) MemTotal è 514.616 KiB e MemAvailable 476.752 KiB. Gli stessi 152 MiB darebbero rapporti 0,302 e 0,326. In un'altra finestra BUS-01 (`sata-tx-cesa-copy-r1`) risultano 1.106 pagine scandite direttamente mentre MemAvailable sale da 451.352 a 451.668 KiB. Una scansione di pagine non implica altrettante espulsioni. La fotografia H3 non descrive il minimo disponibile della composizione 96 durante servizi concorrenti. Su questa occorrerebbe verificare prima la residenza dell'insieme piccolo, poi la trasferibilità a insiemi più grandi entro i margini stabiliti da B. Nessuna riserva fissa o sollecitazione fisica dedotta da questi rapporti.

Per riprodurre [la riduzione](sched01-domanda.md#riproduzione) aggiungere `--fasi` subito dopo `riduci.py` e confrontare con `fasi.tsv`. Il [manifesto](evidence/sched01/dom-v1/manifest.json) spiega colonne, ranghi e limiti. Nessuna nuova simulazione.
