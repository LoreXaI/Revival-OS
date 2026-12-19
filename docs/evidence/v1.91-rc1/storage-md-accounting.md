# Contabilità dei cloni MD al passaggio di jiffies per zero

Nel percorso MD che contabilizza un bio logico, `bio_start_io_acct()` può incrementare il contatore I/O in corso e restituire zero come timestamp valido. Il completamento valuta il timestamp come booleano e salta quindi `bio_end_io_acct()`. Il contatore rimane incrementato e la richiesta manca anche dai contatori di operazioni e settori completati. Sulle build ARM32 a 100 Hz il primo passaggio per zero è previsto dopo circa cinque minuti, per effetto di `INITIAL_JIFFIES`. Un tick dura 10 ms e i passaggi successivi distano circa 497 giorni. [Inizializzazione MD in 6.12.119](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/md.c#L8901-L8925) · [Contabilità block](https://github.com/gregkh/linux/blob/v6.12.119/block/blk-core.c#L1029) · [Inizializzazione di jiffies](https://github.com/gregkh/linux/blob/v6.12.119/include/linux/jiffies.h)

## Verifica su kernel stabili e mainline

Il controllo del sorgente del 19 dicembre 2026 ha confermato il problema anche in 6.18.68 e in mainline al commit `01501348095533e86c662735e2b45e32950f77a6` (7.4-rc7). Nei due kernel stabili i controlli si trovano in `md_end_clone_io()` e `md_free_cloned_bio()`. Nella revisione mainline il controllo comune in `md_end_clone_io()` precede anche la notifica del completamento di reshape. [Linux 6.18.68](https://github.com/gregkh/linux/blob/v6.18.68/drivers/md/md.c) · [Mainline 015013480955](https://github.com/torvalds/linux/blob/01501348095533e86c662735e2b45e32950f77a6/drivers/md/md.c#L9493-L9534)

Il caso del tick zero e l’uso di un flag esplicito erano già stati segnalati il 2 agosto 2026 nella discussione Linux RAID sulla memoria riciclata di un clone. La correzione di quel caso inizializza `start_time` quando la contabilità è disabilitata. Il controllo booleano su `start_time` è stato introdotto da `c687297b8845`. Le tre revisioni provate lo conservano. [Discussione Linux RAID](https://kernelthread.org/m/20260802204518.5BE7C1F00A3A@smtp.kernel.org/raw) · [Introduzione del controllo](https://github.com/torvalds/linux/commit/c687297b8845) · [Correzione su mainline](https://github.com/torvalds/linux/commit/45102fc83305) · [Commit d81822fd5fa81](https://github.com/torvalds/linux/commit/d81822fd5fa81)

La correzione registra nel clone se l’inizio è stato contabilizzato. Al completamento usa il flag salvato e il timestamp originale. Una modifica di `queue/iostats` durante la richiesta lascia coerente la coppia inizio/fine. Ogni diff si applica direttamente al proprio sorgente originale.

| Sorgente | Percorso alternativo esercitato | Casi per variante | Saldi errati con l’originale | Saldi errati con la correzione |
| --- | --- | ---: | ---: | ---: |
| 6.12.119 | `md_free_cloned_bio()` | 96 | 16 | 0 |
| 6.18.68 | `md_free_cloned_bio()` | 96 | 16 | 0 |
| 7.4-rc7, `015013480955` | `md_end_clone_io()` con notifica reshape | 96 | 16 | 0 |

La matrice combina letture e scritture, completamenti con successo e con errore, contabilità abilitata e disabilitata, commutazione della configurazione durante l’I/O e inizio al tick precedente lo zero, allo zero o al tick successivo. Il completamento avviene due tick dopo l’inizio. In tutte le varianti originali i soli avvii contabilizzati al tick zero lasciano una richiesta residua. Il contatore resta a uno dopo un successivo bio bilanciato. Per gli avvii prima del wrap la durata resta di due tick. Lo stato di errore e le notifiche sono corretti in tutti i casi. [Matrice delle 576 esecuzioni](storage-concurrency-data/md-clone-accounting-arm926.tsv)

## Riscontro con kernel ARM926 completo

Due avvii per ciascuna variante 6.12.119 hanno eseguito 20.480 letture dirette da 4 KiB su un RAID1 ext4 montato in sola lettura. Un clock virtuale accelerato ha portato il guest vicino ai 300 secondi, riferiti a uptime e interrupt del timer. La contabilità era abilitata sull’array e sui due membri. Il check MD era inattivo.

| Configurazione | I/O residui dopo la quiete, repliche 1 e 2 | Letture contabilizzate, repliche 1 e 2 |
| --- | --- | --- |
| Originale | 85, 75 | 20.395, 20.405 |
| Sola correzione contabile | 0, 0 | 20.480, 20.480 |
| Correzione contabile con profondità 4 | 0, 0 | 20.480, 20.480 |

Tutte le letture si sono concluse. I due membri hanno registrato complessivamente 163.840 settori letti in ciascun avvio. Il digest dei dati e il controllo ext4 sono riusciti anche con il contatore MD rimasto positivo sulla base. Il clock accelerato rende la prova adatta alla riproduzione, con misure di prestazione raccolte a parte usando clock normale. [Prove wrap](storage-concurrency-data/arm926-accounting-wrap.tsv) · [Campioni](storage-concurrency-data/arm926-accounting-wrap-samples.tsv) · [Artefatti](storage-concurrency-data/arm926-accounting-inputs.tsv)

## Riproduzione e perimetro

La [fixture Python](tools/check_md_clone_accounting.py) estrae le funzioni MD e block dal sorgente specificato e compila con GCC per ARMv5TE. Esegue le funzioni con QEMU in modalità utente, CPU ARM926 ed emulazione di tick, contatori e bio. Il percorso reshape esercita la notifica di completamento. Con `--arch x86_64` la fixture LP64 nativa inietta esplicitamente il timestamp zero e riproduce 16/96 saldi errati su mainline originale e 0/96 con il diff finale.

Su mainline `015013480955`, Kbuild ha compilato con `W=1` gli oggetti MD e RAID0/1/10/456 su configurazioni ARM926 e x86-64. Il DWARF di `md.o` conferma che il diff finale conserva dimensione di `md_io_clone` e offset di `bio_clone`, rispettivamente 104/32 byte su ARM926 e 168/48 su x86-64. La prima collocazione del flag aumentava di 8 byte la struttura a 64 bit. La prova riguarda gli oggetti compilati e le funzioni estratte. La riproduzione con kernel completo è trattata a parte per Linux 6.12.119. [Misure del layout e hash Kbuild](storage-concurrency-data/md-clone-accounting-mainline-layout.tsv)

Con `TREE` impostato al sorgente originale e `PATCH` alla correzione corrispondente, dalla radice Revival:

```sh
tool=docs/evidence/v1.91-rc1/tools/check_md_clone_accounting.py
python3 "$tool" "$TREE" out/md-acct-original
python3 "$tool" "$TREE" out/md-acct-corrected --patch "$PATCH"
```

Le directory di output devono essere nuove. `CROSS_COMPILE` e `QEMU_ARM` permettono di indicare il prefisso del compilatore e l’emulatore. Gli output contengono il C generato, il binario, la matrice CSV e il riepilogo. La correzione viene applicata a copie temporanee dei due file MD. Quando una futura base include già la correzione, usa `--expect-leaks 0` direttamente sul sorgente da qualificare.

- [Diff autonomo per 6.12.119](../../../buildroot/board/ts419/patches/linux/0008-md-fix-zero-tick-accounting.patch)
- [Diff di verifica per 6.18.68](storage-concurrency-data/linux-6.18.68-md-clone-accounting.patch)
- [Bozza di diff per mainline 015013480955](storage-concurrency-data/linux-mainline-0150134-md-clone-accounting.patch)

La bozza Linux RAID include `Fixes: c687297b8845`, il riferimento alla discussione precedente, il riproduttore e la qualifica sulle due architetture. Ha superato `git apply --check` e `checkpatch.pl --no-signoff`. Le misure disponibili lasciano aperta la causa dei timeout SMB. La proposta riguarda esclusivamente la contabilità MD.
