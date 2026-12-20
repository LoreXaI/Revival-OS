# MEM-01 · audit RX e prototipi C2

Le varianti sono estratti e modifiche sperimentali per il laboratorio offline. Nessun caricamento su QNAP. Il [generatore](render.py) verifica gli SHA-256 di driver e Kconfig. L'estratto C usa C2 pura. Le varianti con C0 e T0 sono destinazioni separate per la compilazione. Ogni patch parte dalla stessa C2. Non applicarle in serie.

| Variante | Intervento | Costo potenzialmente evitato |
|---|---|---|
| R0 | C2 originale, 64 TX, budget RX chiamante 64 e 64 tentativi di refill. Turno 16 | Controllo storico |
| H | Guardie comuni per mapping, lunghezza, inizializzazione, teardown e tentativi OOM | Controllo di sicurezza per isolare i costi delle guardie |
| R1 | H con allocazione SKB via NAPI nei soli contesti softirq normali | Coppia esplicita di disabilitazione/riabilitazione BH per allocazione ordinaria e chiamate all'allocatore dei metadati. Restano le protezioni della cache NAPI |
| R2 | H con Page Pool per coda e pagina intera. Costruzione SKB dopo la ricezione | Allocazioni di pagine e mapping se disponibili pagine di ritorno. Costruzione degli SKB evitata per frame invalidi |
| R3 | R2 con copia selettiva dei frame fino a 128 B inclusi | Durata di possesso della pagina RX per pacchetti piccoli. Richiede copia e spazio per un secondo buffer |

R2 ed R3 selezionano PAGE_POOL nel Kconfig perché l'opzione è assente nella configurazione LCD storica. Le due modalità compilabili usano il mapping persistente per default oppure `-DMEM01_TRANSIENT` per map/unmap a ogni utilizzo. Quest'ultimo confronto mantiene la stessa geometria di riciclo. `-DMEM01_POOL_SIZE=N` configura il solo ptr_ring tra 8 e 512. Il default del prototipo è 128 per riprodurre la scala del ring, senza pretesa di ottimalità. Il core userebbe 1.024 con pool_size zero. La scelta avviene alla creazione, senza ridimensionamento a caldo.

## Percorso originale e layout

