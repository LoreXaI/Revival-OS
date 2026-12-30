# Il selettore nativo alimenta due fronti?

Solo sviluppo nel guest UP, nessuna modifica dei kernel di destinazione.
Il ramo di scelta di Linux 6.12.119 conserva le decisioni originali con
read_region_kb a zero. La sonda aggiunge il motivo esplicito, non lo deduce
dalla quantità di lavoro dei membri. Il controllo meccanico rigioca la
scelta con i valori letti subito dopo, prima di update_read_sectors.
Una completion può intervenire tra il confronto e lo snapshot. Contare le
divergenze e conservare il motivo diretto. Sequenziale ha precedenza su
inattivo e vicinanza. Il ramo di abbandono della sequenza lunga richiede
Nonrot, qui escluso. Il bit RR è calcolato dal primo settore MD del BIO.

## Ipotesi e veti

Ripetere la geometria di rr/matrix.py del primo lotto. Il vecchio
conteggio per membro non contiene una cronologia. Il riuso del percorso
LSI riguarda solo il confronto sano. Le prove con errori sono separate su
Virtio-SCSI. Due avvii distinti, ordine diretto e inverso, file ext4 di
40 MiB, verifica per posizione su 32 MiB, pread da 64 KiB, 128 MiB di
RAM, cache pagine rilasciata prima di ogni dose. Le due letture dirette
preparatorie con RR a 4096 fissano le posizioni iniziali nello stesso modo
per tutti i casi. Verificare anche la posizione logica con FIEMAP, senza
attribuire ai metadati una lettura solo perché esterna al file.

- single procede in ordine. split alterna tratti da 1 MiB tra due
  aperture autonome a distanza di 16 MiB. Stesso insieme utile, diversa
  domanda. Un lettore che deve consegnare in ordine richiederebbe inoltre
  ricomposizione o cache. Nessun beneficio gratuito presunto.
- stream usa il solo comando di crescita già qualificato su MD128, dopo
  almeno 16 MiB. MD512 e MD1024 sono controlli globali separati.
  Il riferimento di orizzonte lungo è MD8192. RR da 4 MiB è l'unica
  variante di scelta nel confronto.
- Per ammettere i dati esigere identità di tutti i byte, ruoli e ordini
  previsti, nessuna mancanza o duplicazione di intervalli utili,
  nessun errore o troncamento dell'osservatore, emissioni e rientri
  accoppiati, settori MD e SCSI concordi, contatori verificati.
  Confrontare prima a uguale consumo e medesima impronta speculativa.
  Un cambiamento dei settori o delle pagine future costituisce un costo.
- Per sostenere la tesi di parallelismo nativo equivalente chiedere due
  membri utilmente attivi anche oltre l'avvio, concorrenza SCSI utile
  stabile nei due ordini, assenza di aumento dello spreco a parità di
  domanda e previsione HDD compatibile con continuità e completamento.
  Non promuovere RR sulla sola ripartizione o su tempi del guest.

## Riproduzione

Usare le basi in sola lettura della [procedura V3](../README.md), con
BASE che indica la directory contenente guest/src e guest/obj. Usare il
nome originale registrato da Kbuild. Scegliere X privato nuovo e TMPDIR
in tmpfs. Predisporre lo stesso ambiente di cross-compilazione e QA,
CC e R come nel kit V3. Dalla directory diagv3 eseguire

```sh
python3 -B fronts/build.py "$BASE" "$X/front"
python3 -B fronts/review.py ../../../wiki/docs/testing/evidence/diag-v3/v2
```

L'ultimo comando usa il registro pubblico,
senza guest. Il replay deve essere esatto. Una nuova esecuzione genera
tempi, geometrie ext4 e impronte proprie.

## Registro anonimo

Una riga di events.json contiene tempo ns relativo all'avvio delle pread,
fase, settore MD, settori, membro, motivo o stato e flag. Le sole decisioni
includono poi le coppie next_seq_sect, head_position e nr_pending.
Fasi 1 decisione, 2 invio del clone MD, 3 callback, 4 consegna al driver
SCSI, 5 scsi_done. Un rifiuto 6 invalida la serie. Motivi 1 sequenziale,
2 minimo con membro inattivo, 3 distanza minima, 4 RR. Bit 0 REQ_META,
bit 1 REQ_RAHEAD al livello MD. Extent espressi come settore logico,
fisico, lunghezza, flag. Gli indirizzi di SCSI sono normalizzati
sottraendo 2048 settori della partizione. Nessun dato del NAS.

I due integrali usano rispettivamente invio e completamento MD e
SCSI. La sovrapposizione è l'intersezione dei tempi con almeno una
richiesta pendente per membro divisa per la relativa unione. La versione
utile include una richiesta se copre almeno un settore consumato.
Un comando misto conta per tutta la sua durata, senza costruire tempi
fittizi per i singoli settori. phase riporta per ogni quarto da 8 MiB
di lavoro utile emesso i settori utili assegnati ai due membri, l'unione
e l'intersezione in ns. Il comando è attribuito al quarto del primo
settore utile emesso, i tempi al quarto dell'ultima emissione utile.
Nessuna equivalenza fra periodi pendenti nel driver SCSI e servizio
fisico dei piatti. Osservatore in memoria, esportazione dopo drenaggio,
impatto temporale non sottratto.
## Controllo decisivo con ext4 quieto

