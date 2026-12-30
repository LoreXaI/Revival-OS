# RAID1-BBL-02 · Migrazione su membri sintetici ARM926

**mdadm 4.3 può uscire con codice zero dopo aver aggiornato un solo
membro.** Nel guest i due guasti indipendenti di scrittura del
superblocco hanno lasciato un array avviato RO con due membri e la
riserva BBL presente su uno solo. Dopo lo stop occorre rileggere entrambi
i dispositivi e confrontarli con l'archivio precedente. L'esito di
`reconcile` può essere `mixed` anche con entrambi i checksum validi.
`verify` ha rifiutato entrambi i casi.

Prova funzionale del ramo sperimentale, base `2c7ac27`, main offline
`cde24dfb`, 18 avvii. Per il comportamento applicativo e la decisione di
rilascio valgono le verifiche di integrazione del responsabile del ramo.
Nessuna interazione con il NAS. Le operazioni MD qui descritte riguardano
solo i dischi sintetici del guest. I frammenti shell sono ingressi di
`guest.py`, da non eseguire sul PC.

## Banco ed esiti

Riutilizzo dei controlli di [BBL-01](../../raid1-bbl-01/README.md)
e dei launcher ARM926 OPT-01/02. VersatilePB con 256 MiB e rete assente.
La p1 LCD `2dbe2c52` è la root in sola lettura. Le copie private dei dischi
hanno la partizione 3 a LBA 2048, settori da 512 B e offset dati MD zero.
L'immagine ext4 misura 65400 KiB e contiene un file di 8 MiB con SHA noto.
Linux 6.12.119-opt01 `c6462750` con modulo LDMIA-U per le prove ordinarie.
Le sei prove con errore usano il kernel G13 `0617104b` con RAID1 incorporato,
selettore disattivato per i dati e Virtio-SCSI. Il campo storico tag del
launcher rimane LDMIA-U anche quando il modulo non viene caricato.

| Geometria | Settori array | data_size | super_offset | Margine dopo data_size |
|---|---:|---:|---:|---:|
| seed1, creata da mdadm | 130800 | 131040 | 131056 | 16 |
| exact, adattata alla relazione fra grandezze QNAP | 130800 | 130800 | 131056 | 256 |
| wide, sparse con dimensioni logiche QNAP | 3903891112 | 3903891112 | 3903891368 | 256 |

Le ultime due coppie partono dagli stessi membri sintetici fermati.
`sparse.py` adegua la geometria, riscrive il checksum e conserva il
filesystem piccolo. La lunghezza sintetica wide di 3903891384 settori
soddisfa il posizionamento desiderato. Non è una misura dei limiti
fisici della partizione. Non c'è stato un resync di 2 TB.

- **seed1** crea la coppia 1.0 senza bitmap e rimuove la riserva automatica
  con `--update=no-bbl` solo sulla fixture appena creata. Confermati dati,
  array pulito e assenza di BBL. Questa preparazione non è un rollback.
- **m1, exact-migrate, wide-migrate** eseguono
  `mdadm --assemble --readonly --update=bbl` sui due membri, verificano
  readonly, idle e degraded 0, fermano, riassemblano normalmente,
  controllano e2fsck -fn, mount ro,noload, SHA del file e Health, poi
  fermano. Il campo after passa da 256 a 248 in tutti i casi. La riserva
  di 512 voci è a −8 settori e Feature Map resta zero. Per questa coppia
  differiscono solo i byte 186, 188–191, 216 e 218 relativi al superblocco,
  tra capacità, offset e checksum. Il controllo ammette l'intero campo del
  checksum e verifica il calcolo. UUID MD, identità membro, ruoli, eventi,
  UUID ext4, dati e zona log vuota rimangono invariati.
- **fd1** usa i descrittori 6 e 7 aperti in lettura e scrittura e i nomi
  /proc/self/fd/6 e 7. **again** ripete su una copia già predisposta.
  **resume0, resume1** combinano rispettivamente ruolo 0 o ruolo 1
  predisposto con il peer originario. Tutti arrivano allo stesso contenuto
  finale di m1. Queste combinazioni modellano una scrittura completata per
  intero su un solo membro. Non riproducono un settore parzialmente scritto.
