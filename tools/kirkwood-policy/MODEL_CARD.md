# ML-01 · raccomandazione offline per finestra

L'azione è la scelta di una build prima di una futura prova. Il classificatore
opera solo sul PC. Nessun cambio a caldo, credito locale o esportazione C.
L'eventuale guadagno non include il costo di avviare un'altra build. Servono
controfattuali a stato identico e una valutazione a ciclo chiuso prima di
affrontare decisioni locali.

## Segnali e limiti

Il solo ingresso di `choose` oltre al modello è il vettore `features` della
finestra precedente. TX completati, RX processati e IRQ Ethernet e SATA
richiedono quattro differenze tra snapshot di contatori. La quota per mille
costa somma, moltiplicazione e divisione intera. Il modello completo aggiunge
contatore poll, massimo debito refill al suo ingresso e contatore errori di
allocazione. Il costo incrementale atteso è un incremento e una comparazione
per poll, eventuale aggiornamento del massimo, un incremento per errore e
lettura dei tre aggregati. Il modello ridotto usa solo i primi cinque segnali.
Anche il ridotto presuppone che i contatori siano accessibili e allineati.
Non si valutano in ns la strumentazione, la sincronizzazione o il disturbo
dei contatori. I conteggi TX del modello rappresentano un descrittore per
unità. La loro equivalenza con statistiche di rete fisiche richiede verifica.

Esclusi fase, maschere, costi, configurazione di domanda, clock futuro, semi,
nomi e hash, durata fino all'arrivo successivo e risultati della finestra
da scegliere. L'astensione per profilo inutilizzabile è un controllo qualità
esterno basato sull'esito precedente del simulatore, da ridefinire sul ferro.
L'ipotesi di stazionarietà può essere ottimistica.

## Fit e lettura dei risultati

`model.py` sceglie la fissa su train e costruisce etichette con l'oracolo
vincolato. Parità entro 1% sul fisso valido confluisce in `tie`. Nei nodi si
massimizza la riduzione di impurità Gini con soglia intera su valori osservati,
ordine di feature stabile e parità dei voti convertita in astensione. L'albero
primario richiede al massimo tre confronti. La foresta con rimpiazzo campiona
per nodo la radice quadrata intera del numero di feature. Nessuna selezione
dopo il test. La curva usa sottoinsiemi annidati di un quarto, metà e tutte
le condizioni, ruotando l'indice per fase, costo e riarmo. L'ordine di scelta
del fisso è definito in `PROTOCOL.md`. Ogni configurazione pesa uno.

I TSV mostrano aggregati micro e gruppi. Risparmio percentuale per confronto
uguale a 100 × (1 − CPU scelta / CPU fissa), mediato sulle sole coppie valide.
Distanza dall'oracolo uguale a 100 × (CPU scelta / CPU oracle − 1) sulla scelta
valida. Valori mancanti `NA` indicano assenza di confronti, servizio senza
campioni o identificativo non applicabile. Controllare insieme `n`, `valid`,
`equivalent_pairs`, `violations` e `extra_violations`. Le ultime contano
scelte invalide dove la fissa era valida. Le violazioni includono le triplette
senza riferimento. L'oracolo lascia i casi impossibili senza scelta.
`choice_coverage_pct` misura decisioni esplicite prima della verifica dei
vincoli. Le astensioni sono valutate usando il fisso. `worst_saved_pct` è il
minimo del risparmio, negativo in caso di regressione. P95 e tassi sono medie
tra finestre con scelta valida, separate dai contatori di domanda insoddisfatta
sulle scelte effettuate, incluse le invalide. Gli stessi dati ricompaiono
nei gruppi di sensibilità. Non sommare fra loro tali gruppi.
