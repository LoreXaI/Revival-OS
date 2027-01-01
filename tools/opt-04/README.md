# OPT-04 · Replay offline per H3

Usare il worktree sperimentale basato su 0e5b5064. Il kit è riservato
al laboratorio. Non installare il materiale sotto kit sul NAS, contiene
solo fixture. Nessun dispositivo del PC è passato al guest.

## Riproduzione

Dalla radice del worktree, in una shell a priorità 19. Il laboratorio
preesistente fornisce toolchain, kernel, DTB e QEMU con i digest del
lancio ARM926 BBL-01. La nuova p1 è controllata separatamente e incorporata
su una copia in un disco sintetico a due partizioni, senza montaggi host.
Usare due destinazioni nuove. Il lanciatore originario controlla i pin
dei prerequisiti e i test negativi del modulo guest.

```sh
R=$(git rev-parse --path-format=absolute --git-common-dir)/..
. "$R/out/r4-smb-copies/env.sh"
img=$R/out/lab-results/raid1-bbl-02/a/v2/candidate.ext4
here=$PWD/tools/opt-04
dir=$(mktemp -d)
export CC ROOTFS HEADERS QEMU
sh "$here/build.sh" "$dir/build" "$img"
python3 -B "$here/guest.py" "$R/out" "$dir/build/kit" "$dir/run"
python3 -B "$here/reduce.py" "$dir/run" "$dir/build"
ARM_CC="$CC" sh "$here/passive/test.sh"
python3 -B "$here/startup/parity.py" "$CC" "$img" "$QEMU"
python3 -B "$here/startup/check.py" "$img" "$QEMU" --records "$dir/traces"
python3 -B "$here/startup/test_check.py"
python3 -B "$here/identity/compare.py" --runs 8 --headers "$HEADERS" --arm "$CC" "$QEMU" "$img"
python3 -B "$here/sensors/check.py" "$img" "$QEMU"
cd buildroot/full-system
python3 -B storage-health-native/test-thermal.py
python3 -B storage-health-native/test-bbl.py
python3 -B test-storage-health.py
```

Per le baie usare `storage-layout/test-identify.py` con gli header di
Jansson, blkid e libfdisk e libjansson.so.4. Per il valutatore seguire la
[ricetta BBL-01](../raid1-bbl-01/README.md) con i binari e le librerie
della p1 bfbc1f3f. In thermal-autonomy eseguire test-fan-sensors.py e
test-fan-standby.py con `--shell busybox sh`, poi test-adaptive-fan.py.
Il ramo dei sensori resta indipendente dal kit RAM.

## Cosa viene provato

Il controllo di policy usa gli stessi FD 8 e 9 e la shell della p1, con
una p2 sintetica. I dati di tempo si riferiscono alla chiamata con
figli attesi, la creazione ai delta di processes globali e RSS al massimo
del processo chiamante. Il guest usa init=/bin/sh, senza servizi in
esercizio. La regressione dei consumatori si svolge separatamente.

[Avvio di smartctl](startup/README.md) misura il tratto prima del bersaglio.
parity.py usa lo stesso ELF armel in una radice isolata, senza /dev e rete.
reply.c risponde unicamente alla CDB attesa sul file regolare e non inoltra
nessuna ioctl. Nel guest bench.c confronta timeout più smartctl della p1
con il worker su risposte simulate. Entrambi includono il costo dei mock,
differente tra i due lati. La latenza del 7042 resta sconosciuta.
Non usare queste librerie fuori dalle fixture. Vedere anche
[worker](passive/README.md), [identità](identity/README.md),
[sensori](sensors/README.md) e [consegna](HANDOFF.md).

## Caso SMART lungo con secondo disco fermo

Il riferimento è H3 ordinaria, senza custode in RAM. Riprodurre il
profilo sintetico con test-thermal.py come sopra. Il test esegue il
percorso compatibile di Health e le funzioni reali fan_cached_pair e
fan_target su due ruoli alternati. Il firmware dei dischi, il PIC e la
ventola fisica sono esclusi. Le risposte 31 °C, SoC 36 °C, curva predefinita
e assenza di I/O rendono evidente la scadenza della temperatura.

```sh
cd tools/opt-04
python3 -B startup/smart.py "$CC" "$img" "$QEMU"
python3 -B -m unittest test_long
m="$R/out/lab-results/diag-v3-final/b/smart-monitor"
python3 -B long_test.py "$m/sample-01" "$m/sample-02" "$m/sample-03"
```

smart.py confronta il binario smartctl della p1, in isolamento come
parity.py, su risposte ATA sintetiche. Confronta CDB, dimensioni e
timeout, codice di ritorno, testo di stato e attributo 194. Il modello
ha un solo attributo e non riproduce le particolarità dei firmware WD.
L'eventuale riuso di questo valore richiede ruolo, generazione, validazione
e scadenza propri. Non aggiornare il timestamp della diagnosi SMART
completa usando il solo attributo. Nessuna modifica del manutentore.

long_test.py usa soltanto gli archivi privati di B già acquisiti. Verifica
le impronte e allinea il ruolo fra contatori e Health prima di calcolare
i costi specifici di Health e l'età degli attributi. Il confronto di B
resta la fonte per la CPU dell'host e per le transizioni di turno.
Separare boot, pubblicazioni ripetute, ruoli e finestre oltre 365 s.
Il parametro smart_cpu_ms_per_attempt resta nullo se non ci sono tentativi.
Le nascite nel periodo sono globali e includono anche la raccolta.
Il controllo dello scheduler e la scansione interna al disco rimangono
fuori dalla contabilità dei tick di Health.

Le [letture ridondanti](refine/README.md) hanno una controprova separata.
