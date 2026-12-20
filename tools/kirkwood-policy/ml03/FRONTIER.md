# ML-03 · quanto può guadagnare un selettore?

[frontier.py](frontier.py) misura prima di qualunque fit se cambiare politica tra episodi può giustificare la complessità di un selettore. È una riduzione descrittiva senza addestramento. L'input di sviluppo esclude la riserva. Solo dopo il congelamento dei confronti si può ripetere la riduzione aggiungendo i casi esterni. Il chiamante conserva semi e identità delle famiglie e tiene insieme le repliche correlate.

## Controlli

Ogni episodio presenta gli stessi bracci, C2 incluso. I bracci arrivano con i motivi di esclusione prodotti dal simulatore e dai limiti di servizio. Una C2 esclusa invalida il confronto e rimane nel registro. Un'alternativa esclusa non partecipa alla frontiera. Fra i bracci ammessi la funzione controlla anche esito, perdite, domanda residua, byte offerti, throughput e presenza dei medesimi servizi. Domanda evento per evento e stato iniziale devono essere garantiti dal generatore.

### CPU

- La scelta globale `fixed` minimizza sul training la media dei costi CPU relativi a C2 fra le politiche ammissibili in tutti gli episodi di training. È una sola regola per l'intera campagna. Può avere azioni interne variabili durante un episodio. A parità si preferisce C2 e poi l'ordine lessicografico.
- `oracle_vs_c2` e `oracle_vs_fixed` scelgono per episodio il braccio ammissibile a CPU minima conoscendone l'esito. Il risparmio è 100 × (costo riferimento − costo braccio) / costo riferimento. Ogni episodio ha peso uno. I due margini hanno denominatori diversi. Il secondo misura lo spazio aggiuntivo della selezione per episodio, senza includere costi di osservazione o scelta.
- `fixed_vs_c2` quantifica il vantaggio della regola globale. Se essa fallisce fuori training, le statistiche che la usano espongono la copertura `n` e i casi mancanti `missing`. Una media su copertura parziale non rende adottabile la regola. Gli esiti non qualificati restano nel dataset.

### Costo e servizio

La frontiera di ogni episodio minimizza CPU attiva, IRQ Ethernet, poll, fallimenti di allocazione, durata massima della callback e p95/p99 per TX, RX, refill, SATA e applicazione quando presenti. Massimizza la capacità disponibile ai task. Un braccio domina un altro se migliora almeno una dimensione senza peggiorarne alcuna. I punti coincidenti sulla frontiera restano visibili. `equivalent` conta i bracci validi oltre il primo per ogni vettore identico. È equivalenza nelle metriche registrate. Non stabilisce identità degli eventi, delle code intermedie o del lavoro MMIO. `all_equivalent` richiede tutti i bracci validi e coincidenti.

Per ogni metrica temporale calcolare tre massimi di risparmio rispetto a C2.

| Campo | Bracci ammessi |
|---|---|
| `equal` | Identica CPU simulata in ns |
| `neutral` | CPU minore o uguale, con gli altri vincoli del protocollo |
| `no_tradeoff` | C2 oppure una politica che la domina nel vettore completo |

I vincitori possono differire tra colonne. Non si possono sommare questi massimi. La CPU uguale può nascondere una maggiore latenza altrove. Un servizio assente resta fuori da `active`. Una baseline nulla, ad esempio un refill nella medesima callback, entra in `zero_base` e rende indefinita la relativa percentuale. Si conservano i ns risparmiati e si esclude tale caso dalla media percentuale.

## Criterio proposto per i lotti successivi

La regola seguente è una proposta per la preregistrazione di campagne future, senza effetto automatico sulla selezione corrente.

1. Prima di 100.000 simulazioni confrontare due blocchi da circa 5.000 con famiglie e costi accoppiati. Calcolare su sviluppo e validazione la quota di vettori distinti entro caso, i cambi di vincitore e le violazioni nuove. Non usare il test per scegliere quali regioni espandere.
2. Ampliare solo se esiste una domanda discriminante. Esempi sono margine medio aggiuntivo CPU oltre 1% con copertura integrale o riduzione di almeno 10% del p99 di un servizio o della massima callback senza regressioni in almeno due famiglie e in entrambi i blocchi. Indagare una violazione nuova con una riproduzione mirata prima di qualsiasi estensione. Quando vince sempre la stessa regola semplice, confrontarla direttamente con C2.
3. Per il milione, chiedere anche nuove regioni della frontiera stabili sotto variazione dei costi e delle fasi, con almeno un osservabile causale capace di separare i vincitori. Con esiti ormai coincidenti o inversioni dipendenti solo da grandezze fisiche ignote, privilegiare una misura discriminante. Non trasformare il numero di simulazioni in un obiettivo di per sé.

I [test algebrici](test_frontier.py) si eseguono dalla directory tools/kirkwood-policy con `python3 -B -m unittest ml03.test_frontier`. Verificano isolamento del training, invalidità del comparatore, costi e latenze in conflitto, equivalenza, zeri e rifiuto di coppie incoerenti.
