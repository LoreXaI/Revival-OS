# Linux MD sotto carico concorrente nella 1.91 r3

La r3 usa **Linux 6.12.119**. Su questa versione si possono regolare le velocità di sincronizzazione. Da Linux 6.16 MD espone anche `sync_io_depth`, una soglia di lavoro in corso che interviene quando l’array serve altre richieste. Il riferimento per studiarla in ARM926 è [Linux 6.18.68](https://github.com/gregkh/linux/commit/a3c82e3f4eda6662daba4bc5b67b4078cc76aa60). Questa appendice confronta il codice delle versioni considerate. Il [piano di qualifica](storage-concurrency-plan.md) distingue gli esperimenti dalle [misure dei limiti sulla r3](md-check-limits.md) e dalle [prove con SMB e NFS](service-fairness.md).

## Quando MD lascia spazio agli altri accessi

Il thread `md_do_sync()` chiede al driver del livello RAID di svolgere il lavoro. MD registra in `io_sectors` i settori per cui ha richiesto I/O effettivo e in `recovery_active` quelli ancora da completare. Ogni settore di questa contabilità vale 512 byte. Il numero di byte letti o scritti complessivamente dai membri dipende dal livello, dalla geometria e dall’azione.

| Attributo in `/sys/block/mdX/md/` | Valore iniziale di sistema | Significato |
| --- | ---: | --- |
| `sync_speed_min` | 1.000 KiB/s | Fino a questa velocità il regolatore lascia procedere il lavoro |
| `sync_speed_max` | 200.000 KiB/s | Sopra entrambe le soglie di velocità il thread attende e ricalcola la media |
| `sync_io_depth` | 32 da Linux 6.16 | Moltiplicatore usato per confrontare i settori di sincronizzazione ancora attivi |
| `sync_min`, `sync_max` | 0, `max` per un check intero | Intervallo di lavoro in settori. Raggiungere un limite intermedio può sospendere il check |

I primi tre attributi ereditano rispettivamente `speed_limit_min`, `speed_limit_max` e, dove presente, `sync_io_depth` da `/proc/sys/dev/raid/`. Il valore letto indica l’origine `(local)` o `(system)`. Per ripristinare l’eredità si usa `system`. Scrivere il numero crea un’impostazione locale anche quando coincide con il valore di sistema. I valori appartengono all’array e possono restare attivi al passaggio da un’azione all’altra. [Interfaccia MD 6.12](https://docs.kernel.org/6.12/admin-guide/md.html#md-devices-in-sysfs) · [Valori iniziali in 6.18.68](https://github.com/gregkh/linux/blob/v6.18.68/drivers/md/md.c#L132-L152) · [Attributi per array](https://github.com/gregkh/linux/blob/v6.18.68/drivers/md/md.c#L5398-L5482)

Il thread rivaluta il carico dopo aver emesso almeno 32 pagine di lavoro, pari a 256 settori o 128 KiB con pagine da 4 KiB. L’ultima iterazione passa direttamente alla conclusione. Dieci marcatori distanziati di almeno tre secondi forniscono a regime una storia di circa 30 secondi. Il calcolo interno usa divisioni intere.

```text
completati = io_sectors − recovery_active
delta      = (unsigned long)(completati − resync_mark_cnt)
secondi    = (jiffies − resync_mark) / HZ
velocità   = delta / 2 / (secondi + 1) + 1     [KiB/s]
soglia     = sync_io_depth × settori_per_unità
```

| Condizione al controllo | Linux 6.12.119 | Linux 6.16 e 6.18.68 |
| --- | --- | --- |
| Velocità ≤ minimo | Procede | Procede |
| Velocità > minimo e > massimo | Attende 500 ms e rivaluta, anche a dispositivi liberi | Stesso comportamento |
| Minimo < velocità ≤ massimo, settori attivi sotto la nuova soglia | Verifica se i dischi sono occupati | Procede senza interrogare il rilevatore |
| Minimo < velocità ≤ massimo, settori attivi pari o superiori alla nuova soglia | Verifica se i dischi sono occupati | Verifica l’attività dell’array e delle altre partizioni |

Quando il rilevatore segnala attività concorrente, il thread aspetta che `recovery_active` **scenda a zero**. Fra due controlli il lavoro emesso può superare la soglia. Se il massimo è inferiore o uguale al minimo, la fascia intermedia scompare. Il minimo ha precedenza e la velocità può superare il massimo impostato. Il valore esposto in `sync_speed` divide invece il delta per almeno un secondo e per due. Una lettura isolata di sysfs non identifica quale ramo sia intervenuto. [Ciclo 6.12.119](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/md.c#L9230-L9384) · [Ciclo 6.18.68](https://github.com/gregkh/linux/blob/v6.18.68/drivers/md/md.c#L9681-L9841) · [Velocità esposta](https://github.com/gregkh/linux/blob/v6.18.68/drivers/md/md.c#L5522-L5534)

## Come cambia il rilevamento della contesa

In [6.12.119](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/md.c#L8704-L8750) `is_mddev_idle()` sottrae dai settori completati sul disco intero quelli di sincronizzazione già emessi. Dopo l’inizializzazione considera il membro occupato se la differenza cresce di oltre 64 settori rispetto al riferimento, che a quel punto aggiorna. Molte richieste di sincronizzazione ancora in corso possono nascondere le richieste normali. L’attesa di `mkfs.ext4` durante la ricostruzione di un grande RAID5 ha motivato la [correzione upstream](https://github.com/torvalds/linux/commit/e5797ae7033f39ae5fea49223337762c84ea08a0).

Il [nuovo rilevatore](https://github.com/gregkh/linux/blob/v6.18.68/drivers/md/md.c#L9128-L9178) osserva la crescita dei settori completati sul dispositivo logico MD o DM e le richieste ordinarie ancora in corso. Per un membro su partizione confronta inoltre i settori del disco intero meno quelli della partizione. Una crescita indica attività completata altrove sullo stesso disco. Occorre verificare la contabilità I/O dell’array e dei membri, compreso `queue/iostats`. Le statistiche comprendono letture, scritture e discard. Pressione CPU, risposte servite dalla cache e attese di rete possono sfuggire a questo rilevatore. [Contatori block](https://github.com/gregkh/linux/blob/v6.18.68/include/linux/part_stat.h)

## Geometrie e profondità

La [soglia comune](https://github.com/gregkh/linux/blob/v6.18.68/drivers/md/md.c#L9539-L9547) riguarda settori logici di sincronizzazione. La profondità della coda SATA, il numero di richieste dei client e le barriere interne di ciascun livello sono grandezze distinte.

| Geometria gestita da Revival | Settori per unità | Soglia a 32 | Vincolo interno o particolarità |
| --- | ---: | ---: | --- |
| RAID1 a 2, 3 o 4 membri | 128 | 2 MiB | Barriere per gruppi di indirizzi, `RESYNC_DEPTH=32` |
| RAID10 a 4 membri, `near=2` | 128 | 2 MiB | Barriera condivisa, `RESYNC_DEPTH=512` |
| RAID5 a 3 o 4 membri | 8 | 128 KiB | Gestione delle stripe e parità P |
| RAID6 a 4 membri | 8 | 128 KiB | Stessa soglia di RAID5, parità P e Q |
| RAID0 a 2, 3 o 4 membri e disco singolo ext4 | — | — | Nessuna sincronizzazione di ridondanza |

RAID1 e RAID10 usano [blocchi fino a 64 KiB](https://github.com/gregkh/linux/blob/v6.18.68/drivers/md/raid1-10.c#L1-L5). Nel [RAID1](https://github.com/gregkh/linux/blob/v6.18.68/drivers/md/raid1.c#L972-L1013) il contatore della barriera aumenta prima del confronto con 32. Con 31 blocchi pieni in un solo [gruppo di 64 MiB](https://github.com/gregkh/linux/blob/v6.18.68/drivers/md/raid1.h#L6-L27) il lavoro resta sotto 2 MiB. La soglia comune può quindi rimanere inattiva anche con un altro carico in corso. In [RAID10](https://github.com/gregkh/linux/blob/v6.18.68/drivers/md/raid10.c#L114-L122) il limite interno deriva da 32 MiB divisi per 64 KiB. Cambiare `sync_io_depth` lascia invariate queste barriere e le riserve di memoria.

Per [RAID5 e RAID6](https://github.com/gregkh/linux/blob/v6.18.68/drivers/md/raid5.c#L6605-L6649) una [stripe interna](https://github.com/gregkh/linux/blob/v6.18.68/drivers/md/raid5.h#L696-L704) vale normalmente 4 KiB con pagine da 4 KiB. Il chunk di creazione dell’array può avere un’altra dimensione. Il codice comune considera anche RAID4, assente dal catalogo Revival.

Il [gestore dei volumi](../../../buildroot/full-system/storage-layout/storage-layout.c) usa metadati 1.0 per la coppia primaria e 1.2 per le nuove unità aggiuntive. La disponibilità dipende dalle personalità esposte dal kernel. La r3 include MD e RAID1. La [manutenzione preventiva](../../../buildroot/full-system/storage-maintenance/revival-storage-maintenance) richiede ancora il RAID1 primario sano con due membri ATA distinti. Il supporto funzionale delle altre geometrie si qualifica con le [prove ARM926](../../../buildroot/full-system/storage-layout/test-native-raid-modes-qemu.py). Le misure fisiche riguardano esclusivamente il RAID1 esistente a due membri.

## Azioni e bitmap

Il [ciclo comune](https://github.com/gregkh/linux/blob/v6.18.68/drivers/md/md.c#L9431-L9537) sceglie la posizione iniziale e l’estensione in base all’azione. Un limite temporaneo introdotto durante un check può quindi influire anche sulla successiva ricostruzione se rimane impostato.

| `sync_action` | Significato e copertura |
| --- | --- |
| `check` | Confronta copie o parità nell’intervallo richiesto. `mismatch_cnt` conta settori alla granularità del confronto. Errori di lettura e gestione dei membri possono comportare scritture |
| `repair` | Richiesta esplicita di verifica e correzione. Per confermare quale contenuto fosse corretto serve un riferimento indipendente |
| `resync` | Riallineamento dopo creazione o arresto non pulito. Senza bitmap parte dall’offset di risincronizzazione. Con bitmap può partire da zero e saltare regioni |
| `recover` | Ricostruzione di un membro, detta anche recovery o rebuild. Usa la dimensione del membro e il relativo offset di recupero. Distinguere il reintegro di un membro precedente dalla sostituzione con un disco nuovo |
| `reshape` | Modifica della geometria con avanzamento e checkpoint propri |

Con la bitmap tradizionale, i percorsi [RAID1](https://github.com/gregkh/linux/blob/v6.18.68/drivers/md/raid1.c#L2792-L2811), [RAID10](https://github.com/gregkh/linux/blob/v6.18.68/drivers/md/raid10.c#L3539-L3548) e [RAID5/6](https://github.com/gregkh/linux/blob/v6.18.68/drivers/md/raid5.c#L6605-L6615) escludono l’ottimizzazione ordinaria per le richieste esplicite di check e repair. Per il reintegro contano anche gli eventi conservati e lo stato del membro. Gli intervalli saltati fanno avanzare il cursore senza produrre l’equivalente lavoro sui dischi. La [bitmap sperimentale di 6.18](https://github.com/gregkh/linux/blob/v6.18.68/drivers/md/Kconfig#L40-L65) tratta separatamente le [regioni mai scritte](https://github.com/gregkh/linux/blob/v6.18.68/drivers/md/md-llbitmap.c#L1245-L1266), che può saltare anche con richiesta esplicita. Per interpretare la copertura occorre identificare il tipo di bitmap. [Regole di recupero di Revival](../storage-native/raid-recovery.md)

## Serie upstream e scelta del kernel

Il [merge cf724e5](https://github.com/torvalds/linux/commit/cf724e5e4161f3b1de59163a4f39ba59379f52a4) integra nove commit nella linea block di Linux 6.16. L’ordine chiarisce le dipendenze di un eventuale backport.

| Commit in ordine | Ruolo |
| --- | --- |
| [c1519190](https://github.com/torvalds/linux/commit/c151919080ad4dc98bb40bc9cdcde412d72f8b23), [5b8f19ae](https://github.com/torvalds/linux/commit/5b8f19aee47414b4cf76b6ea0310b2937ebb97e7), [f5482ee5](https://github.com/torvalds/linux/commit/f5482ee5edb9a7aeb020e5896efab67dc0417215), [6b6c3a97](https://github.com/torvalds/linux/commit/6b6c3a97abdebfafa25ef0f4b6b0b8b412b57bbb) | Riorganizzano i contatori block per direzione e distinguono le richieste già al driver da quelle contabilizzate nel sottosistema a blocchi |
| [f2987c58](https://github.com/torvalds/linux/commit/f2987c5816bda01a8ffdd4eb5dfaaa2b41b67039), [7168be3c](https://github.com/torvalds/linux/commit/7168be3c8a6b76ba10a51615a5bdf985dd502226) | Esportano `bdev_count_inflight()` per i moduli e rendono disponibile il disco virtuale DM al rilevatore MD |
| [03720d82](https://github.com/torvalds/linux/commit/03720d82d730d49f517b7ae04a4a4b6a90f5082a), [e5797ae7](https://github.com/torvalds/linux/commit/e5797ae7033f39ae5fea49223337762c84ea08a0) | Introducono la soglia prima del nuovo rilevatore, così l’attività ordinaria non provoca uno svuotamento a ogni controllo |
| [752d0464](https://github.com/torvalds/linux/commit/752d0464b78a5b28682256ed7a057106119e1d1a) | Rimuove la vecchia contabilità dell’I/O di sincronizzazione emesso sui membri |

Il tag 6.16 include anche [c0070621](https://github.com/torvalds/linux/commit/c007062188d8e402c294117db53a24b2bed2b83f), che elimina un falso avviso sui contatori per CPU introdotto dal terzo commit. Nel tag [6.18](https://github.com/torvalds/linux/blob/v6.18/drivers/md/md.c#L9292-L9300) l’helper [raid_is_456](https://github.com/torvalds/linux/commit/7797da149d4622bbe803eaee6eaf22a7f62f44ab) mantiene gli stessi moltiplicatori. Le versioni stabili [6.12.119](https://github.com/gregkh/linux/commit/b04fcf7045e7283c5b11d06838ff12d33c02db21) e [6.18.68](https://github.com/gregkh/linux/commit/7419a8dfa09f0b7af0f4c6e7497e4ed85860d106) includono già un punto di ripianificazione anche quando il ciclo salta il controllo periodico.

**Confronto sperimentale.** Variare la profondità sullo stesso kernel 6.18.68 con limiti di velocità invariati permette di studiare l’effetto della soglia. Per la r3 sono state confrontate due build equivalenti di 6.12.119, originale e con le patch, insieme a 6.18.68 con profondità 4 come riferimento. Il confronto con 6.18.68 comprende le altre differenze fra i kernel. La contabilità al passaggio di jiffies per zero ha una matrice separata sulle due versioni stabili e su mainline. [Confronto delle build MD](storage-md-depth4.md) · [Contabilità dei cloni MD](storage-md-accounting.md)

**Portabilità.** La verifica statica con `git apply --check` sul diff del merge rispetto al primo genitore, file per file sul tag 6.12.119, segnala conflitti di contesto in quattro file su tredici, `block/blk.h`, `block/genhd.c`, `drivers/md/md.c` e `drivers/md/md.h`. Il solo commit della profondità supera il controllo testuale su entrambi i file interessati, ma conserva il rilevatore precedente. L’integrazione richiederebbe di preservare le correzioni stabili, controllare le dipendenze block e DM, ricostruire i moduli e ripetere le prove funzionali.
