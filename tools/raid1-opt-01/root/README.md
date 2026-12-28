# Quale componente si può sostituire a freddo?

**RAID1-OPT-01 · TS-419P+ · 96 · preparazione offline.** Sul profilo USB verificato basta una p1 derivata dalla stessa immagine `b4a5403a`. Cambia un solo file, `raid1.ko`, più i metadati ext4 necessari. Restano invariati NOR, DTB, RootFS1, kernel, configurazione, `md-mod.ko` e cataloghi. La 96 operativa si recupera con la p1 iniziale completa. Le immagini del laboratorio non sono firmate per il dispositivo.

## Perché una p1 intera?

Il [selettore USB](../../../buildroot/full-system/direct-rootfs1/usb-root) rifiuta UUID duplicati e MD già caricato. Nella RootFS1 effettiva `217a0435`, sia `/init` sia il selettore controllano l'assenza di `/proc/mdstat`. Il gruppo di soccorso RAID contiene il vecchio `raid1.ko`, ma i dodici moduli del gruppo USB ne sono privi. La radice viene montata `ro,noload` verificando l'indice della release prima di `switch_root`. L'avvio ordinario non offre un selettore del modulo per un singolo avvio. Introdurne uno richiederebbe cambiare la catena già verificata. Una seconda USB con lo stesso UUID esige anche una p2 coerente e aggiornata.

Nella p1 [S37revival-raid-startup](../../../buildroot/full-system/revival-raid-startup) chiama `modprobe raid1` quando la personalità manca. Anche S37revival-sata chiede `ensure-personality`. Il nome da solo non distingue i percorsi. La dipendenza risolta dall'indice è `kernel/drivers/md/md-mod.ko` con SHA che inizia per `49d31b94`. Il corrispondente oggetto di soccorso ha impronta `212c0b97`. L'installazione di un modulo nella sola CPIO lascerebbe inalterato il percorso ordinario.

## Come preparare le copie?

