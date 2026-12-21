# Sonda v3 con contatori QD2

Variante compilata offline per la diagnosi della sonda MEM-03. Usa gli stessi comandi, profondità e slot della v3. Il modulo e l'endpoint xor_lab_v3_count sono distinti. Si può applicare il delta anche al sorgente originale ridenominato, usando il Kbuild qui presente. Il piano ridotto resta 12 piloti e 36 finestre.

pending_at_last_return ha nove bucket, indicizzati da 0 a 8 descrittori la cui callback deve ancora arrivare al ritorno dell'ultimo invio di un'ondata. Un successo DMA deve avere somma dei bucket uguale a waves. QD2 con valore nel bucket 2 ha sovrapposizione software osservata. L'uguaglianza dei timestamp esclude il descrittore dal conteggio in modo conservativo. qd2_pending_ns somma per le sole ondate con due invii l'intervallo dal ritorno dell'ultimo invio alla prima callback. Non richiede letture di clock aggiuntive rispetto a v3. Nessun dato distingue l'esecuzione fisica simultanea dei descrittori sul singolo canale. I campi a zero del braccio CPU indicano l'assenza del percorso DMA.

La sonda continua a verificare la conclusione di ogni richiesta prima di riutilizzare i buffer. Le ondate che falliscono durante il drain non contribuiscono all'istogramma. Conservare il risultato terminale completo e chiudere il lotto su errore o stato held. Confrontare prima l'effetto osservatore fra v3 e questa variante nelle condizioni d'uso effettive.

Per ripetere i test offline eseguire python3 -B test-drain.py. Il test estrae drain dal sorgente e riproduce sette timeline sintetiche con UBSan, inclusi callback durante submit, inversione, coincidenza del clock, timeout e stato errore. L'estratto prova l'aritmetica e la marcatura del drain. L'ARM Kbuild W=1 ha prodotto due moduli identici a partire dalle basi X0D e X1D. La successiva matrice fisica X0D è riportata nella wiki QK-01.

## Riproduzione

Per evitare due copie del modulo, generare il sorgente in una cartella di lavoro nuova e privata. Dalla cartella di questo file, con WORK già impostata a un percorso assoluto vuoto, eseguire

```sh
patch --batch --fuzz=0 -o "$WORK/xor_lab_v3_count.c" ../xor_lab_v3.c <v3-count.patch
cp Kbuild test-drain.py "$WORK/"
(cd "$WORK" && echo '922d8c1f17d1462c26b8414a75e85be2378b970e44f39adcf6d0636c16dfe331  xor_lab_v3_count.c' | sha256sum -c - && python3 -B test-drain.py)
```

Per ripristinare il modulo di riferimento usare [il sorgente invariato](../xor_lab_v3.c) con il suo Kbuild. Nessuna autorizzazione al caricamento.

## Confronto indipendente della matrice ridotta

Da `tools/kirkwood-sim/qk01` si possono ripetere il pronostico basato su v1 e la riduzione dei campioni v3-count. Il secondo comando usa una lista JSON privata delle righe terminali del modulo nell’ordine del piano, senza la riga di sigillo. Il primo blocco di 12 da solo verifica il pilota. Il secondo richiede gli stessi 12 seguiti dalle 36 osservazioni. La verifica di avvio, integrità della sessione, sigillo e rimozione dello staging resta esterna.

```sh
python3 -B -m mem03.probe.count.forecast ../../../wiki/docs/testing/evidence/qk01/xor-v1/physical.json
python3 -B -m mem03.probe.count.review "$ROWS"
python3 -B -m unittest mem03.probe.count.test_review
```

Per ogni geometria si confronta la mediana dei tre rapporti appaiati di durata QD2/CPU e QD2/QD1. Il valore sotto uno indica che QD2 finisce prima. Il modello v1 copre tre rotazioni, quattro quote di lavoro sincrono e due ipotesi di pressione aggiuntiva a QD2. I 24 scenari sono una sensibilità a carico applicativo nullo. La geometria dei buffer e la strumentazione della sonda sono cambiate. Uno scarto fuori intervallo richiede diagnosi. Non autorizza a ritarare i coefficienti sulla stessa prova. La risoluzione di 10 ms dei tick del chiamante può lasciare valori nulli anche in presenza di lavoro CPU.

Per confrontare i dati pubblicabili e il pronostico congelato prima delle prove usare `python3 -B -m mem03.probe.count.contrast ../../../wiki/docs/testing/evidence/qk01/mem03-xor-turn-v1` da QK-01. Il risultato include i conteggi esterni e il tempo di drain, dall'emissione di `issue_pending` all'ultima verifica del completamento. Le differenze di durata e di drain sono mediane separate delle tre differenze appaiate per richiesta. Il drain comprende anche controllo dei cookie e latenza di risveglio. Non rappresenta il tempo CPU recuperato.
