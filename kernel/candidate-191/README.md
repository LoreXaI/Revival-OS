# Candidata sperimentale 1.91 · composizione 96

Questa ricetta descrive la base kernel H3 e il DTB SATA-01B. Per i moduli e la p1 della candidata installata consultare la [distinta aggiornata](../../wiki/docs/testing/h3-191.md).

Ricetta privata riproducibile su file ordinari per il TS-419P+ 6282. Nessuna
abilitazione del programma di scrittura. La serie comune 6.12 resta invariata.
Vedere [distinta e limiti](../../wiki/docs/testing/p4.md).

## Ingressi

Dalla radice pulita usare la toolchain Bootlin ARM GCC 13.3.0 con binutils 2.41,
il prefisso assoluto `CROSS_COMPILE`, la Jansson ARM statica in
`REVIVAL_CONFIG_JANSSON`, bison, flex, m4, dtc, e2fsprogs 1.47.2, kmod e Python
con gzip deterministico. Servono il tar.xz Linux 6.12.119 (`LINUX`),
il deposito H3 con .config, coppia originale e metadati (`H3`),
la root P4 di riferimento a9cf1df4 (`P4`), fdtget, fdtput, cpp e qemu-arm (`QA`). Usare percorsi assoluti.
Le impronte complete sono vincolate nei programmi. Servono anche gli oggetti Git
dell'integrazione 9f4f372, delle guardie 8862a08 e del laboratorio 29214f1.
Conservare queste dipendenze prima di chiudere i rami.

## Riproduzione

Usare un `OUT` privato esistente con destinazioni figlie nuove e spazio per
tre alberi Linux completi. Le compilazioni partono dallo stesso archivio.
I parametri CONFIG passati a make riproducono il set storico di moduli
aggiuntivi per MD. Il confronto include .config, simboli, moduli e oggetto MAC.

```bash
set -eu
umask 077
K=kernel/candidate-191
# Per la coppia 96 isolare la serie del tempo senza cambiare checkout.
git worktree add --detach "$OUT/source-96" ad9648d5a296c1d21f1d82765af81c62d59fb2ec
B="$OUT/source-96/$K/build.sh"
bash "$B" "$LINUX" "$H3/.config" "$OUT/ref" H3
for b in a b; do
    bash "$B" "$LINUX" "$H3/.config" "$OUT/$b" trial
    python3 -B "$K/sata/build_dtb.py" "$OUT/$b/src" "$H3" "$OUT/dtb-$b"
    python3 -B "$K/compose.py" "$P4" "$H3/pair/RootFS1-stock.bin" "$OUT/$b" "$OUT/usb-$b"
done
diff -r "$OUT/usb-a" "$OUT/usb-b"
cmp "$OUT/dtb-a/H3-01B.dtb" "$OUT/dtb-b/H3-01B.dtb"
python3 -B "$K/test-rearm.py" "$OUT/a/src/drivers/net/ethernet/marvell/mv643xx_eth.c" \
    --arm-cc "${CROSS_COMPILE}gcc" --qemu "$QA"
python3 -B "$K/pair.py" "$OUT/ref" "$OUT/a" "$OUT/b" "$H3/pair" \
    "$OUT/dtb-a/H3-01B.dtb" "$OUT/usb-a/RootFS1-stock.bin" "$OUT/kit" > "$OUT/pair.json"
python3 -B buildroot/full-system/test-service-address-change.py
```

La ricetta locale [SATA-01B](sata/SATA-01B-ts419-6282.patch) sostituisce il
passaggio esterno di `e6555469`. Produce solo il DTB della scheda 6282 e ne
verifica l’impronta prima del controllo indipendente in `pair.py`. La patch
agisce sulla copia temporanea dei DTS dopo la protezione NOR della serie
comune, fuori da firstboot e dalle altre schede. L’inversione della patch
deve restituire il sorgente e il DTB di partenza. Il [collaudo SATA-01-R](../../wiki/docs/testing/sata-01-r.md)
comprende una prova senza gli ingressi privati.

Questi comandi documentano la coppia **96**. Per riprodurre esattamente i
suoi 50 moduli usare la serie del commit `ad9648d` nel checkout di prova.
La serie corrente comprende anche 0010 e 0011. La [candidata integrata](../../wiki/docs/testing/h3-191.md)
conserva la NOR della 96, con moduli RAID1 e componenti applicativi aggiornati
in p1. Il ritorno storico qui sotto è riferito al profilo P4 originario.

Per la preinstallazione servono insieme `kit/pair-forward`
e `usb-a/P4.ext4`. La p1 è una derivazione deterministica della root verificata.
L'overlay applica prima ext4 e il suo consumatore, poi la rete e la salute dischi.
La RootFS1 riusa la CPIO H3 con la sola sostituzione del modulo ext4.
La ricetta verifica ogni immagine contro la rispettiva impronta attesa.
Nessun supporto fisico, chiave privata, archivio di distribuzione o stato p2
è incluso nel repository.

Il ripiego usa `kit/pair-return` **e** la p1 P4 originale. La p1 da sola
non ripristina il kernel o il modulo già caricato prima del cambio di root.
Prima del ferro occorrono pacchetti autenticati per entrambe le direzioni,
verifica indipendente degli ingressi, controllo del supporto corrente e via
dell'operatore secondo la procedura di recupero. Le firme di prova ARM926
non possono essere usate sull'apparecchio.
