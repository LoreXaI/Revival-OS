# ML-01 · piano congelato del pilota

**Ipotesi.** Una finestra precedente C2 può essere informativa per scegliere offline una build per un successivo periodo indipendente a regime stazionario, a stato iniziale comune dopo riavvio. Il profilo ha un costo e non contribuisce ai target. Il confronto è con la migliore build fissa scelta sul training. Le varianti r4, C1 e C2 non si scambiano durante un run. Nessun tuning locale dei crediti.

## Gruppi e segnali

Le 771 simulazioni K5 sono un censimento storico. Nel nuovo pilota si raggruppano le famiglie per forma e direzione. Tutte le repliche correlate, fasi, livelli di costo, di memoria, di carico storage e posizioni di riarmo della stessa famiglia rimangono insieme. Nessun fit su sessioni fisiche o sulla matrice di sensibilità SIM-06.

| Split | Traffico | Semi profilo | Semi misura |
|---|---|---|---|
| Training | Regolare TX, RX e bidirezionale | 701, 709 | 719, 727 |
| Validazione | Raffiche TX | 733 | 739 |
| Test riservato | Raffiche bidirezionali asimmetriche intermittenti | 743 | 751 |
| Sensibilità A1 | Edge-light, fuori fit | assente | 601, 607, 613 |

Solo segnali interi rilevabili prima della scelta, a seconda della disponibilità dei contatori. TX completati, RX processati, rapporto, profondità e debito aggregati, poll e IRQ, scarti e fallimenti di allocazione, I/O SATA se osservabili. Escludere nomi, ID, semi, esiti valutati, arrivi futuri, costi e posizione del riarmo nascosti, parametri del generatore e indicatori irrealizzabili. Non presentare gli scenari SIM-06 privi di prefisso osservabile come validazione predittiva.

## Esiti e regola di arresto

1. Richiedere integrità, terminazione, assenza di perdite, domanda servita e lavoro equivalente TX/RX/SATA/app. Per le latenze p95 disponibili di RX, TX, applicazione e SATA usare il limite maggiore fra 110% del p95 di C2 e p95 di C2 più 10 µs. Dichiarare le metriche indisponibili. Conservare violazioni e domanda insoddisfatta fuori dai risparmi.
2. Fra gli ammissibili minimizzare CPU. Fissa su training per minor numero di violazioni poi minore costo CPU relativo sulla popolazione ammissibile comune. Spareggio C2, C1, r4. Margine di parità 1%, astensione con ritorno alla fissa.
3. Confrontare r4, C2, migliore fissa train, euristica con C2 a pressione RX e r4 altrimenti, albero intero di profondità 3, foresta di 17 alberi profondità 5 con seme 761 e oracolo a posteriori. Riportare costo di osservazione, copertura, regressioni, massimo peggioramento, violazioni, distanza dall'oracolo, throughput, ritardi e domanda residua.
4. Nessuna espansione se il fisso prevale, il margine dell'oracolo è al più 1%, ci sono violazioni aggiuntive, il guadagno è al più 1% o non è robusto in validazione. Considerare una scala maggiore soltanto se la curva al 25/50/100%, le risorse e la copertura lo giustificano. Nessuna modifica dopo l'apertura del test. La griglia esatta e le convenzioni di misura saranno fissate sul ramo policy prima del training.
