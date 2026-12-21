# F2.5 v2 · Conservare un GET intero sulle due porte

**Scelta da verificare.** Con due banche indipendenti da 131.072 eventi e 32.768 poll **per porta** servono 19,5 MiB di dati dinamici. Nei 28 GET storici le ipotesi senza aggregazione TX con due poll per IRQ e anche quelle con quattro poll e ingressi raddoppiati lasciano il margine del 25%. A 65.536 eventi per porta la prima ipotesi copre i dati grezzi, ma manca il margine in cinque casi. Lo stress sulle IRQ mostra che può esaurirsi prima il banco dei poll. Si tratta di contabilità condizionata. Nessuna osservazione simultanea GE0/GE1 sul silicio, qualifica del firmware, modifica ai verdetti precedenti o taratura.

## Da dove arrivano i conteggi

Nel ramo Kirkwood, EVIDENCE identifica la directory `wiki/docs/testing/evidence/eth06`. Le 28 tracce uniche provengono da `app-standby-v2/perf-result.json`. Le prime 25 hanno riscontro anche in `read-pairs-v1/input.json`, le due successive in `standby-split-v1/coexist.json`. L'ultima è il riferimento OFF di perf-result, già compresa nelle 28. Il pilota standby stock OFF è distinto. Le finestre appartengono a 13 trasferimenti MEM-03 close, 10 ETH-06 e 5 SYS-01. Includono il trasferimento RAM01 interrotto dopo la consegna. L'insieme non costituisce una nuova serie A/A.

Ogni riga di `sources.json` lega per SHA-256 il CSV dei sette sink, il doppio estremo TCP, il flusso della guardia e il manifesto di finestra. Si verifica la continuità del cookie per lato. Le impronte dei primi due artefatti coincidono con quelle pubbliche per tutti i GET. L'estrazione dai grezzi è necessaria per verificare autonomamente i campioni IRQ e gli ulteriori contatori TCP assenti dagli allegati. I delta pubblicati non permettono la ricostruzione delle trame.

* Le finestre client di 49 MiB, da begin a end nel clock monotono del PC, durano 4,087–9,745 s. Ordine submit e recv riferito all'ID, sink in ordine di consegna.
* Sul NAS data_segs_out varia da 35.496 a 35.868, segs_out da 35.497 a 35.869, segs_in da 2.239 a 2.505. I 1.373 segmenti ritrasmessi nell'insieme sono già contabilizzati. Non si aggiungono una seconda volta a TX.
* Le misure del contatore IRQ della porta avvengono tra send e reply di ciascuna interrogazione. Si usa il campione più vicino la cui risposta precede begin e quello più vicino il cui invio segue end. Il delta esterno è 2.330–3.277. Tra la prima e l'ultima interrogazione interamente incluse il delta interno è 1.609–2.622. Queste coppie delimitano gli incrementi durante il GET se il contatore è monotono e ciascuna lettura avviene nella propria interrogazione. L'intervallo include il traffico di controllo. La frequenza in observed_interval_peak_per_s usa il delta di uptime NAS in centesimi di secondo, con la sua quantizzazione. Non è un picco istantaneo.
* Da primo a ultimo campione dell'intera guardia si osservano 3.052–3.909 IRQ in 18,05–33,83 s. È una sensibilità a cattura prolungata, a pari traffico filtrato. L'eventuale lavoro del flusso al di fuori degli estremi TCP rimane ignoto.

### Caso OFF di riferimento

`sys01-e08-standby-perf-aa-01-1` dura 4,307857795 s. Delta NAS 35.756 segmenti TX, di cui 35.754 dati, e 2.389 RX, di cui 10 dati. I 258 ritrasmessi figurano già nei contatori d'uscita. Il delta RTO vale uno, senza identificazione causale della singola trasmissione. Gli ingressi non sono tutti ACK puri. Delta IRQ interno 1.824, esterno 2.845, guardia intera 3.635. Con due poll per IRQ il conteggio ipotetico è 2.845 + 11.380 + 2.389 + 35.756 + 516 = **52.886 eventi**, 66.108 col margine. Sull'intera guardia si arriva a 56.836 eventi e 71.045 col margine. Le due serie di conteggi occupano finestre diverse.

## Modello di carico

Registrazione per tutta la finestra, trigger automatico disabilitato, passo poll 1. Con I IRQ, P poll, R ingressi filtrati prima di GRO e T SKB all'ingresso TX, eventi = I + 2P + R + T + 2H. H sono le richieste che raggiungono entrambi i punti supplementari del kernel. Si ipotizza una richiesta per segmento ritrasmesso. La segmentazione multipla e i ritorni anticipati rendono sconosciuto il numero effettivo. Il costo 2H riguarda solo la strumentazione della richiesta.

T è calcolato come ceil(data_segs_out / gruppo TX) più i segmenti senza dati. GSO/TSO possono ridurre il numero di SKB osservati dal driver. Raggruppare il totale è un'ipotesi favorevole che ignora i confini. R usa segs_in oppure il doppio come stress per ingressi pre-GRO, scarti, aggregazioni e finestre non coincidenti. Non si divide per un fattore GRO un conteggio a monte. I rapporti poll/IRQ non sono misurati. IRQ vuote, ripoll e riattivazioni autonome possono cambiarli.