Le letture preliminari f03/f04 e i01–10 non fanno graduatoria. f01/f02
interrotte al richiamo prima delle dosi. Le prime matrici hanno identificato
scritture ritardate di ext4, spostamenti di head_position e, anche dopo
rimontaggio RO, letture esterne al file di prova al primo accesso.
Le ricevute complete restano nel deposito privato. La serie pubblica usa
interguest.py per tutti i casi, compreso il controllo nativo. È un secondo
kernel osservato, con lo stesso raid1.c e scsi_lib.c del primo e la sola
variazione del ramo V3_GROW in mm/readahead.c. Nessun aggiornamento
dell'immagine confezionata. Le scritture del parametro privato del guest
avvengono soltanto dopo drenaggio e a controllo spento. Nessuna ABI proposta.

Il controllo quiet inizializza ext4, lo rimonta RO, esegue un passaggio
di preparazione non misurato e rilascia la cache dati prima delle letture
dirette di allineamento. Si preservano i metadati in RAM. Nessun settore
scritto sui membri nelle dosi ammesse, posizioni iniziali [808,9000],
nr_pending nullo, settori letti tutti mappati a file, nessuna duplicazione
utile. Il reset riporta il parametro d'ordine e il selettore a zero. Il
tempo processo include il verificatore, il globale è quantizzato a 10 ms,
le latenze riguardano le singole pread da 64 KiB senza confronto dei byte.
I due ordini verificano la ripetibilità del meccanismo e restano descrittivi
per i tempi. Nessuna taratura sulle prestazioni del guest.

L'ordine 0 conserva una richiesta alla page cache. Gli ordini 1 e 4 usano
quattro parti lineari, gli ordini 2 e 3 usano 0,128,64,192 pagine. Soltanto
3 e 4 tengono il plug aperto sull'intera concessione. Ogni parte ha un
iteratore proprio, soltanto l'ultima imposta l'anticipo di 32 pagine. Il
primo marcatore di crescita è a pagina 4128 e i nuovi dati iniziano a 4160.
Il controllo delle riduzioni individuali è quello di V3_GROW, con uscita
anticipata tra parti se il limite cambia o una parte viene allocata solo
parzialmente. Le prove EIO non coprono una riduzione concorrente nel mezzo
di una stessa concessione. Il kernel wide è separato e varia solo la
lunghezza di una concessione in un guest dedicato, in accordo con la
progressione del marcatore logico. A ogni nuova dose riparte da 256.
Nessuna variazione al selettore o al codice della sonda.

Con le basi già preparate sopra usare il seguente percorso per rigenerare
gli estratti pubblici del lotto ammesso. X e NEW sono
directory esterne. Non riutilizzare i nomi di un lotto precedente.

```sh
set -eu
python3 -B fronts/interbuild.py "$X/front" "$X/inter"
python3 -B fronts/interbuild.py "$X/front" "$X/wide" wide
run_front_guest() {
    label=$1
    kernel=$2
    driver=$3
    shift 3
    mkdir "$X/log-$label"
    python3 -B "fronts/$driver.py" "$X/$label" "$@" "$R" \
      "$R/out/smb-191-release/images" "$QA" \
      "$X/$kernel/obj/arch/arm/boot/zImage" "$CC" >"$X/log-$label/host.log" 2>&1
    cp -a "$X/$label/run/." "$X/log-$label/"
}
run_front_guest i11 inter interguest 0 quiet-regular
run_front_guest i12 inter interguest 1 quiet-regular
run_front_guest i13 inter interguest 0 quiet-cut
run_front_guest i14 inter interguest 1 quiet-frag
run_front_guest i15 inter interguest 0 quiet-native
run_front_guest i16 inter interguest 1 quiet-native
run_front_guest w01 wide wide 0
run_front_guest w02 wide wide 1
python3 -B fronts/review.py "$NEW" "$X/inter/build.json" "$X/log-i15" "$X/log-i16"
python3 -B fronts/interreview.py "$NEW" "$X/inter/build.json" "$X/log-i11" "$X/log-i12" "$X/log-i13" "$X/log-i14"
python3 -B fronts/order_model.py "$NEW" --write
python3 -B fronts/wideaudit.py "$NEW" "$X/wide/build.json" "$X/log-w01" "$X/log-w02"
python3 -B fronts/test_fronts.py
```

Il replay pubblico copre la logica sui registri congelati. I test avversi
rifiutano perdita di eventi, orologi regressivi, contatori incoerenti,
membro errato, esiti di I/O falliti, campioni incompleti e variazioni di
stato, geometria e ordine. Per una nuova esecuzione non imporre il primo
LBA storico come risultato generale. Si ricava da FIEMAP.

order_model.py isola le sedici concessioni da 1 MiB, inclusa la coda
speculativa. I comandi SCSI osservati entrano in FIFO per membro, tutti
disponibili subito dentro una concessione e con barriera fra concessioni.
Ogni discontinuità fisica costa da 0 a 12 ms, anche se il supporto può
mascherarla. Prima posizione libera per un membro mai usato. I 50 µs per
comando sono un'ipotesi comune. La somma dei massimi dei due tempi è un
costo di servizio ipotetico, senza contesa sul bus, velocità del client,
latenza CPU o costo del secondo lettore. Non è banda NFS.
