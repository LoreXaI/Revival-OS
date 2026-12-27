# F6 · Come verificare le decisioni sul riciclo?

**Solo prototipo diagnostico offline.** Kernel 6.12.119 H3 uniprocessore, driver a selettori 89. Nessuna modifica alla build 89, al riarmo, alla politica di allocazione o ai servizi. Per usare i risultati occorre confrontare il costo aggiuntivo anche a sonda spenta. Conservare il riferimento 89 senza questo prototipo per il turno ordinario.

## Che cosa osserva

[Il generatore](overlay.py) richiede gli SHA esatti dei sorgenti e riproduce prima i due oggetti di riferimento. Compila in una cartella nuova i soli oggetti del driver e di `net/core/skbuff.c`. Il [contratto interno](cache90.h) non esporta simboli ai moduli. Non è previsto il collegamento o il caricamento.

Per ogni poll selezionato con slot T0 effettivamente assegnato, il driver circoscrive i giri di `txq_reclaim` e i due punti di chiamata di `mv643xx_eth_refill_turn`. Un giro può coprire più descrittori o nessuno. Il timer, il percorso forzato fuori poll, il riempimento iniziale, i poll saltati e i campioni senza slot restano fuori. Con passo 97 il campione può avere alias. Conservare il totale dei poll, il numero di slot usati e le perdite separatamente. Le finestre senza eventi del tipo osservato non stimano una probabilità.

[L’accessore](scope.inc) legge `skb_count` sotto `local_lock_nested_bh` ai due bordi. Sul profilo UP di H3 si applicano le stesse regole del core. Nessun lock attraversa l'operazione osservata. L'occupazione non prenota un elemento. Il contesto è statico su una sola CPU con softirq in esecuzione e interrupt abilitati. SMP, PREEMPT_RT e configurazioni prive di PREEMPT_NONE sono esclusi. La contabilità del core è limitata all'intervallo. Include eventuali attività annidate ammesse nello stesso contesto. Non identifica la provenienza di una testa o il passaggio da una porta all'altra. Il ramo di controllo del puntatore è presente anche con T0 spento.

## Lettura dopo arresto e prima del rilascio

Il nuovo attributo per interfaccia `f6_cache90` (0400) segue le stesse verifiche di generazione e lo stesso ordine di lock di `f6_stats`. Il formato [cache90-v2](stats.inc) espone ifindex, modo decimale, periodo T0 e slot conservati. Seguono le righe `reclaim` e `refill`, ciascuna con questi contatori cumulativi azzerati all'armamento T0.

| Colonne | Unità e significato |
|---|---|
| valid, rejected | Giri osservati interamente, giri rifiutati per contesto o sovrapposizione |
| pre, post, pre_empty, post_empty | Somme delle occupazioni, conteggi di giri con profondità zero |
| gets, batches, heads, failed | Prelievi riusciti, tentativi di allocazione in blocco, teste ottenute, tentativi con esito zero |
| puts, flushes | Depositi, scarichi effettivi di 32 teste al raggiungimento di 64 |
| referenced, fclone, poison | Ritorni anticipati per riferimento ancora attivo o fclone in napi_consume_skb e per mancato avvelenamento in napi_skb_cache_put |
| high, with_bulk, empty_bulk, with_flush, high_flush | Giri iniziati con almeno 48 teste, giri con almeno un tentativo bulk, intersezione con pre vuoto, giri con almeno uno scarico, intersezione con high |
| opportunities, shortfall, opportunity_bulk, shortfall_bulk | Giri con domanda R1 positiva, profondità iniziale insufficiente, tentativo bulk tra le opportunità, intersezione fra domanda insoddisfatta all’ingresso e tentativo bulk |

Le colonne consentono due tabelle 2×2 per giro. Con P conteggio del predittore, E dell'evento, J della loro intersezione, le quattro celle sono J, P−J, E−J e valid−P−E+J. In refill il predittore è `pre_empty` e l'evento `with_bulk`. In reclaim il predittore è `high` e l'evento `with_flush`. Un residuo negativo invalida il confronto. La soglia 48 deriva da 64 meno il quanto TX di 16 descrittori. Non tutti i descrittori liberano uno SKB. Gli eventi sono rilevati nei rami reali di get, put, kmem_cache_alloc_bulk e kmem_cache_free_bulk, indipendentemente dal saldo. Un tentativo bulk fallito conta come tentativo. Un riferimento trattenuto o una fclone non equivalgono a un deposito. Confrontare i due giri separatamente, distinguendo gli scarti.

### Quante teste mancano prima del refill?

La terza tabella 2×2 usa soltanto le opportunità di refill R1. Al posto di valid usare opportunities. P è shortfall, E è opportunity_bulk e J è shortfall_bulk. Il predittore scatta se la profondità iniziale è strettamente inferiore al minimo fra credito di refill rimasto, quanto di 16 descrittori e buchi del ring di quella coda **prima** del giro. Profondità uguale alla domanda conta come sufficiente. Credito esaurito, ring pieno, OOM già presente, allineamento incompatibile, percorso H3, contesto rifiutato e reclaim restano fuori dal denominatore. Un errore successivo di allocazione o mappatura conserva l’opportunità iniziale. Si osserva almeno un tentativo bulk anche se fallito. Non confrontare il numero di singole chiamate con il numero di giri.

La fixture controlla esplicitamente le soglie, inclusa una testa disponibile su due richieste. Nella variante R1 campionata del replay dei ring, 23 giri di refill validi producono 19 opportunità, 18 previsioni positive e 17 giri bulk, tutti fra i positivi. Il falso positivo è un errore simulato prima del prelievo. A sonda spenta o R1 disabilitato tutte e quattro le colonne sono nulle. Questi sono controlli funzionali costruiti, senza stima di accuratezza sul Marvell.

## Riproduzione

Da QK-01, con la toolchain H3 e `CC`, `QEMU` come per [la fixture 89](../README.md). TREE e BUILD sono la sorgente e l'output Kbuild originali. WORK è una cartella privata nuova, ARM89 è il T0.c generato da build.py della revisione 89.

```sh
python3 -B eth06/f6_driver/cache90/overlay.py "$TREE" "$BUILD" "$ARM89" "$WORK/arm" > "$WORK/build.json"
python3 -B eth06/f6_driver/cache90/verify.py "$WORK/arm" "$WORK/build.json" > "$WORK/fixture.json"
```

[Il replay](verify.py) riusa la fixture dei ring 89 con le funzioni estratte di get, put e consume e i [sostituti](fixture.inc) per allocatore, contesto e lock. Le immagini dei registri, i buffer, la contabilità dei riferimenti, DMA e KASAN sono simulati. Il replay verifica errori, esaurimento, refill, scarico, sovrapposizione, riferimenti, fclone, contatori a sonda spenta e accesa. Lo sysfs è verificato solo in compilazione.

I controlli ARM hanno riprodotto gli oggetti 8600a9a6 e b35bb74b. Nei due oggetti diagnostici il totale cresce di 2.199 B di testo, 20 B di dati e 800 B di BSS. Il frame di napi_skb_cache_get passa da 24 a 32 B, quello del poll rimane di 112 B. Host ASan/UBSan e ARM926 QEMU user hanno superato entrambi i riallineamenti, otto modi per OFF e ON. Restano ignoti il tempo sul silicio, il costo residuo sul resto dello stack, il margine dell'immagine collegata e l'efficacia predittiva reale. Il rientro di laboratorio consiste nell'escludere entrambi gli oggetti e usare i riferimenti 89 già verificati.