Riferimenti locali verificati nella sorgente r4 di [mv643xx_eth.c](https://github.com/gregkh/linux/blob/v6.12.119/drivers/net/ethernet/marvell/mv643xx_eth.c), [skbuff.c](https://github.com/gregkh/linux/blob/v6.12.119/net/core/skbuff.c), [skbuff.h](https://github.com/gregkh/linux/blob/v6.12.119/include/linux/skbuff.h) e [page_alloc.c](https://github.com/gregkh/linux/blob/v6.12.119/mm/page_alloc.c).

Per MTU 1.500 il driver aggiunge 36 B, inclusi due ottetti iniziali hardware, intestazione Ethernet, quattro VLAN possibili e FCS. L'arrotondamento a otto lascia 1.536 B. Con cache line e NET_SKB_PAD entrambi a 32, SKB_DMA_REALIGN è nullo. La destinazione DMA inizia al byte 32. Il frame utile inizia al byte 34, l'header IP ordinario al 48. Il conteggio hardware comprende i due ottetti e i quattro di FCS. La statistica rx_bytes sottrae i primi due e la consegna allo stack ne sottrae sei. Un frame più corto di ETH_HLEN o oltre la dimensione del buffer viene scartato nelle varianti protette. Restano obbligatori i bit FIRST, LAST e l'assenza di ERROR_SUMMARY.

La [proiezione del layout ARM](truesize.py) distingue la carica iniziale allo stack dalla RAM fisica. La struttura SKB di 176 B arrotonda a 192 e skb_shared_info di 248 B a 256. SKB_TRUESIZE(0) vale 448. La tabella usa la dimensione utile passata a SKB_TRUESIZE dopo aver tolto l'area riservata allo shared info.

| Caso | Allocazione per testa, B | Inizio shared info | truesize iniziale, B |
|---|---:|---:|---:|
| R0/R1 a MTU 1.500 | 1.824 | 1.568 | 2.016 |
| R2 o R3 senza copia | 4.096 | 3.840 | 4.288 |
| R3 copia NAPI fino a 128 B | 1.024 | 768 | 1.216 |
| Ipotesi futura di due mezze pagine | 2.048 | 1.792 | 2.240 |

R0 usa netdev_alloc_skb. A questa taglia il kernel normale usa page_frag_alloc sulla cache per CPU e __build_skb per la struttura. L'allocatore dei frammenti tenta 32 KiB di ordine 3 e ripiega sull'ordine 0. Un blocco da 32 KiB può contenere 17 frammenti da 1.824 B e una pagina ne contiene due. Il ring vuoto al primo riempimento di 128 slot può quindi impegnare circa 64 pagine e 24 KiB di strutture allineate. Un singolo frammento trattenuto può impedire il rilascio del blocco condiviso. R1 chiede 1.534 B a napi_alloc_skb, che riserva automaticamente altri 32+2 B e usa una cache di metadati alimentata a lotti di 16. Il DMA parte due byte prima dei dati. Fuori dal contesto previsto, come in open, si usa netdev_alloc_skb. R1 conserva map e unmap per singolo buffer. Questa differenza impone di contare chiamate e costi effettivi anziché assumere una pagina nuova per skb.

## DMA, riciclo e chiusura

Il core [page_pool.c](https://github.com/gregkh/linux/blob/v6.12.119/net/core/page_pool.c) usa cache locale di 128 posizioni, lotto fino a 64, ptr_ring separato e capienza indipendente dalle pagine in volo. Sul target a 32 bit il ptr_ring differisce il recupero degli slot consumati a gruppi di 16 per capacità da 32 in su. La disponibilità del pool non autorizza il riciclo di una pagina posseduta dallo stack. Le pagine esaurite possono essere sostituite tramite nuove allocazioni. Il limite complessivo dipende anche da quante pagine l'applicazione trattiene.

R2 non associa un consumatore NAPI automatico al pool. La creazione standard usa cpuid −1 e napi nullo. Per il ritorno ordinario skb_mark_for_recycle abilita il percorso di rilascio page_pool tramite skb_pp_recycle e napi_pp_put_page. Il ritorno passa da ptr_ring ed eventualmente dall'allocatore se il ring è pieno. L'ultimo rilascio dello SKB può essere rinviato da clone, trasferimento della testa a GRO o ulteriori riferimenti. page_pool può staccare la pagina quando i riferimenti reali sono elevati o la pagina è di riserva. Solo una copia R3 riuscita o una costruzione SKB fallita possono usare il ritorno diretto in softirq, con IRQ abilitati e senza hardirq. Con errore della copia si tenta la normale costruzione R2. Se fallisce anche l'allocazione dei metadati, la pagina torna al pool e il frame è conteggiato fra gli scarti. Nessun doppio tentativo indefinito.

Il mapping persistente usa PP_FLAG_DMA_MAP e PP_FLAG_DMA_SYNC_DEV, DMA_FROM_DEVICE. Il core mappa l'intera pagina una volta. Si sincronizza l'area dati di 1.536 B all'offset 32, sia verso CPU prima di leggere sia verso dispositivo al riciclo, anche per pacchetti corti. page_pool_dma_sync_for_cpu riceve zero come offset aggiuntivo, perché l'helper aggiunge già pool->p.offset. Non si presume coerenza. [Il percorso ARM](https://github.com/gregkh/linux/blob/v6.12.119/arch/arm/mm/dma-mapping.c) comprende manutenzione della cache nelle direzioni CPU e dispositivo. Il ramo transitorio usa dma_map_page e dma_unmap_page della sola finestra allineata. La [DMA API](https://docs.kernel.org/6.12/core-api/dma-api-howto.html) mantiene il vincolo di ownership in entrambi i casi. Non si eliminano le barriere, il controllo dell'ownership del descrittore o le pubblicazioni hardware.

Per le pagine persistenti il core registra gli indici DMA in XArray. Su ARM LCD PAGE_OFFSET 0xc0000000, PP_SIGNATURE 0x40, shift 7, 23 bit, indici da 1 a 8.388.607. La capacità supera le 131.072 pagine teoriche dei 512 MiB. I nodi reali hanno 64 slot con BASE_SMALL spento e 300 B di struttura prima dell'arrotondamento. Sono necessari anche pool, coda delle restituzioni, puntatori per descrittore e metadati SLUB. Per il mapping transitorio non si attiva l'indice persistente. Le pagine gestite dal sistema hanno già struct page e non vanno contate nuovamente per ogni riuso.

Ogni pool viene creato dopo l'allocazione del ring e prima del primo refill. Un MTU incompatibile con pagina singola o l'impossibilità di creare il pool selezionano il percorso H per tutta la vita della coda. La guardia dimensionale richiede headroom, area DMA arrotondata per linea cache e shared info senza sovrapposizioni. Un cambio MTU richiude e riapre l'interfaccia. La coda conserva la vecchia geometria fino a teardown. Dopo la disabilitazione della RX si prendono in carico i descrittori rimasti e si restituiscono i rispettivi buffer, poi page_pool_destroy consente al core di terminare asincronamente se restano riferimenti. Il reset TX puro non distrugge il ring RX. Le interazioni reali di reset, error handling e carrier richiedono ancora qualifica.

Nel percorso R0 rxq_refill non verifica l'esito di dma_map_single e rxq_deinit libera gli SKB residui senza il corrispondente unmap. Le varianti H e successive verificano il mapping prima della pubblicazione, conservano il bit di lavoro se il primo riempimento è parziale e attivano il timer dopo il successo delle inizializzazioni. Se NETPOLL invoca con budget zero durante OOM, la variante protetta esce prima di annullare il timer di recupero. Questo caso non produce un campione T0. Non si cambia la semantica storica di TX con budget zero o di riarmo dopo completamento rifiutato. Le [regole NAPI](https://docs.kernel.org/6.12/networking/napi.html) richiedono una verifica dedicata di queste due condizioni prima di proporre codice operativo. Nessuna chiamata RX o page pool è ammessa con budget zero.

Con linea da 32 B la condizione per pagina intera equivale a MTU ≤ 3.772. Su cambio MTU il driver ricalcola skb_size prima dello stop. Per questo la restituzione usa le dimensioni originali del descrittore o del pool, indipendenti dalla nuova dimensione calcolata. Il primo page_pool_scrub disabilita la sincronizzazione verso il dispositivo, attende gli eventuali produttori secondo le condizioni del core e rimuove i mapping residui tramite XArray anche con SKB ancora in volo. Vita dello SKB e durata del mapping possono terminare in istanti distinti. L'implementazione originale di change_mtu segnala nei log una riapertura fallita ma restituisce comunque zero. Il test inietta questa condizione e pretende che NAPI sia disabilitato e le risorse RX siano rilasciate. Un esito zero di quella chiamata non dimostra l'avvenuta riapertura.

## Ipotesi supplementare di pressione sul socket

Il [controllo analitico](truesize.py) ipotizza buffer non aggregati, senza autotuning. In una dotazione teorica di 256 KiB entrano 130 cariche R0/R1, 61 R2 o 215 R3 con copia. A pari durata media, R3 pareggia R0 sulla carica iniziale media solo dal 73,96% di copie riuscite. Con piccoli pacchetti che vivono un decimo degli altri la soglia aumenta. Il contributo dipende dalla frazione di tempo di occupazione, non solo dal numero di ACK. Il [percorso TCP](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp_input.c) può modificare la carica e l'ammissione in funzione dello stato del ricevitore. Questa capacità teorica non prevede il throughput TCP.

Inoltre [skb_gro_receive](https://github.com/gregkh/linux/blob/v6.12.119/net/core/gro.c) e skb_try_coalesce rifiutano di combinare buffer aventi pp_recycle diverso. Su 64 candidati dello stesso flusso con metà copie e metà pagine ci sono 63 confini di tipo se alternati, uno se raggruppati. Si tratta di occasioni potenziali di incompatibilità. I flussi reali e gli ACK non sono necessariamente candidati all'aggregazione. Confrontare in futuro frame piccoli e grandi nello stesso flusso, registrando distribuzione GRO e pressione di ricezione. Un esito privo di aggregazioni miste o senza effetti sulla coda smentirebbe questa pista.

Un ulteriore prototipo potrebbe suddividere ogni pagina in due frammenti da 2.048 B per scendere a 2.240 B di truesize mantenendo pp_recycle uniforme. La [documentazione Page Pool](https://docs.kernel.org/6.12/networking/page_pool.html) impone di sincronizzare tutti i frammenti prima del ritorno dell'ultimo. Va verificata la durata comune di pagina e il costo della sincronizzazione estesa prima di confrontarlo con R2. Nessuna divisione in frammenti nel codice corrente.

## Confronto con il successore Marvell

In [mvneta](https://github.com/gregkh/linux/blob/v6.12.119/drivers/net/ethernet/marvell/mvneta.c) il percorso software crea un pool per coda con mapping e sync per dispositivo, recupera l'indirizzo DMA e costruisce lo SKB sulla pagina con build_skb e skb_mark_for_recycle. Con XDP può selezionare DMA_BIDIRECTIONAL. L'altro percorso con gestore hardware dei buffer usa anche rx_copybreak a 256 B. MEM-01 prende come riferimento il meccanismo software senza introdurre XDP. Il limite R3 di 128 B è una scelta sperimentale indipendente sul frame completo senza FCS. Per uno scambio TCP basta generalmente a copiare gli ACK con opzioni ordinarie. Non è stato misurato un limite ottimale.

## Controlli differenziali host

[verify.py](verify.py) preleva dalla sorgente verificata corpi C di gestione del ring, ricezione, refill, poll, apertura, arresto, ripristino dopo TX timeout e cambio MTU. [host.c](host.c) usa le stesse operazioni e sequenze di input per il confronto sui pacchetti validi. Verifica singolarmente ogni byte, lunghezza, allineamento e checksum hardware dichiarato, poi confronta conteggio e firma della sequenza delle lunghezze. Gli scenari includono 20 giri da 128 descrittori a ring saturo, esaurimento budget esatto, 127/128/129 B, un riferimento aggiuntivo sopravvissuto alla chiusura e il riavvio del port in seguito a timeout TX.

Per R0 lo svuotamento finale prima della chiusura evita di incorrere nella mancata unmap storica. Da H in poi si aggiungono ring vuoto al primo riempimento, OOM parziale, NETPOLL simulato a budget zero con timer pendente, mapping fallito, frame invalido o troncato, passaggio al massimo MTU 9.500, inizializzazione TX fallita dopo tre pubblicazioni RX e riapertura. Con i pool si forzano anche errori di creazione, costruzione degli SKB e copia R3. I contatori di mapping, sync, restituzioni dirette e chiamate NAPI coprono l'intero programma e dipendono dai diversi casi di errore. Solo la fase di pacchetti validi condivide il denominatore.

[shim.h](shim.h) sostituisce servizi Linux, registri, timer, PHY, TX, scheduler, allocatori, DMA e stack. Ogni allocazione del pool host usa una nuova pagina e ogni restituzione la libera. Un registro segue le aree DMA visibili ai descrittori. Anche in modalità persistente la fixture identifica soltanto la finestra dati e termina il mapping a ogni rilascio o allo stop se anteriore, senza emulare cache e ptr_ring. Il modello A2 tratta il riuso. I due riferimenti imitano la durata condivisa di un clone, senza implementare skb_clone o GRO. I sanitizzatori verificano gli accessi alla memoria host. Restano da qualificare la concorrenza durante il reset, la fine effettiva del DMA, il recupero del servizio dopo riapertura fallita, le cache non coerenti, la durata asincrona dei riferimenti Linux, il vero NETPOLL e le tempistiche sul silicio.

## Riproduzione

Dalla directory driver, con TREE che punta alla copia di C2 pura generata da base.sh e LAYOUT al file JSON delle costanti ARM. CC deve essere il compilatore nativo, con supporto ASan e UBSan. Utilizzare una directory temporanea privata.

```bash
set -euo pipefail
out=$(mktemp -d)
for v in H R1 R2 R3; do
    python3 -B render.py "$TREE" "$v" > "$out/$v.patch"
    patch --dry-run --batch -d "$TREE" --fuzz=0 -p1 < "$out/$v.patch"
done
CC=cc python3 -B verify.py "$TREE" > "$out/host.json"
python3 -B truesize.py "$LAYOUT" > "$out/truesize.json"
cmp "$out/host.json" host.json
cmp "$out/truesize.json" truesize.json
```
