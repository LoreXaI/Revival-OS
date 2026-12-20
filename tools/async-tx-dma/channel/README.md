# XOR-DMA-01 · Selezione del canale su 6.12.119

Esperimento host su estratti della coppia LCD OFF/ON. La scheda non viene contattata. La [build](../arm/README.md) definisce l'identità delle immagini. Il [censimento delle copie](COPIES.md) separa il test storico del motore dalle chiamate dei consumatori.

## Riproduzione

[Rapporto, estratti ARM e tabelle complete](evidence/README.md) della campagna XOR-DMA-01. Il codice della prova è congelato a `5ebb51e5f42e3919e8d7ec74b72ef235646bba0c`.

Dalla radice del checkout, dopo le due build, mantenere il medesimo `CROSS_COMPILE` di A1. Impostare `work` alla directory con `src/`, `OFF/` e `ON/`. Scegliere una directory di destinazione nuova ed esterna alla build. Servono Python 3.10+, un GCC host con UBSan, ripgrep, objdump ARM della toolchain e il dtc costruito da Kbuild. Il runner legge gli alberi senza rigenerarli.

```sh
python3 -B tools/async-tx-dma/channel/run.py "$work" "$out"
python3 -B tools/async-tx-dma/channel/summary.py "$out" "$acquisition_sha" > "$out-summary.json"
```

Il secondo comando prepara un estratto per la wiki. `acquisition_sha` è il commit completo della ricetta impiegata. [summary.py](summary.py) confronta i digest dei cinque file eseguibili con quel commit, verifica i digest TSV indicati nel rapporto e proietta 17 casi per profilo mantenendo entrambi i controlli negativi di avanzamento ed errore. I conteggi sono per singolo caso. `maps` conta le chiamate simulate di mapping, `submitted`, `done` e `failed` i descrittori e `CPU_*` le invocazioni delle rispettive primitive software sostitutive.

[run.py](run.py) salva per profilo i risultati TSV e gli estratti ARM. Il JSON comprende SHA del codice della prova, sorgenti e intervalli estratti, macro selezionate, configurazioni, dispositivi DT, oggetti, riferimenti ARM e corrispondenze lessicali di `async_memcpy`. Le menzioni nel preprocessato possono includere semplici dichiarazioni. Il controllo esamina i corpi di inizializzazione e selezione e le rilocazioni delle chiamate per distinguere le due cose. Le funzioni incorporate dal compilatore possono apparire sotto il nome della chiamante. L'assemblato host temporaneo viene eliminato.

[extract.py](extract.py) estrae le definizioni dal sorgente comune della build, con gli interruttori da `include/generated/autoconf.h`. Il percorso ARM viene verificato separatamente dai file `.i` e `.o` di Kbuild. Ogni eseguibile host viene eseguito con timeout esterno di otto secondi. Il runner richiede esiti identici fra `-O0` e `-O2` con UBSan. [cases.h](cases.h) definisce ingressi e oracoli. Per ogni prova ordinaria controlla callback, completamenti, risorse restituite e contenuto richiesto. Le due eccezioni diagnostiche ON hanno esiti espliciti e non sono successi di I/O.

- Sono Linux le funzioni MD di copia, compute, prexor, reconstruct e check P di RAID5, il selettore Async TX, il ramo Kconfig di `async_dma_find_channel`, l'acquisizione dei canali, `min_chan`, `dma_channel_rebalance`, `dma_find_channel`, l'allineamento, le API di copia, XOR e P/Q, i due ingressi di recovery RAID6, le funzioni Marvell di preparazione, submit di Async TX, callback di dipendenza e quiesce.
- [provider.h](provider.h) sostituisce le liste di sistema con zero, uno o due provider locali già registrati, l'acquisizione risorse, la CPU, gli accessi per CPU, gli indirizzi DMA, le finestre MBUS, gli slot, il descrittore fisico, `tx_submit` del dispositivo e lo stato di completamento. Una FIFO seriale esegue le copie e le XOR su memoria host, con conteggi di riferimenti. Nessun dato su cache ARM, IRQ reali, concorrenza, tempo o visibilità del buffer. La callback di completamento e le primitive CPU di parità e recupero sono sostituti. La parte software P/Q usa solo due blocchi dati, verificati rispetto a contenuti iniziali e sindromi attese. Le operazioni P/Q hardware terminerebbero la prova se raggiunte.
- [stripe.h](stripe.h) offre una stripe singola, senza batch, journal o esecuzione concorrente. Le prove RMW concatenano il prexor, `async_copy_data` per 512 B e la ricostruzione finale su 4 KiB. La fixture assegna direttamente i bit di stato e il bio. La scelta di strategia da parte di MD, il percorso di blocco completo e la persistenza esulano dalla prova. Il caso D+Q riproduce la sequenza di helper. Non esegue il dispatcher MD RAID6.

