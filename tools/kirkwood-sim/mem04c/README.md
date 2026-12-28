# MEM-04C · Ripetere le verifiche

Dalla radice del ramo `experimental/kirkwood-sim` vedere il [dossier](../../../wiki/docs/testing/mem04c.md) e le edizioni [v1](../../../wiki/docs/testing/evidence/mem04c/v1/manifest.json) e [RAM1](../../../wiki/docs/testing/evidence/mem04c/ram1/manifest.json). Profilo PHY-01 96 separato dal guest VersatilePB e dalle ipotesi EDMA. Metodo di main `6e61704`. La prova in RAM curata da B ha consumato l'unico lancio autorizzato. Tutti i comandi seguenti operano offline.

## Replay pubblico

Python 3.11 o successivo, checkout completo. Il controllo standard usa le impronte del codice, gli estratti dei due lotti ARM, i contatori fisici, lo storico e i profili PHY-01. Verifica le tracce di pagina già ridotte. Per rigenerarle occorrono gli strumenti indicati sotto.

```sh
cd tools/kirkwood-sim
set -eu
E=../../wiki/docs/testing/evidence/mem04c
python3 -B -m mem04c
python3 -B -m unittest discover -s mem04c -t .
(cd "$E/ram1" && sha256sum -c SHA256SUMS.txt)
python3 -B -m mem04c.feroceon.report "$E/ram1/ram.txt" | cmp - "$E/ram1/report.json"
python3 -B -m mem04c.feroceon.budget | cmp - "$E/ram1/budget.json"
```

Le righe RAM1 sono interamente incluse. `report.py` controlla ordine, dimensioni, dose e fault. La ricevuta del custode verifica lo stato del banco e il codice di uscita separatamente. `budget.py` usa soltanto il costo globale di PHY-01, senza calibrazione sulla CPU del microbenchmark.

## Come rigenerare il confronto senza un dispositivo MD?

Serve l'albero `TREE` di Linux 6.12.119 con i due file fissati in `page.py`, GCC host con ASan e UBSan, Bootlin GCC 13.3.0 (`CC` assoluto terminante in `arm-linux-gcc` e relativo objdump senza risolvere il collegamento al wrapper), nm, `QEMU` percorso di qemu-arm 10.2.1, `NEW` directory privata nuova. L'ultimo argomento è facoltativo e vincola entrambi i corpi macchina all'immagine 96 disponibile localmente. Il controllo dei digest dei corpi resta anche senza immagine.

```sh
nice -n 15 python3 -B -m mem04c.page "$TREE" "$CC" "$QEMU" "$NEW/page" "$VMLINUX96" | cmp - "$E/v1/page.json"
nice -n 15 python3 -B -m mem04c.feroceon.build "$TREE" "$CC" "$QEMU" "$NEW/dry"
python3 -B -m mem04c.feroceon.report "$NEW/dry/dry.txt" > "$NEW/dry-report.json"
```

Il primo comando estrae `process_checks` e `__bitmap_equal` dagli ingressi verificati, compila `page.c` e usa il tracciatore di `phy01.sata_cost`. La fixture di `decision.h` registra intenzioni di copia e stato dei riferimenti. Nessun dispositivo. Il secondo esegue soltanto la prova a vuoto QEMU. Il suo tempo non riproduce il Feroceon. La compilazione di riferimento produce il binario descritto in [FREEZE](feroceon/FREEZE.md). Ispezionare `asm.txt` se cambiano toolchain o configurazione.

## Come verificare gli archivi privati o ripetere il guest?

`LAB_RESULTS` identifica il deposito dei grezzi. `LAB_OUT` identifica la radice degli ingressi fissati in `qk01/inputs.json` e `sim07/guest/arm926.py`. Servono i programmi del laboratorio QK-01, e2fsprogs, patch, GCC e le immagini con digest corrispondenti.

```sh
nice -n 15 python3 -B -m mem04 --archive "$LAB_RESULTS"
nice -n 15 python3 -B -m mem04c --archive "$LAB_RESULTS/mem-04c" --phy "$LAB_RESULTS/phy-01-r2"
```

`arm1` e `arm3` contengono i tre avvii ciascuno, `arm2` il controllo, `bench1` e `bench2` il confronto autonomo. La riduzione integrale serve per gli archivi originali. Una nuova esecuzione ha altri tempi e impronte. Non sovrascrivere o aggiornare i sigilli. Per nuove misure solo nel laboratorio virtuale, con destinazioni assenti e carico host compatibile, a partire dai piani [iniziale](PLAN.md), [controllo](CONTROL.md), [distanze](COMPARE.md), [sospensioni](SWITCH.md) e [pagine](PAGE.md).

```sh
nice -n 15 python3 -B -m mem04c.acquire "$LAB_OUT" "$NEW/arm1"
nice -n 15 python3 -B -m mem04c.control "$LAB_OUT" "$NEW/control"
nice -n 15 python3 -B -m mem04c.control "$LAB_OUT" "$NEW/shift" --shift
nice -n 15 python3 -B -m mem04c.bench "$LAB_OUT" "$NEW/bench1"
nice -n 15 python3 -B -m mem04c.bench "$LAB_OUT" "$NEW/bench2" --switch
```

`control/arm2` e `shift/arm3` sono i due risultati dei controlli. Usare `arm.archive(path, numero)` poi `arm.report` per gli avvii 1 e 3. Per il controllo 2 usare `arm.comparison` o il calcolo di `contrast.report` sulle tre serie. `bench.archive` legge le due cartelle bench. Il generatore usa volumi ext4 sintetici nuovi e rifiuta output già esistenti. Dopo le prove chiude QEMU, verifica filesystem e file. Nessuna azione sulla candidata.

## Quali regressioni controllare?

Dalla stessa directory eseguire `python3 -B -m unittest discover` e `python3 -B runner.py validate examples/sample`. Per le riduzioni usare `python3 -B -m` seguito da `sim07 --verify --jobs 2`, `sim07b --verify`, `sim07c --verify`, `mem04 --verify`, `mem04b --verify`, `tcp_replay verify`, `sim08` e `sim08.release`. Per QK-01 usare `python3 -B qk01/audit/contention.py ../../wiki/docs/testing/evidence/qk01/core-v1`. Per i controlli C SATA e quelli sui servizi seguire le procedure in [SATA](../../../wiki/docs/testing/mem04c-sata.md) e [servizi](../../../wiki/docs/testing/mem04c-servizi.md).

Il replay di `transfer96` conserva la dipendenza originale da `phy01/smb.py` antecedente a `7752944`. L'esecuzione sul codice posteriore rifiuta correttamente l'impronta. Usare una directory vuota esterna a Git, senza aggiornare la firma.

```sh
mkdir "$NEW/transfer"
git -C ../.. archive 6c2b431d47ee5f49280006f72b2a7eb4499a181f | tar -xf - -C "$NEW/transfer"
(cd "$NEW/transfer/tools/kirkwood-sim" && python3 -B -m transfer96 --archive "$LAB_RESULTS")
```
