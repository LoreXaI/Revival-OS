# DIAG v3-RX2R-BBL02 · confezionamento offline

Questa composizione sperimentale di Revival OS 1.91 aggiorna il kernel
Kirkwood e i due moduli NFS su p1. **RootFS1 ed ext4 restano quelli di H3**.
L'ingresso e il ritorno ordinari richiedono H3 con p1 BBL-02.
Nessuna autorizzazione al banco, firma per dispositivo o installazione.

| SHA256 abbreviato | RX2R | Ritorno H3 |
|---|---|---|
| Note kernel | `f2e2fa4a` | `ae6beb31` |
| uImage | `4db5d850` | `6f23c4f9` |
| RootFS1 | `217a0435` | `217a0435` |
| SHA256SUMS di kernel e RootFS1 | `2f45427c` | `ec53dde3` |
| p1 | `ffc2a5b8` | `bfbc1f3f` |

La ricevuta pubblicabile SHA256
`189a18c824c8bceeecd875a4ba7d86d5ba7288734d300e2202ce00e145ae8a34`
identifica il manifesto privato
`0b33a75c963e9f0d0a5f426ee0b5aa8a09bfcf69bc55ac720d7ae2a55d13dbb4`.
Lo schema 5 richiede il profilo `v3-rx2r-bbl02` e l'etichetta U-Boot
`Revival 1.91 DIAG v3-RX2R-BBL02`. I kit [RX1](../pack/REVIEW.md)
e [RX2 esteso](../pack2/README.md) restano separati.

## Limiti di composizione

[package.py](package.py) confronta due build indipendenti, configurazione
H3, DTB SATA-01B, note ELF, simboli, BSS iniziale e 50 moduli. La uImage
occupa 1.666.788 byte, +1.584 rispetto a H3, con 168.220 byte di margine
nel prefisso NOR. Il kernel residente aumenta di 16.416 byte.
Il [controllo](../reduced/gate.inc) parte disarmato, con interfaccia
`/proc/revival_rx2r` e firma `0x52583252`. Sono compilati i modi 0, 20, 23,
31 e 32. Il modo 25, TX guard e GROW restano esclusi. La disponibilità di
un modo nel binario non ne dimostra la sicurezza d'impiego.

Con `CONFIG_MODVERSIONS=n` mancano i CRC di versione. Il controllo verifica
tutte le importazioni globali, preserva le esportazioni originali e ammette
tre sole aggiunte GPL. SUNRPC importa `revival_rx_vector`, NFSD importa
`shmem_rx_register` e `shmem_rx_withdraw`. Le unità NFSD vfs, shmem e
filemap dipendono dallo stesso header `revival_rxpage.h`. La ricevuta
conserva le impronte delle sorgenti e le 17 dipendenze compilate da
`svcsock.h` nei gruppi esaminati. Il campo aggiunto `sk_rx_pad` è privato
a SUNRPC. Nella revisione delle sorgenti di lockd, NFSD e auth_gss
non risultano accessi diretti alla porzione variata di `struct svc_sock`.

[volume.py](volume.py) vincola `raid1-bbl-02/a/v2/{candidate.ext4,p1.json}`.
Su p1 verifica 33 file e il catalogo di 49 moduli. Delle 50 build modulari
48 restano identiche a H3, incluso `ext4.ko` (`bb83c1c6`). Cambiano solo
`nfsd.ko` (131.628 byte) e `sunrpc.ko` (296.624 byte). Il confronto copre
92 blocchi modificati, un solo nuovo blocco per NFSD (29823), 2.944 blocchi
liberi da 4 KiB, metadati associati e controlli `e2fsck -fn`.

