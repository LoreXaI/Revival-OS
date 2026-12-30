# RAID1-READ-02 · Quanti membri possono servire una finestra di lettura?

**Misurare prima il limite effettivo del volume.** Su RAID1 a due HDD l'anticipo da 128 a 1.024 KiB è un aumento. Nelle geometrie RAID0, 5, 6 e 10 n2 osservate nel guest READ-01, con chunk da 512 KiB, il calcolo di Linux 6.12.119 all'applicazione dei limiti produce già **almeno 2.048–4.096 KiB** secondo il layout. Portarlo ovunque a 1.024 KiB ridurrebbe la finestra in questi esempi.

Laboratorio sul simulatore c48b8be, candidata [a6c926c](https://github.com/LoreXaI/Revival-OS/tree/a6c926c692ec84652811d394b080033b810ccab5), Metodo 1.1 di main cde24dfb. Il modello descrive la collocazione possibile dei byte. Il guest preesistente attesta compatibilità funzionale. Rimangono da misurare sovrapposizione, velocità, pressione sulla cache e costo del secondo lettore sul 7042.

## Quali configurazioni sono documentate?

Riutilizzo dei 12 casi ARM926 di [READ-01](https://github.com/LoreXaI/Revival-OS/blob/c48b8be3833044170469a6a97f72a5aece0d8b64/wiki/docs/testing/raid1-read-01.md), senza altri avvii. Singolo, RAID1 2 con metadata 1.0, poi metadata 1.2 per RAID0 e RAID1 a 2/3/4 dischi, RAID10 n2 a 4, RAID5 a 3/4 e RAID6 a 4. In `compat_guest` i due RAID1 a coppia riportano 284 decisioni ciascuno, le tre e quattro copie zero. Il valore nullo indica che la metrica manca o non si applica. Dai riepiloghi `blocks super` nelle console originali si ricavano 512 KiB per i sette casi a strisce, due copie vicine per RAID10, algoritmo 2 per RAID5/6. L'estratto pubblico conserva gli hash delle console. Il controllo completo di queste righe richiede l'archivio privato.

La [procedura della candidata](https://github.com/LoreXaI/Revival-OS/blob/a6c926c692ec84652811d394b080033b810ccab5/buildroot/full-system/storage-layout/storage-layout.c#L3351-L3356) specifica n2 per RAID10, delega il chunk a mdadm. Il test indipendente `test-native-raid-modes-qemu.py` usa anche un chunk da 64 KiB. La [ricetta di build](https://github.com/LoreXaI/Revival-OS/blob/a6c926c692ec84652811d394b080033b810ccab5/kernel/candidate-191/build.sh#L38-L42) richiede esplicitamente RAID0/10/456 come moduli oltre alla configurazione di base. JBOD concatenato e layout f2/o2 sono controesempi teorici.

## Come leggere i valori calcolati?

Stato sano e stabile, membri identici con area dati sintetica da 128 MiB ciascuno, offset relativo a tale area, pagine e blocchi fisici da 4 KiB, allineamenti compatibili, `io_opt` dei membri nullo, nessun limite utente, limite hardware dei membri sufficiente. BDI iniziale 128 KiB. Le cifre sotto sono in KiB e rappresentano modelli condizionati. I limiti dei singoli boot di compatibilità restano da accertare.

| Geometria | io_min | io_opt | RA al commit | SEQUENTIAL | max richiesta |
|---|---:|---:|---:|---:|---:|
| HDD o SSD singolo, RAID1, linear senza arrotondamento | 4 | 0 | 128 | 256 | 1.280 |
| RAID0 a 2/3/4 | 512 | 1.024/1.536/2.048 | 2.048/3.072/4.096 | 4.096/6.144/8.192 | 512 |
| RAID5 a 3/4 | 512 | 1.024/1.536 | 2.048/3.072 | 4.096/6.144 | 1.024 |
| RAID6 a 4 | 512 | 1.024 | 2.048 | 4.096 | 1.024 |
| RAID10 n2 a 4 | 512 | 1.024 | 2.048 | 4.096 | 1.280 |
| RAID10 f2/o2 a 4 | 512 | 2.048 | 4.096 | 8.192 | 2.048 |
| RAID10 n2 a 4, chunk 64 | 64 | 128 | 256 | 512 | 1.280 |

Nel [blocco Linux](https://github.com/gregkh/linux/blob/v6.12.119/block/blk-settings.c#L58-L72) `blk_apply_bdi_limits()` imposta RA al massimo fra valore precedente, 128 e due volte `io_opt`. Il nuovo ottimo combina quelli non nulli tramite minimo comune multiplo. Il valore di `io_min` da solo non raddoppia RA. `queue_ra_store()` in `block/blk-sysfs.c` permette di scendere sotto quel massimo fino alla prossima riapplicazione dei limiti. Un file normalmente acquisisce la finestra all'apertura. In `mm/fadvise.c` SEQUENTIAL prende due volte il valore BDI corrente, NORMAL lo rilegge una volta. Con un SSD che pubblicasse un ottimo di 128 KiB si partirebbe da 256. Verificare sempre entrambe le code, quella MD e quella dei membri, lo stato per file e l'ordine di apertura.

Il tetto della richiesta `max_sectors_kb` è distinto. In queste ipotesi vale il minore fra la capacità hardware e il massimo fra 1.280 e l'ottimo. `io_pages` conta pagine, da `max_sectors >> 3`. In `mm/readahead.c:ractl_max_pages` una domanda più ampia della finestra può elevarla fino al minore fra domanda e `io_pages`. Una finestra capiente può produrre più BIO. Chunk, segmenti, barriere, estensioni ext4 e fusioni cambiano la granularità a valle. I 96 segmenti del guest e i 128 storici di H3 richiedono riscontri distinti.

## Quali copie sono disponibili?

Si considera la sequenza logica già tradotta in offset del volume. I sorgenti seguenti appartengono a Linux 6.12.119.

- **Singolo e JBOD.** Un file su un disco indipendente ha un solo percorso dati, anche su SSD. Su due volumi distinti può esserci sovrapposizione fra file. In [linear](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/md-linear.c#L233-L284) solo il passaggio al componente seguente divide l'intervallo contiguo. La candidata non propone questa concatenazione come modalità gestita.
- **RAID0.** Una sola zona di membri uguali. Il chunk logico k appartiene a k modulo n e alla riga k div n. [RAID0](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid0.c#L379-L395) limita la richiesta alla taglia del chunk. Nessuna scelta di copia. Zone diseguali escluse.
- **RAID1.** Fino a n copie dello stesso intervallo. [choose_best_rdev](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid1.c#L720-L838) può mantenere la sequenza su un HDD. Solo per Nonrot con ottimo positivo valuta il passaggio dopo una sequenza sufficiente. Una coppia mista richiede un controllo dedicato. Il caso simulato non include guasti, blocchi difettosi, WriteMostly, resync, ricostruzione o reshape. Il prototipo [RR-LBA](../../raid1read/md/README.md) rimane separato e spento, limitato a md0 sano con due HDD. La barriera nativa è di 64 MiB.
- **RAID10.** In [n2](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid10.c#L578-L637) su quattro dischi la coppia disponibile alterna 0/1 e 2/3. Ogni singolo chunk ha due copie. La richiesta viene divisa al confine anche con tetto di coda più alto. Le sensibilità f2 e o2 usano un unico insieme di quattro membri e secondo disco ruotato di una posizione, con copia distante di mezzo membro oppure a un chunk di distanza nelle righe raddoppiate. Questi layout cambiano sia la posizione sul disco sia la formula Linux di `io_opt`.
- **RAID5/6.** [Algoritmo sinistro simmetrico](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid5.c#L3016-L3084) con P sulla posizione n−1−(riga modulo n), Q subito dopo P in RAID6, dati a seguire in ordine circolare. La parità permette la ricostruzione. Una lettura sana dispone di una sola copia diretta per intervallo. Il tetto superiore della coda deriva da 256 unità di 4 KiB in `raid5_set_limits`. Permangono i limiti dei membri.

## Che cosa smentisce il modello?

In `model.layouts`, ciascuna riga di `aligned` segue l'ordine `windows` da 128 a 8.192 KiB, partendo da zero. Ogni pezzo termina al primo confine fra fine finestra, quanto sintetico da 256 KiB e discontinuità di mappatura. N256 è un riferimento di dose. Una RPC non determina da sola la richiesta al VFS, il BIO, il comando SATA o la profondità di coda.

Le quattro colonne contano pezzi, membri assegnando sempre la prima copia, massimo di membri distinti assegnando una sola copia per pezzo, e limite inferiore al carico inevitabile sul membro più impegnato. Il massimo viene da un abbinamento bipartito, ammettendo tutti i pezzi disponibili. Per ogni sottoinsieme di membri si sommano i byte che possono andare soltanto in quell'insieme e si divide arrotondando in alto per la sua dimensione. Si prende il massimo fra le quote e la dimensione del pezzo maggiore. Il limite può sottostimare lo sbilanciamento. Il controllo della prima copia è deterministico. Entrambe le valutazioni escludono tempi, collaborazione fra dischi, riposizionamenti e richieste speculative aggiuntive.

1. Un N256 che comincia 4 KiB prima di un confine RAID0 può toccare due membri lasciando 252 KiB su uno solo. `cross_N256` usa il primo confine di chunk, di membro linear o di barriera RAID1. In RAID0 a quattro membri con 2 MiB contigui da zero si hanno 512 KiB per membro. Otto estensioni da 256 KiB distanti 2 MiB ricadono tutte sul primo disco.
2. Una finestra contigua da 1 MiB con quattro pezzi può impiegare quattro membri in RAID10 n2, al massimo tre in f2/o2. Nessuna garanzia di emissione simultanea. L'anticipo e l'assegnazione delle copie richiedono confronti indipendenti.
3. Nel controllo RAID1 la regione è scelta dal primo settore. Con regioni da 128 KiB e BIO da 256 KiB, 8 MiB vanno interamente alla prima copia da offset zero o alla seconda traslando di 128 KiB. BIO da 64 KiB ripristinano l'equilibrio. Con regioni da 4 MiB la finestra da 1 MiB resta su un solo disco da zero e si divide a metà partendo da 3.584 KiB. Cambiare l'aggregazione può cambiare la distribuzione anche mantenendo lo stesso selettore.

## Come riprodurre?

Da questa cartella con Python 3.11 o successivo, senza compilazione, rete o guest. Il replay pubblico verifica l'impronta di `regression.json`. Per rileggerlo da un'altra posizione usare `--evidence PERCORSO`. Il controllo privato aggiunge `--archive PERCORSO` verso la cartella originale `compat` con le dodici sottocartelle `compat-00` … `compat-11`, verifica le dodici impronte e i riepiloghi di chunk senza esportare i log.

```sh
python3 -B -m unittest test_layout
python3 -B layout.py | cmp - geometries.json
```

Stesse verifiche automatiche con `python3 -B -m unittest raid1read02.layout.test_layout` da `tools/kirkwood-sim`. Il solo file di risultati è `geometries.json`. Nessun cambio al dispositivo o al kernel.
