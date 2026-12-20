# ML-01 · dati per la scelta offline della build

Tutti i campioni sono **simulati**. Le finestre fisiche esaminate in K5 sono
escluse dall'apprendimento e dalla valutazione. Nessuna riga descrive la
presenza di CESA, le prestazioni di Samba reale o la causalità di una pausa.

## Origine e unità

* `split.json` fissa il commit del simulatore, i digest degli ingressi, la
  griglia e i semi. `audit.py` verifica gli hash dei due file usati contro
  i rispettivi manifest e i pin della preregistrazione.
* SIM-05 fornisce `matrix.tsv` solo per il censimento storico. Si accoppiano
  le tre varianti per carico, fase, seme, motore, profilo, posizione del
  riarmo, MMIO, coda, sonda e priorità CPU. Il numero di hash di arrivi
  deriva da `profiles.sim05.cases()` congelato. Raggruppiamo anche sequenze
  identiche, prefissi hidden/censored, varianti NFS e phase/admin con rete
  comune. Il conteggio di gruppi è descrittivo. Nemmeno gruppi distinti
  garantiscono indipendenza statistica.
* SIM-06 fornisce `ethernet.jsonl` per confrontare la graduatoria CPU grezza
  a MAIN e riarmo variabili. Si conserva `pair_id` per ricongiungere le righe.
  Mancano profilo antecedente e latenza applicativa totale comparabile. Sono
  disponibili attesa applicativa e conteggi di servizio. Questo controllo
  non valuta il classificatore.
* `pilot.py` importa direttamente `core.timed.Timed` dal simulatore congelato
  nello stesso worktree e usa `profiles/costs.json`. Un record JSONL è una
  decisione per finestra futura. `pair_id` è SHA-256 della configurazione
  serializzata da `encode`. Le liste di eventi si rigenerano con `demand`,
  `cfg` e i due semi. Il profilo precedente C2 ha `prefix_hash` e la
  domanda successiva ha `trace_hash`. Non si usa il profilo per il costo
  della build candidata. Il regime è assunto stazionario tra le due prove.
  Le quattro esecuzioni ripartono da zero, salvo il debito iniziale comune.

## Lettura dei record

Una finestra di 6 ms usa un solo core e il modello a circuito aperto di
SIM-05. L'istante del riarmo scorre entro il suo costo CPU. Le condizioni
frazionarie correlano scala, dischi, debito e pressione di memoria. Il fault
è richiesto sul primo tentativo del primo poll e può non intervenire se quel
poll non fa refill. `alloc_errors` conta gli errori effettivi. Le latenze
di arrivo e servizio sono sintetiche. Non vi è feedback TCP.

Il profilo e ogni voce di `runs` conservano stato, cause di esclusione, costo
attivo in ns, copertura e p95 nearest-rank per servizio. `demand`, `completed`
e `unmet` contano descrittori TX, frame RX, completamenti SATA e operazioni
applicative da 128 B. `service_per_s` divide il servizio completato per la
durata prevista, compreso il lavoro non eseguito in caso di arresto.
Nessuna conversione di completamenti SATA in byte. Il costo CPU è il tempo
simulato trascorso meno l'idle, verificato contro IRQ + NAPI + deferred + task.
Nessun servizio mancante riceve p95 zero. `missing_reason` identifica i null.

Il confronto p95 richiede C2 completo. `missing_reference` rende l'intera
tripletta indisponibile per la graduatoria. Una build altrimenti completa
con servizio tardivo conserva le cause `late_*`. Un profilo fallito produce
`features=null` e astensione, con il motivo nei campi del profilo.
Rimane nel denominatore dell'esperimento. Non si aggiungono esempi per poll
o frame. Le partizioni rispettano famiglie e repliche correlate.

## Riproduzione e conservazione

`experiment.py` tiene la lista degli hash di traccia del training e della
validazione in `lock.json`. L'apertura della riserva richiede il digest
del lock e verifica modelli, codice, split e disgiunzione degli arrivi.
`manifest.json` conserva i digest di dati e risultati. I JSONL completi e i
modelli di grandi dimensioni si rigenerano fuori Git. Le impronte verificano
l'identità, non l'attendibilità delle ipotesi o del simulatore.
