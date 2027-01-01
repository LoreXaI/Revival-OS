# G13 su un nuovo albero privato

Adattatore offline per la regressione di Health su p1 ARM, tre avvii del
guest ARM926 Virtio-SCSI e nove osservazioni. La zImage di questo replay
include RR e la sonda sul selettore. È distinta da quella destinata alla NOR.
Restano validi i vincoli di G13 in `tools/raid1-bbl-01/g13.py` sulla
candidata. Il replay usa il QEMU locale senza rete e membri sintetici
in tmpfs. Non esercita il MAC, l'aggiornamento della NOR o il ritorno dei
servizi. Nessun dispositivo del banco è necessario.

Dalla directory `tools/kirkwood-sim/diagv3` del simulatore, con PC
rilasciato per il laboratorio e archivio locale della candidata disponibile,
impostare `R` alla radice principale e `candidate` al file ext4 di 128 MiB
con `p1.json` adiacente e impronta `p1` della composizione da verificare.
Occorrono Bootlin, pexpect e debugfs. Usare una subshell a priorità nice
19. Accertare che /tmp sia tmpfs eseguibile con spazio e inode per Linux.
Se esiste già una build trace integra, passare direttamente al secondo blocco.

```bash
set -eo pipefail
. "$R/out/lab-results/hr-softirq-01/a/env"
TMPDIR=$(mktemp -d /tmp/g13.XXXXXXXX)
export TMPDIR
trace=$TMPDIR/trace
bash final/g13/source.sh "$R" "$TMPDIR/base"
python3 -B virtio/build.py "$TMPDIR/base" "$trace" trace
cmp "$trace/build.json" "$L/diag-v3/c/rr-final/trace.json"
```

La ricetta da tarball riusa il prefisso verificato di build.sh fino a
.config e applica il delta diagnostico alla sorgente. In alternativa alla
riga source.sh si può usare `mkdir "$TMPDIR/base"` seguito da
`python3 -B build.py "$L/hr-softirq-01/a" "$TMPDIR/base" guest --jobs 2`
con target/src, guest/obj e kit2 già presenti. Un digest differente ferma
l'ammissione in entrambi i percorsi. Conservare base e trace insieme perché
l'overlay del sorgente usa collegamenti verso la base.

```bash
set -eo pipefail
D=$(mktemp -d /dev/shm/g13.XXXXXXXX)
export TMPDIR=$D
J=$D/stage
bash final/g13/stage.sh "$R" "$trace" "$J"
python3 -B "$R/tools/raid1-bbl-01/g13.py" "$J/lab" "$J/previous" "$candidate" "$D/run" > "$D/result.json"
python3 -B "$R/tools/raid1-bbl-01/g13.py" "$D/run" | cmp - "$D/result.json"
```

stage.sh ripristina le fixture OPT dal commit 11f62d77 e copia il kernel
nativo c6462750 nella posizione privata richiesta da b.inputs. Il replay
verifica prima il riferimento poi seleziona il kernel trace 0617104b e la
p1 fornita. Gli input storici sono solo letti. `$D/run/STOP` impedisce il
boot successivo. Preservare privatamente anche host.log, console, trace e
impronte dei dischi nel percorso run. Non interpretare un replay interrotto
come prova superata.