| Scenario | Gruppo TX | P/I | RX × | IRQ × | Max eventi | Max poll | Eventi +25% | Poll +25% |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| gso16 | 16 | 1 | 1 | 1 | 15.321 | 3.277 | 19.152 | 4.097 |
| gso4 | 4 | 2 | 1 | 1 | 28.600 | 6.554 | 35.750 | 8.193 |
| plain | 1 | 2 | 1 | 1 | 55.501 | 6.554 | 69.377 | 8.193 |
| whole_guard | 1 | 2 | 1 | guardia intera | 58.661 | 7.818 | 73.327 | 9.773 |
| dense | 1 | 4 | 2 | 1 | 71.114 | 13.108 | 88.893 | 16.385 |
| stress | 1 | 4 | 2 | 2 | 100.607 | 26.216 | 125.759 | 32.770 |
| poll_overflow | 1 | 6 | 2 | 2 | 126.823 | 39.324 | 158.529 | 49.155 |

Il margine è ceil(1,25 × domanda) per ciascuna banca. I 32.768 poll consentono al più 26.214 poll grezzi con tale margine. Nello scenario stress manca il margine su un GET per due posizioni. Con sei poll e IRQ raddoppiate solo 20 GET su 28 entrano integralmente anche aumentando a 262.144 eventi. La prima perdita pone fine alla validità integrale.

## Memoria e scritture

| Eventi per porta | Eventi su due porte | Poll su due porte | Totale dinamico | Copertura plain grezza / con margine |
|---:|---:|---:|---:|---:|
| 32.768 | 2 MiB | 11,5 MiB | 13,5 MiB | 0 / 0 |
| 65.536 | 4 MiB | 11,5 MiB | 15,5 MiB | 28 / 23 |
| 131.072 | 8 MiB | 11,5 MiB | 19,5 MiB | 28 / 28 |
| 262.144 | 16 MiB | 11,5 MiB | 27,5 MiB | 28 / 28 |

La variante da 524.288 eventi è ammessa solo per una porta, con 5,75 MiB di poll per 21,75 MiB complessivi. Si applica il limite di 16 MiB sulla sola somma degli eventi. La ripartizione è rigida. Con 131.072 su una porta e 65.536 sull'altra il margine plain resta 23/28 a pari domanda per porta. A domanda aggregata invariata, la ripartizione teorica 50/50 su 32.768 per porta dà 28/23, quella 75/25 dà 0/0. Non si trasferisce capacità fra banche.

La memoria temporanea effettiva comprende anche pagine, strutture del kernel, T0 statico ed eventuali copie di esportazione. Allocare e verificare prima della cattura, prevedere il rifiuto di allocazione, rilasciare dopo congelamento ed esportazione verificata. I campioni dinamici aggiungono 184 B per poll e 32 B per evento. Nel caso plain massimo sono 2.981.968 B logici per porta. A capacità sufficiente, aumentare le posizioni non cambia queste scritture per GET. La modalità circolare sovrascrive i primi record dopo il riempimento, la lineare non scrive più i record eccedenti. Restano filtri, contatori, accessi al clock, interferenze cache e intervalli con IRQ mascherate. Le scritture logiche non misurano il traffico fisico o i tempi della sonda.

## Cronologia ipotetica e limiti

Per plain e stress si concentrano gli incrementi IRQ e i rispettivi poll all'estremo di risposta di ogni campione. Le altre marcature sono ripartite per le dimensioni 8+8+8+8+8+8+1 MiB e concentrate alla fine di ogni submit oppure di ogni recv, conservando l'ordine effettivo dei rispettivi eventi. Sono prove di sensibilità a raffiche, senza distribuzione uniforme o ricostruzione dell'ordine causale. Il primo eccesso per 32.768 eventi nel caso OFF plain cade a 2,648 oppure 3,412 s dal begin secondo il posizionamento. Le date non stimano il momento reale di saturazione.

In full.json, peak_events_ms contiene per ogni finestra mobile semiaperta da 10, 60 e 200 ms tre conteggi aggregati. Il primo usa una porta, il secondo due copie simultanee, il terzo due copie sfasate di 50 ms. Lo sfasamento può diminuire il picco aggregato senza cambiare la capienza necessaria per porta. Le sequenze replicate non dimostrano che il sistema sostenga il doppio della domanda.

Per l'impiego fisico mancano i numeri veri dei poll e degli SKB per porta, le scadenze di armamento, il tempo di lettura e l'effetto sul carico. Verificare su ogni banca ID, estremi, contatori, ancoraggio, assenza di errori, assenza di sovrascritture o scarti e copertura congiunta dell'intervallo. Arresto manuale anticipato o congelamento al primo evento non valgono come GET intero. I confronti temporali richiedono controlli distinti con e senza strumentazione.

## Replica offline

Python 3.10+ e libreria standard. L'estratto pubblico basta per il confronto con le tre fonti pubbliche. L'operazione opzionale sull'archivio richiede le ricevute originali sotto la radice dei lotti conservati.

```sh
sha256sum -c SHA256SUMS
python3 -B -m unittest -v test_full
python3 -B full.py "$EVIDENCE" > replay.json
cmp full.json replay.json
# Opzionale con archivio locale
python3 -B extract.py "$ARCHIVES" "$EVIDENCE/app-standby-v2/perf-result.json" > fresh.json
cmp sources.json fresh.json
```

In summary.by_bank i vettori sono [GET interi, GET interi anche con margine]. one usa una porta, mirror due carichi identici, equal e skew dividono le cardinalità aggregate. Il caso asymmetric usa due carichi identici su banche da 131.072 e 65.536. Ogni durata è relativa. Le impronte degli ingressi supplementari permettono la verifica sul deposito originale. Nessun dato di taratura.