Il CPIO contiene 25 moduli. I 12 del gruppo USB coincidono con p1 prima
di `switch_root`, compresi ext4, jbd2 e mbcache. Le copie di soccorso di
MD, RAID1, CESA, SUNRPC e NFSD differiscono dai corrispondenti moduli su p1.
Prima di una misura sul dispositivo verificare dopo il passaggio a p1 le
note effettive del kernel e dei moduli caricati contro `notes` e
`module_notes` nella ricevuta. La sola corrispondenza del vermagic o la
risoluzione simulata delle dipendenze non dimostra tale caricamento.

## Riproduzione

Dalla directory corrente su PC offline nice 19 usare Python 3, readelf,
debugfs, e2fsck, GNU cpio e kmod. `$L` indica il deposito privato
`out/lab-results`. `$W/target` e `$W/replica` contengono le build
Kirkwood indipendenti con sorgenti, oggetti e moduli del profilo ridotto.
`$D` è una destinazione nuova su tmpfs. `$SEAL` è il sigillo già verificato
della consegna, esterno alla destinazione.

```bash
set -euo pipefail
umask 077
mkdir -m 700 "$D"
export TMPDIR="$D"
python3 -B package.py "$L" "$W" "$D/kit" >"$D/receipt.json"
python3 -B package.py "$L" "$W" "$D/replica" >"$D/independent.json"
cmp "$D/receipt.json" "$D/independent.json"
python3 -B check.py "$D/receipt.json" --seal "$SEAL" --private "$D/kit" "$D/replica"
```

Per una nuova versione il solo primo congelamento usa `--freeze "$D/seal.json"`
al posto di `--seal "$SEAL"`, dopo revisione e con entrambe le copie.
Il file viene creato esclusivamente se assente. Nel replay conservare il
sigillo originario anche in caso di divergenza. Con sola ricevuta e
`--seal`, [check.py](check.py) applica 13 controlli negativi. Con due kit
verifica inoltre dieci file su inode distinti, risoluzione NFSD simulata
nei due versi, header, CPIO, p1 e scambi fra immagini incompatibili.

## Confine con il banco

Il [preflight NOR](../../../kit/preflight-nor.py) su byte sintetici include
due intervalli possibili. Solo i sette blocchi del prefisso mtd1 devono
risultare modificabili in questo confronto. mtd2 rimane identica nei due
versi. Il modello usa padding FF e registra anche l'impronta di andata
con padding 00. Il confronto non osserva le operazioni del writer.
B ha confermato che l'ingresso vendor TFTP cambia anche mtd2. Sul
percorso vendor il requisito di zero scritture su mtd2 resta insoddisfatto.
Saltare il ripristino di RootFS1 dopo TFTP lascerebbe la regione errata.
Questo controllo sintetico copre H3 ↔ RX2R. L'ingresso effettivo, i writer,
l'inversa e il soccorso richiedono una verifica propria di A e B.

## Derivata RXRA512 separata

Usare `--unified` sia per le due invocazioni di [package.py](package.py)
sia per [check.py](check.py). Servono due nuovi alberi derivati con
[unified/apply.py](../unified/apply.py), una destinazione nuova e un
sigillo distinto. Le invocazioni senza opzione conservano il profilo
RX2R e i suoi artefatti. La derivata resta nello schema 5 con profilo
`v3-rxra512-bbl02` ed etichetta U-Boot `Revival 1.91 DIAG v3-RXRA512`.

La verifica distingue i due profili mediante le impronte di
`mm/readahead.c` e `mm/shmem.c`, confronta anche l'oggetto readahead e
richiede il controllo di crescita GROW512 sul file selezionato. Il
proprietario condiviso e i riferimenti dei due controlli devono trovarsi
in BSS. Il pacchetto richiede la stessa p1 derivata di RX2R, lo stesso
oggetto MAC e il medesimo ritorno H3. Cinque negativi pubblici aggiuntivi
coprono l'uso del verificatore originario e la sostituzione del nome, del
profilo o di ciascuna delle due impronte. L'esclusione reciproca durante
l'uso e il recupero del proprietario richiedono prove nel guest.
