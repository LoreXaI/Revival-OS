# RX2 su ext4 e RAID1 in ARM926

Il profilo 25 ha ceduto pagine al solo inode autorizzato nel guest. Le due
riscritture sono passate per la copia. Un errore dopo la cessione può
lasciare dati visibili anche quando la chiamata del client fallisce.
L'esperimento copre Linux 6.12.119-opt01 su VersatilePB con 256 MiB,
NFSv3 TCP in loopback, due worker, N256, ext4 a blocchi di 4096 byte con
journal ordered e delalloc, RAID1 LDMIA-U metadata 1.0 su due dischi
sintetici. Il guest usa md0 9:0, UUID di prova e nessuna NIC esterna.
La guardia fisica per MD, i costi sul Kirkwood e il MAC restano fuori prova.

## Evidenze e separazione delle versioni

| Avvio | Immagine | Riscontro |
|---|---|---|
| g1 | 0bbbc2cb iniziale | Degrado successivo all'armamento, 4096 adozioni, riscrittura 0, recovery e contenuti verificati. |
| g2 | 0bbbc2cb iniziale | STOP durante l'ultimo braccio. Drenaggio incompleto, escluso per intero. |
| g3 | 4b8516a9 finale | Ordine 0/20/25/25/20/0. I due 25 adottano 3966 pagine ciascuno su 4096 offerte al primo invio. Zero adozioni su riscritture, altro inode e riferimenti. |
| g4 | 6f10d568 da finale | ENOSPC forzato dopo l'adozione. Zero del folio, dati ripristinati in una pagina privata, un retry, un errore interno. 3902 adozioni, contenuto intero corretto. |
| g5 | 27e92033 da finale | EIO forzato dopo il primo write_end riuscito a offset zero. O_DIRECT di 256 KiB restituisce −1 con errno 5. Resta esattamente il primo blocco di 4096 byte. |
| g6 | 4b8516a9 finale | Come g1, medesimo esito. |
| g7 | nessun avvio | Collisione fra import Python, risolta prima di g8. |
| g8 | 4b8516a9 finale, due avvii | Profilo 25, 4096 adozioni, 65 WRITE e un COMMIT. Dopo SIGKILL del processo QEMU e replay del journal, prefisso confermato integro e coda assente. |

I due guest con guasto forzato hanno gli stessi sei moduli del guest finale.
Il primo riusa il patch guest-fault di ASYM-01. Il secondo altera una sola
volta lo stato restituito da write_end a generic_perform_write, quando il
folio è già sbloccato. La sonda legge solo gli scalari locali. Queste
iniezioni controllano il recupero dei riferimenti e la propagazione
dell'errore nel percorso specifico. L'errore EIO rappresenta la consegna
posticipata di uno stato negativo, senza simulare un disco guasto. Il
conteggio delle adozioni riguarda il trasferimento di proprietà e può
includere una pagina per cui si osserva poi un errore.

Il controller sorgente ha SHA-256
`1861102167bd8324234f33e76be7d04a0fb3db75080b3475c58251fc2e3bce29`.
Su g1 e g3–g6 si verificano rifiuti di dispositivo, UUID e hard link
nel controller, permessi, UID root e file già popolato al comando kernel.
Il controller verifica inoltre direttamente il rifiuto kernel di UUID
e minor alterati. La morte del proprietario precede il riarmo a zero.
Per ogni profilo si prova prima un file diverso sullo stesso filesystem.
Gli invii ordinari usano 16 MiB + 37 byte con identificatore distinto
per posizione e generazione, controllo client e server, fsync e chiusura.
Il controllo EIO legge lato server la lunghezza esatta e il contenuto.
Dopo drenaggio, i controlli comprendono ripristino N32, rifiuto di cambio
a servizio attivo, e2fsck -fn, rimontaggio RO, check e repair con zero
mismatch, riassemblaggio RO, seconda lettura ed e2fsck. Il file payload
indipendente resta integro.

