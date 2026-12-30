# Dove si ferma GROW512?

**Qualifica funzionale ARM926 di DIAG-V3 su Linux 6.12.119.**
Con BDI md0 a 128 KiB il modo 3 riceve concessioni anche su NFSD
loopback. Al limite di EOF la finestra richiede 160 pagine residue.
Tre avvii da QEMU senza scheda di rete, 128 MiB RAM, due membri
sintetici da 64 MiB in RAID1 metadata 1.0, ext4, pagine da 4096 B,
zImage `f1c18d77`. Nessun risultato fisico o decisione di promozione.

## Controlli

Il [kit RA](../../ra/README.md) verifica ogni parola secondo la posizione.
Le letture applicative sono di 64 KiB, con controllo separato della coda.
Un contatore di concessioni misura decisioni del selettore prima delle
allocazioni. La residenza è misurata sul file locale con mincore dopo
100 ms nelle 512 pagine oltre il consumo.

* **local**. La modalità 4 viene rifiutata. Restano l'esclusione HR,
  il secondo controllo escluso e il disarmo su SIGKILL del custode,
  ora nel modo 3. Modo 1 invariato con 8 concessioni a 24 MiB.
  Il passaggio diretto 1→3 restituisce EBUSY. Nel modo 3, zero concessioni
  sia allo stop a 16 MiB sia dopo due tratti da 10 MiB con salto di 2 MiB
  e 4 MiB da una seconda apertura. Quest'ultima conta 32 ingressi.
  Fino a 36 MiB si osservano 40 concessioni, prima pagina 4128.
  Dopo disarmo, 32 pagine residenti oltre 38 MiB. Una lettura separata
  fino a 40 MiB registra 47 concessioni. Le richieste che le attraversano
  iniziano alle pagine 4128, 4256 e così via fino a 10016, passo 128.
  Solo la prima posizione del marcatore è esportata direttamente.
* **boundary**. Sullo stesso inode troncato prima di armare, cache fredda
  tra i casi, 46 concessioni prima di leggere dalla pagina 10016.
  Con file di 10176 pagine il contatore sale a 47, con 10175 resta 46.
  Il margine di 160 pagine equivale a 32 più 128. Verificati coda,
  lunghezza, lettura a EOF e rientro. Il controllo a granularità di
  byte è separato nel programma host del selettore.
* **nfs**. NFSv3 TCP RO, due worker, rsize 262144 B, client ordinario.
  Sono osservati 320 READ, 320 trasmissioni, zero timeout, 320 acquisizioni
  e una sola allocazione nella filecache di NFSD, senza rilasci ai bordi.
  I 128 KiB medi utili per READ non determinano le singole taglie.
  A 16 MiB zero concessioni, a 36 MiB 22 e prima pagina 6528. Residenza
  a 16, 36 e 38 MiB rispettivamente 64, 160 e 64 pagine. Il client può
  anticipare richieste. Una concessione non garantisce il completamento
  e il disarmo non annulla il lavoro già inviato. Contatore fermo a 22
  dopo disarmo e fino a EOF. Alla riattivazione i contatori ripartono
  da zero. Ripristinati max_block_size 16384 e BDI 128 KiB.

L'attesa di eth0 finisce col timeout previsto nella fixture senza NIC.
I guest usano solo immagini provvisorie. Il test locale e quello NFS
hanno condiviso parte della finestra host, senza confronti di durata.

## Riproduzione

Dalla presente directory, per leggere le console private e gli ingressi
dei tre kit e confrontare il derivato, senza ripetere gli avvii.

```sh
python3 -B reduce.py "$ARCHIVE" | cmp - "$ARCHIVE/guest.json"
```

Per una nuova qualifica usare i percorsi della fixture RA storica,
immagini verificate, nuovo deposito e una finestra di laboratorio
autorizzata. Il launcher richiede la radice della candidata per leggere
i due script fissati da digest. Il controllo degli ingressi riusa
`ra/closure/verify_ra_inputs.py` con il solo pin del kernel sostituito.
La verifica finale ha anche confrontato i tre kit rigenerati con quelli
usati dal guest. Il controllo esplicito del pin atteso nello script
di lancio è stato aggiunto dopo le prove, già eseguite confrontando il
digest con quello consegnato dal costruttore.

```sh
set -eu
umask 077
export TMPDIR="$(mktemp -d /dev/shm/grow512-guest.XXXXXXXX)"
mkdir "$NEW"
pin=f1c18d77efa6f5fc7b84c5f4b0fc6a5d2a8ec5e842f46bb3bf93e140e1879a69
nice -n 19 python3 -B prepare.py
for k in local nfs boundary
do
    nice -n 19 sh run.sh "$k" "$NEW/$k" "$pin" "$candidate" "$images" "$qemu" "$kernel" "$cc"
done
nice -n 19 python3 -B reduce.py "$NEW" >"$NEW/guest.json"
```

Le console, i contatori e i tempi di mountstats dipendono dall'esecuzione.
Gli script interni dei guest contengono operazioni riservate ai dispositivi
sintetici e non vanno eseguiti sulla macchina ospite.
