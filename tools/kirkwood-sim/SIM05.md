# SIM-05 · tempo dentro il poll e dataset 1.1

Il [rapporto della fase 4](REPORT.md) resta il riferimento del modello atomico. SIM-05 separa il tempo in cui la scheda registra una causa, quello in cui il driver la legge e quello in cui il gestore ha un core disponibile. Il simulatore e le prove SATA girano su PC. Solo la sessione B usa il banco fisico.

## Ripetere l'esperimento

Dalla radice del ramo `experimental/kirkwood-sim`, con Python 3 e Git, senza servizi esterni o pacchetti Python aggiuntivi. Per il confronto byte per byte dei TSV numerici la versione di riferimento è Python 3.14.4. Scegliere una destinazione nuova e privata fuori dal repository. Gli esempi non devono essere riscritti sul posto.

```bash
set -euo pipefail
cd tools/kirkwood-sim
OUT=$(mktemp -d)
echo "$OUT"
python3 -B -m unittest discover -v
python3 -B -m adapters.timed_reference
python3 -B -m adapters.k5_exchange contracts/k5-v1/fixture
python3 -B -m adapters.k5_ethernet.validate > "$OUT/validation.tsv"
cmp "$OUT/validation.tsv" adapters/k5_ethernet/validation.tsv
python3 -B runner.py physical "$OUT/physical"
python3 -B sim05.py sample "$OUT/sample5" --physical-v1 "$OUT/physical"
python3 -B sim05.py validate "$OUT/sample5"
python3 -B sim05.py full "$OUT/full5" --physical-v1 "$OUT/physical"
python3 -B sim05.py validate "$OUT/full5"
```

Per ripetere anche il controllo storico e i test C con l'albero 6.12.119 r4 preparato seguire il [README](README.md) e la [scheda della callback](devices/timed_mac.md). Dalla stessa directory aggiungere

```bash
ASAN_OPTIONS=detect_leaks=0 python3 -B -m adapters.timed_reference --tree "$TREE_R4"
```

Servono le sorgenti Linux con impronte esatte, il compilatore host con sanitizzatori, GNU patch e l'oggetto Git Ethernet indicato nella scheda. Nessuna dipendenza da altri worktree nel replay ordinario.

## Il passaggio dal registro alla CPU

1. Un arrivo esterno alimenta il lotto. A scadenza del timer i descrittori disponibili entrano nel modello MAC e aggiornano le cause. Se la maschera non consente la consegna, il lavoro resta nei registri. La prima lettura MAIN idonea può trovarlo anche a linea mascherata. Un TX che arriva dopo una MAIN priva di EXT attende la raccolta successiva. Se MAIN aveva EXT, la successiva lettura EXT può ancora includerlo.
2. Il [generatore del poll](devices/timed_mac.py) sospende l'esecuzione prima del costo di ogni fase. [Il calendario](core/timed.py) utilizza segmenti consecutivi dello stesso lavoro NAPI. IRQ di maggiore priorità possono interrompere anche un turno TX. Fra due segmenti il processo applicativo rimane in attesa. I turni TX e RX e la pubblicazione degli slot hanno granularità massima di 16 descrittori. Non conosciamo gli istanti interni a ciascun turno.
3. Il modello applica la richiesta e l'esito di completamento, poi la scrittura software, poi la visibilità dell'abilitazione e la generazione della linea. Il ritardo della disabilitazione nel gestore resta nullo. La coda di persistenza opzionale vale per la linea MAC. Per il 7042 il ponte INTx, la causa e la conferma restano distinti. La gara fra le operazioni interne al gestore SATA si studia separatamente nel ramo SATA.
4. A parità di timestamp nel controllo standard arrivano prima hardware e timer. Nel controllo opposto la fine del segmento CPU e la prosecuzione della stessa callback precedono l'arrivo. La prima selezione di un nuovo lavoro conserva la fotografia simultanea della banca Orion. Per ogni callback terminata vale durata = CPU NAPI + tempo sottratto dalle hard IRQ. Il tempo IRQ-off è incluso nel consumo CPU. Con una sezione critica sintetica si può ritardare la consegna senza perdere la causa.
5. Il modello mantiene un solo esecutore, priorità fisse e nessun percorso indipendente ksoftirqd. L'assenza di una classe schedulata nel simulatore non implica che ksoftirqd sia assente sul NAS. Non sono modellati cache, concorrenza sul bus DMA, costo di contesto Linux o retroazione TCP.

