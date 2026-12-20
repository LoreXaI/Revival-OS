# MEM-01 · modello per una coda RX

**La capacità della coda di restituzione non coincide con il numero delle pagine impegnate.** Linux 6.12.119 mantiene una pila locale fino a 128 elementi, alimentata a lotti di massimo 64, oltre al `ptr_ring`, alle pagine nei descrittori e a quelle nello stack. A questi elementi si aggiungono i frammenti di un eventuale copybreak. Il valore 0 in Linux richiede il valore di default 1.024 e la dimensione viene limitata a 16.384. Nel laboratorio la capacità 0 identifica esclusivamente R0/R1. R2 e R3 richiedono un valore positivo esplicito.

## Riproduzione

Dalla directory che contiene la sottocartella model. Solo libreria standard Python 3.11+ e per il differenziale un compilatore C11 con AddressSanitizer e UBSan. Non sono necessari moduli caricati o accessi al banco.

```bash
set -euo pipefail
out=$(mktemp -d)
python3 -B -m unittest -v model.test_model
python3 -B -m model.differential > "$out/check.json"
python3 -B -m model.falsify > "$out/discontinuity.json"
python3 -B -m model.pinning > "$out/pinning.json"
cmp "$out/check.json" model/check.json
cmp "$out/discontinuity.json" model/discontinuity.json
cmp "$out/pinning.json" model/pinning.json
```

[Implementazione](pages.py) · [Controlli](test_model.py) · [Fixture indipendente C](fixture.c) · [Accoppiamento](differential.py) · [Esperimento sulla capacità](falsify.py)

## Ipotesi del confronto

Il formato degli ingressi è una lista di coppie con istante intero in ns e lista dei pacchetti della callback. Ogni pacchetto contiene byte del frame fra 14 e 1.530, senza FCS o prefisso di due byte, durata fino all'ultimo rilascio SKB, indicatore di restituzione fuori contesto e indicatore di clone. Un eventuale quinto campo aggiunge ns di proprietà esterna successivi all'ultimo rilascio SKB. Gli arrivi sono imposti dall'esterno. Nessun campo costituisce una stima del clock reale. Una callback riceve da zero a 64 frame, rispetta il limite di 64 tentativi di refill e si ferma sul primo fallimento. Una lista vuota rappresenta un poll con budget 64 senza traffico. I casi a budget NAPI nullo richiedono le prove del driver. Un retry richiede un ulteriore evento esterno. Il simulatore non inventa un timer o una callback dopo la finestra.

Ad ogni istante si eseguono, in ordine, i rilasci di chiamate precedenti già scaduti, l'elaborazione RX, i rilasci immediati e il refill. I rilasci tra callback sono contabilizzati fuori dal poll. Una vita breve positiva può restituire la pagina solo al successivo evento. L'intero poll è istantaneo rispetto al clock degli arrivi. Lavoro CPU e durata si valorizzano separatamente. La soglia temporale di riuso sotto il tempo di una callback resta da calibrare. Un clone aggiunge un secondo riferimento logico al dato condiviso e una testa SKB. Il primo proprietario rilascia a metà durata, l'ultimo alla scadenza. La presenza di un clone fino al rilascio finale non implica da sola un rifiuto di riciclo. Un riferimento veramente esterno, esplicitato col quinto campo, causa invece il distacco dal pool e il rilascio differito della pagina senza mapping.

## Come il modello traduce il sorgente

