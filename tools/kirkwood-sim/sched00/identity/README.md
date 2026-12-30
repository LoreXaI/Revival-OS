# A quale composizione si riferiscono i costi?

SCHED-00 · TS-419P+, Linux 6.12.119. La candidata documentata in
`4734d02` usa il confronto LDMIA e il riuso U. Il costo di 12,852 ms/MiB
deriva dal check isolato U-02 precedente a CTR e MC-14. Il codice di
`buildroot/full-system/storage-maintenance` è identico nei tre riferimenti
REF, U e OPT-01 (albero Git `348dd68e`). La 0009 rimane invariata.

| Riferimento | p1 | Distinzione |
|---|---|---|
| Prima installazione 96 | `5bec08e6` | Coppia NOR `ec53dde3` |
| REF RAID1-OPT-02 · `c2d0cab` | `b4a5403a` | Nota live di raid1 nella misura, nota md-mod disponibile solo in una transizione separata |
| LDMIA-U · `fb45983` | `2e6dee83` | Immagine già osservata nella campagna, confermata all'installazione |
| OPT-01 · `85c4a56` | `f831bdda` | Note md-mod `e2596268` e raid1 `6cbc134a` conservate. Cambiano tx.so, catalogo S1 e libtorrent |
| PHY-01-DIAG v1 | `9e3f6bfd` | Kit offline, senza firma per il dispositivo. DTB 96, raid1 REF, md-mod strumentato |

U e R-U condividono il modulo raid1. La nota di md-mod distingue la
variante R (`8bed48ef`). Le note caricate e gli SHA-256 dei file .ko
sono grandezze distinte. La prova SMB CTR QD1 precede l'installazione
integrata, perciò l'identità di tx.so permette il confronto del codice ma
non predice le prestazioni durante il check.

Conservare DIAG v1 per i replay. Prima di attribuire a LDMIA-U eventi
interni con le sonde S5/S7 occorrerebbe riallineare il kit alla specifica
candidata, inclusi DTB, moduli, radici e ritorno, e misurarne la
perturbazione. Nessuna ricompilazione per il confronto passivo.

## Controllo offline

Da questa directory in un clone con tutti i commit di `identity.json`,
anche se archiviati tramite tag, eseguire `python3 -B verify.py`.
Con `--print` il programma emette la distinta ricostruita. Servono Git,
Python 3 e oggetti locali. Una storia incompleta impedisce il confronto.

Il controllo legge per SHA i file indicati in `sources_sha256`, verifica
le somme degli allegati usati e confronta le cinque finestre del profilo
opt02-v2 con le rispettive fonti e note di caricamento. Gli hash delle p1
e dei binari sono quelli delle distinte e ricevute pubbliche. Una nuova
verifica dei byte originari richiede gli archivi privati.