## Disegno e limiti

I [profili](profiles/sim05.py) sono confronti appaiati per seme e traccia. La prima matrice usa dodici lotti distanziati di 400 µs, due porte del 7042, produttore software e fase TX a 80 o 320 µs rispetto agli ACK. Conserviamo il jitter di fase 4 e i costi disaggregati [mid e high](profiles/costs.json). Lo spostamento della fase riguarda soltanto i TX. I due intervalli esplorativi 292–322 e 386–416 µs avanzano a passi di 2 µs. Oltre i 400 µs il lotto TX passa nel periodo successivo. Si osservano sia la prima raccolta sia le conseguenze sul resto della traccia.

A 306 e 400 µs si varia la quota del costo di riarmo consumata prima della scrittura fra 0%, 50% e 100%. La scrittura segue sempre l'esito del completamento. Le altre ipotesi sono visibilità ritardata di 1.500 ns, persistenza di 3.000 ns, sonda di 500 ns all'ingresso e 500 ns dopo la scrittura o all'uscita senza riarmo, ordine alternativo al bordo e combinazione dei tre ritardi. I 500 ns sono uno scenario di sensibilità. Non rappresentano il costo osservato di ETH-T0. La posizione della lettura MAIN può essere più determinante della sola posizione della scrittura.

| Gruppo | Domanda imposta | Uso |
|---|---|---|
| light, no-contention | TX leggero, ACK e lavoro software intermittente, senza SATA | CPU ordinaria e controllo a costo zero |
| rx, hidden, censored | RX sostenuto oppure RX nel registro sotto TX continuo, anche con orizzonte breve | verificare servizio, attesa e censura |
| admin | due letture separate da SMART sulla stessa porta, con traffico Ethernet | passaggio da EDMA al comando amministrativo e ritorno |
| nfs8, free, check | una porta, poi due porte con letture aggiuntive per il check sintetico | effetto della domanda storage e applicativa |
| burst | arrivi a raffica e due porte, costi nulli, medi, alti | gruppo test congelato |
| shift | una completion fra 0 e 60 µs a passi di 2 µs, a parità di lavoro | spostamento rispetto a poll e task |

Nello scenario NFS limitato il produttore richiede 4.096 B ogni 488.281 ns per la fase attiva. In 6 ms si osservano dieci richieste, con media di 6,51 MiB/s comprendendo la coda finale. Il caso libero usa un passo imposto di 180 µs. Il costo NFS è esplorativo a 6 ns/B. Il produttore software SMB usa lo stesso ancoraggio GnuTLS della fase 4. L'offerta di lavoro applicativo, le completion SATA e il traffico TX sono indipendenti. Il modello SMART verifica lo svuotamento, l'arresto e il riavvio di EDMA. Addebita il lavoro MMIO di arresto, senza stimare tempo del dispositivo, costo del riavvio o arbitraggio effettivo. Il profilo check non simula l'algoritmo Linux MD. CESA è disabilitato. Nessuna stima di RTT, throughput applicativo o p99 della dashboard da questi replay.

## Leggere il dataset

La [specifica 1.1](schemas/v1.1.json) aggiunge un manifest e una tabella di temporizzazioni riferite alle [tabelle v1](dataset/README.md) nella sottodirectory `v1/`. Il manifest principale identifica la base tramite dataset_id, include impronte degli allegati e distingue 7042 e SoC. Il manifest di base reca data, SHA, stato Git, unità, elenco sorgenti e digest dello split. Lo SHA di generazione può precedere i commit che versionano gli esempi e la documentazione.

