# Approfondimenti storage RC25 su cache, priorità, RAID1 e interrupt

Questo seguito parte dall'[audit delle capacità native](README.md) e riguarda quattro ipotesi applicabili a Revival indipendentemente dal modello del disco. Le prove funzionali si svolgono in ambiente isolato. Sul NAS in servizio la raccolta usa solo contatori già esposti dal kernel. Le misure emulatrici e quelle fisiche indicano fenomeni distinti.

## Cache durante scansioni estese

Il recheck di rTorrent usa letture via `mmap(MAP_SHARED)` in libtorrent Rakshasa 0.13.8. `HashTorrent` accoda intervalli di pezzi, `ChunkList` acquisisce o riutilizza le mappature e `File::prepare()` può riutilizzare un file descriptor compatibile. Le mappature di verifica reali sono normalmente di sola lettura. Il codice Rakshasa contiene helper per `mincore()` e `MADV_WILLNEED`. Nel percorso di recheck esaminato la coda invia direttamente il lavoro al thread disco e il functor che richiama il suggerimento non ha call site. Il precaricamento esplicito usato dal percorso di upload è distinto. In aMule 3.2.7 l'hash passa da `CFileArea::ReadAt()`. La modalità ordinaria usa lettura buffered. Se `MMapEnabled` è attivata e il supporto è compilato, prova invece la mappatura con ripiego sulla lettura buffered. Il valore predefinito della preferenza è disattivato. [Sorgenti e componenti rTorrent](../../../apps/rtorrent/README.md) · [Coda Rakshasa](https://github.com/rakshasa/libtorrent/blob/v0.13.8/src/data/hash_queue.cc) · [Coda del recheck](https://github.com/rakshasa/libtorrent/blob/v0.13.8/src/data/hash_torrent.cc) · [Vincolo sulle verifiche di sola lettura](../../../apps/rtorrent/cesa/read-only-hash-check.patch) · [Percorso AICH Revival](../../../apps/amule/patches/aich-direct.patch)

