# Dataset Kirkwood v1

**[GROW-PHY-01](../../../wiki/docs/testing/grow-threshold-01.md#grow-phy-01)** · Il riferimento fisico 1.91 è E256-M16. Dalla radice del simulatore, con OUT nuovo fuori dal repository, eseguire `python3 -B -m growfinal.physical --dataset "$OUT"`. Con `--extract` si verificano anche le fonti della candidata 3fa8a98b in Git. Senza questo flag bastano gli allegati pubblicati sul ramo. Dataset v1 con 43 aperture e 86 finestre applicative, primo MiB e successivi 263. Per le misure NAS usare `matrix.tsv` e `timeline.jsonl` con lo stesso run_id. I contatori comprendono il drenaggio e non si assegnano alle finestre del client. Lo split train raggruppa misure già esaminate, escluse da fit e validazione indipendente. La tabella pubblicata usa il riferimento G512-clean ove presente. G512-rsync è separata e le tre repliche E256-P10 restano fuori dal confronto principale.

**[Letture locali di RAID1-READ-03](../read04/FIRST.md)** · Importare le 14 dosi di sviluppo con `python3 -B -m read04.dataset03 "$OUT"` dalla radice del simulatore. Conservare il gruppo e i divieti di fit e validazione.

La [specifica JSON Schema](../schemas/v1.json) descrive il manifest e ogni riga
dei sei file JSON Lines UTF-8. Il nome della tabella seleziona la definizione
in `$defs`. Il validatore Python usa il sottoinsieme del vocabolario presente
nel file e aggiunge controlli fra tabelle. Richiede solo la libreria standard.
Dalla directory `tools/kirkwood-sim` si può provare l'intero ciclo in directory
temporanee con `python3 -B -m unittest -v tests.test_dataset`.

## Costruzione e verifica

`Campaign.add(scenario, config, run, windows, outcomes, decisions=())` riceve
tre dizionari e tre sequenze di dizionari. Restituisce `run_id`. Il primo
esito globale ha `decision_id=null`. Ogni decisione ha un esito locale separato.
Gli ID di finestre e decisioni sono stringhe uniche nella prova.
I campi opzionali omessi ricevono `null`. Una mappa vuota dichiara che non
ci sono letture in quella categoria. Un valore esplicitamente mancante nelle
mappe numeriche richiede il motivo in `missing_reasons`. Una prova fallita
richiede `stop_reason`. Attribuire `failure_origin` al banco (`bench`),
al dispositivo (`device`) o al modello (`model`) solo in presenza di evidenza.
Altrimenti si conserva `unknown`.

- `c.freeze()` congela e restituisce il piano `run_id → split`. Dopo il
  congelamento non si possono aggiungere prove alla campagna.
- `c.write(directory, git_sha=sha, dirty=False, source_refs=refs, license=lic)`
  valida, salva e restituisce il manifest. Servono lo SHA Git completo,
  lo stato reale del checkout, una lista non vuota di riferimenti pubblici
  e la licenza applicabile. La data UTC automatica può essere fissata con
  `generated_utc` in formato ISO 8601 con suffisso Z.
- `validate(directory)` rilegge le tabelle, ricostruisce i confronti e verifica
  manifest, chiavi, schema, legami, intervalli, unità e digest. Restituisce il
  manifest e solleva `ValueError` per dati incoerenti.
- `export(directory, output_dir)` esegue la stessa verifica prima di scrivere
  `static.jsonl` e `local.jsonl`. Restituisce i due SHA-256. Tenere le campagne
  estese e le viste in una directory esterna a Git configurata dal chiamante.
  La generazione v1 tiene una campagna in memoria.

Le prove [nei test](../tests/test_dataset.py) mostrano l'API con casi sintetici
di successo, arresto del guardiano e mancato progresso. Per i dati fisici
usare `adapters.physical.add_physical(c)` prima del congelamento.

## Identità, misure e provenienza

La codifica canonica usa `json.dumps` con chiavi ordinate, UTF-8, separatori
compatti, valori numerici finiti e nessuna conversione degli assenti in zero.
Gli ID sono SHA-256. Lo scenario comprende seme, traccia e carico. La coppia
comprende scenario, replica, fonte, calibrazione e ipotesi. La prova aggiunge
configurazione, sessione e derivazione, escludendo risultati e split.
Una ripetizione distinta richiede una nuova replica. I file sono riordinati
prima del calcolo dei digest. `dataset_id` copre anche il piano degli split,
lo schema, le fonti e la revisione del generatore. Solo `generated_utc` rimane
fuori dal calcolo. Per confrontare esecuzioni fra commit usare i singoli
`file_hashes`. I digest rilevano alterazioni rispetto al manifest conservato.

I profili derivati indicano `source_run_ids` e `formula_version`.
Le riduzioni fisiche esterne indicano invece la versione della riduzione,
il manifest delle fonti in `assumptions.source`, la sessione e l'indice
`assumptions.window`. I profili ipotetici devono mantenere le loro ipotesi
esplicite e distinte dalle calibrazioni. Il valore di `duration_ns` è la durata
prevista. Nelle campagne fisiche la copertura misurata può oltrepassarla.
Le finestre relative sono disgiunte e semiaperte. Un solo aggregato senza
intervallo può avere entrambi gli estremi nulli, con motivo `interval`.

- I contatori cumulativi sono differenze intere non negative. Usare
  `counter_delta(before, after)` per istantanee comparabili. Un wrap richiede
  `width` in bit, `wraps` osservati e `proof` con il riferimento alla prova.
  La mappa facoltativa `counter_evidence` permette di ricontrollare questi dati
  per nome di contatore. Dopo un reset lasciare il delta mancante. Conservare
  `unhandled` Linux come letture puntuali. `rx_discard` può includere filtri.
- Il manifest riporta unità per campo. I suffissi distinguono ns, ms, us, byte,
  B/s, MiB, KiB, settori da 512 B, percentuali, frazioni e tassi al secondo.
  Gli altri contatori sono conteggi. La CPU per contesto esclude interruzioni
  annidate. La metrica `cpu_ms_MiB` richiede copertura comune e vale
  `(cpu_ns / 1e6) / (useful_bytes / 1048576)`. Il denominatore deve essere
  positivo. Per `rx_p95_ns` indicare `sample_counts.rx` e `percentile_method`.
  La stessa regola vale per gli altri percentili p95 e p99.
- Pubblicare solo riepiloghi già revisionati. I controlli bloccano nomi di
  campi sensibili e indirizzi comuni, senza garantire l'anonimato del testo
  libero. Omettere nomi host, contenuti, credenziali, indirizzi, identificativi
  macchina e catture. Assegnare ordinali locali alla sessione per connessioni
  osservabili. L'adattatore TCP conserva solo la coppia univoca per servizio e
  finestra quando è verificata.

## Due viste per analisi successive

`static.jsonl` mantiene ogni prova con configurazione, finestre, esito e
chiavi per risalire allo scenario. `comparisons.tsv` usa r4 come riferimento
quando presente, altrimenti la prima variante in ordine stabile. A e B sono
identificati dai loro `run_id`. Il delta vale B meno A. Un gruppo singolo resta
nella vista statica. Un valore assente dà una cella vuota. Nessuna media
automatica fra più finestre o fra fonti diverse.

La frontiera di Pareto minimizza CPU e latenza e massimizza throughput ed
equità per coppia di input. Richiede una sola finestra, quattro obiettivi
osservati, successo, integrità e progresso verificati, senza censura.
I record esclusi conservano la causa e `pareto=null`. Il campo `pareto`
indica la frontiera empirica. Il verdetto è più prudente. A parità di carico,
famiglia, configurazione, sessione, split e ipotesi, la variabilità per metrica
è la somma delle escursioni delle due configurazioni fra repliche, variando
seme e traccia. È una regola descrittiva. Per `preferred` occorre non
peggiorare alcun obiettivo e superare la variabilità in almeno uno per ogni
alternativa. Parità esatte danno `tie`, un compromesso fra obiettivi o
evidenza insufficiente dà `abstain`. Una prova senza repliche non dimostra
un vantaggio robusto.

`local.jsonl` ammette solo callback simulate. `features` contiene esclusivamente
lo stato disponibile all'ingresso del poll, `action` la scelta e `label`
l'esito specifico successivo. Usare `provenance` per verifiche e divisione
dei dati. Tenere fuori dalle variabili predittive ID, tempi futuri, verità
interne del simulatore e risultato della finestra globale. Una callback
interrotta conserva un esito censurato.

| Variabile prima del poll | Costo di acquisizione previsto sul Kirkwood |
| --- | --- |
| Bit di lavoro TX, RX e refill | Lettura dello stato software già mantenuto e maschera per bit |
| Buchi RX, OOM, NAPI pianificato | Lettura di contatore o flag già disponibile. Omettere se serve scansionare il ring |
| Ultimi conteggi TX, RX e refill facoltativi | Una memorizzazione per contatore a fine poll, una lettura al poll successivo |

Sono costi in operazioni. I tempi sul dispositivo restano da misurare.
Il confronto TX 16/32/48/64 è offline. `r4` identifica il controllo.
RX resta a 64, il refill segue la variante. Cambiare stadio o credito del
driver richiede una build distinta finché manca un controllo runtime
verificato. La coalescenza Ethernet può essere regolata soltanto in una
campagna separata con rilettura e ripristino. ACK, DMA, protezioni, errori
e integrità restano fuori dalle azioni. Nessuna selezione attiva sul NAS.

## Congelamento prima della calibrazione

Lo split esplicito ha precedenza. In sua assenza il resto modulo 10 dello
SHA-256 canonico della famiglia assegna 0–7 a train, 8 a validation e 9 a
test. Con poche famiglie questa regola può lasciare gruppi vuoti. Le sessioni
fisiche seguono il piano versionato dell'adattatore. Il validatore impedisce
a famiglia, traccia, sessione o derivazione di attraversare gli split.
Congelare gli input prima di tarare. Usare solo train per stime e generatori,
validation per controlli separati e test solo alla valutazione finale.
Per carichi con retroazione conservare generatore, meccanismo e stato iniziale
in `arrival_model` e `assumptions`. Confrontare tracce effettivamente appaiate.

Il confronto futuro fra r4, migliore statica scelta su train, euristica e
albero intero dovrà includere tempi di acquisizione, inferenza e transizione
e una verifica fisica indipendente. Queste viste preparano gli input.
Nessun addestramento o promozione fa parte della fase 4.

## H3 e DIAG v2 sulla 1.91

Da `tools/kirkwood-sim`, con gli oggetti Git di candidate/1.91,
experimental/kirkwood-sim ed experimental/diag-v3-rx disponibili localmente,
eseguire in una nuova directory esterna al checkout

    python3 -B runner.py h3 "$OUT"
    python3 -B runner.py validate "$OUT/dataset"

Il riduttore importa in un processo isolato gli strumenti HR e OPT dei
commit indicati in `diagv3/observations.py`. Non avvia il guest e non richiede
i grezzi privati. Il manifest di `$OUT/v1` identifica i file di ingresso.
`train` qui indica materiale di sviluppo già esaminato. Tutte le righe hanno
`fit_allowed=false`. Le sessioni non forniscono una nuova validazione.
La durata della consegna e i contatori di cornice hanno bordi diversi.
Per questo motivo `cpu_ns` resta nullo anche dove sono disponibili tick.
I dati per direzione nelle prove simultanee condividono il turno indicato
in `assumptions.turn`. Nessuna somma fra direzioni o clock di host diversi.

Una verifica successiva può usare `--closed RECEIPT` in un'altra directory.
Il JSON richiede `p1` (SHA-256 integrale della p1 in esercizio), `supervisor`
(prefisso attestato 78cc266f) e `samples` nello schema OPT-03 cpu-v1.
La ricevuta deve provenire dal responsabile del banco. Il riduttore controlla
gli identificativi dichiarati, i due riferimenti storici invariati e i cinque
bordi della sola nuova misura a dashboard chiusa. Il digest in `receipt:closed`
vincola il file ricevuto, la custodia fisica resta a carico del banco.
I due valori nulli della versione storica rimangono tali in assenza del file.
