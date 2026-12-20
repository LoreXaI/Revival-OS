# Scambio K5 v1 sul ramo Ethernet

[Contratto del simulatore](https://github.com/LoreXaI/Revival-OS/tree/2655d80febe4cf5ee96dab98f1dac6f8235f7ab0/tools/kirkwood-sim/contracts/k5-v1) · [Esportatore](../tools/ethernet/k5_export.py) · [Test locali](../tools/ethernet/test_k5_export.py)

## Blocco pause

[pause-02](pause-02/manifest.json) · [Risultati Samba](https://github.com/LoreXaI/Revival-OS/blob/5d164ba993f3ce40127950156b5f9f7c9586ff15/docs/evidence/v1.91-rc1/smb-k5-physical.md) · [Riduzioni per caso](https://github.com/LoreXaI/Revival-OS/blob/5d164ba993f3ce40127950156b5f9f7c9586ff15/docs/evidence/v1.91-rc1/smb-server-data/k5-physical/pause.tsv)

**Usare solo `pause-02` per l'analisi di questo blocco.** Sostituisce [pause-01](pause-01/manifest.json) senza aggiungere repliche. Il test locale verifica l'uguaglianza di tutti i campi originali e delle righe TCP.

Due GET isolati e dodici prove miste. Tutte le 14 finestre hanno raggiunto il termine previsto con verifica del prefisso ricevuto. Le copie SMB sono censurate. In ognuno dei sette GET a 256 KiB il file verificato include altri 262.144 B oltre il termine utile. Totale escluso 1.835.008 B. Le 24 coppie TCP nelle prove miste hanno continuità verificata. Le 258 richieste dashboard risultano valide. Il controllo di proiezione conserva entrambi i percentili e i tre vettori IRQ per ogni finestra.

In `r1-3` erano già residenti 399 pagine NFS su 196.608. Le altre tredici finestre riportano cache iniziale fredda. Il contatore netdev `tx_bytes` diminuisce tra le letture in `r1-6`, `r1-10` e `r1-13`. I valori puntuali restano visibili. Non viene stimato un delta in assenza di una prova del riporto.

Nel caso `r1-10` i tick indicano 63,180 s di CPU su un intervallo stimato di 63,155 s. Le due istantanee hanno ampiezza 100 e 110 ms. Il valore resta in `counter_busy_ns`, con `cpu_ns` nullo e motivo `ticks_exceed_interval`.

## Blocco soglie

[threshold-01](threshold-01/manifest.json) · [Risultati Samba](https://github.com/LoreXaI/Revival-OS/blob/ae2b47e6cb6abc49f2306351bc0dcc47e77dab10/docs/evidence/v1.91-rc1/smb-k5-physical.md) · [Riduzioni](https://github.com/LoreXaI/Revival-OS/blob/ae2b47e6cb6abc49f2306351bc0dcc47e77dab10/docs/evidence/v1.91-rc1/smb-server-data/k5-physical/threshold.tsv) · [Messaggi osservati in GET separati](https://github.com/LoreXaI/Revival-OS/blob/ae2b47e6cb6abc49f2306351bc0dcc47e77dab10/docs/evidence/v1.91-rc1/smb-server-data/k5-physical/threshold-wire.json)

Tre finestre SMB esclusive e tre miste con NFS libero, tutte a cache fredda. Sono disponibili sei coppie TCP e 87 campioni dashboard validi. In `r2-4` il contatore netdev `tx_bytes` diminuisce. Anche qui i dati pubblicati si limitano alle letture puntuali.

I tre GET supplementari da 16 MiB sono distinti dalle misure temporizzate. Il confronto con la riduzione Samba conferma istogrammi e residui. Sottraendo 80 B per messaggio si ricostruiscono esattamente i byte verificati in ciascun GET. Le dimensioni osservate lasciano aperta l'identità del provider. SHA-256 della riduzione degli istogrammi `3984afb80a9e71a8721044f108551a5aca7e9619494e03e77ef42d9d98317ca5`.

[threshold-replicate-01](threshold-replicate-01/manifest.json) · [Due coppie a NFS libero](https://github.com/LoreXaI/Revival-OS/blob/5fc315f0f9c0e619e512fcfbd22941d65b9c92d3/docs/evidence/v1.91-rc1/smb-k5-physical.md) · [Dati per caso](https://github.com/LoreXaI/Revival-OS/blob/5fc315f0f9c0e619e512fcfbd22941d65b9c92d3/docs/evidence/v1.91-rc1/smb-server-data/k5-physical/threshold-replicate.tsv)

Le quattro repliche da 60 secondi sono distinte dalla prima esplorazione e dalla riserva prospettica. Due coppie 120 e 128 KiB in ordine inverso, otto coppie TCP e 80 risposte dashboard valide. Cache iniziale fredda. Il contatore netdev `tx_bytes` diminuisce in `r5-1` e `r5-4`. La [verifica indipendente degli estremi](https://github.com/LoreXaI/Revival-OS/blob/5a8ebd66f9b23cf487c33c128cbf4c6cab9c24cd/tools/kirkwood-sim/adapters/k5_snapshots.py) conferma l'assenza di sovrapposizioni sui tre intervalli registrati e la corrispondenza dei delta pubblicati.

## Copertura RX su SSH

Il [pacchetto rx-01](rx-01/manifest.json), collegato al [rapporto Ethernet](https://github.com/LoreXaI/Revival-OS/blob/4105cd7632e522b191b0a221b08f44cb7ad84cf6/docs/evidence/v1.91-rc1/kernel-k5-rx-ssh.md), conserva tre righe per due trasferimenti verificati. Il primo tentativo `r4-0` si è interrotto prima del trasferimento per uscita 255 della lettura SSH. Sono conservati i due campioni IRQ e il campione di salute, ordinati per ricezione sul client e seguiti dai marcatori di chiusura. Gli estremi applicativi sono ignoti e i byte trasferiti non sono stimati. Il manifest distingue lo script di quel tentativo da quello usato per il rilancio.

| Prova | MiB verso il NAS | MiB dal NAS | RX elaborati | Refill riusciti | Scarti MAC | Campioni dashboard | Mediana e massimo, ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| RX | 64 | 0 | 48.605 | 48.605 | 14 | 9 | 1.086,83 e 1.306,15 |
| Bidirezionale | 64 | 64 | 56.618 | 56.618 | 6 | 12 | 1.201,01 e 1.726,47 |

Nessun incremento di overrun o refill falliti. L'uguaglianza dei conteggi di RX e refill tra gli estremi non misura eventuali deficit transitori. La durata del campionamento non consente di stimare percentili estremi.

## Riserva prospettica

[validation-01](validation-01/manifest.json) · [Rapporto Samba](https://github.com/LoreXaI/Revival-OS/blob/c682a2ec9c0e429eb563d31c1bfe7e877f58e7a2/docs/evidence/v1.91-rc1/smb-k5-holdout.md) · [Quattro finestre](https://github.com/LoreXaI/Revival-OS/blob/c682a2ec9c0e429eb563d31c1bfe7e877f58e7a2/docs/evidence/v1.91-rc1/smb-server-data/k5-physical/validation.tsv)

Sessione s3 riservata alla valutazione. Le quattro finestre da 60 secondi rispettano il piano congelato. Gli intervalli applicativi, quelli dei contatori di sistema e quelli Ethernet sono disgiunti dalle sessioni precedenti nei rispettivi domini. Le otto coppie TCP e gli 80 campioni dashboard sono disponibili. Il primo caso esclude 262.144 B dal denominatore utile. In `r3-2` erano residenti 564 pagine NFS su 196.608. Questa osservazione è inclusa con `cold_start=false`.

In `r3-4` la CPU cumulativa ammonta a 62,150 s. La distanza fra i punti medi delle istantanee è 62,135 s e le due letture durano 60 e 130 ms. La differenza di 15 ms resta visibile con `counter_busy_ns=62150000000`, tick originali, `cpu_ns=null` e motivo `ticks_exceed_interval`. Nella stessa finestra il contatore netdev `tx_bytes` diminuisce. Si conservano entrambi gli estremi senza attribuire la regressione a una causa specifica.

## Fixture ETH-T0

[eth-t0-model-01](eth-t0-model-01/manifest.json) contiene **otto poll inventati**. La fonte è la [fixture del decodificatore](https://github.com/LoreXaI/Revival-OS/blob/35fd328f47e91cc4a025f7d33ac393b4cdebc062/docs/evidence/v1.91-rc1/tools/ethernet/eth-t0/synthetic.jsonl). Escludere questo pacchetto da taratura e stime fisiche. Il riepilogo è la somma degli otto esempi, incluso un poll a budget zero. Il budget 64 della finestra è quello nominale. Il secondo esempio conserva la scrittura dopo un esito negativo di completamento.

- `complete_result_ns` segue il ritorno di NAPI. `tail_ns` è il limite interno della sonda. Uscita esterna e IRQ sovrapposti rimangono ignoti. `rearm_ns` indica la scrittura MMIO. L'effetto elettrico non è osservabile qui.
- `main_ns` ed `ext_ns` riportano le letture effettivamente rappresentate nella fixture. Le liste vuote indicano zero letture nel caso modellato. I flag `no_rearm_*` conservano il motivo del decodificatore. `complete_calls` conta le richieste, `refill_failed` i fallimenti. I tentativi della fixture sommano successi e fallimenti.

## Qualifica e riproduzione

Dalla radice del repository, con Python 3.10 o successivo e i commit indicati disponibili localmente, i comandi seguenti generano solo directory temporanee. L'esportatore rifiuta una destinazione già presente. Il controllo locale ammette i soli profili del produttore B. Il secondo controllo usa il codice esportato dal ramo simulatore, inclusa la sua fixture di riferimento.

```sh
set -eu
OUT=$(mktemp -d)
E=docs/evidence/v1.91-rc1
K="$E/tools/ethernet/k5_export.py"
python3 -B "$E/tools/ethernet/test_k5_export.py"
python3 -B "$K" fixture "$OUT/eth-t0-model-01"
diff -r "$OUT/eth-t0-model-01" "$E/k5-exchange/eth-t0-model-01"
python3 -B "$K" historical "$OUT/historical-01"
mkdir "$OUT/sim"
git archive 2655d80febe4cf5ee96dab98f1dac6f8235f7ab0:tools/kirkwood-sim | tar -xf - -C "$OUT/sim"
(cd "$OUT/sim"
 python3 -B -m adapters.k5_exchange contracts/k5-v1/fixture
 python3 -B -m adapters.k5_exchange "$OUT/eth-t0-model-01"
 python3 -B -m adapters.k5_exchange "$OUT/historical-01")
```

La prova `historical` usa le sole [tabelle pubblicate a 5ae6103](https://github.com/LoreXaI/Revival-OS/tree/5ae610359aea6580335a93343b0538ef2c437ac5/docs/evidence/v1.91-rc1/smb-server-data/ethernet-c-series) di coalescenza C2. In questo test `acquisition_sha` punta alla revisione delle riduzioni anonime. `build_sha` identifica la sezione kernel `.notes`. Il profilo dei due controller riprende il [riferimento r4](https://github.com/LoreXaI/Revival-OS/blob/16f0401fae4cf247e626e9d286f1d2ab44a0ad4f/docs/evidence/v1.91-rc1/sata-mv/hardware.md), senza una nuova verifica per finestra. **Il pacchetto temporaneo non va aggiunto all'importazione storica di A.**

Il test copre 42 finestre ammesse, 840 risposte dashboard e 84 coppie TCP. Gli arresti fuori dalle tabelle rimangono nel [rapporto della serie C](../kernel-mv643xx-c-series-results.md). La durata utile e quella dei socket sono disponibili, gli estremi restano nulli. Nessun recupero di CPU, IRQ o tempi NAPI dai rapporti pubblicati. `censored` registra il limite programmato SMB. Il riduttore richiede che i byte verificati coincidano con quelli ricostruiti da durata e tasso utile.

## Semantica delle misure

Gli identificativi dei flussi sono ordinali locali alla finestra. `bytes_delta` deriva da TCP_INFO bytes_sent, `retrans_delta` da total_retrans in segmenti, `bytes_retrans` da bytes_retrans. `elapsed_ns` descrive solo i due campioni TCP dello stesso socket. Cambio di socket, ambiguità o regressione dei contatori escludono i delta. Nessuna identità del socket è esportata.

`mac_frames` conta i buoni frame MAC TX. `tx_descriptors` conta i descrittori recuperati. `rx_processed` e `refill_success` sono due contatori distinti. `rx_discard` può includere scarti di filtro. La CPU cumulativa include softirq. Il rapporto CPU/MiB richiede identità di clock, estremi e copertura utile. `storage` mantiene l'array e i membri su righe separate con settori da 512 B. Un vettore SATA si conta una volta sola. Una porta locale non identifica una baia. Il controller integrato privo di driver resta distinto dal 7042.

## Finestre C2 di fase 5

[Lettore locale dei casi](../tools/ethernet/k5_cases.py) per il profilo `pause-02`. Il coordinatore indica la cartella privata del blocco chiuso, il commit delle riduzioni Samba e una destinazione nuova. Il lettore ignora autenticazione, file delle copie e contenuti di rete. Elabora soltanto gli aggregati numerici e gli esiti previsti. Prima di pubblicare si controllano la corrispondenza con il registro del banco e l'importazione dal simulatore.

```sh
python3 -B "$E/tools/ethernet/k5_cases.py" pause-02 "$CASES" "$OUT/pause-02" --samba-sha "$SAMBA_SHA"
python3 -B "$K" validate "$OUT/pause-02"
PYTHONPATH="$OUT/sim" python3 -B "$E/tools/ethernet/check_k5_projection.py" "$OUT/pause-02"
```

Il [controllo di proiezione](../tools/ethernet/check_k5_projection.py) verifica che il dataset v1 conservi esito, motivo di arresto, copertura e campioni della dashboard con metodo e percentili originali. Il campo `percentile_method` indica il metodo su ogni finestra SMB di fase 5. Nel test storico la fonte non indica il metodo completo e i percentili restano disponibili soltanto nel pacchetto K5.

Per una fase interrotta prima della chiusura del record serve il motivo dal registro, per esempio `--stop 3 irq_limit`. Se il registro non permette di stabilire la causa, `--stop 3 cause_unavailable` registra una finestra incompleta con questa limitazione. Una fase ancora aperta senza indicazione di arresto blocca l'esportazione. Il motivo esplicito ha precedenza e `smb_status` conserva separatamente l'esito del processo. Lo stato `success` richiede i digest dei byte utili e ammette una copia censurata al termine programmato. I byte aggiuntivi nel file locale sono in `smb_post_cutoff_bytes`. Un timeout resta tale anche quando il digest del prefisso ricevuto è valido.

### Provenienza e convenzioni

- `acquisition_sha` identifica la parte pubblica usata per l'acquisizione, il [guardiano Ethernet](https://github.com/LoreXaI/Revival-OS/blob/5ae610359aea6580335a93343b0538ef2c437ac5/docs/evidence/v1.91-rc1/tools/ethernet/guard/ethernet_guard.py). `guard_version` è il suo SHA-256. `runner_sha256` copre lo script privato di orchestrazione del blocco. `samba_sha` identifica le riduzioni sul ramo Samba. `build_sha` e `dtb_sha` sono rispettivamente SHA-256 di `/sys/kernel/notes` e `/sys/firmware/fdt`.
- Il controllo B1 ha osservato un unico vettore storage, 35 per il 7042, e il vettore 30 per Ethernet. L'associazione del delta aggregato storage al 35 vale solo per questo avvio. Il riscontro sullo stesso avvio ha identificato un unico vettore CESA, 37, esposto come `f1030000.crypto`. Il primo filtro per nome non l'aveva selezionato. Il delta CESA, come quello SATA, segue gli estremi dei contatori del NAS. Include anche attività di controllo e non identifica il provider dei PDU dati. `provider` resta nullo. Il profilo NCQ e le soglie derivano dall'inventario citato sopra. Il controllo dei percorsi dei membri confermava ata1 e ata2 su PCIe. In assenza di `port_no` l'ordinale del membro resta separato da `port`, che K5 numera da zero.
- Ogni caso ha un solo `run_id` e una finestra. Per le coppie della matrice `pair_id` riporta il livello di offerta e il numero di coppia. I controlli senza coppia hanno un identificativo singolo e replica zero. Nel test storico lo stesso ordinale di carico e replica è riutilizzato fra le sette serie. Il limite NFS di 8 MiB/s vale 8.388.608 B/s. Zero indica SMB esclusivo. Il carico libero è nullo con motivo `uncapped`.
- `read_max_bytes` è il limite del server. `negotiated_read_bytes` è quello negoziato e `read_actual_bytes` il massimo richiesto osservato. Le distribuzioni di richieste e residui restano nelle riduzioni Samba. `first_read_ns` e `max_read_gap_ns` riguardano il completamento READ sul client. `smb_max_pause_ns` usa il massimo fra prima crescita, intervalli di crescita del file e pausa terminale. Le richieste pendenti restano separate. La dashboard include le richieste avviate nell'intervallo utile semiaperto. I percentili seguono il rango superiore sui campioni validi. Errori e numerosità sono separati.

### Orologi

`start_ns` ed `end_ns` delimitano la finestra osservata sul clock monotono del client. La durata utile si ferma al primo fra fine osservata e scadenza programmata. `coverage_ns` indica la copertura applicativa conosciuta. Gli estremi `counter_*` sono i punti medi delle letture di uptime del NAS per CPU, array, membri e IRQ storage. Le due ampiezze delle letture sono registrate in ns. I tick CPU sono a 100 Hz e comprendono user, nice, system, IRQ e softirq. Il valore grezzo convertito è `counter_busy_ns`. Qualora superi l'intervallo stimato su un solo core, `cpu_ns` resta nullo. La copertura dei worker Samba è ignota.

Le letture Ethernet e C0 sono adiacenti a quelle CPU. `eth_first_uptime_ns` ed `eth_last_uptime_ns` hanno granularità 10 ms. I rispettivi `send_ns` e `reply_ns` le delimitano sul client. I due estremi TCP sono sul clock monotono NAS. Con questa strumentazione gli intervalli non coincidono, quindi K5 non fornisce CPU/MiB.

### Estensione snapshot versione 1

I pacchetti a partire da `pause-02` aggiungono cinque campi a ogni riga di `windows.jsonl`. Il manifest identifica il blocco, l'eventuale revisione sostituita e il vincolo `fit_allowed=false`. Per la riserva prospettica `validation_only=true` e i riferimenti al modello e al protocollo congelati devono accompagnare la sessione distinta. Le riduzioni si possono riprodurre dalle sole informazioni autorizzate con il [lettore degli estremi](../tools/ethernet/k5_snapshots.py).

| Campo | Contenuto |
|---|---|
| `initial` | Durata prevista, flag di preparazione della cache e pagine residenti, totali e dimensione della pagina per servizio |
| `cache_after` | Stesse grandezze a fine intervallo per le fixture presenti |
| `markers` | Ordinale del registro, fase, tempi monotoni e codice di chiusura dove osservato |
| `before`, `after` | Letture originali di CPU, IRQ, memoria disponibile, Ethernet, MD, membri e stato ext4 |

Gli ordinali partono da zero e preservano l'ordine di registrazione. Il marker `end` può essere scritto dopo il secondo `ethernet-endpoint` pur riportando un tempo precedente. Ordinare i campioni temporizzati per `client_ns` per ricostruire la sequenza sul client. `send_ns` usa lo stesso clock. `nas_ns` proviene dall'uptime NAS. Non si convertono questi orologi in UTC. Le chiusure prive di tempo e le letture parziali mantengono i campi nulli con motivo.

`cpu_ticks` conserva la sequenza aggregata di `/proc/stat` in tick, nell'ordine utente, nice, sistema, idle, iowait, IRQ, softirq, steal e, se presenti, guest e guest_nice. Gli IRQ sono cumulativi per vettore Linux. I settori di lettura e scrittura sono da 512 B e restano separati per livello. Le letture Ethernet includono i soli campi consentiti di netdev, MAC e C0 base. `unhandled` è un valore puntuale. Un valore cumulativo non nullo di refill falliti all'avvio della prova non implica nuovi errori. Il validatore ricostruisce i delta pubblicati, le durate CPU, gli estremi temporali e il riferimento alla finestra. Non calcola variazioni dei contatori soggetti a regressioni non spiegate.

### Distinzione delle sessioni

| Sessione | Profilo | Scopo e vincoli |
|---|---|---|
| s1 | `pause-02` | Revisione del confronto principale, sostituisce `pause-01` |
| s2 | `threshold-01` | 96, 120 e 128 KiB. I GET aggiuntivi per le dimensioni CCM hanno una sonda separata, identificata nel manifest |
| s5 | `threshold-replicate-01` | Coppie di controllo 120 e 128 KiB, ordine AB poi BA, NFS libero |
| s4 | `rx-01` | Copertura RX e bidirezionale indipendente con trasferimenti SSH |
| s3 | `validation-01` | Riserva prospettica, esclusa da stima e selezione del modello |

Gli ordinali di sessione identificano il blocco e non indicano l'ordine di esecuzione. Il lettore B2 verifica il nome del blocco e la corrispondenza del piano con i singoli casi. Per la riserva controlla anche la sequenza fissata prima delle prove e l'assenza di sovrapposizioni con le sessioni precedenti sia sul client sia sul NAS. L'ordine previsto è 256 KiB poi 8 MiB con NFS limitato, 8 MiB poi 256 KiB con NFS libero. [Modello congelato](https://github.com/LoreXaI/Revival-OS/tree/85fcc996e4d66e0a69399f6d064ca707acbd8c66/tools/kirkwood-sim) · [Protocollo di verifica](https://github.com/LoreXaI/Revival-OS/blob/1c57c802b7aef9337de46d08c19802807d19fdae/tools/kirkwood-sim/HOLDOUT.md)

Il [lettore RX](../tools/ethernet/k5_rx.py) usa come riferimento `ethernet_sha` e identifica il protocollo con `application_protocol=ssh`. Le direzioni sono viste dal NAS. `planned_rx_bytes` e `planned_tx_bytes` identificano le quantità previste, `application_rx_bytes` e `application_tx_bytes` quelle trasferite. `transfer_ns` segue il timer interno del trasferimento, mentre gli estremi osservati delimitano l'operazione sul client. I marker del client provengono dai tempi espliciti del record di trasferimento, affiancati dalle due letture Ethernet. Le quantità SMB e NFS rimangono nulle con motivo `not_applicable`. Il valore zero di `nfs_offer_Bps` indica assenza del generatore NFS. Sulle brevi prove SSH la dashboard riporta numerosità, errori, mediana e massimo, con p95 e p99 nulli. Il flusso TCP di laboratorio SMB/NFS non è campionato su SSH.

La [proiezione v1 verificata](https://github.com/LoreXaI/Revival-OS/blob/2655d80febe4cf5ee96dab98f1dac6f8235f7ab0/tools/kirkwood-sim/adapters/import_k5.py) mantiene i contatori di base e la provenienza. Per tempi e byte SSH, cache, estremi cumulativi e cronologia si consulta direttamente `windows.jsonl`. Il controllo locale ricalcola i delta dagli estremi originali. La validazione lato simulatore verifica anche le chiavi e la proiezione delle finestre.

## Controprova CESA a READ costante

I lotti CESA appartengono a una campagna successiva. Le finestre della riserva prospettica rimangono fissate al protocollo precedente. I nuovi pacchetti distinguono la verifica del provider, le finestre temporizzate a domanda libera, le prove a pari byte SMB e la sonda delle chiamate GnuTLS. Anche le interruzioni e i timeout restano nello scambio. [Contratto, lotti e verifica CESA](../tools/ethernet/k5-cesa/README.md) · [Rapporto delle misure fisiche](https://github.com/LoreXaI/Revival-OS/blob/9131d2989d3b01e17fb86486ccf0ddc3f273c942/docs/evidence/v1.91-rc1/smb-k5-cesa-performance.md)

### Verifica incrociata di tutti i lotti

Dalla radice del ramo Ethernet con la revisione dei lotti disponibile in Git e una directory temporanea nuova, il seguente controllo usa il [validatore indipendente](https://github.com/LoreXaI/Revival-OS/blob/5a8ebd66f9b23cf487c33c128cbf4c6cab9c24cd/tools/kirkwood-sim/adapters/bench_audit.py). Le 31 osservazioni comprendono 30 finestre riuscite e la precondizione RX fallita. La prima revisione delle pause e la fixture sintetica sono escluse.

```sh
set -eu
OUT=$(mktemp -d)
REV=$(git rev-parse HEAD)
git archive 5a8ebd66f9b23cf487c33c128cbf4c6cab9c24cd:tools/kirkwood-sim | tar -xf - -C "$OUT"
PYTHONPATH="$OUT" python3 -B -m adapters.bench_audit \
  "$REV:pause-02" "$REV:threshold-01" "$REV:threshold-replicate-01" \
  "$REV:rx-01" "$REV:validation-01"
```