- **meta1** esercita la CLI sul profilo wide con descrittori, archivio in
  ordine inverso e tre rifiuti previsti. **reconcile0, reconcile1** usano
  l'archivio sintetico anteriore e i due stati misti. In entrambi i casi
  la CLI rifiuta verify e un nuovo save prima della ripresa esplicita nella
  fixture, poi restituisce ready. **rw1** conferma che un vero mount RW
  con scrittura e sync porta entrambi i resync_offset a zero. Il piano
  conserva token e UUID, la cattura esclusiva fallisce a caldo e riesce
  dopo umount e stop. Il ritardo di safe mode di 20 secondi stabilizza
  solo questa finestra sintetica.
- **sb0, sb1** iniettano EIO persistente al settore disco 133104 su un
  ruolo alla volta. Il trace riporta due WRITE di un settore, la console
  individua il dispositivo in errore e mdadm avverte che non ha riscritto
  il superblocco. Entrambi i comandi terminano con rc 0. I dischi del
  ruolo interessato conservano esattamente lo stato precedente, i peer
  quello aggiornato. Nessuna seconda scrittura applicativa su questi casi.

Le revisioni della CLI sono distinte. Sorgente ed ELF hanno rispettivamente
prefissi `0b49fc99` e `07bdc6a1` per meta1, `9b157fcf` e `b10c598a` per
reconcile e sb, `d705626e` e `e5c4f1ae` per rw1. Il binario è stato aggiunto
al kit del guest. I risultati non attestano ogni revisione successiva della
CLI o dell'orchestrazione.

## Errore di scrittura sui dati

Si usa il blocco ext4 4096 libero nella fixture exact, mai montata durante
l'iniezione. La scrittura di 4096 byte al settore MD 32768 corrisponde al
settore disco 34816. Dopo sync e scarto cache si confrontano separatamente
il peer, il membro in errore e il contenuto letto da MD, poi si ripete la
lettura dopo assemblaggio RO. La dicitura DIRECT-READ-OK nel log indica
il caso sul membro e il confronto effettuato con dd, senza O_DIRECT.
In tutti i casi i 4096 byte del peer e del percorso MD corrispondono al
riferimento, quelli del componente in errore differiscono. e2fsck e SHA
del file indipendente passano.

| EIO persistente | Senza riserva iniziale | Dopo migrazione |
|---|---|---|
| d-exact e d-exact-migrate, membro attivo | Membro disattivato, degraded 1, classificatore BBL unknown | Retry per settore, [UU], un settore a rischio ancora registrato dopo il riassemblaggio |
| r-exact e r-exact-migrate, ricambio nuovo durante recovery | [UU], 1920 settori a rischio sul ricambio | [UU], stessi 1920 settori a rischio sul ricambio |

Il ricambio nuovo riceve la riserva in entrambi i casi. Il trace riproduce
una WRITE di 1920 settori, inizialmente quindici tratti di 128, dopo il
riassemblaggio tre di 512 e uno di 384. Il caso che isola il beneficio
della migrazione è quello sul membro attivo. Gli intervalli registrati
permettono di circoscrivere il danno. Il settore guasto resta servito da
una sola copia. I flag transitori spariscono al riassemblaggio, il rischio
rimane. Queste prove non equivalgono a una prova di perdita di alimentazione
o di resistenza fisica dei dischi.

## Replay senza nuovi avvii

Dalla directory corrente, D è il deposito privato
`out/lab-results/raid1-bbl-02/c/md`. L'unico estratto JSON destinato alla
pubblicazione è `report-v1.json`. Console, trace, ricette generate, ricevute
ed immagini dei membri restano nel deposito privato. La directory
direct-exact è esclusa per collisione degli import prima di avviare QEMU.
Le due immagini del ricambio temporaneo vengono rilasciate dal launcher
al termine dei rispettivi guest. Il confronto dei contenuti è registrato
nella console. Le guardie iniziali nei frammenti shell duplicano il
controllo del launcher storico contro l'esecuzione fuori dal guest.

