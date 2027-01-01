# RAID1-READ-03 · Laboratorio isolato 1.91

Il [dossier](../../wiki/docs/testing/raid1-read-03.md) distingue le due finaliste, i controlli, la diagnostica e i limiti. [Custodia e rientro](HANDOFF.md). Nessun writer fisico in questo ramo sperimentale.

## Replay senza laboratorio

Dalla radice del ramo, con Python 3.11 o successivo.

```bash
d=tools/raid1-read-03
e=wiki/docs/testing/evidence/raid1-read-03/v1
(cd "$e" && sha256sum -c SHA256SUMS.txt)
python3 -B "$d/test_rca117.py"
python3 -B "$d/rca117.py" "$e/bridge3.csv.gz" | cmp - "$e/rca117.json"
python3 -B "$d/checks.py"
```

Per l'estrazione originaria usare l'opzione `--export` di rca117.py in una directory nuova con bridge3 e timeline.py del laboratorio. I codici da 1 a 6 sono ingresso e uscita di nfsd_read, visita, rifiuto, ammissione e concessione. Pagine da 4 KiB, worker rinumerati. Il replay del simulatore vive sul ramo experimental/kirkwood-sim nel modulo raid1read03.

## Build privata

Usare il registro locale del laboratorio. R è la radice principale con out, W il checkout del presente ramo, F una directory privata nuova con spazio per Linux, L la radice dei risultati privati. Il pacchetto richiede le basi H3 del consolidamento 96, il catalogo dei moduli e SMART-FINAL-01 combined-8. Il guest richiede inoltre i checkout di kirkwood-sim e raid1-opt-02, la fixture OPT-02 e il QEMU locale. Gli script guest riusano il banco sintetico di OPT-01. I frammenti shell run, keeper, stress e http sono destinati **solo** al guest sacrificabile isolato. Non eseguirli sulla macchina ospite o sul NAS.

```bash
set -euo pipefail
export R W F L
umask 077
D="$W/tools/raid1-read-03"
mkdir "$F/kernel"
nice -n 19 bash "$D/build.sh" "$F/kernel/target" target base
nice -n 19 bash "$D/build.sh" "$F/kernel/target" target rebuild
nice -n 19 bash "$D/build.sh" "$F/kernel/replica" replica
nice -n 19 python3 -B "$D/series.py" "$F/kernel/target" "$F/series"
nice -n 19 bash "$D/build.sh" "$F/guest" guest
for suite in long reverse refs short cut blocks one edge dual stress tight severe keeper http webback cache less; do
  nice -n 19 python3 -B "$D/guest.py" "$F/guest" "$F/${suite}1" "$suite"
done
nice -n 19 python3 -B "$D/reduce.py" "$F"/{long,reverse,refs,short,cut,blocks,one,edge,dual,stress,tight,severe,keeper,http,webback}1 > "$F/replay.json"
nice -n 19 python3 -B "$D/reduce.py" "$F"/{cache,less}1 > "$F/cache-public.json"
```

La sequenza propone sorgenti separati se lo spazio lo consente. Nella serie depositata i due alberi oggetto Kirkwood sono distinti e condividono la stessa sorgente. Per la replica a spazio ridotto creare replica/obj vuota, collegare replica/src a target/src solo dopo aver congelato il sorgente, copiare original.c e obj/.config, poi usare `replica rebuild`. Non rilanciare in parallelo su sorgenti in mutazione. Il guest originale ha omesso documentazione e sorgenti inutilizzati per quota, reintegrando Documentation/Kconfig. La ricetta normale estrae l'archivio completo. Verificare sempre .config, note, zImage e moduli.

La prima patch lascia GROW512 e il controllo GROW1024. La seconda aggiunge ADAPTIVE. series.py usa gli argomenti della compilazione Kbuild locale fidata e controlla che l'oggetto finale ottenuto riapplicando le due patch coincida byte per byte. Il manifesto pubblico include i digest degli oggetti intermedi. La prova su console richiede l'immagine combinata. Il pilota long2 rimane soltanto nell'archivio storico. Le posizioni degli interrupt e i tempi possono differire al replay. Il controllo dei campioni congelati usa checks.py, quello di nuove console usa reduce.py. Per riprodurre le due confezioni seguire HANDOFF.md e usare build_report.py con gli argomenti directory contenente kit e repeat, directory keeper e directory series.
