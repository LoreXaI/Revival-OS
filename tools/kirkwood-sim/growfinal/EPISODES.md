# GROW-FINAL-02 · Persistenza del credito su ARM926

Il [riduttore](episodes.py) verifica i quattro boot lunghi di GROW-FINAL-01 contro le [impronte di acquisizione](../../../wiki/docs/testing/evidence/grow-final-01/v1/guest.json). Non richiede nuovi guest. Ricostruisce le 16 sequenze dai record EV delle console e confronta le posizioni di concessione e la durata con la riduzione originale. I contatori di dispositivo e VM sono ripresi da quella riduzione per l'intera dose. La sonda è in mm/readahead.c e non traccia ogni singola pagina con la sua storia di I/O e reclaim.

## Che cosa interrompe la crescita

Ogni dose osserva un solo stato di apertura lato server o locale. Nel guest a 256 MiB il lettore verifica tutti i 264 MiB utili con [long.c](long.c). NFS su loopback condivide la RAM fra client e server, il consiglio RANDOM è sul client. I 117 MiB sono il taglio storico per leggere i risultati e non una soglia nel codice.

Nelle 12 dosi NFS si contano 38 interruzioni del credito maturo. **Tutte e 38** passano da G a S con lo stesso worker, prev_pos alla pagina richiesta e credito azzerato all'evento seguente. In 36 casi req è inferiore a 16 pagine. 37 ingressi precedono il prossimo marcatore atteso, uno è in corrispondenza esatta. 17 riguardano il residuo della finestra precedente, 21 l'ultima finestra nominale. Né il cambio di worker né il superamento del marcatore spiegano da soli questi arresti. In nessuna delle 16 dosi compaiono i rami espliciti U, M o L di indisponibilità, identità del device o protezioni finali, compreso il veto di memoria.

In filemap_get_pages il batch vuoto porta alla richiesta sincrona. In page_cache_sync_ra il credito viene ritirato prima di procedere. La correzione della coppia invertita agisce durante l'accumulo e non ripara queste interruzioni a credito maturo. La sonda non dimostra se la pagina interessata sia stata saltata in emissione, espulsa o divenuta indisponibile per un'altra causa. I contatori globali della VM non identificano la pagina.

Il costo strutturale è nella ripartenza. Dopo il taglio le 12 dosi NFS perdono credito positivo 250 volte su ingresso sincrono S e 20 su marcatore inatteso X, includendo il credito ancora in formazione. Un evento C accredita 32 pagine. Ne servono 128 consecutivi nel percorso regolare, poi un altro marcatore per emettere G. In G512 long128 la migliore serie residua è 127 e non si rientra mai dopo la prima perdita. In G512-R si rientra tre volte dopo 7.840, 14.358 e 8.947 pagine dal relativo S.

## NFS ordinato da 128 KiB

| Variante | Serie di G consecutive nella dose | Primo S dopo G, pagina | C dopo il taglio / migliore serie | MiB utili in finestre larghe sui 147 finali | ms/MiB prima → dopo | I/O membri totali |
|---|---|---:|---:|---:|---:|---:|
| G512 | 231 | 33601 | 1016 / 127 | 14,75 | 26,02 → 28,14 | 1481 |
| G512-R | 202, 16, 1, 1 | 29953 | 1075 / 128 | 9,25 | 26,15 → 28,75 | 1496 |
| E256 | 200, 1, 3, 7, 4 | 29610 | 1096 / 128 | 7,50 | 26,36 → 28,88 | 1510 |
| E256-R | 188 | 28077 | 1129 / 127 | 0 | 26,85 → 29,17 | 1606 |

La copertura è l'unione degli intervalli nominali di 128 pagine intersecata con i byte richiesti. A parità di ordine, sul percorso locale si contano 635, 635, 733 e 637 letture complessive dei membri. I tempi riguardano avanzamento applicativo nel guest. Le posizioni EV sono indici di pagina lato server. I due tagli non implicano simultaneità, né dimostrano un costo temporale del singolo reset sul Kirkwood.

## Replay

Da tools/kirkwood-sim nel laboratorio con gli archivi privati disponibili.

~~~sh
R=$(realpath "$(git rev-parse --path-format=absolute --git-common-dir)/..")
L="$R/out/lab-results"
nice -n 19 python3 -B -m growfinal.episodes "$L/grow-final-01/watch" | cmp - "$L/grow-final-02/episodes.json"
~~~

Rotte di verifica in episodes.json. Ogni grants contiene il primo e ultimo marcatore, il numero di rinnovi inclusa l'ammissione, l'eventuale loss e la distanza fino alla nuova concessione oppure alla fine della prova censurata. Increments riporta indice, lunghezza della serie, credito entrante e ramo successivo. Lost_increments contabilizza gli incrementi persi a credito immaturo nel segmento di reset anche se maturati prima del taglio.
