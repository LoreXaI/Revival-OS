# Quale immagine sottoporre a revisione?

RX2-BBL è la sorella sperimentale di RX1. Ha un solo controllore e una sola
selezione per volta. Con RX2 si possono distinguere allineamento, adozione,
copia breve e sincronizzazione. La scelta richiede anche il collaudo del
ritorno della RootFS1. Non scambiare gli artefatti con RX1, V3-TX o TX-RA.

Il [dossier](../../../wiki/docs/testing/diag-v3-rx.md) e il [piano](../PLAN.md)
distinguono candidata, laboratorio ARM926, Kirkwood e banco di B.
Linux 6.12.119 H3 ordinaria, derivata da 1fb35a12 con contenuto di kernel
e buildroot invariato fino a f1eec6b7. Composizione con la p1 BBL di
6c6458af, separata da candidate/1.91. Nessuna modifica a budget, moderazione,
timer, MD128, RAID1, SATA o servizi. Tutti i selettori sono spenti al boot.

## Come si riproduce il lotto?

Da tools/diag-v3-rx dopo la [preparazione del primo kit](../README.md).
R e K sono le radici assolute del progetto e del simulatore ed5657d4.
L indica l'archivio privato out/lab-results. J e N sono nuove directory
private eseguibili su tmpfs, N direttamente in /dev/shm, E un deposito
nuovo. Concordare spazio RAM, inode, priorità nice 19 e finestra con A e B.
Non usare le build originali come directory di uscita. Le copie di lavoro
Kirkwood derivano separatamente dalla stessa base compilata H3. Durante
lo sviluppo il controllo della porta è stato ricompilato dopo l'aggiunta
del notifier. Qui la composizione applica subito il controllo finale.

```bash
set -euo pipefail
umask 077
export R K L J N E
export G="$R/out/worktrees/raid1-opt-02/tools/raid1-opt-02/guest"
for b in guest target replica; do
    bash rx2/stage.sh "$N/$b" "$b"
    python3 -B rx2/apply.py "$N/$b/src"
    bash build.sh "$N/$b" "$b"
done
bash rx2/inspect.sh "$E/inspect"
for item in stress:overlap ab:overlap-ab ba:overlap-ba pair:pair short:short mixed:mixed errors:errors drain:drain; do
    bash rx2/guest.sh "$E/${item%:*}" "${item#*:}"
done
python3 -B rx2/pressure.py "$E"
python3 -B rx2/faults.py "$E" build
RX_KERNEL="$E/refill-guest" bash rx2/guest.sh "$E/refill2" refill
RX_KERNEL="$E/retry-guest" bash rx2/guest.sh "$E/retry" retry
python3 -B rx2/faults.py "$E" check
```

Impostare `W="$N"` per [confezionamento e ritorno](../pack2/README.md).
La [prova software DMA](../dma2/README.md) confronta il codice ARM con
la copia già esercitata. Per [ext4](../ext42/README.md) usare il guest di N
e destinazioni nuove. Il lanciatore riutilizza la stessa fixture in una
directory privata distinta per la pressione. I nomi sono etichette nuove
nel deposito ext42. Avviare una sola macchina per volta.

```bash
TMPDIR=$(mktemp -d /dev/shm/extload.XXXXXXXX) python3 -B rx2/ext-pressure.py newpair "$N/guest"
TMPDIR=$(mktemp -d /dev/shm/extload.XXXXXXXX) python3 -B rx2/ext-pressure.py newtight "$N/guest" tight
```

Per riprodurre le riduzioni archiviate, P è out/lab-results/diag-v3-rx/c,
E è P/v2. Conservare manifesti e console completi nel deposito privato.
Il riduttore richiede i sigilli delle prove originali, comprese le esclusioni.
I nuovi avvii possono avere durate, firme, ordine delle pagine e contatori
diversi. Usare il percorso delle nuove prove al posto delle etichette
storiche nel confronto, mai sovrascrivere una prova già acquisita.

```bash
python3 -B rx2/pressure.py "$E" | cmp - "$E/stress-public.json"
python3 -B rx2/replay.py "$P" | cmp - "$E/checks.json"
python3 -B rx2/faults.py "$E" check | cmp - "$E/rpc.json"
python3 -B ext42/replay.py "$P/ext42" | cmp - "$P/ext42/summary.json"
python3 -B pack2/verify_rx2.py "$E/receipt.json"
(cd dma2 && python3 -B replay.py --verify)
```

## Cosa controlla la pressione?

In ogni giro i due processi aprono lo stesso file via NFS prima della
barriera. Scrivono ciascuno 3 MiB con O_DIRECT e O_SYNC a offset 0 e 1 MiB,
con richieste di 256 KiB. La sovrapposizione logica è di 2 MiB.
Il padre legge un secondo file, attende entrambi, controlla il contenuto di
ogni parola sulla vista locale e remota, quindi tronca. È ammesso uno dei
due produttori per pagina condivisa, con giro e offset corretti. Questo
controllo non dimostra l'atomicità di una WRITE di 256 KiB o l'esecuzione
contemporanea di due sezioni critiche. Ogni pagina anonima occupata viene
toccata e ricontrollata prima di munmap. MemAvailable è una stima del guest.

