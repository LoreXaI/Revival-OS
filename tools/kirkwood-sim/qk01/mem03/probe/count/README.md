# Sonda v3 con contatori QD2

Variante compilata offline per la diagnosi della sonda MEM-03. Usa gli stessi comandi, profondità e slot della v3. Il modulo e l'endpoint xor_lab_v3_count sono distinti. Si può applicare il delta anche al sorgente originale ridenominato, usando il Kbuild qui presente. Il piano ridotto resta 12 piloti e 36 finestre.

pending_at_last_return ha nove bucket, indicizzati da 0 a 8 descrittori la cui callback deve ancora arrivare al ritorno dell'ultimo invio di un'ondata. Un successo DMA deve avere somma dei bucket uguale a waves. QD2 con valore nel bucket 2 ha sovrapposizione software osservata. L'uguaglianza dei timestamp esclude il descrittore dal conteggio in modo conservativo. qd2_pending_ns somma per le sole ondate con due invii l'intervallo dal ritorno dell'ultimo invio alla prima callback. Non richiede letture di clock aggiuntive rispetto a v3. Nessun dato distingue l'esecuzione fisica simultanea dei descrittori sul singolo canale. I campi a zero del braccio CPU indicano l'assenza del percorso DMA.

La sonda continua a verificare la conclusione di ogni richiesta prima di riutilizzare i buffer. Le ondate che falliscono durante il drain non contribuiscono all'istogramma. Conservare il risultato terminale completo e chiudere il lotto su errore o stato held. Confrontare prima l'effetto osservatore fra v3 e questa variante nelle condizioni d'uso effettive.

Per ripetere i test offline eseguire python3 -B test-drain.py. Il test estrae drain dal sorgente e riproduce sette timeline sintetiche con UBSan, inclusi callback durante submit, inversione, coincidenza del clock, timeout e stato errore. L'estratto prova l'aritmetica e la marcatura del drain. L'ARM Kbuild W=1 ha prodotto due moduli identici a partire dalle basi X0D e X1D. Nessun replay DMA fisico è stato eseguito per questa variante.

## Riproduzione

Per evitare due copie del modulo, generare il sorgente in una cartella di lavoro nuova e privata. Dalla cartella di questo file, con WORK già impostata a un percorso assoluto vuoto, eseguire

```sh
patch --batch --fuzz=0 -o "$WORK/xor_lab_v3_count.c" ../xor_lab_v3.c <v3-count.patch
cp Kbuild test-drain.py "$WORK/"
(cd "$WORK" && echo '922d8c1f17d1462c26b8414a75e85be2378b970e44f39adcf6d0636c16dfe331  xor_lab_v3_count.c' | sha256sum -c - && python3 -B test-drain.py)
```

Per ripristinare il modulo di riferimento usare [il sorgente invariato](../xor_lab_v3.c) con il suo Kbuild. Nessuna autorizzazione al caricamento.
