# GROW-NATIVE-01 · È sufficiente il marcatore Linux?

[Decisione e confronto](../../../wiki/docs/testing/grow-final-02.md) · [Attivazione e reset](EPISODES.md) · [Sensibilità al client](GOALS.md) · [Oggetti ARM e prova della geometria ambigua](NATIVE_COST.md).

Linux 6.12.119 H3, pagine da 4 KiB, ext4 md0, G512 su 48dbb568. L'unico delta per A è [E256](patches/E256.patch). Per integrazione e rientro seguire [la ricetta congelata](README.md). Non applicare in sequenza le alternative. Nessuna modifica alle immagini distribuite.

## Varianti da riprodurre

* NG e NE ammettono la prima finestra nativa 32/32 al marcatore atteso di ordine zero. Conservano il limite su prev_pos e le verifiche di protezione. Usano finestra reale da 128 pagine e residuo 32 o 64. Al ritiro sul dispositivo d'interesse un limite esplicito impedisce al massimo nativo di trascinare una finestra larga. La forma può però provenire da una lettura ordinaria. Il confronto scalare e il guest ne mostrano il costo in NE.
* In arm.json, `full` è il delta su Linux senza GROW, `delta` comprende anche il ritiro del campo e dei reset sulla candidata. `patch` riguarda il solo oggetto readahead, insufficiente per sostituire l'implementazione completa. In native_cost.json la build aggiuntiva ricompila entrambi gli oggetti contro l'header ripristinato. Per i soli guest strumentati si conserva il campo inattivo della fixture e l'azzeramento di fadvise, senza leggerli per decidere. Il costo si misura sugli oggetti senza sonde.
* M1 è E256 con otto incrementi da 32 pagine invece di 128, il primo MiB protetto come in READ-02. `m1.json` conserva il delta e la misura dell'oggetto. Nessuna selezione basata sui tempi emulati.

## Riproduzione

Dalla radice tools/kirkwood-sim del ramo. Senza archivio privato sono disponibili i controlli sulle riduzioni e il replay del calendario. La ricostruzione delle console richiede gli ingressi privati di [GROW-FINAL-01](README.md), il suo deposito F con watch e i due kernel originali, gli alberi di [Virtio-SCSI](md.md) e la toolchain. Eseguire in una shell a priorità nice 19, un solo guest alla volta.

~~~sh
set -eu
python3 -B -m unittest growfinal.test_native growfinal.test_goals
python3 -B -m growfinal.goals
~~~

~~~sh
set -eu
R=$(realpath "$(git rev-parse --path-format=absolute --git-common-dir)/..")
L="$R/out/lab-results"
F="$L/grow-final-01"
N=$(mktemp -d "$L/grow-native-replay.XXXXXXXX")
PY="$R/out/smb-191-server/env/bin/python"
mkdir -p "$N/scope" "$N/md"
python3 -B -m growfinal.episodes "$F/watch" >"$N/episodes.json"
python3 -B -m growfinal.native objects "$R" "$N/obj" >"$N/arm.json"
python3 -B -m growfinal.native_cost "$R" "$N/arm.json" "$N/review" >"$N/native_cost.json"
python3 -B -m growfinal.alias "$N/review" "$N/native_cost.json" >"$N/alias.json"
for m in NG NE G512 E256; do
    base="$F"
    case "$m" in NG|NE)
        base="$N"
        python3 -B -m growfinal.native build "$R" "$N" "$m"
        "$PY" -B -m growfinal.native_md boot "$R" "$N" "$N/md" "$m" ;;
    esac
    "$PY" -B -m growfinal.previews "$R" "$base" "$N" "$m"
    python3 -B -m growfinal.useful build "$R" "$N/scope" "$m"
    "$PY" -B -m growfinal.useful run "$R" "$N/scope" "$m"
done
python3 -B -m growfinal.native_md report "$N/md" >"$N/md.json"
python3 -B -m growfinal.shorter build "$R" "$N" >"$N/m1.json"
"$PY" -B -m growfinal.shorter run "$R" "$N"
for k in brief use; do
    python3 -B -m growfinal.native_results "$F" "$N" "$k" >"$N/$k.json"
done
~~~

Confrontare proprietà e contenuti. PID, tempi, gare tra worker, unioni delle richieste e ricambio della cache possono cambiare.

## Lettura dei contatori

`brief` aggiunge diciotto dosi ai [34 casi esistenti](README.md). Il numero dopo brief è in KiB tranne 1 e 2, rispettivamente sedici aperture e sedici posizioni in ordine permutato sulla stessa apertura, con 256 KiB a posizione. `extra_KiB` è la differenza fra settori dei membri divisi per due e byte verificati dal lettore principale divisi per 1.024. Comprende metadati e attività concorrente. Può essere negativa a cache parziale. Solo a freddo e in isolamento descrive la coda oltre la dose. `ns` misura tempo trascorso. `self_us` è getrusage cumulativo del processo al termine, compreso il caricamento del riferimento. `counts` include tick di CPU globale del guest a 100 Hz e scansioni della VM, con client e server sulla medesima macchina. Gli intervalli fra MiB includono la verifica dei dati.

`use` separa i primi 117 MiB e il resto per indice di pagina del file da 272 MiB. Le quattro letture locali da 512 KiB verificano la geometria ambigua. In exact si preriscaldano 21 MiB sul server per leggerne 20 da NFS. Long verifica 264 MiB. Shed rilascia dal solo client ogni 8 MiB consumati tramite DONTNEED. Per isolare la domanda, RANDOM solo al client. I conteggi READ reali includono le eventuali frammentazioni. I byte di risposta comprendono 128 B di intestazione per RPC nella fixture.

`first` classifica una sola volta ogni pagina vista nella prima ricerca del batch, per ultimo BIO ext4 registrato prima di quell'osservazione. Assenza di BIO registrato non garantisce assenza di dati. Un batch vuoto classifica solo la prima pagina mancante. Il batch interno al ripiego sincrono non è strumentato, le pagine rimanenti non osservate sono in `unclassified`. La sonda assume la mappatura contigua delle pagine dentro ciascun BIO della fixture. La somma dei tempi in `locks` e `ns` per classe di primo incontro riguarda le chiamate e la loro durata attorno a folio_put_wait_locked. Può comprendere descheduling e sovrapposizioni fra worker. Non misura il tempo recuperabile dal servizio.

`jobs` conta BIO ext4 per pagina iniziale, `sectors` ripartisce per singola pagina. `repeat` conta pagine nuovamente sottoposte. `skip` indica una pagina già presente durante la preallocazione, `skipped_marker` i casi in cui coincide col punto da marcare. `alloc` conta fallimenti di filemap_alloc_folio nel percorso strumentato e `insert` solo -ENOMEM all'inserimento. Gli eventi sono conteggi separati. Un fallimento non attribuisce da solo la successiva attesa. Le sonde vivono solo nel guest UP di laboratorio e alterano memoria e temporizzazione.