Su tmpfs il secondo lettore percorre 8 MiB a giro. La prima esposizione
riserva MemAvailable meno 20 MiB, le due successive 169 MiB fissi con
ordine inverso. Zero blocchi dopo ogni troncamento e nessun OOM sono
necessari. Un aumento degli allocstall richiede un confronto a carico
identico anche senza pressione prima della promozione.
Su ext4 il lettore ripete otto volte i 256 KiB del file di controllo.
Seguono prima scrittura, riscrittura e verifica del contenuto persistente.
I 28 MiB di margine nominale non garantiscono reclaim. Il controllo
separato con 12 MiB di margine verifica i contatori durante il lavoro.
La prima preparazione load1 è esclusa. Una riga della fixture riscriveva
la dimensione del blocco a NFSD attivo e il kernel ha opposto EBUSY.
Il generatore ora importa solo la funzione di osservazione.

## Sequenza ridotta proposta a B

1. A verifica [tutti e tre gli elementi e la loro inversa](../pack2/README.md).
   B rilegge l'installato. Servono verifica separata dei writer, salvataggi,
   soccorso indipendente dal nuovo ext4, confronto completo delle riletture
   e attestazione di note e moduli realmente residenti. Restano vietate
   transizioni basate sui soli nomi dei file. Un solo boot RX2 se ammesso.
   Altrimenti preservare RX1 con la sua coppia, oppure rientrare in H3.
2. Confrontare H3 puro e RX2 inattiva a condizioni uguali. Controllare
   servizi, memoria, I/O, MAC, RX128/TX512, N256 e identità del volume.
   Due esposizioni di riferimento con A/A e sonde minime. Sospendere
   su anomalie, errori di contenuto o mancato rientro. Non imputare a
   23, 25 o 32 i costi della strumentazione comune.
3. Il supervisore di B custodisce stdin del [controllore](control.c)
   compilato con inspect.sh. Nessun altro utilizzatore di NFSD o del
   trasporto SUNRPC in prova. Richiedere zero worker prima di armare
   e dopo il drenaggio, console separata e scadenza esterna inferiore
   ai 120 secondi di emergenza. Attendere ARMED del profilo richiesto.
   Per chiudere, smontare il client, fermare i worker, inviare Q, richiedere
   DISARMED e uscita zero. Perdita del custode o timeout annullano il
   lotto. La chiusura dell'ultimo fd blocca nuove offerte e attende le
   registrazioni attive. I record TCP parziali conservano il layout già
   deciso. Chiudere connessioni e riprovare zero da nuova apertura.
4. Su tmpfs privata, file nuovo e poi riscrittura sul medesimo inode,
   controllore con argomenti modo e file. Usare 0/20/23/23/20/0,
   due worker, dose uguale con fsync, verifica separata e contatori
   prima e dopo. Cominciare con 16 MiB più 37 B. Allungare solo se RAM
   e custodia lo consentono. Il modo 20 modifica il vettore sul trasporto,
   la cessione è circoscritta all'inode nei soli 23 e 25.
5. Con NFSD a riposo e porta di prova isolata, confronto H3, zero, 31
   e solo dopo 32 in ordini opposti. Zero qui significa controllore chiuso.
   Per 31 e 32 passare modo e nome interfaccia. Prima pacchetti brevi,
   poi ACK durante TX e controllo con dati grandi. Scartare se il delta
   copied è nullo o se cambiano ifindex, carrier, MTU, configurazione,
   stato del driver o dei contatori. A traffico fermo inviare Q e verificare
   disarmo e contatori. Il drenaggio NAPI non dimostra l’arresto del DMA.
   Ripetere solo se [proprietà e ciclo del ring](../dma2/README.md)
   sono verificabili. Mai provare il vecchio RX-SYNC sullo SKB estensibile.
6. Solo su volume sintetico isolato autorizzato, confronto 0/20/25/25/20/0.
   Il controllore richiede anche 9:31 e UUID 5a72d149-ccea-40f5-85d5-f176f4e3e5aa.
   Servono ext4 a blocchi 4 KiB, journal ordered, delalloc, RAID sano e
   inattivo rispetto a manutenzione e altri servizi, file regolare vuoto
   0600 di utente non root, singolo link, nessuna mappatura né accesso
   estraneo. Verificare anche la provenienza dei membri e del mount.
   Il solo numero MD o UUID non sostituisce la custodia. Nessun cambio
   di UUID su un volume esistente. Su errore rileggere il prefisso prima
   di decidere qualsiasi retry. Nessuna iniezione sul NAS.
7. Applicare i criteri del piano. Usare [exposure.py](../exposure.py)
   solo su finestre valide, tenere separati i contatori di CB128.
   Registrare CPU/MiB, banda, p99, fsync, allocstall, refault, RAM,
   writeback, progressione di un secondo servizio, IRQ, softirq, NAPI
   se disponibile, ritrasmissioni, DSACK, TLP, RTO, scarti e contenuto
   alle due estremità. Nessuna composizione simultanea. Ritornare alla
   terna H3 validata e verificare filesystem, servizi e profili iniziali.
