# DIAG v3 · ricetta privata di C

Il primo lotto è [TX](BANK.md). [Criteri comuni](PLAN.md) fissati prima
dei risultati. [Controllo DMA](sync/README.md). Nessuno script programma la
NOR, installa moduli sul NAS o apre sessioni sul banco. Le immagini locali
sono solo per la revisione indipendente di A e la successiva procedura di B.
Non distribuire file di boot, log del banco o credenziali.

## Come ripetere la compilazione?

Dalla directory di questo file. Ingressi di A in sola lettura. R è la radice
candidata con kernel/hr-softirq-01 del commit 32ac9874, L è il deposito
privato lab-results. Usare un albero temporaneo nuovo su volume locale
eseguibile. Controllare spazio, quota reale, RAM e inode prima di ogni
passaggio. Riservare almeno 7 GiB e 350.000 inode **oltre** al margine degli
altri lavori per le tre copie base. Ridurre i lavori simultanei se necessario.
Le varianti usano sorgenti condivise in sola lettura e O= separati. Eseguire
in una subshell Bash a priorità 19. Il file env è quello del laboratorio di A.

```bash
set -eu
umask 077
A="$L/hr-softirq-01/a"
. "$A/env"
J=$(mktemp -d)
export TMPDIR="$J"
S="$L/eth-06/a/napi96"
P1="$L/opt-02-phy/a/p1/combined/candidate.ext4"
python3 -B generate.py "$A/target/src" | cmp - v3.patch
for kind in target replica guest; do
  python3 -B build.py "$A" "$J" "$kind"
done
python3 -B "$HR/package.py" "$A/base" "$J/target" "$J/replica" \
  "$S/kit/pair-forward" "$S/dtb-a/H3-01B.dtb" "$P1" "$J/kit"
python3 -B guest.py "$HR" "$J/vtest" "$J/guest/obj/arch/arm/boot/zImage" \
  "$R/out/smb-191-release/images" "$QA" "$CC"
python3 -B audit.py "$A" "$J" "$J/vtest" "$R" >"$J/tx.json"
```

Le build incrementali target e replica partono da due distinti prodotti
v2 congelati e duplicano fisicamente gli oggetti prima di rilocare i comandi
di Kbuild. Per il guest si conservano gli oggetti VersatilePB e si riallinea
il sorgente Ethernet a kit2. La 8139cp in rete utente ristretta esercita il
controllo, non il MAC Marvell. Per l'inversione rimuovere soltanto il delta
di laboratorio con `patch -R -p1 --fuzz=0` sulla propria copia dei sorgenti e
verificare le impronte di generate.py. Il rientro fisico usa esclusivamente
il riferimento H3 verificato, mai il risultato di una ricompilazione inversa.

```bash
python3 -B sibling.py "$J" "$J/tra" target ra/ra.patch
python3 -B sibling.py "$J" "$J/rra" replica ra/ra.patch
python3 -B sibling.py "$J" "$J/gra" guest ra/ra.patch
python3 -B "$HR/package.py" "$A/base" "$J/tra" "$J/rra" \
  "$S/kit/pair-forward" "$S/dtb-a/H3-01B.dtb" "$P1" "$J/kit-ra"
python3 -B sibling.py "$J" "$J/trr" target ../raid1read/md/RR-LBA.patch
python3 -B sibling.py "$J" "$J/grr" guest ../raid1read/md/RR-LBA.patch
python3 -B sibling.py "$J" "$J/gboth" guest ra/ra.patch --rr
python3 -B variants.py "$J" "$J/gboth" "$J/kit/diag.json" "$J/kit-ra/diag.json" \
  "$J/trr/modules/lib/modules/"*/kernel/drivers/md/raid1.ko
python3 -B storage_arm.py "$J"
python3 -B rr/matrix.py "$J/check" "$R" "$R/out/smb-191-release/images" \
  "$QA" "$J/gboth/obj/arch/arm/boot/zImage" "$CC"
python3 -B rr/summary.py "$J/check/run/console"
```

Le sole differenze Linux delle sorelle sono in mm/readahead.c o
drivers/md/raid1.c. Per rimuoverle si scarta la copia di lavoro dedicata.
Non applicare una patch inversa ad alberi collegati. I due file modificabili
sono copie locali. L'overlay collega gli altri file alla base privata.
Il modulo RR resta **fuori** dalle coppie. Il catalogo di p1 accetta solo
il modulo ordinario, come verificato dal packager.

## Come verificare le ricevute?

Per i vecchi profili usare invariati gli strumenti v2. Per i modi aggiunti
passare a receipt.py il file e i quattro parametri nell'ordine **mode mask
capacity ms**. L'ordine di collect è invece **mask mode capacity ms**.
I confronti con un termine superato, eventi perduti o combinazione non
valida falliscono. Il protocollo richiede in più la copertura della dose
e del drenaggio, i controlli di stato e il margine di fine prova.

```bash
python3 -B receipt.py "$J/vtest/run/guard.bin" 4 0 1 5000
python3 -B receipt.py "$J/vtest/run/guardlog.bin" 4 451 65535 5000 \
  --decoder "$R/tools/hr-softirq-01"
python3 -B -m unittest discover -s . -t ..
```

Vedere il dossier in wiki per i limiti di misura. I contatori e i tempi
del guest sono riproduzioni funzionali, con console e tempi variabili.
Verificare separatamente i digest deterministici del kit e le condizioni
di accettazione delle prove.

## Quale etichetta usare?

Per riprodurre le due immagini storiche usare package.py a
`32ac9874ee041d58bc73e54ec7714f5bf17f6b01`. La stringa U-Boot
indica ancora v2. Il solo profilo TX selezionato ha una seconda ricevuta
con intestazione corretta da A. Da checkout candidato
`945201bcf34f338502726c65f19698ecd184e0ab` verificare il derivato
in una directory nuova. Il controllo include anche il ritorno.

```bash
python3 -B "$R/kernel/hr-softirq-01/package_tx.py" "$J/kit" "$J/verify-tx"
python3 -B package_check.py "$J/kit" "$L/diag-v3/a/tx" "$J/verify-tx"
```

Per le prove del recupero consultare [RCA](rca/README.md), il
[protocollo RAID1](rr/README-retry.md) e i [controlli di anticipo](ra/README.md).

## Seconda consegna

Le [due immagini](packra/README.md) sono distinte dai guest strumentati.
Usare [la matrice dei fronti](fronts/README.md) per decisioni e concorrenza,
[il modello HDD](hdd/README.md) per le sensibilità, [la copertura RA](ra/closure/README.md)
e [i relativi controlli](ra/closure/unroll/README.md) per i meccanismi di arresto.
I [guasti Virtio](virtio/README.md), il [riavvio con blocchi residui](residual/README.md)
e la [regressione Health](health/README.md) non richiedono alcun accesso al NAS.