Eseguire da questa directory con Python 3, e2fsprogs 1.47.2 e modinfo. Usare un checkout pulito e fidato di [PHY-01-DIAG a 01728f3](https://github.com/LoreXaI/Revival-OS/blob/01728f3fee48c6d4e506a11a4c54e12a95b4410a/kernel/phy01/package.py) per la sola funzione di composizione ext4. `LAB` è il deposito privato `out/`, `BUILD` il risultato della [build modulare](../build.py) e `DIAG` il file del modulo diagnostico. `WORK` è una directory temporanea nuova con almeno 7 GiB liberi. Non montare le immagini.

```sh
set -eu
umask 077
REF=$LAB/lab-results/eth-06/b/deploy-c2d0cab/candidate.ext4
RAM=$LAB/lab-results/eth-06/a/napi96/kit/pair-forward/RootFS1-stock.bin
python3 -B p1.py "$PHY01" "$REF" "$RAM" "$BUILD" "$WORK/kit"
python3 -B diag_image.py "$PHY01" "$REF" "$DIAG" "$WORK/diag"
```

Le impronte sono fissate per la build H3 `e6f1dd08`. Nel [controllo MD](../../../buildroot/full-system/kernel/check-raid-modules.py) vengono rilette le 49 voci dell'indice e validate le dipendenze delle personalità. Per C4 e LDMIA il confronto byte per byte ammette solo i dieci blocchi del file con coda azzerata, dimensione e checksum dell'inode, contatore delle scritture e checksum del superblocco. La verifica indipendente DIAG-REF richiede anche il singolo blocco libero 29672, secondo extent, bit, contatori e checksum corrispondenti. Ogni filesystem passa `e2fsck -fn`. Il test non estende le stesse ipotesi a immagini con geometrie differenti.

## Come verificare il ritorno senza NAS?

```sh
for V in C4 LDMIA DIAG-REF; do
    images=$WORK/kit
    if test "$V" = DIAG-REF; then images=$WORK/diag; fi
    python3 -B rescue96.py "$V" "$LAB" "$RAM" "$REF" "$images" "$WORK/r-$V"
done
```

[La prova originale](../../../buildroot/full-system/test-usb-release-rescue-qemu.py) usa ARM926 VersatilePB, EHCI, USB virtuale, chiavi effimere e kernel guest `6.12.119`. Per ciascuna immagine si usano il writer `1d6514b5` e tutte le sei librerie della CPIO. Si verifica la ricevuta a due righe, il rifiuto della chiave errata e della p2 montata, la rilettura di p1 e l'identità di p2 e GPT. Dopo il rollback l'impronta dell'intero disco deve coincidere con quella di partenza.

Per le due finaliste si recupera anche la prova storica PHY-01-DIAG con SWUpdate. Il launcher privato `4ebf7dec` applica la patch `db59ed21` al test `3477c020` e usa il writer `ebf4db61`. Verifica anche RSA errata, preparazione e formati Samba di entrambi gli estremi. La ricevuta include `REVIVAL_IMAGES` solo in questa fixture.

```sh
J=$LAB/lab-results/rc191-r5/guest/adapter/tools/async-tx-dma/md
export BASE_ROOT=$REF BASE_SHA256=$(sha256sum "$REF" | cut -d' ' -f1)
for V in C4 LDMIA; do
    export TARGET_ROOT=$WORK/kit/$V.ext4
    export TARGET_SHA256=$(sha256sum "$TARGET_ROOT" | cut -d' ' -f1)
    mkdir "$WORK/test-$V"
    bash "$J/rescue.sh" "$LAB" "$WORK/test-$V"
    mv "$WORK/test-$V/rescue" "$WORK/$V"
done
python3 -B review.py "$WORK" > "$WORK/review.json"
```

Le console cambiano a ogni replica. Conservarle nel deposito privato. Il rapporto ridotto riporta le impronte e i risultati. La preparazione p2 in SWUpdate avviene su una copia distinta. Il ripristino dopo interruzione a metà scrittura e il caricamento dei moduli Kirkwood sono fuori dal perimetro di questa prova del writer.

## Cosa deve attestare B?

Prima delle esposizioni rimangono la baseline 96 con check e SMB, l'ammissione del banco e i bundle firmati per la singola USB. Verificare [firme e geometria nelle due direzioni](../../../buildroot/full-system/usb-release-update.py), accettazione da soccorso e p1, disponibilità del rientro e riscontro indipendente del contenuto. Solo a freddo e con la stessa NOR 96. Nessun caricamento anticipato di MD, sostituzione a caldo o ripiego su un modulo ambiguo.

A ogni nuovo boot confrontare con il rapporto l'impronta p1 da readback, la release `6.12.119-lcd-lab-revival-direct-services`, il SHA-256 del file `/lib/modules/<release>/kernel/drivers/md/raid1.ko` e quello dei **36 byte binari** di `/sys/module/raid1/notes/.note.gnu.build-id`. Quest'ultimo identifica il codice associato al modulo caricato e differisce dal build ID esadecimale a 20 byte. Verificare anche la registrazione in `/proc/mdstat`, lo stato della personalità, dell'array e dei servizi. Su H3, SYSFS e KALLSYMS sono attivi, MODULE_UNLOAD, MODULE_SIG e MODVERSIONS disattivati. A parità di release, la compatibilità richiede anche configurazione, import, simboli e dipendenze. Il selettore USB reale manca della copia della ricevuta in `/dev/.revival-usb-maintenance-images` presente nel sorgente più recente. Nessun consenso in caso di nota mancante o contraddittoria.

La stessa tecnica si può valutare per altre personalità modulari solo dopo aver verificato di nuovo il caricamento anticipato, le dipendenze, gli eventuali vincoli sugli hash e il recupero. Non vale automaticamente per componenti integrati nel kernel né per moduli necessari a raggiungere la root o il soccorso.