- Nel [driver Marvell](https://github.com/gregkh/linux/blob/v6.12.119/drivers/net/ethernet/marvell/mv643xx_eth.c) la taglia richiesta per MTU 1500 è 1.536 B. Aggiungendo 32 B di pad e 248 B di shared info arrotondati a 256 B, ogni frammento occupa 1.824 B. Le dimensioni derivano dal controllo ARM locale. I percorsi [netdev e NAPI](https://github.com/gregkh/linux/blob/v6.12.119/net/core/skbuff.c) convergono su page_frag per questa taglia. R1 modifica l'ottenimento dei metadati e il contesto, mantenendo la geometria. La differenza CPU va imputata al costo degli SKB e al percorso BH, mai a una riduzione dei mapping.
- [Linux mm/page_alloc.c](https://github.com/gregkh/linux/blob/v6.12.119/mm/page_alloc.c) e [mm_types.h](https://github.com/gregkh/linux/blob/v6.12.119/include/linux/mm_types.h) descrivono il blocco da 32 KiB con fallback a 4 KiB. Nel modello ogni blocco ha una sola identità e ospita rispettivamente 17 o 2 frammenti RX. Solo il blocco corrente può ripartire dall'inizio se interamente restituito. Il tracciamento esclude il bias contabile interno del contatore di riferimenti. Nessun altro consumatore condivide la cache di frammenti nel modello, che ne addebita al servizio l'intera capacità occupata. Un batch di 128 descrittori R0 iniziali occupa 8 blocchi da 32 KiB. R2 ne richiede 128 da 4 KiB.
- [Linux net/core/page_pool.c](https://github.com/gregkh/linux/blob/v6.12.119/net/core/page_pool.c) e [types.h](https://github.com/gregkh/linux/blob/v6.12.119/include/net/page_pool/types.h) determinano la politica della cache. Ogni prelievo usa la cima della pila alloc. A pila vuota si trasferiscono al massimo 64 elementi dal ptr_ring, in ordine FIFO, e si consuma l'ultimo. In mancanza di pagine riciclate si tenta un lotto massimo di 64 pagine order 0. La quantità concessa può essere inferiore, con scarti per mapping fallito. Limite pagine e dimensione del lotto sono condizioni di stress del modello. In particolare `budget_pages` vincola solo la memoria fisica dei dati. Non include lo slab.
- La restituzione diretta presuppone che sia sicuro toccare la pila. La variante A1 usa page_pool_create senza cpuid o NAPI associata. Di conseguenza il percorso stack via napi_pp_put_page non ritorna direttamente alla pila, anche se il pacchetto non è classificato come remoto. `napi_local=True` studia solo la sensibilità ad una diversa associazione. Il copybreak R3 entro 128 B può rendere subito la pagina nel contesto NAPI ordinario. La copia passa per page_frag_alloc_1k sulle build con pagine da 4 KiB. Quattro frammenti piccoli condividono una pagina order 0. Un fallimento della copia torna al prestito R2 conservando il frame.
- Il driver sperimentale distingue map/unmap a ogni descrittore e mapping persistenti. Nel secondo caso ogni nuova pagina mappata comporta una sync per il dispositivo. Ciascuna RX sincronizza per la CPU. Ogni restituzione riciclabile sincronizza per il dispositivo anche se la coda risulterà piena. Le operazioni implicite della DMA API ordinaria restano incluse nei costi di map/unmap transitori. Il modello conta richieste di sincronizzazione. L'effettivo costo della manutenzione cache resta da misurare. Il percorso R0 con guasto mappatura o teardown è il controllo sicuro R0H, dato che il sorgente storico non controlla ogni errore.
- Il riferimento puntuale per il riciclo è [Linux 6.12.119](https://github.com/gregkh/linux/blob/v6.12.119/include/linux/ptr_ring.h). La coda ARM usa 2 × 32 / 4 = 16 slot per lotto di invalidazione, o 1 se il lotto supera metà della capacità. I puntatori invalidati in ritardo bloccano temporaneamente il produttore. Sono privi di proprietà logica della pagina già consumata. Il passaggio per fine anello forza l'invalidazione.

## Contabilità e limiti

`counts` somma i singoli `polls` e `outside` fino a horizon_ns, che in assenza di valore esplicito coincide con l'ultimo poll. `init` descrive solo il primo riempimento, `after` i rilasci dopo la finestra e `cleanup` lo svuotamento finale. Il pool è tenuto in vita fino al ritorno di tutti i riferimenti. Questo definisce il limite a riposo del modello e non prova lo smontaggio asincrono reale. Un'eventuale disattivazione prima dell'ultimo rilascio richiede le prove di teardown A1.

`alloc` conta blocchi fisici ottenuti, `pages` le pagine di base corrispondenti. `bulk` conta richieste di lotto. `frag` indica frammenti tradizionali o piccoli. `skb` comprende le teste per i cloni. `cache_get` comprende i prelievi di pagine appena allocate, `ring_get` i trasferimenti dal ptr_ring e `reused` soltanto i prelievi di pagine già pubblicate in precedenza. `local` e `remote` indicano le due destinazioni riuscite delle pagine al ritorno. `external` conta il contesto esterno dichiarato, `rejected` la pressione o la proprietà esterna e `ring_full` i rifiuti per mancanza di slot visibili al produttore. `max_deficit` è il massimo dei buchi dopo il refill, escluso il normale consumo prima del refill. Il conteggio delle operazioni sulla via di errore è funzionale. I casi con errori, perdita o lavoro parziale vanno esclusi dai confronti di costo.

Dopo ogni evento il modello confronta pagine, buffer, frammenti, teste, riferimenti e mapping. Il controllo completo con `audit=True` ricostruisce anche gli insiemi di proprietari indipendentemente dai contatori. `peak_pages` comprende i dati, `peak_refs` i riferimenti logici dei buffer compresi i cloni, `peak_mapped` i mapping. I tre massimi possono cadere in istanti diversi. Il picco in byte somma invece nello stesso istante dati, 192 B per testa SKB allineata, 4 B per puntatore di slot e per il pool costi stimati di 1.024 B sullo slab per 752 B di struttura, coda arrotondata alla successiva potenza di due con minimo 32 B e 320 B per nodo XArray da 300 B. Quest'ultimo calcolo adotta l'inviluppo della massima occupazione con allocazione degli ID liberi più bassi, indice zero riservato e fanout 64. Sono stime, escluse le perdite da frammentazione SLUB, i rilasci RCU pendenti, la cache privata delle teste NAPI e i descrittori comuni. Non si aggiungono nuovamente i metadati struct page già presenti nel memmap.

`little` integra il numero di buffer nello stack tra istanti successivi. La somma totale delle durate deve uguagliare l'area prima e dopo l'estremo della finestra. Per le sole pagine intere prestate, il prodotto tasso di ingresso di prestiti × durata media coincide con l'occupazione media della finestra solo se la coda residua è nulla. Il tasso è quello dei nuovi prestiti, non delle chiamate all'allocatore. Su finestre finite si conserva il termine di coda esplicito. Questa è una verifica interna della scala, non una conferma di stazionarietà.

## Prova di falsificazione della crescita monotona

La [matrice mirata](discontinuity.json) studia due arrivi ciascuno, entrambi con vita zero e nessuna pressione. Il ring RX da 128 parte pieno, la cache locale vuota. Si confrontano 18 capacità sulla stessa coppia senza cambiare timer, throughput o CPU. Superare la soglia del batching può rendere una coda più grande meno efficace.

Dopo il primo gruppo di 15, una coda da 31 elementi ha liberato tutti gli slot all'atto del consumo. A 32, invece, i primi 15 puntatori risultano ancora fisicamente occupati anche se le pagine sono già rientrate nel ring RX. Se ora arrivano 31 restituzioni per il secondo gruppo, ci sono solo 17 posti. Il modello prevede il rifiuto di 14 pagine e la richiesta di 64 pagine aggiuntive, di cui 50 rimangono in cache. Il controcontrollo usa 16 pacchetti nel primo gruppo per forzare l'invalidazione.

Una condizione sufficiente per escludere questo particolare costo, con gruppi da 1 a 64, restituzione immediata integrale e nessun rifiuto di altro tipo, è una capacità di **79 elementi**. Prima di ogni gruppo ci sono al massimo 15 slot ritirati in attesa di invalidazione. Ne restano almeno 64 disponibili. Tutto il gruppo entra nel ptr_ring e il successivo refill della cache lo consuma integralmente, lasciando entrambe le code logicamente vuote. Per induzione il caso continua a rispettare tale limite. La coppia 15 e 64 a capacità 78 prova che togliere anche un solo elemento può già produrre un rifiuto. Il limite cambia quando più poll restituiscono insieme, il pool parte con pagine libere, la cache è alimentata dal copybreak, le pagine sono respinte per altri motivi oppure l'architettura cambia la dimensione del lotto. Non è una raccomandazione di dimensionamento universale.

Per distinguere questa causa dalle pagine ancora trattenute dallo stack, contare quante pagine rientrano fra due richieste di refill della cache, quanto spesso la coda rifiuta il ritorno, la dimensione dei successivi lotti concessi e l'occupazione residua della cache al termine di un burst. La distanza in tempo fra i due gruppi, da sola, non libera uno slot ritirato. Occorre un avanzamento del consumatore o il passaggio per fine anello.

## Oltre la durata media · dove si concentrano i riferimenti lenti?

[Prova di raggruppamento](pinning.py) e [dati](pinning.json). Su 578 frame da 64 B, 34 gruppi di 17 ogni 500 µs, due sequenze trattengono ciascuna esattamente 34 frame per 50 ms. Nella prima sono i primi due gruppi interi. Nella seconda è il primo di ogni gruppo. Gli altri rilasci sono immediati. I numeri indicano pagine dati da 4 KiB ancora occupate a 17 ms, senza teste o metadati.

| Configurazione | Nessuna attesa | Gruppi interi | Riferimenti dispersi |
|---|---:|---:|---:|
| R0 blocchi order 3 | 64 | 80 | 336 |
| R0 fallback order 0 | 64 | 81 | 98 |
| R2 capacità 128 | 128 | 192 | 192 |
| R3 capacità 128 | 129 | 138 | 163 |

La stessa distribuzione delle durate rovescia la graduatoria RAM fra R0 order 3 e R2 cambiando soltanto la collocazione dei riferimenti lenti. Un solo frammento impedisce il rilascio del blocco da 32 KiB. Il fallback order 0 evita buona parte del vincolo ma richiede 289 allocazioni contro 34 durante il traffico. L'esempio forza la risonanza con 17 frammenti per blocco, un solo consumatore e una coda. Sul ferro servirebbe la distribuzione congiunta di ordine dell'allocazione, identità locale del blocco e durata dell'ultimo riferimento. La sola vita media o la sola curva marginale possono nascondere questa inversione.

## Verifiche

Tredici test e [confronto C](check.json) su 78 sequenze per 6.474 snapshot complessivi, con 15 campi confrontati senza divergenze. La fixture usa transizioni C indipendenti, sanitizzatori e ingressi fissi. Copre allocazioni a lotti, esaurimento, rigetto e riciclo del pool order 0. Non esegue il codice del kernel. I casi differenziali e le due prove mirate da 90 e 12 esecuzioni sono rigenerati due volte con digest identici tramite `bash model/verify.sh "$out"`.
