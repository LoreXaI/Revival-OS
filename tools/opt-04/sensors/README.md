# Cache termica HDD su H3 1.91

La variante cambia il solo `fan-sensors.sh` installato in
`/usr/libexec/revival/thermal/`. Il checkpoint, la curva, il PIC e la
frequenza di campionamento restano quelli della p1 di riferimento. La
variante richiede il riavvio controllato del proprietario termico o un
nuovo avvio per caricare le funzioni. L'eventuale ripristino richiede
anche la rilettura della versione precedente. Il laboratorio non comanda
la ventola del NAS.

## Verifica riproducibile

Dalla radice del worktree, con R impostata alla radice del laboratorio,
usare una directory temporanea locale eseguibile. Servono Python 3.11+,
debugfs, strace e qemu-arm. Il test estrae con debugfs in lettura la shell
BusyBox, il loader, le librerie e il riferimento direttamente dalla p1 con
SHA-256 verificata. Non monta il filesystem. Il percorso di prova degli
applet contiene solo cat e readlink, invocati con exec tramite la stessa
BusyBox ARM. La prova principale verifica il delta nella creazione di
processi nel ramo di lettura della coppia. Le prove del checkpoint
coprono anche l'invalidazione della cache e le precedenze.

```bash
nice -n 19 python3 -B tools/opt-04/sensors/check.py \
    "$R/out/lab-results/raid1-bbl-02/a/v2/candidate.ext4" \
    "$R/out/legacy-compat/out/full-system-test-tools/extract/usr/bin/qemu-arm"
for test in test-fan-sensors test-fan-standby; do
    nice -n 19 python3 -B "buildroot/thermal-autonomy/$test.py"
    nice -n 19 python3 -B "buildroot/thermal-autonomy/$test.py" --shell busybox sh
done
nice -n 19 python3 -B buildroot/thermal-autonomy/test-adaptive-fan.py
```

Per una coppia valida la shell evita sei creazioni su dieci. Rimangono
due letture di stato MD con cat e due risoluzioni canoniche via readlink.
Su sysfs ordinario due percorsi che raggiungono la stessa directory
devono avere la stessa identità di filesystem e inode. Il test `-ef`
confronta il genitore della partizione risolta con la directory del disco
sotto `/sys/block`. Rimangono i vincoli ATA, esclusione USB, corrispondenza
esatta del nome della partizione 3, stato, rotazione, nodo a blocchi in
produzione e diskseq della cache. L'assunzione è il sysfs nativo di H3,
senza alias estranei da bind mount. Il confronto non aggiunge una
garanzia di atomicità in caso di rimozione durante il campione.

La coppia viene pubblicata solo dopo due successi. Il chiamante azzera
entrambe le misure in caso di errore e applica il profilo di sicurezza.
I tempi sono decimali canonici come nell'emissione del campionatore.
Un tempo con zero iniziale potrebbe provocare un errore ottale fatale
ora che il calcolo avviene nella shell del servizio. La regressione
controlla rifiuto e successivo rientro. Il campione sano, i tempi scaduti,
la conservazione del calore in standby e i percorsi quiet restano distinti.
La misura non quantifica tempo CPU, durata delle syscall, attività SATA
o risparmio energetico sul silicio.
