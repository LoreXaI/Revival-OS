# Lettore sperimentale per la protezione storage di SYS-01

Il profilo segue esclusivamente la revisione funzionale `5585262`. Conserva i sorgenti storici e genera una copia separata per il laboratorio. Il contratto comprende lo script di protezione e la presenza di lavoro in attesa. Sostituire soltanto l'impronta dello script permetterebbe di leggere una decisione precedente con una richiesta ancora pendente.

Prima e dopo il campione il lettore esige l'assenza di `pending` e `overflow`. Mantiene aperto il file della decisione e verifica dispositivo e inode alla fine, perché il produttore pubblica per sostituzione. Anche una normale pubblicazione coincidente può interrompere la misura. Una transizione interamente compresa fra le due letture senza differenza osservabile ai bordi resta fuori copertura. Il lettore non prende i lock del produttore.

## Riproduzione locale

Dalla directory `observer`, indicare in `POLICY` il file `buildroot/full-system/storage-protection/storage-protection.sh` della revisione funzionale. Serve un compilatore C con header e libreria Nettle. La prova di ordine delle pubblicazioni usa un corpo sintetico deterministico. Le altre prove esercitano il lettore completo con sorgenti di dati sintetiche.

```sh
set -eu
scratch=$(mktemp -d)
cc -std=c11 -O2 -Wall -Wextra -Werror functional/check-transition.c -o "$scratch/check"
(cd "$scratch" && ./check)
python3 -B functional/prepare.py "$POLICY" "$scratch/profile"
cd "$scratch/profile"
sh protocol/build.sh fixture "$PWD/reader"
python3 -B health/test_reader.py "$PWD/reader"
```

Per l'eseguibile ARM usare la toolchain H3 con CC, CPPFLAGS, LDFLAGS e NETTLE_LIB del sysroot, poi anteporre `qemu-arm -cpu arm926 -L "$P1"` al percorso del lettore passato al test. Il [protocollo a due canali](../protocol/README.md) richiede anche gli ingressi di replay originali per il controllo congiunto. Le prove non installano componenti sulla macchina di destinazione.

Restano da verificare la parità del controllo shell sulla stessa base, il trasporto effettivo, le scadenze e la raccolta dei processi remoti. Lo stato energetico ammesso per il GET richiede entrambi i dischi in rotazione e dati recenti. Le simulazioni in standby non cambiano queste condizioni.

## Shell comparison on the functional image

Run `python3 -B test_adapter.py -v` here on Linux. For each of the two channels
use `body = adapter.adapt(legacy, channel, profile)` on the previously verified
loop and `command, payload = adapter.bootstrap(adapter.HEADER, body)`.
The names are health and irq. Select stock or functional only after independent
verification of the running image and protection script. Never fall back to
stock on a mismatch. The functional script digest starts with 9360b1a6.
The guarded read holds the gate descriptor and checks identity and absence
of pending work at the edges. This assumes trusted runtime directories and
atomic replacement. A transition entirely between observations is invisible.

Send exact payload bytes with bounded nonblocking writes, under the original
startup deadline. A single write can be short. Do not append another newline.
The shell checks size and digest before exec. The first valid numbered request
unlocks the single anchor. These tests cover local pipes, including a deliberate
pause after exec. The module provides no transport, authorization or process
cleanup on a remote system. The shell still requires separate ownership and
reaping of children on timeout.
