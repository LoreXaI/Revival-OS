# DIAG v3-RX2-BBL · kit offline

Il profilo RX2 richiede **tre immagini abbinate**. Cambiano il kernel,
la RootFS1 di avvio e la p1. La coppia di ritorno H3 e la p1 con BBL
sono conservate integralmente. Questo ritorno presuppone che A e B abbiano
già qualificato quel riferimento. La p1 N256 `809b8018` segnalata al
momento della produzione è diversa. L'archivio non autorizza alcuna
transizione, scrittura o avvio sul banco. Nessun accesso al NAS.

| Voce | RX2 | Ritorno H3 con BBL |
|---|---|---|
| Note kernel | `6b1959ab` | `ae6beb31` |
| uImage | `2eda5179` | `6f23c4f9` |
| RootFS1 | `3723d9ec` | `217a0435` |
| SHA256SUMS di kernel e RootFS1 | `4d35f200` | `ec53dde3` |
| p1 | `736fc776` | `16245267` |

Le impronte complete sono nella ricevuta pubblicabile
`fe6bd85972311d914a9ec7429f3709d2e476ac3d2b6928eedade1e4d45fe6db7`
e nel manifesto privato
`0638265380fbeca6c3033bbe221c5fa6a56cfc81cd3e0830677dada41e4c0f87`.
Il ramo resta `experimental/diag-v3-rx`. La [prima versione](../pack/REVIEW.md)
resta verificabile con i suoi ingressi originali. Il controllo intermedio
RX1 su base BBL ha prodotto p1 `f60e4a2c`, due repliche uguali, 92 blocchi
diversi, un nuovo blocco e manifesto privato `a12a20b3`. Non è parte del kit RX2.

## Quali componenti servono al primo avvio?

Il nome `RootFS1-stock.bin` è imposto dal contratto di coppia.
**Il contenuto di andata è nuovo.** Il gruppo USB carica ext4
prima del passaggio alla p1. Sostituire soltanto la p1 lascerebbe in uso
il vecchio modulo ext4. [rootfs.py](rootfs.py) sostituisce solo il contenuto
di ext4.ko, la sua lunghezza e gli allineamenti newc, poi ricomprime
l'archivio. Tutti i 137 elementi sono confrontati in ordine. La sostituzione
inversa ricostruisce al byte il CPIO iniziale. Il ritorno usa il gzip originale.

- RootFS1 compressa in 9 MiB, con 3.486.855 byte di margine. Archivio
  espanso da 16.185.856 a 16.186.368 byte.
- 25 moduli nel CPIO. Tutti i 12 del gruppo USB coincidono con la p1.
  Fuori da tale gruppo rimangono i tre scarti storici MD, RAID1 e CESA,
  oltre a SUNRPC e NFSD di soccorso. Le prove richiedono i moduli
  NFS della p1 dopo il passaggio, verificati mediante note ELF in uso.
- [bbl.py](bbl.py) vincola l'immagine BBL di partenza e il relativo
  manifesto. Confronta 30 file applicativi e di sistema, compresi i 18
  aggiornati dalla BBL, 49 moduli a catalogo p1 e le loro dipendenze.
  Cambiano i soli ELF di ext4 (534.992 byte), NFSD (132.104 byte) e SUNRPC
  (296.624 byte). Risultano 200 blocchi diversi e una sola allocazione,
  il blocco 29810 per NFSD. Restano 2957 blocchi liberi da 4096 byte.
  Vincolati payload, metadati e mappa dei blocchi. Controllo dei checksum
  con `e2fsck -fn` su entrambe le immagini.

[package_rx2.py](package_rx2.py) confronta le build separate con
[pins.json](pins.json), verifica tutti i 50 moduli generati e i loro import
globali. Restano 47 moduli identici a H3. Quattro nuove esportazioni GPL
servono ai tre moduli aggiornati. Cambia anche il MAC integrato. La verifica
del kernel include le note, la configurazione, il DTB, i simboli CB128 e lo
stato iniziale in BSS. La porta è un puntatore dinamico. La variabile
`rx_profile` del controllo è di quattro byte e risiede in BSS. Il simbolo
omonimo da 160 byte è estraneo al controllo. Il confronto statico non attesta
l'armamento, i percorsi effettivi o il drenaggio sul silicio.

## Riproduzione

Dalla directory corrente, in Bash offline nice 19. Servono due build
Kirkwood RX2 indipendenti in `$W/target` e `$W/replica`, l'archivio privato
`$L` corrispondente a `out/lab-results`, il riferimento H3 e il deposito
BBL. Usare una destinazione nuova `$D` su tmpfs privato con spazio per le
due copie e la preparazione. Servono Python 3, readelf, debugfs, e2fsck,
GNU cpio e kmod. Il controllo opzionale RX1 usa le sue due build in `$J`.

```bash
set -euo pipefail
umask 077
mkdir -m 700 "$D"
export TMPDIR="$D"
python3 -B package_rx2.py "$L" "$W" "$D/kit" >"$D/receipt.json"
python3 -B package_rx2.py "$L" "$W" "$D/replica" >"$D/independent.json"
cmp "$D/receipt.json" "$D/independent.json"
python3 -B verify_rx2.py "$D/receipt.json" --private "$D/kit" "$D/replica"
# Opzionale, senza cambiare la base o il kit RX1.
python3 -B bbl.py "$L" "$J" "$D/bbl"
```

[verify_rx2.py](verify_rx2.py) con la sola ricevuta verifica 11 controlli
negativi. Con due kit privati controlla anche dieci file su inode distinti,
due risoluzioni NFSD tramite kmod in modalità simulata e 23 ulteriori negativi.
I controlli comprendono lo scambio delle immagini fra direzioni, il modulo
ext4 estratto con GNU cpio rispetto alla p1, le intestazioni U-Boot, il
riempimento del gzip e alterazioni del filesystem in memoria.

Il [preflight NOR](../../../kit/preflight-nor.py) è esercitato sui soli byte
sintetici. Il modello FF prevede due intervalli modificabili, il prefisso
di sette blocchi di mtd1 e l'intera mtd2. Verifica il ritorno al contenuto
iniziale, incluso l'ultimo blocco di mtd1. La ricevuta distingue anche il
digest del prefisso a zero. La procedura fisica, la scrittura di entrambe
le regioni, la custodia degli originali e l'inversione effettiva richiedono
la verifica indipendente di A e B. Nessun writer è incluso.