- La migrazione accetta il gruppo fisico v1 originario di 76 finestre, confrontato per contenuto canonico con l'archivio congelato. In assenza di `--physical-v1` ricostruisce quelle stesse osservazioni dagli input versionati. Si aggiungono soltanto le 23 nuove finestre descritte nel [rapporto di importazione](adapters/k5_ethernet/README.md). Il riferimento aggregato di fase 4 e la verifica su 17 finestre esterne sono separati dalle ipotesi temporali.
- `poll.jsonl` identifica ogni callback temporizzata tramite run_id e decision_id. I campioni includono le letture MAIN/EXT, le fasi della completion, l'eventuale riarmo e la sua distanza dall'ultima MAIN, la CPU netta, il tempo interrotto e il lavoro. Una mancata scrittura è classificata repoll o censura. Il controllo atomico non produce istanti interni. I record fisici aggregati restano privi di decisioni locali.
- `storage.jsonl` associa i campi storage al controller e alla porta locale quando identificabile. Le etichette m0 e m1 sono ruoli logici. I contatori MD rimangono separati dai valori fisici. Il riferimento hardware del manifest riguarda la configurazione r4. Non sostituisce le riletture per finestra. I contatori di sistema restano senza attribuzione. L'host SoC è inattivo lungo la matrice SIM-05.
- `views/static.jsonl` applica la frontiera di Pareto della fase 4 a input appaiati. I record insicuri o senza progresso restano nel dataset ma sono esclusi dalla scelta. La vista locale conserva stato anteriore e soli esiti delle azioni realmente simulate. Ogni build resta fissa per il replay. Le azioni disponibili indicano alternative offline. Dopo la prima callback gli stati possono divergere. L'equità di Jain può saturare a uno quando tutte le classi si svuotano.
- `matrix.tsv` mantiene gli esiti individuali. `contrast.tsv` mostra mediane e minimo, mediana, massimo del delta C2 meno C1 sui semi validi appaiati. Il verso favorevole per l'equità è maggiore, per tempi e CPU è minore. L'indicazione per metrica richiede almeno tre repliche complete, segno concorde e vantaggio mediano oltre la somma delle escursioni. Sono ammessi parità esatta e astensione. Gli intervalli sono escursioni empiriche su tracce costruite, senza significato probabilistico.
- I semi base sono 17, 47 e 83. I carichi NFS riservati usano +100, le raffiche di test +200. Le osservazioni usate per taratura o validazione non diventano test indipendenti di apprendimento. Non viene addestrata alcuna politica.
- Lo [scambio con B](contracts/k5-v1/README.md) è versionato separatamente. Un nuovo batch si valida sullo SHA di consegna senza alterare retroattivamente questa popolazione.

Per confrontare i file scientifici tra due generazioni usare la stessa versione Python e lo stesso commit pulito. Confrontare tutti i contenuti di `full5/` escluso il solo timestamp `generated_utc` nel manifest v1. Gli aggregati della fase 4 restano riproducibili tramite `runner.py`. I nuovi file cambiano impronta per l'estensione delle acquisizioni, le tracce aggiunte e la diversa granularità di servizio.

Il comando `python3 -B -m adapters.analyze_sim05 "$OUT/full5"` rilegge una campagna validata e ricostruisce le tabelle essenziali. Il campo `phase_ns_sweep` contiene nell'ordine fase in ns, minimo, mediana, massimo del delta CPU C2 meno C1 in ns e indicazione di confronto. Per verificare anche l'allegato SATA separato, con il commit completo disponibile localmente, usare `python3 -B -m adapters.k5_sata "$SHA_SATA"`. La procedura legge i blob di quel commit, verifica impronte, sequenza discriminante, ordine degli host e conteggi. Non esegue codice da un ramo esterno.

Per confrontare le 26 impronte con quelle pubblicate, dopo i comandi iniziali

```bash
(cd "$OUT" && sha256sum -c "$OLDPWD/examples/k5/scientific.sha256")
python3 -B sim05.py validate examples/k5/sample
```
