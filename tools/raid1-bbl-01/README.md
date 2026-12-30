# RAID1-BBL-01 · Replicare il controllo

La [scheda](../../wiki/docs/testing/raid1-bbl-01.md) descrive segnalazioni e limiti. I dati sintetici esercitano esclusivamente coppie MD private. Non usare dispositivi reali. Con Python 3.11 o successivo, dalla radice del ramo:

```sh
E=wiki/docs/testing/evidence/raid1-bbl-01/v1
(cd "$E" && sha256sum -c SHA256SUMS.txt)
python3 -B tools/raid1-bbl-01/review.py "$E"
(
 cd buildroot/full-system
 python3 -B storage-health-native/test-bbl.py
 python3 -B test-storage-health.py
 python3 -B storage-health-native/test-thermal.py
 python3 -B storage-layout/test-raid-bbl.py
 python3 -B storage-events/test-storage-events.py
)
python3 -B ui/phase4/test-storage-bbl.py
```

Per gli strumenti host servono BusyBox, GCC con UBSan, Jansson (eventualmente `CPPFLAGS` e `LDFLAGS`), OpenSSL e le dipendenze dei test Firefox di phase4. Il confronto pubblico controlla le relazioni e le impronte delle evidenze. I log integrali dei guest, le immagini e le toolchain restano nel laboratorio privato.

## Costo aggiuntivo

Eseguire in una nuova directory privata su tmpfs. Bench scrive solo il file sintetico di ingresso e misura il tempo CPU del processo fra due letture del clock. Nessuna inferenza sul costo in cicli del controller reale.

```sh
src=$PWD/tools/raid1-bbl-01
(
 set -eu
 cd "$(mktemp -d)"
 mkdir -p md/rd0/block md/rd1/block
 echo raid1 >md/level
 echo 2 >md/raid_disks
 for i in 0 1; do
    echo "$i" >md/rd"$i"/slot
    echo in_sync >md/rd"$i"/state
    touch md/rd"$i"/bad_blocks md/rd"$i"/unacknowledged_bad_blocks
 done
 gcc -std=c11 -O2 -Wall -Wextra -Werror "$src/bench.c" -o host
 ./host host
 "$CC" -std=c11 -O2 -Wall -Wextra -Werror "$src/bench.c" -o arm
 "$QEMU" -L "$ROOT_ARM" -cpu arm926 ./arm arm926-user
)
```

## Assemblaggio e prova privata

Preparare `REF` dal commit 127db620 e `NEW` da 22f1a8a4. Servono due directory sorgenti assolute, un'area temporanea nuova `T`, il compilatore ARM `CC`, il suo adattatore con header e librerie della p1 `XCC`, Jansson statico `JA` e util-linux `UT` della build integrata. `LAB` indica la radice out verificata, `L` la sottodirectory lab-results, `V` il deposito immutabile con tools di RAID1-OPT-01/02, fixture e trace/obj usati da [G13](https://github.com/LoreXaI/Revival-OS/tree/258e5d8422b94901dc077da18a8e95a4d0bef497/tools/kirkwood-sim/diagv3/residual). I runner eseguono esclusivamente script fidati dagli archivi originali. Servono e2fsprogs 1.47.2, QEMU e pexpect. Gli ingressi non devono provenire da una condivisione NAS.

```sh
set -eu
export CC XCC JA UT
export TMPDIR="$T"
s=tools/raid1-bbl-01
sh "$s/stage.sh" "$REF" "$T/ref"
sh "$s/stage.sh" "$NEW" "$T/new"
python3 -B "$s/compose.py" "$L/opt-03/a/composition/combined" "$L/eth-06/a/napi96" "$T/ref" "$T/new" "$T/final"
python3 -B "$s/g13.py" "$LAB" "$V" "$T/final/candidate.ext4" "$T/g13" >"$T/result.json"
python3 -B "$s/g13.py" "$T/g13" | cmp - "$T/result.json"
python3 -B "$s/matrix.py" "$LAB" "$V" "$T/final/candidate.ext4" "$T/matrix"
```

Le prove della matrice si possono dividere passando gli indici a partire da zero dopo la destinazione. Ogni indice richiede una directory ancora assente. I 12 profili seguono l'ordine della matrice di concorrenza 1.91, seguiti dalle coppie 1.0 e 1.2 con bitmap interna. La prima p1 della matrice depositata è riproducibile con `NEW` a c57ca277. A ogni nuova esecuzione cambiano i digest delle console. Controllare i verdetti e la geometria. Il runner G13 usa il kernel con sonda della prova di origine. Quello di compatibilità usa l'ABI opt01 con modulo LDMIA-U del guest e mantiene i controlli negativi del caricatore. Le immagini H3 e DIAG non vengono installate né alterate.

Per il valutatore compilare anche `storage-protection.c` su host con Jansson e `-DSYS01_TEST`. Dalla sua cartella eseguire `python3 -B test-generation.py --barrier "$HOST"`, `python3 -B test-storage-protection.py "$QA" -cpu arm926 "$ARM"` e `python3 -B test-generation-sampler.py "$HOST" "$QA" "$ARM"`. QA è un wrapper per qemu-arm con prefisso librerie della p1. ARM è il valutatore della p1. Ripetere le regressioni di boot, rejoin, assemble, autostart, osservazione, scheduler e telemetria al riallineamento dei sorgenti. Non importare i pin di una composizione precedente su una p1 con ulteriori modifiche.
