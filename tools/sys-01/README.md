# SYS-01 · Confronto dei servizi r5 a riposo

Questo ramo contiene due proposte sperimentali indipendenti. La [scheda di prova](../../wiki/docs/testing/sys-01.md) distingue carico per controllo, lavoro per intervallo e verifiche ancora da fare sul NAS. Non serve un NAS per queste prove.

## Verificare il risultato pubblico

Da questa directory, con Python 3.11 o successivo, eseguire

```sh
V=../../wiki/docs/testing/evidence/sys-01/v1
(cd "$V" && sha256sum -c SHA256SUMS.txt)
python3 -B report.py "$V/traces.json" | cmp - "$V/results.json"
python3 -B -m unittest test_report
```

Per ciascuna condizione in `trial.CASES` si controllano la coppia dei sorgenti, gli estremi dei cinque intervalli, il conteggio dei task, i cicli completi e gli esiti dei lock. Un errore di contratto ferma il replay. I dati dei singoli servizi conservano le unità nell'ordine di `fields`. I tempi CPU del guest non entrano nella calibrazione.

## Ricostruire la misura privata

Usare un checkout separato di [QK-01 alla revisione della prova](https://github.com/LoreXaI/Revival-OS/tree/af6f16ab7a9726b6d21cc5226b0b610657f8ec68/tools/kirkwood-sim/qk01/eth06/observer/idle). Seguire le istruzioni della pagina collegata fino a build-meter.sh compreso. Servono gli input archiviati, una p1 in file regolare, le variabili LAB, P1, CC, K, QK_IDLE_CIDR e Q che punta alla directory qk01. Impostare WORK sul percorso assoluto di una directory nuova. Eseguire senza privilegi.

```sh
set -eu
umask 077
python3 -B trial.py "$WORK"
PYTHONPATH="$Q" python3 -B analyze.py "$WORK" >"$WORK/traces.json"
python3 -B report.py "$WORK/traces.json" >"$WORK/results.json"
```

Il programma crea una base QK con chiave TLS effimera e tre copie che ricevono rispettivamente web, termica o entrambe. Il controllo della p1, le letture di ritorno dei due file e la verifica ext4 precedono gli avvii. Ogni avvio usa solo hardware virtuale, dischi sintetici nuovi e una rete senza uscita. Il lanciatore impiega fino a quattro guest. Conservare tracce e console in privato anche in caso di interruzione, ritirare le copie delle immagini e le chiavi dopo la verifica. Gli avvii sono distinti e possono cambiare fase.

Il ciclo web è delimitato dalle uscite di due sleep consecutivi interni all'intervallo. I campi di patterns sono creazioni, exec di awk, sha256sum e stat, e frequenza della combinazione. Controllare anche una chiamata a network-native e a revival-web-tls completata per giro. Nel ciclo termico si usa il riconoscimento del checkpoint di QK-01 con il numero di cat previsto per quel sorgente. Ogni sottoalbero storage o discovery contiene tempo di nascita rispetto al primo marcatore, confini, conteggi, stati di uscita Linux di flock e storage-protection. Il valore 256 corrisponde a uscita 1. Un ciclo al bordo non vale come intero.

## Regressioni su file sintetici

Dalla radice del ramo, con TMPDIR privata, BusyBox e strace disponibili, eseguire

```sh
set -eu
tmp=$(mktemp -d)
base=cf205050549800bd6593fad9b82eab1fc34fc8c7
web=buildroot/package/revival-lan-observer
fan=buildroot/thermal-autonomy
git show "$base:$web/web-access-policy.sh" >"$tmp/web.sh"
git show "$base:$fan/stable/fan-sensors.sh" >"$tmp/fan.sh"
python3 -B "$web/test-web-cycle.py" --reference "$tmp/web.sh" --trace
python3 -B "$web/test-web-cycle.py" --reference "$tmp/web.sh" --trace --busybox "$(command -v busybox)"
python3 -B "$fan/test-fan-sensors.py" --reference "$tmp/fan.sh"
python3 -B "$fan/test-fan-sensors.py" --shell busybox sh
(cd "$fan" && python3 -B test-adaptive-fan.py)
```

Per BusyBox ARM della p1 usare il lanciatore ARM in modalità utente e la radice estratta con `test-fan-sensors.py --shell "$EMU" -cpu arm926 -L "$P" "$P/bin/busybox" sh`. La prova termica usa valori sysfs testuali a riga singola. Il formato anomalo viene respinto. Il validatore IPv4 generale conserva la tolleranza preesistente sui separatori. Il suo irrigidimento richiede un controllo distinto dei chiamanti.