Per g1 e g6 si marca guasto e si rimuove sdc3 dopo l'armamento e prima
delle WRITE. Le scritture completano su [U_]. Solo dopo il disarmo si
riaggiunge sdc3 con verifica di recover e [UU]. Sul banco restano
indispensabili le esclusioni di degrado e recovery, perché la selezione
di inode, dispositivo e UUID da sola lascia operare il profilo dopo
il degrado.

G8 riusa esattamente sonda dati, taglio e recupero di [RX1](../ext4/).
La coda di 262161 byte segue la conferma di 16777253 byte da fsync.
Si interrompe QEMU dopo la scrittura della coda senza fsync. La prima
lettura dopo il journal e la seconda dopo riassemblaggio RO con noload
verificano ciascun byte e la lunghezza. La prova ammette anche un prefisso
corretto della coda. I due membri originali restano immutati e il recupero
opera su copie. Il risultato riguarda un singolo taglio software e non
stabilisce la durata fisica al venir meno dell'alimentazione.

## Verifica senza nuovi avvii

Dalla directory corrente, con D uguale al deposito privato
`out/lab-results/diag-v3-rx/c/ext42`, eseguire

```sh
python3 -B replay.py "$D" | cmp - "$D/summary.json"
```

Il riduttore ricontrolla le trascrizioni, gli ingressi dichiarati, i sei
moduli comuni, i profili, i contatori e le evidenze di restituzione.
Il riepilogo conserva unicamente digest, condizioni e valori derivati.
Gli eventi di implementazione sono in ordine eligible, ok, cache, error,
noslot. Le prime due colonne contano pagine. La console e i manifesti
integrali restano nel deposito privato. Per le riproduzioni servono gli
ingressi locali attestati di ASYM-01 e RAID1-OPT-01/02.

## Riproduzione di laboratorio in una nuova finestra

Usare un checkout di prova con lo stesso controller, il kernel finale
ARM926 preparato dal responsabile, il percorso R della radice principale,
G corrispondente a `out/worktrees/raid1-opt-02/tools/raid1-opt-02/guest`,
TMPDIR privato nuovo da `mktemp -d /dev/shm/rx-ext42.XXXXXXXX` e priorità
nice 19. Il deposito D deve esistere. I nomi degli avvii devono essere
nuovi. Il riduttore storico usa le etichette della tabella.

```sh
export R G TMPDIR
umask 077
mkdir "$TMPDIR/reference" "$TMPDIR/twins"
cp "$guest"/native "$guest"/*.ko "$guest/src/.config" "$TMPDIR/reference/"
cp -a "$guest/src" "$TMPDIR/twins/src"
bash twins.sh
python3 -B test_guest.py pair pair2 "$TMPDIR/reference" 4b8516a9fd0d488a5e24e904acef08341be01c567954c9db40c8b806c631c104
python3 -B test_guest.py enospc space2 "$TMPDIR/enospc" 6f10d56853d6f4e622afdefbec8482937372b46dd6bdb9ae5190df025a0e1e1d
python3 -B test_guest.py eio io2 "$TMPDIR/eio" 27e920338def43a8fbe54cca0487eb2d3fa29f8129a645d204816a547c0ce5b0
python3 -B test_guest.py degraded degraded2 "$TMPDIR/reference" 4b8516a9fd0d488a5e24e904acef08341be01c567954c9db40c8b806c631c104
python3 -B crash.py cut cut2 "$TMPDIR/reference"
python3 -B crash.py replay cut2 "$TMPDIR/reference"
```

Verificare lo spazio prima del taglio. In questa esecuzione è stata
rilasciata la sola copia di lavoro privata dei sorgenti dopo aver
ricontrollato il ripristino dei file e conservato le immagini distinte.
Non usare i due kernel con iniezione fuori da questi guest. I launcher
non richiedono rete esterna né dispositivi host.
