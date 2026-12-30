# RAID1-READ-01 · Come riprodurre le decisioni?

Laboratorio 1.91 LDMIA-U, Linux 6.12.119. [Ipotesi iniziali](FORECAST.md),
[percorso e precedenti](PATH.md), [inventario fisico](evidence/README.md),
[scheda A/B](evidence/protocol.md), [criteri del selettore](md/README.md),
[alternative meccaniche](mech/README.md). Il solo confronto nativo è candidato
a una futura misura autorizzata. Nessun comando di questo kit opera sul NAS.

## Replay pubblico

Dalla radice del worktree, Python 3.11+, Git con oggetti storici per l'inventario.

```sh
export E="$PWD/wiki/docs/testing/evidence/raid1-read-01/v1"
cd tools/kirkwood-sim
python3 -B -m raid1read.reduce "$E"
python3 -B -m raid1read.mech --verify "$E/mechanics.json"
python3 -B -m unittest raid1read.test_read raid1read.mech.test_model
(cd raid1read/evidence && python3 -B reduce.py | cmp - "$E/physical.json")
(cd raid1read/md && sha256sum -c SHA256SUMS)
```

Gli estratti riportano righe numeriche, controllo di chiusura e impronte del
kit. I manifesti integrali e i log originali richiedono l'archivio privato.
I tempi variano con l'host. Non usarli per tarare il silicio.

## Rigenerazione nel laboratorio offline

Da questa directory. R è la radice con out, G la directory
`tools/raid1-opt-02/guest` al commit 11f62d77d875f4bd9d5f309120771cd2bef9480f
con il relativo albero RAID1-OPT-01. Esportare entrambe. Servono gli
ingressi congelati dei due laboratori, toolchain di cross-build, pexpect,
QEMU system ARM, immagini e moduli del guest, sorgenti e oggetti originali
ETH-06 96. Verificare in particolare che il launcher sia quello fissato
in prepare e compat. Usare un deposito nuovo con permessi 0700, senza
interfacce esterne. Gli script guest dipendono da dischi sintetici.

```bash
set -eu
umask 077
lab=$R/out
X=$(mktemp -d)
tmp=$X
source <(sed -n '/^export TMPDIR/,/^export KBUILD_BUILD_USER/p' "$G/build.sh")
bash guest/build.sh "$X/build"
bash guest/h3.sh "$X/h3"
mkdir "$X/boots"
for v in pick src; do cp -a "$X/build/$v" "$X/$v"; done
cp -a "$X/build/clean" "$X/plain"
for job in base:native:src reverse:trace:src region:region:pick control:control:pick local:local:pick; do
    IFS=: read -r n v d <<< "$job"
    python3 -B guest/prepare.py "$X/boots/$n" "$v" "$X/$d"
done
python3 -B guest/train.py "$X/boots/train" "$X/pick"
python3 -B guest/train.py "$X/boots/order" "$X/pick" order
for n in base reverse region control local train order; do
    img=d16
    if test "$n" = base; then img=native; fi
    (cd "$X/boots/$n"; python3 -B guest.py "run:$img:up:rabig")
done
mkdir "$X/out"
python3 -B reduce.py "$X/out" --extract "$X"
python3 -B guest/compat.py "$X/pick" "$X/compat" functional writer compat
python3 -B guest/compat.py "$X/plain" "$X/unwatched" fault0 fault1
RR_REFERENCE=1 python3 -B guest/compat.py "$X/plain" "$X/ref" fault0
python3 -B guest/compat.py "$X/pick" "$X/confirm" fault0
```

Per il lotto storico soltanto, `python3 -B guest/regression.py "$ARCHIVE"`
controlla anche la prova esclusa compat/fault0-00, l'assenza del sigillo
finale e il confronto con confirm/fault0-00. Richiede un archivio con
i riferimenti RAID1-OPT adiacenti. Non riprodurre artificialmente un timeout.

## Come leggere i risultati?

NFS usa md0:membri:regione in KiB. La serie base usa il kernel originale.
Reverse ha sonde e parametro a zero, region e control anche il contatore
delle scelte. Ogni dose fredda stream ha 33 intervalli di 8 MiB e legge
1 MiB per volta con confronto del contenuto nel tempo. I due peer usano
file distinti di 8 MiB, passi di 1 MiB e 64 KiB. Gli intervalli si
sovrappongono, i loro contatori globali non si sommano. La verifica della
coppia include una lettura corta vicino a EOF. Il pattern NFS si ripete
ogni 8 MiB. I controlli locali usano valori distinti per posizione.

Local, train e order usano modo:md0:regione:passo:MiB, prime tre
dimensioni in KiB. Il caso old cambia md0 dopo open. Il caso stop aggiunge
quattro pread da 4096 B dopo il tratto sequenziale. Short termina a 16 MiB.
Will, train, eight e zip hanno anticipo richiesto entro 8 MiB, reintegro
ogni 1, 4, 8 e 8 MiB. Zip alterna 0,4,1,5,2,6,3,7 entro il gruppo.
Le finestre reali dipendono da Linux. Le prove locali includono generazione
del riferimento e confronto per ogni tratto, con possibili altre attività
sull'host. La sonda conta le chiamate a page_cache_ra_unbounded per i file
regolari MD, le pagine richieste, l'argomento lookahead anche prima del
ritaglio, quelle trovate, massimi di finestra e BDI. Il contatore raw copre
file speciali SCSI disk0. Gli intervalli MD vanno da prima della submit al
callback per letture inclusi metadati. I due DISK sono slot logici, non nomi
di dischi. La simultaneità usa l'unione degli intervalli attivi come
denominatore. La misura in UP include il costo della strumentazione.