In Linux 6.12.119 `POSIX_FADV_NOREUSE` imposta `FMODE_NOREUSE` sulla descrizione di apertura del file che il kernel associa alla mappatura. Il reclaim può ignorarne la recenza e anche la rimozione delle PTE tiene conto del flag. L'apertura indipendente di uno stesso inode conserva la sua normale politica, mentre i descrittori duplicati condividono il flag. Le letture buffered marcano comunque i folio acceduti nel percorso `filemap_read()`. `MADV_SEQUENTIAL` modifica la politica di recenza della singola mappatura e il readahead, perciò risponde a un quesito diverso. `POSIX_FADV_DONTNEED` può ridurre la cache dell'inode anche per gli altri lettori. Nel banco viene usato sulle sole fixture per ripristinare lo stato iniziale. [Manuale fadvise](https://man7.org/linux/man-pages/man2/posix_fadvise.2.html) · [Flag del file](https://github.com/gregkh/linux/blob/v6.12.119/mm/fadvise.c) · [Recenza della VMA](https://github.com/gregkh/linux/blob/v6.12.119/include/linux/mm_inline.h) · [Percorso buffered](https://github.com/gregkh/linux/blob/v6.12.119/mm/filemap.c) · [Semantica dei suggerimenti sulle mappature](https://man7.org/linux/man-pages/man2/madvise.2.html)

**Banco ARM926 emulato.** Linux 6.12.119 su Versatile PB, 128 MiB di RAM configurati, circa 110 MiB inizialmente disponibili, ext4 su disco virtuale separato e rete disattivata. Il piccolo programma ARMv5TE confronta lo stesso stream freddo da 192 MiB, con finestre mappate da 4 MiB, e lettura buffered come controllo. Il secondo file, da 48 o 80 MiB, viene scaldato prima di ogni passaggio. Sono registrate la residenza via `mincore()` e 256 letture pseudocasuali da 4 KiB dopo la scansione, con contatori del guest. Per la prova da 80 MiB i passaggi usano ordini ABBA e BAAB, con il secondo file pienamente residente e la scansione fredda all'inizio. Nessun drop globale. Il valore p95 è il p95 interno al singolo passaggio. La tabella riporta il minimo e il massimo osservati fra i passaggi.

| Secondo file e modalità | Pagine del secondo file residenti dopo la scansione | p50 accessi successivi | p95 accessi successivi | Refault file del guest durante le sonde |
| --- | ---: | ---: | ---: | ---: |
| 48 MiB, `mmap` + `MADV_WILLNEED`, baseline | 10.303–12.288 / 12.288 | 39–40 µs | 44–296 µs | 0–41 |
| 48 MiB, stesso percorso con `NOREUSE` | 12.288 / 12.288 in due passaggi | 38–39 µs | 44–49 µs | 0 |
| 80 MiB, `mmap` senza precaricamento esplicito, baseline | 4.552–5.912 / 20.480 | 272–298 µs | 294–380 µs | 174–192 |
| 80 MiB, stesso percorso con `NOREUSE` | 11.728–13.317 / 20.480 | 41–46 µs | 295–350 µs | 84–103 |

A pressione elevata l'hint conserva più pagine dell'altro file e riduce la latenza mediana. Gli intervalli della coda p95 continuano a sovrapporsi e il tempo dell'intera scansione si sovrappone fra 1,23–1,26 s nella baseline e 1,22–1,24 s con il suggerimento. La configurazione da 48 MiB vede una sola perdita di pagine, nel primo passaggio di baseline. L'effetto osservato a 80 MiB riguarda questa combinazione di memoria e accessi. Fra i due banchi cambia anche il suggerimento `MADV_WILLNEED`, quindi il confronto fra banchi non attribuisce il delta al solo aumento del working set. Nel controllo buffered da 80 MiB i due gruppi si sovrappongono per residenza e refault. Entrambi i file sono verificati durante le letture con confronto byte per byte e SHA-256 indipendente dopo le prove. Il controllo ext4 offline della fixture è regolare.

**Decisione.** Tenere `NOREUSE` come candidato circoscritto alle verifiche di rTorrent se sul Feroceon si osservano effettive espulsioni e latenze durante i recheck. Il banco modella la cache di Linux con RAM ridotta, disco virtuale e un lettore campionato dopo la scansione. Restano da qualificare la contesa simultanea, l'insieme dei file, l'hashing reale, l'I/O SATA e le latenze su hardware. La serie fisica storica del recheck documenta 37,48 MiB/s da MD in quella finestra, ma senza refault o latenza di un secondo carico. Un'eventuale candidata usa una descrizione d'apertura separata per verifiche di sola lettura, con verifica del riuso dei chunk, pool di descrittori, transizione a download e seeding e compatibilità Verifica soltanto. Il confronto fisico mantiene manifest, client e carichi uguali e misura refault, p50/p95/p99 del foreground, throughput del recheck, I/O e CPU/MiB. Nel controllo buffered rappresentativo del percorso ordinario di aMule, l'hint non ha mostrato benefici. [Finestra fisica e misure del recheck](filesystem-md.md#evidenze-fisiche-riutilizzabili) · [Fixture rTorrent](../../../apps/rtorrent/web/test-rtorrent-reuse.py)

## Priorità I/O dei lettori di fondo

Linux 6.12.119 conserva la priorità del thread lungo il percorso ext4 → MD → membro. La I/O diretta sincrona la copia da `ki_ioprio`. Nei refill della cache la BIO riceve la priorità del contesto che la invia quando manca una classe esplicita. Il clone RAID1 conserva `bi_ioprio`. `mq-deadline` usa le classi, quindi BE0 e BE7 finiscono nella stessa coda di classe. I livelli possono comunque influire sulla fusione delle richieste, che confronta l'intero valore. IDLE agisce sulla dispatch e lascia concludere quelle già inviate al dispositivo. L'invecchiamento delle richieste `mq-deadline` favorisce il progresso dei lavori di classe inferiore senza garantire un tempo di servizio. [Attribuzione della priorità](https://github.com/gregkh/linux/blob/v6.12.119/block/blk-core.c#L879) · [Clone BIO](https://github.com/gregkh/linux/blob/v6.12.119/block/bio.c#L828) · [Classi e dispatch](https://github.com/gregkh/linux/blob/v6.12.119/block/mq-deadline.c) · [Fusione BIO](https://github.com/gregkh/linux/blob/v6.12.119/block/blk-merge.c)

**Banco ARM926 emulato.** Ext4 su due membri SCSI virtuali con `mq-deadline`, Linux 6.12.119, root in sola lettura e rete disattivata. Il leader resta BE4. Il thread lettore verifica e imposta la propria classe prima di leggere 1 MiB per passaggio. Breakpoint QEMU lato host osservano la BIO e la richiesta inserita nella coda del membro. Le pause del debugger limitano la prova alla propagazione della priorità. [Percorso di lettura RAID1](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid1.c#L1314-L1435)

| Lettura | Classi del thread | Richieste inserite |
| --- | --- | ---: |
| `O_DIRECT`, ordine A–B–B–A | BE4, IDLE, IDLE, BE4 | 4 × 16 |
| Buffered a freddo | BE0, BE7, IDLE | 3 × 8 |
| Buffered a caldo | IDLE | 0 |
| `mmap` a freddo | IDLE | 9 |
| `O_DIRECT` sul secondo membro, selezionato con `writemostly` sul primo nella sola fixture | IDLE | 16 |

Tutte le **113 richieste inserite** hanno conservato la priorità del thread, con la stessa corrispondenza ai tentativi di merge osservati. Le nove letture fredde hanno registrato 2.048 settori sia su MD sia sul membro scelto per ciascun passaggio. La lettura a caldo è rimasta in RAM. RAID `[UU]`, contenuto e SHA-256 indipendente concordi.

**Decisione.** Tenere BE → IDLE come candidata per le sole letture di fondo sotto contesa riproducibile, applicata al thread che le emette. Un eventuale A/B fisico deve identificare la coda contesa, tenere fisso il foreground e misurare p95/p99 del servizio, throughput aggregato e tempo di fine del lavoro di fondo. Cambio del leader, writeback, journal e worker NFS richiedono attribuzioni distinte. Se lo stesso thread disco serve più funzioni di rTorrent, è da verificare l'effetto sulle altre operazioni prima di assegnargli IDLE. [Limiti e precedenti](sata-block.md#priorit%C3%A0-di-processo-e-cgroup)

La [qualificazione applicativa successiva](application-ioprio.md) aggiunge un banco A/B su una coda contesa, l'esame dei worker e la prova funzionale dello scanner ReadyMedia.

## Distribuzione delle letture RAID1

In Linux 6.12.119, `read_balance()` sceglie un membro eleggibile per BIO. Con i membri rotazionali, la lettura sequenziale privilegia la continuità. Fra gli altri candidati contano le richieste pendenti e la distanza dalla posizione della testina stimata dal driver. Il criterio differisce per le code non rotazionali. Durante la risincronizzazione MD seleziona il primo membro leggibile per le richieste negli intervalli indicati dal percorso di resync. Un membro in recupero è eleggibile solo per gli intervalli già recuperati. Il thread o la connessione del lettore da soli non determinano il membro. [Implementazione Linux RAID1](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid1.c#L620-L891) · [Intervalli di risincronizzazione](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid1-10.c#L279-L295)

**Banco ARM926 emulato.** Ext4 rimontato in sola lettura, RAID1 virtuale a due membri sano, Linux 6.12.119, `mq-deadline` e rete disattivata. Due file sintetici da 16 MiB con letture `O_DIRECT` da 64 KiB. I lettori simultanei emettono una richiesta alla volta ciascuno. I casi casuali percorrono una permutazione deterministica di tutti i blocchi. Ogni scenario ha tre repliche. Il limite di 256 letture/s nel terzo banco crea richieste pendenti nel backend virtuale. L'attributo rotazionale influenza il ramo scelto da MD e il banco non replica la meccanica di un HDD. [Metodo di misura MD e membri](sata-block.md#misura-ripetibile)

Quota dei settori di lettura sul **secondo membro**, intervallo fra repliche:

| Carico | Virtuale rotazionale rapido | Virtuale non rotazionale rapido | Rotazionale limitato a 256 richieste/s per disco |
| --- | ---: | ---: | ---: |
| Un file sequenziale | 0% | 0% | 0% |
| Due file sequenziali, in serie | 0% | 0% | 0% |
| Due file sequenziali, insieme | 0% | 0–2,54% | 43,36–50,00% |
| Due file casuali, in serie | 0% | 0–0,39% | 0–0,39% |
| Due file casuali, insieme | 0% | 0–0,39% | 51,17–52,34% |
| Un file sequenziale e uno casuale, insieme | 0% | 0–4,10% | 48,24–49,41% |

**54 finestre valide**, 1.584 MiB sintetici verificati byte per byte e SHA-256 indipendenti concordi. Nessun settore scritto nelle finestre di misura. I contatori MD e la somma dei membri concordano per i settori letti. Nel banco limitato, sui due file sequenziali identici, il throughput mediano passa da 16,04 MiB/s con letture in serie a 32,19 MiB/s con letture concorrenti. Il valore quantifica il comportamento di quel backend virtuale.

**Decisione.** Conservare il bilanciamento nativo. Il recheck fisico precedente, con 37,22 e 0,26 MiB/s sui due membri, è compatibile con l'affinità sequenziale. Per distinguere la saturazione da una scelta efficiente del mirror occorre misurare contesa, richieste pendenti e latenza del servizio nello stesso carico. Una ripartizione forzata rischierebbe di perdere l'affinità quando una sola sequenza serve il carico. [Evidenze fisiche del recheck](filesystem-md.md#evidenze-fisiche-riutilizzabili)

## Interrupt del controller SATA

Sul TS-419P+ il Marvell 88SX7042 PCIe usa `sata_mv` con INTx e un'unica riga di interrupt del controller visibile in `/proc/interrupts`. La RC25 in servizio riporta `msi=0`, `irq_coalescing_io_count=0` e `irq_coalescing_usecs=0`. L'handler è registrato con `IRQF_SHARED`. Il conteggio vale per la linea esposta dal kernel e per il controller nel suo complesso. [Inventario SATA](sata-block.md#inventario-passivo-della-rc25-in-servizio) · [Driver Linux 6.12.119](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c)

In `sata_mv` una singola chiamata alla routine EDMA può drenare più risposte già pronte. Il driver gestisce anche indicazioni di errore e percorsi non EDMA. Il rapporto fra interrupt e I/O completati dipende dal tipo di traffico e dalla disponibilità simultanea di più risposte. Il confine DMA da 64 KiB riguarda i segmenti della richiesta e lascia distinto il conteggio degli interrupt di completamento. Il coalescing è una funzione nativa con soglia di conteggio e tempo. Entrambe devono essere positive per attivarlo. Per l'88SX7042 a quattro porte la configurazione si applica al gruppo del controller, con possibile ritardo delle richieste sporadiche. I parametri sono impostati al caricamento del driver. [Gestione coalescing e code EDMA](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c)

### Finestra fisica in lettura passiva

Su RC25 con kernel `6.12.119-lcd-lab-revival-direct-services`, 19 fotografie a intervalli di circa 10 s hanno coperto **182,05 s** di attività ordinaria. L'array era `idle` rispetto alla sincronizzazione in ogni fotografia. La sessione ha letto `/proc/interrupts`, `/proc/stat`, `/proc/softirqs` e i contatori block di MD e dei due dischi SATA.

| Misura | Delta nella finestra |
| --- | ---: |
| Interrupt sulla riga `sata_mv` | 173, pari a 0,95/s |
| Letture MD | 173 richieste, 28,37 MiB |
| Letture dei membri | 157 richieste e 25,81 MiB sul membro A, 16 richieste e 2,56 MiB sul membro B |
| Scritture completate su MD e membri | 0 |
| CPU attiva dell'intero NAS, iowait | 30,78%, 0,59% |
| CPU della shell di raccolta e figli attesi | 1,25 s, circa 0,69% di un core. Il conteggio esclude il trasporto SSH. |

La finestra ha registrato **6,10 IRQ per MiB** letto dall'array e un rapporto di 1,00 fra IRQ osservati e letture completate sui membri. Il traffico medio era circa **0,16 MiB/s**. La coincidenza fra i due conteggi appartiene a questo carico leggero e non identifica l'origine di ogni interrupt. La finestra precedente dell'audit mostrava a sua volta letture concentrate sul membro A, con una quota diversa. [Finestra fisica dell'audit](README.md#finestra-passiva-sul-nas)

La colonna IRQ della CPU in `/proc/stat` è aggregata e dipende dal metodo di accounting. La configurazione Buildroot archiviata per il profilo diretto ha `CONFIG_IRQ_TIME_ACCOUNTING` disabilitato. Un delta di zero tick lascia indeterminato il tempo del singolo handler. Le softirq e il tempo CPU complessivo sono altre misure aggregate. Un aumento del numero di interrupt per MiB può derivare da richieste più piccole senza implicare più tempo per singolo interrupt. [Statistiche CPU e interrupt](https://docs.kernel.org/6.12/filesystems/proc.html) · [Contatori block](https://docs.kernel.org/6.12/block/stat.html)

**Decisione.** Conservare INTx e coalescing disattivato. Per qualificare il costo servirà prima un carico fisico riproducibile con contesa effettiva, su supporti dedicati. Usare richieste a parità di taglia e profondità, letture sequenziali e casuali con un lettore foreground concorrente. Contare IRQ, completamenti e byte a livello dei membri. In una build laboratorio l'abbinamento dei tracepoint `irq_handler_entry/exit` sul controller misura la durata dell'handler. Confrontare anche il costo della strumentazione e il totale CPU/MiB. Un eventuale A/B con coalescing richiede un avvio dedicato, la verifica dei parametri caricati, p95/p99 del foreground, throughput aggregato, salute e log SATA. Il rientro è l'avvio con le soglie originali. [Tracepoint IRQ 6.12.119](https://github.com/gregkh/linux/blob/v6.12.119/include/trace/events/irq.h)

## Decisione per RC25

**Nessuna modifica alla configurazione RC25.** Il bilanciamento nativo RAID1 è confermato nel banco funzionale e la finestra fisica degli IRQ fornisce un riferimento per carichi leggeri. Le due candidate applicative sono indipendenti. `NOREUSE` va valutato quando un recheck espelle dati utili dalla cache. BE → IDLE va valutato quando i servizi contendono la stessa coda fisica. La prima agisce sulla recenza delle mappature, la seconda sull'ordine di servizio in coda. Un confronto fisico dovrà prima riprodurre il problema e cambiare una sola variabile. Coda SATA, scheduler e profilo globale restano quelli della baseline.
