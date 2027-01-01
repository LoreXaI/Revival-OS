# RAID1-READ-03B · Riproduzione

[Esiti](../../wiki/docs/testing/raid1-read-03.md) · [Consegna ad A e B](HANDOFF-B.md) · [Precedenti](PRECEDENTS.md) · [Costo dei contatori](VM.md).

## Replay pubblico

Python 3.11 o successivo, dalla radice di experimental/raid1-read-03. I test confrontano estratti congelati. I tempi di una nuova esecuzione possono differire.

```bash
e=wiki/docs/testing/evidence/raid1-read-03/native-v1
(cd "$e" && sha256sum -c SHA256SUMS.txt)
python3 -B tools/raid1-read-03/test_rca117.py
python3 -B tools/raid1-read-03/checks.py
python3 -B tools/raid1-read-03b/checks.py
```

## Composizione privata

Usare le [basi 03](../raid1-read-03/README.md) con R radice del laboratorio, W checkout sperimentale, L radice degli archivi, F archivio privato di 03 e B nuova directory privata assoluta. GCFG è il file .config ARM926 del guest 03, impronta verificata da build.sh. Gli alberi source condividono collegamenti ai sorgenti invariati. Ogni variante ha una copia privata dei due file modificati e directory oggetto separate. Gli script guest impiegano esclusivamente macchine sintetiche sacrificabili e rete loopback.

```bash
set -euo pipefail
umask 077
export R W L F B
T="$W/tools/raid1-read-03b"
for i in micro production extra; do
    mkdir "$B/$i"
    nice -n 19 bash "$T/source.sh" "$F/kernel/target" "$B/$i"
    export SOURCE="$B/$i/source"
    case "$i" in
      micro) python3 -B "$T/compact.py" "$B/$i" trial ;;
      production) python3 -B "$T/compact.py" "$B/$i" production ;;
      extra) python3 -B "$T/apply.py" "$B/$i" diag ;;
    esac
    if test "$i" != production; then
        for kind in target replica; do
            nice -n 19 bash "$T/build.sh" "$B/$i/kernel/$kind" "$kind" unused
        done
    fi
    nice -n 19 bash "$T/build.sh" "$B/$i/guest" guest "$GCFG"
done
nice -n 19 python3 -B "$T/series.py" "$B/extra/kernel/target" "$B/finalseries" > "$B/finalsize.json"
cmp "$B/finalseries/trial.o" "$B/micro/kernel/target/obj/mm/readahead.o"
mkdir "$B/micro/tests"
for test in cuts stress8 dual8 qualify auto; do
    variant=micro
    if test "$test" = auto; then variant=production; fi
    nice -n 19 python3 -B "$T/guest.py" "$B/$variant/guest" "$B/micro/tests/$test" "$test"
done
nice -n 19 python3 -B "$T/reduce.py" "$B"/micro/tests/{auto,cuts,dual8,stress8,qualify} > "$B/replay.json"
```

Per le due confezioni e la verifica seguire HANDOFF-B.md, impostando C alla directory micro/kernel appena costruita.

Ogni patch decompressa si applica **da sola** alla base H3 con original.c e original.h. trial è la diagnostica C, compact la variante automatica priva del controllore. diag è la diagnostica più ampia, native, bounded e near sono le alternative automatiche. series.py riusa il comando Kbuild di un laboratorio fidato e confronta gli oggetti. La prova automatica impiega il guest dedicato. Il pacchetto da proporre per il banco resta diagnostico.

Per rigenerare gli estratti dall'archivio completo usare `python3 -B tools/raid1-read-03b/export.py "$B" "$NUOVO"`. Il comando richiede anche i lotti intermedi conservati, incluse due prove negative. Le chiavi pilot, near0, wide e compact0 corrispondono rispettivamente ai sorgenti 55d9c7b1, d48156cb, d75d8de9 e 30b3bbc8. Il gruppo compact usa la revisione finale. Le console contengono le prove di contenuto, i valori prima e dopo, le condizioni di boot e la chiusura. I casi auto usano mincore senza controllo. Per il confronto ml usare il replay del [simulatore](https://github.com/LoreXaI/Revival-OS/blob/9631e2c27a49d1c1ab11ed4c15f1ef25c1a11441/wiki/docs/testing/raid1-read-03b.md).