```sh
python3 -B replay.py "$D" | cmp - "$D/report-v1.json"
BBL02_LOG="$D" python3 -B test_replay.py -v
```

Per ogni membro della migrazione il riduttore legge superblocco, riserva,
UUID del filesystem e soli extent allocati. Il campo sparse_except_super è
SHA256 di lunghezza in byte, poi per ciascuna pagina non nulla di 4096 B,
esclusa la pagina del superblocco, posizione in byte e contenuto in ordine
crescente. Lunghezza e posizione sono interi little-endian a 64 bit.
Il limite è 72 MiB di extent per file e si richiedono SEEK_DATA e SEEK_HOLE.
Evitare copie o hash integrali delle immagini wide.

## Riproduzione di laboratorio

In una nuova finestra dedicata usare l'ambiente di BBL-01, con LAB pari
alla directory out, V contenente la copia attestata degli strumenti e
del kernel G13, C pari a `lab-results/diag-v3/a/plan/lcd/preview/candidate.ext4`
sotto LAB e N destinazione privata nuova. Impostare TMPDIR in N. Le
sorgenti storiche in LAB sono di sola lettura. Ogni comando avvia al più
un guest e usa copie indipendenti. La p1 è collegata readonly.

```sh
umask 077
mkdir "$N"
export TMPDIR="$N"
run_guest() { python3 -B guest.py "$LAB" "$V" "$C" "$@"; }
run_guest "$N/seed1" seed.sh
run_guest "$N/m1" migrate.sh "$N/seed1"
run_guest "$N/fd1" fd.sh "$N/seed1"
run_guest "$N/again" migrate.sh "$N/m1"
python3 -B sparse.py "$N/seed1" "$N/exact" short
python3 -B sparse.py "$N/seed1" "$N/wide" wide
for profile in exact wide; do
    run_guest "$N/$profile-migrate" migrate.sh "$N/$profile"
done
for i in 0 1; do
    j=$((1-i))
    mkdir "$N/mixed$i"
    cp --sparse=always "$N/m1/member$i" "$N/seed1/member$j" "$N/mixed$i/"
    run_guest "$N/resume$i" migrate.sh "$N/mixed$i"
done
```

Per gli ingressi aggiuntivi
compilare storage-bbl-meta.c con il wrapper ARM di BBL-01, C11, -O2 e
-lcrypto. N/extra, extra2 ed extra4 contengono solo l'eseguibile delle
rispettive revisioni. N/extra3 aggiunge all'eseguibile di extra2 i file
manifest, role0.bin e role1.bin della CLI host compilata in modalità
BBL_META_FIXTURE, generati con save sulle due partizioni estratte dal
nuovo seed1 (inizio 2048, lunghezza 131072 settori). Non riusare i token
della prova storica su una coppia diversa.

```sh
run_guest "$N/meta1" meta.sh "$N/wide" "$N/extra"
run_guest "$N/rw1" rw.sh "$N/exact" "$N/extra4"
for i in 0 1; do
    run_guest "$N/reconcile$i" reconcile.sh "$N/mixed$i" "$N/extra3"
    python3 -B fault.py "$LAB" "$V" "$C" "$N/sb$i" "$N/exact" "$N/extra2" "sb$i"
done
for source in exact exact-migrate; do
    python3 -B fault.py "$LAB" "$V" "$C" "$N/d-$source" "$N/$source" "$N/extra" direct
    python3 -B fault.py "$LAB" "$V" "$C" "$N/r-$source" "$N/$source" "$N/extra" recover
done
python3 -B replay.py "$N"
```

Per una nuova esecuzione verificare il blocco libero con debugfs testb
sulla copia ext4 estratta da exact prima delle iniezioni. Cambiano UUID e
digest. Il riduttore richiede i binari storici riportati nell'estratto.
