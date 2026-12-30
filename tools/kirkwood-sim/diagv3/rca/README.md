# Come distinguere l'errore MD dall'anomalia del controller?

**Per il controllo funzionale sul guasto singolo usare il secondo bus
virtio-scsi-pci.** Il boot originale resta su LSI. Il precedente LSI per
i membri rimane come controllo diagnostico. La scelta distingue due
percorsi del guest e non fornisce garanzie su SATA. Nessuna modifica
al driver, a MD o al recupero in produzione.

## Che cosa è conservato?

Il deposito privato D3 è `out/lab-results/diag-v3/c`. L'originale
`rca/original` contiene quanto effettivamente scritto in g2, inclusi
manifesto iniziale, ELF, oggetti, configurazione e ricetta. La console
termina a 4096 B. Le due console complete successive in `rca/spare_lsi`
e `rca/ref_disk` sono prove distinte, con propri ELF e impronte.
Vedere [localizzazione ARM](arm/README.md). Non interpolare la traccia
mancante. Due preparazioni iniziali prive di dipendenze del launcher sono
escluse prima del boot. Le ricette generate sono in `closure/recipes`.

Per il replay già eseguito servono il deposito, il compilatore incrociato
del laboratorio di A e la cartella E degli estratti pubblici v1. Dalla
directory diagv3 usare una subshell con D3 esportata.

```bash
export D3="$L/diag-v3/c"
RC="$D3/rca"
(cd "$RC/original" && sha256sum -c private.sha256)
python3 -B rca/proof.py "$RC" "$E" | diff -u "$E/rca.json" -
python3 -B rca/controls.py "$RC" | diff -u "$E/spare.json" -
python3 -B rca/gate.py "$RC/pinned_virtio"
python3 -B rca/arm/test_replay.py
```

gate.py ammette il solo protocollo a guasto singolo.
Un esito `controller-diagnostic-only` ou `unclassified-error` restituisce
codice 2. Un errore di chiusura, una seconda regola, un dato inatteso
o un Oops escludono la prova. Per i risultati con due errori richiesti
usare esclusivamente controls.py. Il parametro del dispositivo virtuale
è una condizione richiesta. La traccia WRITE descrive una richiesta,
senza accertarne il codice di ritorno o la consegna di un secondo errore
al kernel. Anche una chiusura integra non dimostra tale consegna.

## Come ricostruire il solo controllo funzionale?

Solo su dischi sintetici nuovi senza rete. Prima verificare spazio,
quota e inode, anche per la console. Usare un Y nuovo privato in
/dev/shm e TMPDIR nello stesso spazio. J identifica le basi del
[kit](../README.md). Il riferimento `original` sostituisce solo raid1.c
nella composizione guest. Il controllo modulare indipendente usa il
kernel opt01 originale e il modulo REF. I nomi delle varianti vecchie
nel launcher non identificano il codice integrato nel kernel.

```bash
export TMPDIR="$Y"
git -C "$R" archive 11f62d77d875f4bd9d5f309120771cd2bef9480f \
  tools/raid1-opt-{01,02}/guest buildroot/full-system buildroot/phase5 | tar -x -C "$Y"
native="$L/raid1-opt-01/c/build/linux-6.12.119/drivers/md/raid1.c"
python3 -B rca/build.py "$J" "$Y/kernel-virtio" "$native" virtio
python3 -B rca/case.py "$Y/recipe" rr-on virtio fault
python3 -B "$Y/recipe/retry.py" "$R/out" "$Y/tools/raid1-opt-02/guest" \
  "$Y/kernel-virtio/obj/arch/arm/boot" "$Y/new" \
  ca9f5acb711ad4a3d2116ba0e0125985f76e6ecb0e3d199562d16c6230b0b193
python3 -B rca/gate.py "$Y/new"
```

Le coppie a parametri espliciti confrontano i manifesti e le opzioni.
Il caso senza guasto controlla lo script. Il completamento verificato
richiede ritorno, check, cinque confronti di 4096 B, rimontaggio, controllo
del filesystem ed arresto. Gli UUID, la cronologia e i digest di console
possono cambiare. Il tempo del guest non stima quello del Feroceon.