## Dove si decide

I risultati della coppia LCD mostrano in OFF l'istruzione `mov r2, #0` all'offset 0x84 del testo di `async_tx.o` sul ramo senza riuso. In ON le rilocazioni `R_ARM_CALL` puntano a `dmaengine_get` a 0x0c nella sezione di inizializzazione e a `dma_find_channel` a 0x6c nel testo ordinario. La prova host registra 42 casi OFF con esito ordinario e 40 casi ON con esito ordinario, più due arresti diagnostici attesi. Nella RMW simulata di 512 B, ON effettua una ricerca, otto mapping e tre invii in dipendenza. Nella ricostruzione della parità di una stripe completa a tre o quattro membri effettua rispettivamente tre o quattro mapping e un invio. Questi sono conteggi, non risparmi temporali.

| Passaggio | Condizione, prima uscita e verifica |
|---|---|
| Consumer | [raid5.c](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid5.c#L1370) decide se servono copie, prexor, parità, verifica o ricostruzione. Una scrittura che può riusare la pagina oppure un discard completo evita lavoro prima di Async TX. |
| Registrazione | [mv_xor.c](https://github.com/gregkh/linux/blob/v6.12.119/drivers/dma/mv_xor.c#L1096) espone sulla via DT MEMCPY, XOR e INTERRUPT. Occorrono risorse, IRQ e autotest riusciti per arrivare a `dma_async_device_register`. Il messaggio “Marvell XOR” precede la chiamata e da solo non ne prova l'esito. Nessuna capacità PRIVATE nel profilo iniziale. Una richiesta esclusiva o un canale senza client lo escludono dalla tabella. |
| Primo delta | [async_tx_init](https://github.com/gregkh/linux/blob/v6.12.119/crypto/async_tx/async_tx.c#L18) chiama `async_dmaengine_get`. OFF non acquisisce nulla tramite questa API. ON chiama [dmaengine_get](https://github.com/gregkh/linux/blob/v6.12.119/drivers/dma/dmaengine.c#L969), che acquisisce i canali pubblici e al primo riferimento ribilancia. Il messaggio “api initialized (async)” è comune. Altri client possono usare DMAengine anche su OFF. |
| Tabella | [min_chan e dma_channel_rebalance](https://github.com/gregkh/linux/blob/v6.12.119/drivers/dma/dmaengine.c#L315) cercano prima canali locali idonei con minore `table_count`. Senza riferimenti la tabella resta vuota. La prima registrazione utile vince a parità. INTERRUPT è una capacità, senza una voce operativa autonoma. |
| Scelta | [__async_tx_find_channel](https://github.com/gregkh/linux/blob/v6.12.119/crypto/async_tx/async_tx.c#L43) riusa prima il canale della dipendenza se capace, anche su OFF. Il caso dedicato inietta un predecessore esterno e non afferma che MD possa iniziare la catena su OFF. Senza riuso, [dmaengine.h](https://github.com/gregkh/linux/blob/v6.12.119/include/linux/dmaengine.h#L1374) restituisce NULL con OFF. ON con ENABLE_CHANNEL_SWITCH usa il tipo richiesto nella tabella della CPU. Senza lo switch cercherebbe DMA_ASYNC_TX. Manca l'insieme completo dei tipi per tale assegnazione. Nessun override ARCH_HAS_ASYNC_TX_FIND_CHANNEL ammesso dalla prova. |
| Risorse | [async_memcpy](https://github.com/gregkh/linux/blob/v6.12.119/crypto/async_tx/async_memcpy.c#L32) usa due mappature. [async_xor_offs](https://github.com/gregkh/linux/blob/v6.12.119/crypto/async_tx/async_xor.c#L188) una per sorgente non nulla e una bidirezionale per il risultato. Senza canale, record di unmap o allineamento si attende la dipendenza e si esegue il calcolo sulla CPU. I due casi con requisito di 64 byte sono controlli artificiali. Il driver alloca il dispositivo azzerato e non imposta copy_align o xor_align, quindi il filtro generico vale un byte. Ciò non garantisce coerenza fisica per ogni offset. |
| Preparazione | [mv_xor_prep_dma_xor](https://github.com/gregkh/linux/blob/v6.12.119/drivers/dma/mv_xor.c#L555) richiede lunghezze da 128 B a 16 MiB meno uno, finestre accessibili e slot. La copia è XOR a una sorgente. L'interrupt autonomo usa una copia fittizia di 128 B. `max_xor=8` comporta due descrittori per nove sorgenti con riuso del risultato intermedio. Un rifiuto di preparazione di copia riporta al percorso sincrono. XOR invece attende la dipendenza, forza l'emissione e riprova. |
| Invio | [async_tx_submit](https://github.com/gregkh/linux/blob/v6.12.119/crypto/async_tx/async_tx.c#L143) distingue append, invio diretto e cambio di canale. La prova copre invio diretto e dipendenza compatibile. Le altre transizioni non sono qualificate. [mv_xor_tx_submit](https://github.com/gregkh/linux/blob/v6.12.119/drivers/dma/mv_xor.c#L382) assegna il cookie sotto lock e collega o avvia la catena. Soglia driver pari a uno. La FIFO host non esegue quel lock né il codice MMIO. |
| Completamento | Sul driver reale [tasklet e cleanup](https://github.com/gregkh/linux/blob/v6.12.119/drivers/dma/mv_xor.c#L263) ritirano i descrittori conclusi. La funzione di completamento esegue unmap, callback e dipendenze. Anche la verifica dello stato può promuovere il cleanup. Una callback di dipendenza può richiedere un descrittore aggiuntivo. In fixture sono verificati i conteggi della FIFO e i dati, senza prova dell'IRQ. |

### Canali su una CPU

Il DTB ricostruito va tenuto distinto da quello avviato sulla macchina. I nodi 60800 e 60900 descrivono ciascuno due figli. Le celle interrupt 5/6 e 7/8 sono numeri DT. La [sonda](https://github.com/gregkh/linux/blob/v6.12.119/drivers/dma/mv_xor.c#L1378) limita ciascuna istanza Kirkwood a `min(2, ceil(cpu_presenti/2))`, cioè al primo figlio su una CPU. Il controllo separato di `max_engines` legge `mv_xor_engine_count`. In questa revisione il contatore statico è soltanto dichiarato e letto, senza incremento. Il limite sul numero di istanze non viene quindi applicato. Due canali pubblici sono possibili se entrambe le sonde riescono.

Con due provider identici registrati in ordine, la prova richiede che la tabella MEMCPY scelga il primo e quella XOR il secondo. Una copia seguita da una XOR dipendente rimane invece sul primo, senza seconda ricerca. La simulazione non misura alcun parallelismo né identifica l'ordine reale delle due sonde.

### Cosa impedisce di promuovere ON

Un rifiuto isolato della preparazione XOR deve progredire al tentativo successivo nel caso di test. Per il rifiuto permanente il guardiano interrompe all'ottavo rifiuto ed effettua la sola pulizia del processo di prova. Il loop in [do_async_xor](https://github.com/gregkh/linux/blob/v6.12.119/crypto/async_tx/async_xor.c#L64) presume progresso del driver. Questo caso non soddisfa il criterio di avanzamento. Con un errore simulato dopo metà della copia, il sostituto della wait restituisce DMA_ERROR e la prova intercetta il ramo `panic` di [async_tx_quiesce](https://github.com/gregkh/linux/blob/v6.12.119/crypto/async_tx/async_tx.c#L253). Il prefisso scritto e la coda invariata impediscono di classificare la copia come riuscita. Non vi è ritentativo CPU. Non si presume che gli errori hardware Marvell vengano segnalati in questo modo.

Ulteriori limiti riguardano il comportamento DMA dopo preparazione rifiutata con pagine già mappate, la coerenza delle cache in caso di alias del risultato fra le sorgenti, la durata di possesso del descrittore e il recupero del log PPL. La fixture non certifica queste condizioni. Occorre verificarle prima di proporre il percorso interessato per il banco.

## Matrice per operazione

Le colonne di selezione e completamento indicano solo i descrittori della fixture. La disponibilità del codice in entrambi i profili non qualifica una macchina reale. Nelle righe a più sottopassi la selezione si riferisce esclusivamente al sottopasso indicato.

| Operazione | Compilato | Selezionabile | Selezionato in fixture | Completato in fixture | Osservato sul silicio | Conveniente |
|---|---|---|---|---|---|---|
| Copia pagina, biodrain e biofill | OFF/ON | ON | ON | ON | ignoto | ignoto |
| Riuso pagina con skip_copy | OFF/ON | helper evitato | nessuno | riuso verificato | ignoto | ignoto |
| RAID5 P intera a 3/4 membri | OFF/ON | ON | ON | XOR | ignoto | ignoto |
| RAID5 RMW di 512 B | OFF/ON | ON | ON | XOR, copia, XOR | ignoto | ignoto |
| RAID5 ricostruzione dati | OFF/ON | ON | ON | XOR | ignoto | ignoto |
| Discard completo | OFF/ON | helper evitato | nessuno | bit di discard | ignoto | ignoto |
| RAID5 check | OFF/ON | XOR, manca XOR_VAL | ON XOR | XOR e controllo zero CPU, anche errore P | ignoto | ignoto |
| RAID6 gen P+Q e aggiornamento | OFF/ON | manca PQ | nessuno | calcolo CPU in fixture | ignoto | ignoto |
| RAID6 check P+Q | OFF/ON | XOR per P, manca PQ_VAL | ON XOR | P via XOR, Q e confronti CPU, errori distinti | ignoto | ignoto |
| RAID6 check solo Q | OFF/ON | manca PQ | nessuno | CPU | ignoto | ignoto |
| RAID6 mancante D+Q | OFF/ON | XOR per D | ON XOR | XOR e generazione Q CPU | ignoto | ignoto |
| RAID6 mancanti D+D o D+P | OFF/ON | serve PQ per la via DMA | nessuno | due recuperi CPU su sostituto a quattro membri | ignoto | ignoto |
| RAID1 e RAID10 | OFF/ON | nessuna chiamata diretta a queste API | fuori fixture | fuori fixture | ignoto | ignoto |
| Disco singolo e RAID0 | kernel e RAID0 OFF/ON | nessuna parità | fuori fixture | fuori fixture | ignoto | ignoto |
| PPL e reshape | OFF/ON | copie e XOR condizionali | fuori fixture | fuori fixture | ignoto | ignoto |
| Predecessore compatibile già presente | OFF/ON | OFF/ON | entrambi | entrambi, origine esterna | ignoto | ignoto |
| Errore dopo invio | OFF/ON | ON | ON | arresto simulato | ignoto | ignoto |
| Slot XOR sempre indisponibile | OFF/ON | ON | canale ON | arresto senza invio | ignoto | ignoto |

Per [RAID6](https://github.com/gregkh/linux/blob/v6.12.119/crypto/async_tx/async_pq.c#L373), il check P ricalcola P su una pagina temporanea tramite XOR ordinaria. Il check Q usa il generatore di sindrome e il confronto CPU. La [ricostruzione singola](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid5.c#L1692) di dati o P usa XOR. Q e la coppia P+Q richiedono generazione della sindrome. Con D+Q si recupera prima D tramite P. Per [D+D e D+P](https://github.com/gregkh/linux/blob/v6.12.119/crypto/async_tx/async_raid6_recov.c#L411), senza DMA_PQ o memoria di lavoro i due entry point scelgono la routine software prima di raggiungere eventuali `async_memcpy` o XOR interne. Deducendo l'uso del motore dalla sola presenza di quelle chiamate nel file si sovrastimerebbe il lavoro delegabile.
