# Le pause coincidono con riletture o recupero di errori?

**R-ML-02, ARM926 Linux 6.12.119-opt01.** Nessun eccesso netto nei contatori dei due membri nelle 132 fasi senza timeline. Il massimo di 16,278 ms nel gate LDMIA D al ritorno resta senza attribuzione. Sono esclusi i settori additivi che comparirebbero nel bilancio finale. Restano possibili un retry trasparente sotto il punto di conteggio, compensazioni, interferenza delle scritture MD e attese di CPU. Vedi anche [percorso dei completamenti](WORKER.md).

## Verifica senza guest

Dalla directory `tools/r-ml-02`, con le dipendenze di `evaluate.py` e `timeline.py`. Gli ingressi sono i cinque JSON del dossier v1 elencati con SHA-256 nel risultato. Rigenerare anche il controllo positivo secondo [safety](../safety/README.md). `OUT` indica la directory dell'estratto pubblico.

```sh
E=../../wiki/docs/testing/evidence/r-ml-02/v1
python3 -B safety/report.py "$E" | cmp - "$E/safety.json"
python3 -B recovery/reads.py "$E" | cmp - "$OUT/read-recovery.json"
```

Con il deposito privato è disponibile anche il confronto delle 18 estrazioni con i grezzi. `V` indica la radice della campagna R-ML-02. Il comando verifica le ricevute, i digest e l'assenza in console delle stringhe di errore elencate in `FLAGS`. I log possono essere filtrati o limitati in frequenza.

```sh
python3 -B recovery/reads.py "$E" "$V/panels" | cmp - "$OUT/read-recovery.json"
```

## Quanta lettura attendersi

Il [lettore](../exposure.c) su ext4 rimontato ro,noload apre il file con O_DIRECT, esegue un solo pread sincrono alla volta e verifica ogni byte. LAT include questa verifica. In long e late il lettore percorre deliberatamente **16 volte** lo stesso file di 8 MiB, con 64 blocchi da 128 KiB per giro. In short e spread lo percorre una volta. Le pause programmate di spread sono esterne a LAT. Indici di lettura e passaggio da zero.

A ogni membro competono 1.023 blocchi del check da 128 settori di 512 byte, ossia 130.944 settori. Ogni lettura ordinaria aggiunge 256 settori su uno dei membri. Il controllo riusa il criterio di [R-ML-01](../../r-ml-01/aggregate.py) e separa le due finestre. Per membro la differenza rispetto a 130.944 è sempre multipla di 256. Chiamando q il quoziente, risulta sempre `read_ios + read_merges = 1023 + q`. Sulla coppia la somma dei q uguaglia il numero di consegne e di ingressi ordinari misurati in GATES[8]. Le q sono **equivalenti**. Gli aggregati non assegnano un particolare pread a un membro e non provano che ogni comando abbia dimensione identica.

Le 264 finestre membro hanno tutte 17 scritture, 17 settori scritti, zero fusioni di scrittura e 17 flush. Non si osservano scritture ordinarie in GATES[16]. La sequenza è compatibile con aggiornamenti dei superblocchi. In `drivers/md/md.c` 9590–9607 l'avanzamento oltre 1/16 del volume può far attendere lo svuotamento e impostare MD_SB_CHANGE_CLEAN. Qui la prima soglia di 8.184 settori si supera a 8.192. La funzione md_update_sb chiama md_super_write con PREFLUSH e FUA (2879, 1086). I contatori da soli non localizzano queste operazioni nella fase.

## Massimi LDMIA B e D

In ogni cella i due numeri sono le durate massime B → D, in ms. Le righe appartengono ad avvii diversi. Solo gate usa il regolatore frazionario.

| Pannello | Andata | Ritorno |
|---|---:|---:|
| main long | 6,495 → 5,805 | 7,125 → 3,728 |
| phase late | 3,388 → 16,122 | 2,887 → 5,613 |
| repeat long | 8,000 → 16,030 | 16,311 → 16,160 |
| gate long | 4,275 → 6,831 | 7,166 → 16,278 |

Nel gate le fusioni per membro sono uguali fra B e D, 809 all'andata e 812 al ritorno. Le q sdb/sdc cambiano da 1008/16 a 1024/0 e da 912/112 a 976/48. La scelta del membro in `raid1.c` passa da read_balance. Per il massimo D al ritorno, i=152, gli altri 15 accessi allo stesso offset hanno mediana 1,161 e massimo 2,552 ms. Delle 68 fasi con più giri solo una presenta un altro accesso oltre 5 ms all'offset del massimo, nessuna arriva di nuovo a 10 ms. È un confronto descrittivo scelto dopo l'osservazione delle code. Non misura la probabilità di guasto.

## Consegne e prove di errore

Le quattro tracce brevi hanno **256** intervalli LAT. In ciascuno il riduttore richiede in ordine un E14 di 131.072 byte, due E15, E60=1 ed E61=0. `md_submit_bio` registra E14. `raid1_read_request` chiama md_account_bio (raid1.c 1538), che clona sul medesimo dispositivo MD. `bio_endio` chiama end08 prima del callback, quindi md_end_clone_io completa l'originale (md.c 472, 9120–9173). La coppia E15, separata al più da 12 µs, è coerente con clone e originale. Gli eventi privi di ID non identificano i puntatori. E60 precede la sveglia in iomap_dio_done, E61 segue il ciclo di attesa in `fs/iomap/direct-io.c` 186 e 768. Questo conferma il percorso direct nelle tracce. E61 precede il ritorno in spazio utente. Per il gate manca la timeline corrispondente e O_DIRECT da solo non certifica il percorso seguito dal filesystem.

Nel [controllo separato di errore](../safety/README.md) blkdebug provoca su sdb al settore 34.816 o su sdc a 132.864 un errore con rispettivamente 96 o 16 segmenti fisici. Per REF, C4 e LDMIA mismatch_cnt sale a 768 o 128 settori senza pagine confrontate diverse. Il successivo check torna a zero. Si tratta di una nuova invocazione deliberata. Nelle misure il binario richiede mismatch_cnt zero al termine di ogni check e la correttezza di tutti i 72.704 blocchi applicativi.

Un errore ordinario può passare da raid1_end_read_request a R1BIO_ReadError e handle_read_error, fino a blocco dell'array, correzione e nuovo invio. La contabilità di `block/blk-mq.c` usa i byte completati. Un rinvio dello stesso comando in `drivers/scsi/scsi_lib.c` può precedere tale contabilità. La verifica discriminante è correlare il singolo ID richiesta, il suo stato, le riemissioni e gli estremi del pread con quelli del worker e degli aggiornamenti MD. Non disabilitare il recupero degli errori e non attribuire le code alla sola presenza di retry_list.
