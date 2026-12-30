# DIAG-V3-RX · coppia H3 e ritorno

**Pacchetto offline riprodotto su due build, fuori dalla candidata.**
Ramo `experimental/diag-v3-rx`, base `1fb35a120c25b855d1a21fdc19e540585aff7cc5`.
Il profilo RX richiede il proprio kernel **e** la propria p1. Il ritorno
conserva H3, LDMIA-U, N256, LCD a eventi e supervisore C di
[OPT-03](../../../wiki/docs/testing/evidence/opt-03/composition-v1/composition.json).
Il laboratorio ha verificato file privati. Avvio, prestazione e rientro
sul Kirkwood restano da qualificare con A e B. Nessuna firma per il
dispositivo né autorizzazione al banco.

| Prodotto | SHA-256 |
|---|---|
| Ricevuta pubblicabile | `f804625a544e8ee98fad9903ba55ded0b48e09694929e2d26ab8d795e09e013a` |
| Manifesto privato diag.json | `a31364480e4c4f93dc1c14f4a245751ecb44f921dc2d77b8bd3b81d73ebbc070` |
| Andata, SHA256SUMS di kernel e RootFS1 | `40f183e855c911516fc1033901f1270443c37aa311affc1321eef84e7614f8a2` |
| p1 di andata | `c95d20dfbe0a3e7de27b939de1ac92c32725fbaff4c9efe676ddc1ac37395c5f` |
| Ritorno, SHA256SUMS di kernel e RootFS1 | `ec53dde349cdddf75a1e0826d65916186d1b6cc6eeeba1ae9cee4a63dda08f87` |
| p1 di ritorno | `15f48fd49a89dfb23cb63842d48baa8e7992582166728f0e5dec9fc5e81bdbfa` |

## Perché cambiare anche p1?

Il kernel originale non esporta le tre funzioni richieste da SUNRPC
(`revival_rx_vector`) e NFSD (`shmem_rx_register`, `shmem_rx_withdraw`).
Il nome della release è identico e MODVERSIONS è disattivato. Occorre
verificare le note ELF dei moduli **caricati**, oltre alle impronte su disco.
Rispetto a H3 risultano tre sole esportazioni GPL aggiuntive, zero rimozioni.
Confrontati i 50 moduli generati in ciascuna build, i relativi import globali e
i 49 moduli a catalogo p1 (48 della build e l’extra S1). Restano invariati
i due moduli SHA omessi dalla composizione originaria. In p1 cambiano
solo NFSD e SUNRPC. Verificati anche 14 file inclusi LCD, supervisore e
launcher N256. Il produttore ext4 e il MAC restano quelli di H3.

| Modulo ridotto | Byte OPT-03 | Byte RX | Blocchi 4096 B prima → dopo |
|---|---:|---:|---:|
| fs/nfsd/nfsd.ko | 129504 | 131628 | 32 → 33 |
| net/sunrpc/sunrpc.ko | 295484 | 296624 | 73 → 73 |

La [prima build tmpfs](../../../wiki/docs/testing/evidence/asym-01-phy/v1/h3-tmpfs.json)
aveva già mostrato il rischio di superamento. Nella variante attuale NFSD
eccede la prima estensione di **556 B**. Il blocco 26703 è occupato.
[p1.py](p1.py) usa libext2fs tramite debugfs 1.47.2 per allocare il blocco
29798 su una copia privata. Vincola le mappe di entrambi gli inode,
preserva nomi, permessi, orari e indici, ricostruisce il delta consentito
byte per byte e verifica separatamente i checksum con e2fsck -fn.
Sono cambiati 92 blocchi, con una sola nuova allocazione e 2969 blocchi
liberi. L’inversa conserva l’intera immagine originale, compresi i byte
precedentemente presenti nello spazio libero.

## Quali controlli proteggono il passaggio?

[package_rx.py](package_rx.py) riusa la ricostruzione e la geometria del
[confezionatore H3](../../../kernel/hr-softirq-01/package.py). Verifica
entrambi i kernel, le note e le impronte di tutti i moduli su oggetti
distinti. Il nuovo nome U-Boot è `Revival 1.91 DIAG v3-RX`.
Immagine da 1.666.292 B nel prefisso di sette blocchi, margine 168.716 B.
Prima della RootFS1 in RAM rimangono 5.078.416 B. La ricevuta distingue il
riempimento FF del kit dal modello a zero del writer.

Il primo tentativo di riusare il controllo CPIO v2 ha correttamente
rifiutato due differenze aggiuntive. La RootFS1 immutata `217a0435`
contiene copie **originarie** di NFSD e SUNRPC riservate al soccorso.
Il controllo vincola tutti i 25 moduli originali e verifica che le cinque
differenze rispetto alla build RX (due NFS e tre storiche MD/CESA) siano
estranee ai 12 moduli usb-root caricati prima di switch_root. Fra questi
ultimi figura ext4 immutato. In caso di soccorso, identità mista o modulo
precedente in memoria, escludere la prova. Per ciascuna direzione serve
l’ammissione della coppia completa, compresa la verifica separata della p1.

All’avvio le variabili del [controllo RX](../gate.inc) sono in BSS. La
verifica distingue `rx_profile` da 4 B dall’omonimo da 160 B nella
sezione dati. Usare il riferimento disarmato, 20 per il vettore e 23
per l’offerta su tmpfs. I vecchi parametri dei moduli sono stati rimossi.
Il vettore riguarda il ricevitore RPC nel suo insieme, la cessione è
vincolata all’inode tmpfs scelto. Per il confronto isolare i client,
svuotare e chiudere le connessioni fra i profili, verificare il rilascio
del controllo e separare prima scrittura, riscrittura ed errore.
Resta necessaria la verifica di integrità dei contenuti.

## Come ripetere i controlli?

Dalla directory di questo file con Python 3.11 o successivo, e2fsprogs,
readelf e kmod locali. La verifica pubblica usa solo la ricevuta ridotta.

```bash
python3 -B verify.py "$RICEVUTA"
```

Per il replay privato L è il deposito lab-results, J contiene target e
replica prodotti da [build.sh](../build.sh). Servono gli ingressi di
ETH-06 napi96, hr-softirq-01/a/base, OPT-03 e gli strumenti con impronte
vincolate. Preservare i kit, scegliere una nuova directory di lavoro e
riservare spazio per immagini e confronto in memoria. Usare file regolari
locali. Nessun montaggio e nessuna installazione.

```bash
set -eu
umask 077
export TMPDIR="$J"
C="$L/diag-v3-rx/c"
T=$(mktemp -d "$J/replay.XXXXXXXX")
nice -n 19 python3 -B package_rx.py "$L" "$J" "$T/kit" >"$T/receipt.json"
cmp "$C/receipt.json" "$T/receipt.json"
nice -n 19 python3 -B verify.py "$C/receipt.json" --private "$C/kit" "$T/kit"
```

[verify.py](verify.py) ricostruisce l’intestazione e i CRC, verifica
zImage e DTB SATA-01B e confronta i dieci file su inode distinti. Su entrambe
le p1 la risoluzione locale di kmod a secco, con moduli e indici estratti,
restituisce SUNRPC, grace, lockd e NFSD in quest’ordine. Le otto controprove
pubbliche e le undici private coprono fra l’altro scambi delle coppie,
alterazione di un solo modulo, blocco adiacente occupato, bitmap, CRC e
rientro. I controlli non caricano moduli e non accedono al NAS.
