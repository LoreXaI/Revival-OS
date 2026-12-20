# ML-03 · eliminare lavoro su Kirkwood

**Primo risultato verificabile** — Raddoppiare i turni interni da 16 a 32 a crediti invariati ha ridotto le chiamate di recupero TX da 10.578 a 5.965 (−43,61%) nelle fixture C su host. Su 2.453 ingressi e 19.694 callback per variante coincidono gli altri 17 campi osservati. Il risparmio medio di CPU simulata sul test è però solo 0,288%. La durata massima del tratto associato al lock aumenta in 376 dei 500 episodi, inclusi tutti i 100 riservati. **Conservare C2 64/64/64 e il turno 16.**

[Protocollo](PROTOCOL.md) · [Metodo e replica](METHOD.md) · [Esperimenti NAPI](NAPI.md) · [Frontiere](FRONTIER.md) · [Fonti e calibrazione](CALIBRATION.md) · [Controllo C](results/check.json)

## 10.000 replay sintetici, ripetuti in una directory nuova

Cinquecento domande distinte, due ipotesi di visibilità nel ring e dieci bracci. Ogni ipotesi è analizzata separatamente. La [registrazione 771682f](PROTOCOL.md) precede lo sviluppo. I [limiti teorici](results/gate.json) sono fissati a 57615aa prima di aprire il [test](results/final.json). Diciannove test Python superati. Nessun addestramento. Il margine aggiuntivo dell'oracolo in validazione resta sotto l'1% richiesto in entrambe le ipotesi. La quantità di dati non giustifica da sola 100.000 o un milione di replay.

| CPU media risparmiata per episodio | Sviluppo 300 | Validazione 100 | Test 100 |
|---|---:|---:|---:|
| Migliore regola globale, turn32, contro C2 | 0,664% | 0,609% | 0,288% |
| Ulteriore massimo del selettore ideale rispetto a turn32 | 1,015% | 0,190–0,192% | 0% |
| Massimo tra sole regole di credito e C2 rispetto a C2 | 0,131% | 0,191% | 0% |

Il campo di scelta comprende otto politiche. Le due riduzioni ipotetiche di costo restano separate. Non si sommano le percentuali con denominatori diversi. Nessuna inversione stretta di segno fra i due modelli sulla CPU rispetto a C2. I risultati di aggregazione variano in validazione. Queste sequenze non identificano la semantica fisica corretta.

## Dove insistere

1. **Coda RX.** Passare da 250 a 100 µs riduce il p99 RX medio del 51,37% nei 100 episodi riservati, con CPU in aumento dello 0,79%. Fallisce però i criteri su 55 delle 500 sequenze. TX a 50 µs passa solo 77 casi. Fra i soli controllori di credito, tail e pace hanno rispettivamente 19 e 12 esclusioni. I risultati parziali non autorizzano un default.
2. **Costo del refill.** Dimezzando per ipotesi il costo dei tentativi, il risparmio medio arriva a 5,07% in sviluppo, 5,78% in validazione e 2,11% in test. Sul test con riserva da 32 pagine il tetto di riuso dei buffer scende da 83,16% a 21,74% se la restituzione passa da immediata a 5 ms. Prima di progettare un pool occorre misurare la vita dei buffer e il costo effettivamente evitabile.
3. **Lock e MMIO.** In ciascun modello turn32 evita 5.586 ingressi nel reclaim sulle 500 sequenze, ma il massimo simulato del tratto sale da 29,95 a 41,15 µs. Aumentano anche le raccolte MAIN e le letture EXT in validazione. La prossima domanda è se accorpare solo il TX quando la coda non è ferma possa mantenere il vantaggio senza ritardare il risveglio.
4. **RAM e storage.** Nei [512 scenari di A3](https://github.com/LoreXaI/Revival-OS/tree/610c292ea8ada622f184970c5bdf1729f4715460/docs/evidence/v1.91-rc1/sata-mv/k6/ml03) il prestito senza copia domina in 64 gruppi su 128 ma aumenta il picco di memoria vincolata in 32. Lo sfalsamento SATA peggiora sempre il disco più lento. Il prestito riguarda dati immutabili in chiaro.

[Effetti per famiglia](results/effects.tsv) e [bilancio del riuso](results/review.json). Nessuna configurazione è stata installata. La misura prioritaria resta ETH-T0 sincronizzata con disponibilità TX, MAIN, durata del reclaim e riarmo, prima di ottimizzare sulla fase degli arrivi.
