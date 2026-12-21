# SATA-02 e baseline funzionale

I risultati pubblici contengono quattro domini distinti. La configurazione H3 documenta le capacità del kernel. QK-01 esegue un kernel ospite diverso con tracepoint. QEMU in modalità utente misura il costo dei processi sull'host. Il modello a eventi assegna tempi ipotetici a transizioni e notifiche. Non convertire queste durate in CPU del NAS.

## Riproduzione pubblica

Dalla radice del ramo simulatore, con Python 3.10 o successivo, senza connessioni e senza immagini.

~~~sh
set -eu
D="$PWD/wiki/docs/testing/evidence/eth06/sata-v1"
(cd "$D" && sha256sum -c SHA256SUMS.txt)
cd tools/kirkwood-sim/qk01
python3 -B -m unittest eth06.observer.idle.test_storage_cost
python3 -B -m eth06.observer.idle.storage_cost --replay "$D/prices.json" | cmp - "$D/paired.json"
python3 -B eth06/observer/idle/receipts/price_report.py "$D/static.json" "$D/extra.json" | cmp - "$D/result.json"
cd eth06/observer/sata
python3 -B -m unittest discover
python3 -B qk_results.py --replay "$D/qk-inputs.json" | cmp - "$D/qk-results.json"
python3 -B sata.py | cmp - "$D/model.json"
python3 -B latency.py | cmp - "$D/latency.csv"
python3 -B latency.py --witnesses | cmp - "$D/witnesses.json"
python3 -B conservative.py | cmp - "$D/conservative.csv"
python3 -B conservative.py --controls | cmp - "$D/controls.csv"
~~~

Per valutatore e ricevute vedere il [protocollo a processi separati](../idle/receipts/README.md). Il calendario dei servizi riproduce le nascite in intervalli di un secondo con il clock del simulatore Kirkwood. Le durate aggregate delle famiglie provengono dalla traccia ospite. Le variazioni fra due avvii non costituiscono coefficienti o stime isolate della sincronizzazione.

## Ricostruzione privata dei guest

Servono gli artefatti della [verifica H3](H3.md) per riprodurre la sola analisi statica. I sette avvii diagnostici usano invece la root sintetica e le variabili del [protocollo standby](https://github.com/LoreXaI/Revival-OS/blob/ef69a40bd5581dc613bf7f0fd07369c63477fcc5/tools/sys-01/STANDBY.md). Dopo i quattro avvii di riferimento conservare input-reference e lavorare nella stessa directory con destinazioni nuove. Il modulo non va caricato sull'host o sul NAS. Il guest usa un singolo core e dispositivi SCSI virtuali sacrificabili. Il limite di un avviso per membro vale per l'armamento iniziale. Il disarmo avviene in lavoro differito. Non esiste un percorso di riarmo in questo modulo.

~~~bash
set -eu
export PYTHONPATH="$SX:$Q"
SQ="$Q/eth06/observer/sata"
python3 -B -m eth06.observer.idle.storage_cost --extract . >new-prices.json
mkdir mod
cp "$SQ/qk_first.c" mod/
echo 'obj-m := qk_first.o' >mod/Kbuild
make -s -C "$K" M="$PWD/mod" ARCH=arm CROSS_COMPILE="${CC%gcc}" modules
"$CC" -static -O2 -Wall -Werror "$SQ/qk_io.c" -o mod/qk_io
for pair in 00a 00b 10a 10b 20a 20b 21a; do
    n=io$pair
    python3 -B "$SQ/qk_block.py" input-reference "input-$n" mod/qk_first.ko mod/qk_io "${pair:1:1}" "${pair:0:1}"
    bash "$J/launch.sh" "$PWD/input-$n" "$PWD/$n" 3 60 36000 3
done
python3 -B "$SQ/qk_results.py" --extract . >new-inputs.json
~~~

L'estrattore verifica le impronte del lotto chiuso. Ricompilazioni o root differenti richiedono un insieme di ingressi verificato separatamente. Consultare [riscontri e limiti dei sette guest](QK-REVIEW.md), [latenze](LATENCY.md) e [controlli periodici preservati](CONSERVATIVE.md). I conteggi per risorsa e il costo parametrico rimangono separati dalla calibrazione Ethernet.
