# SYS-01 · Riproduzione dei confronti

Usare soltanto la root sintetica e il modulo del procedimento QK-01 idle nel ramo del simulatore, revisione 85420d2. L’esperimento richiede immagini private, Python, BusyBox, debugfs e gli strumenti di quella prova. Non installare le fixture. Impostare Q, K, LAB, CC, P1 e QK_IDLE_CIDR secondo la ricetta QK-01. In una directory sacrificabile nuova, indicare con SX questo percorso, con B la directory buildroot/full-system della revisione e08fad1 e con EV il valutatore ARM dinamico esatto della p1 del turno. Usare i percorsi assoluti. I sei avvii di 300 s si eseguono ciascuno in una destinazione nuova.

```sh
set -eu
export PYTHONPATH="$SX:$Q"
J="$Q/eth06/observer/idle"
python3 -B - <<'PY'
from integrated import *
p=Path.cwd()
trial.prepare(p/'base', Path(os.environ["Q"])/"eth06/observer/idle")
compose(p/'input-reference',p/'base/ref','standby',Path(os.environ["B"]),Path(os.environ["EV"]))
PY
python3 -B "$SX/stock_sample.py" input-stock base/ref standby
for k in stock ref; do
    src=input-stock
    if test "$k" = ref; then src=input-reference; fi
    python3 -B "$SX/baseline_load.py" "$src" "input-work-$k" base/ref
done
cmp input-work-stock.worker input-work-ref.worker
for k in v2-15 v2-35 b0 b15 b35; do
    n=${k#v2-}
    python3 -B "$SX/standby_guest.py" input-reference "input-$k" "${n#b}"
done
for k in reference stock work-stock work-ref v2-15 v2-35 b0 b15 b35; do
    bash "$J/launch.sh" "$PWD/input-$k" "$PWD/$k" 2047 300 36000 3
done
python3 -B "$SX/standby_report.py" reference v2-15 v2-35 b0 b15 b35
python3 -B "$SX/baseline_trace.py" "$PWD"
for pair in probe5:both probe6:check probe7:deadline; do
    k=${pair%:*}
    python3 -B "$SX/standby_guest.py" input-reference "input-$k" 35 "${pair#*:}"
    bash "$J/launch.sh" "$PWD/input-$k" "$PWD/$k" 3 60 36000 3
done
grep REFRESH_VERIFIED probe7/events
```

Le nuove esecuzioni possono avere durate e impronte diverse. I controlli delle impronte servono a riprodurre il lotto conservato. Per la riproduzione pubblica, D indica la directory degli allegati standby-v1.

```sh
python3 -B "$SX/standby_tests.py"
python3 -B "$SX/standby_verify.py" --public "$D" | cmp - "$D/transition.json"
```
