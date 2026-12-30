# DIAG-V3 · Il tetto segue il file servito da NFSD?

**Sì, sul guest ARM926 a 128 MiB il profilo cambia le pagine residenti oltre il consumo e torna al riferimento sulla stessa apertura NFSD.** Il client può anticipare altre richieste. Una sospensione dei rinnovi sul server non svuota il lavoro in volo. Nessuna misura di prestazione fisica o promozione.

Sei avvii nuovi, zImage RA b79282fc Linux 6.12.119, RAID1 metadata 1.0 su due dischi temporanei da 64 MiB. Stesso [kit RA](../README.md), file di 40 MiB, parole verificate per posizione, letture applicative da 64 KiB. Scheda di rete assente. Il timeout di eth0 all’avvio è quello previsto dalla fixture. [Risultati anonimi](../../../../../wiki/docs/testing/evidence/diag-v3/v2/ra.json) con digest degli ingressi, dei kit generati e delle console private.

## NFSD su loopback

BDI di md0 fisso a 1.024 KiB prima dell’apertura, NFSv3 TCP, due worker, mount N256, cinque stadi continui sullo stesso file. La misura con mincore sul file ext4 locale conta le pagine residenti da 4 KiB nelle successive 512 dopo 100 ms. Le colonne dei tetti sono riportate per modalità, anche quando si inverte l’ordine. Il punto finale di nfs coincide con EOF e non offre pagine osservabili. Gli altri due giri misurano il ritorno a 36 MiB e verificano poi gli ultimi 4 MiB.

| Caso | Ordine KiB | REF 8 MiB | 128 | 256 | Pausa 32 MiB | REF 36 MiB | READ |
|---|---|---:|---:|---:|---:|---:|---:|
| nfs, RANDOM client | 128 poi 256 | 480 | 32 | 96 | 0 | n.d. | 640 |
| reverse, RANDOM client | 256 poi 128 | 480 | 32 | 96 | 0 | 480 | 640 |
| ordinary, client senza consiglio | 128 poi 256 | 480 | 64 | 128 | 32 | 512 | 320 |

I due tetti si osservano dopo 16 e 24 MiB. In ogni avvio le acquisizioni nella filecache coincidono con i READ, una sola allocazione e nessun rilascio ai bordi. La media utile è 64 o 128 KiB per RPC. La taglia effettiva di ogni singola RPC rimane ignota. Il client ordinario mostra altri 19 ingressi sul bersaglio fra la lettura del contatore in pausa e quella a modo zero. Sono compatibili con attività concorrente prima del disarmo. Il campionamento non localizza ogni richiesta. Le pagine residenti includono le ammissioni precedenti e la lettura utile per il client. Il tetto di anticipo non limita tutta la residenza. Il valore 512 satura la finestra osservata.

## Controlli locali

Con BDI a 128 KiB, modalità crescita e cache svuotata fra i casi locali.

- Cambio BDI a 256 KiB dopo due concessioni e ritorno a 128 KiB. Il conflitto continua a bloccare la crescita fino al disarmo. Nuova sessione con contatori azzerati.
- SEQUENTIAL su 18 MiB e RANDOM sui successivi 2 MiB non ottengono crescita. NORMAL con WILLNEED su 1 MiB e altri 20 MiB letti concede due finestre. I due ultimi consigli non sono isolati tra loro.
- Seconda apertura in un altro processo sullo stesso inode, 18 turni da 1 MiB per lettore dopo 2 MiB iniziali del primo. Le regioni sono disgiunte. Il controllo registra 145 ingressi da altra apertura e quattro concessioni. Le barriere verificano il progresso di entrambi, senza misurare sovrapposizione fisica o equità.
- Con 76 MiB e poi 92 MiB anonimi, toccati e riletti pagina per pagina, si osservano 23 concessioni. A 92 MiB i delta globali sono 7.123 scansioni kswapd, 368 dirette, 6.912 e 368 pagine recuperate, 36 refault file, zero OOM kill. MemAvailable a fine lettura vale 17.428 KiB. Il profilo non impone un veto automatico al reclaim. Restano necessari i criteri esterni di arresto. Nessuna inferenza sui tempi o sul minimo di memoria raggiunto.
- SIGKILL del custode dopo quattro concessioni a 20 MiB. Il padre conserva l’apertura dati, riapre il controllo in REF e legge altri 4 MiB con 32 pagine residenti future. Al riarmo i successivi 4 MiB non ottengono concessioni. La morte avviene fra letture, senza provare la revoca degli I/O ammessi.

## EIO confermato nel guest

Solo nel disco sacrificabile di eio, ext4 a blocchi da 4 KiB. FIEMAP localizza la pagina a 8 MiB, dopo verifica degli offset nulli dei membri. Il controllo scrive e rilegge otto settori da 512 B in bad_blocks di entrambi i membri sintetici. pread restituisce EIO. Sullo stesso descrittore i 20 MiB sani da 12 a 32 MiB sono integri, 322 interruzioni su altrettanti ingressi cumulativi, nessuna crescita, 16 pagine future. DONTNEED sul tratto sano e NORMAL precedono una seconda lettura integra con quattro concessioni. Il risultato è compatibile con la riduzione per errore di mm/filemap.c. Non misura direttamente ra_pages.

L’errore riguarda entrambi i membri nella mappa MD. Nessun guasto del controller SCSI emulato, recupero, riscrittura o qualifica del retry su specchio singolo. Ogni avvio ripristina il BDI e arresta md0. Il supporto sintetico viene distrutto alla chiusura del guest. Non eseguire le fixture interne su dischi reali.

## Replay

Da questa directory. Senza archivio la verifica pubblica salta solo il confronto con le console. Il deposito privato originale è out/lab-results/diag-v3/c/ra-final.

```sh
python3 -B test_closure.py
V3_RA_RAW="$ARCHIVE" python3 -B test_closure.py
python3 -B reduce.py "$ARCHIVE" | diff -u ../../../../../wiki/docs/testing/evidence/diag-v3/v2/ra.json -
```

Per una nuova qualifica usare solo una finestra offline autorizzata. Rispettare gli ingressi del [kit originale](../README.md) e un nuovo deposito. Il wrapper QEMU locale 1b1bc461 esegue qemu-system-arm d2414235. La prima raccolta ha verificato i digest anche dopo il lancio. La ricetta ora li controlla prima di avviare il guest. I sei kit rigenerati coincidono byte per byte con quelli della raccolta. I nuovi log e alcuni contatori dipendono dall’esecuzione.

```sh
set -eu
umask 077
export TMPDIR="$(mktemp -d /dev/shm/ra-final.XXXXXXXX)"
mkdir "$NEW"
for k in nfs local eio reverse pressure ordinary
do
    nice -n 19 sh run.sh "$k" "$NEW/${k}1" "$candidate" "$images" "$qemu" "$kernel" "$cc"
done
nice -n 19 python3 -B reduce.py "$NEW" > "$NEW/observed.json"
```
