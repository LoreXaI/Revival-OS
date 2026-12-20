# MEM-01 · due descrittori per pagina

Filone aggiuntivo, fuori dalla matrice originale. Le patch di [fragments.py](fragments.py) partono dalla stessa C2 con le guardie H e con i controlli SHA di [render.py](../driver/render.py). Il generatore riusa il codice sorgente comune. Ogni patch risultante si applica direttamente alla base. Nessuna modifica ai crediti, al ring, ad ACK o alla coalescenza.

| Variante | Buffer RX | Copia selettiva | Mapping |
|---|---|---|---|
| R3C | Una pagina per slot come R3 | Da 64 a 512 B inclusi | Persistente oppure transitorio, come R3 |
| R4 | Due frammenti da 2.048 B per pagina | Assente | Persistente |
| R4C | Stessa geometria R4 | Da 64 a 512 B inclusi | Persistente |

La macro MEM01_COPYBREAK seleziona la soglia alla compilazione, con default 128. Si confronta la lunghezza del frame Ethernet, inclusa l'intestazione, tolti i due ottetti iniziali hardware e la FCS. La copia usa napi_alloc_skb in softirq con IRQ abilitati, altrimenti netdev_alloc_skb_ip_align. Se l'allocazione per la copia fallisce si tenta la costruzione dello SKB sulla testa originale. MEM01_POOL_SIZE regola la coda delle pagine restituite. Un elemento del ptr_ring è sempre una pagina.

## Posizione nel percorso RX

R1 sostituisce la preparazione anticipata del buffer nel refill tramite napi_alloc_skb. Con Page Pool il buffer è già disponibile e viene collegato allo SKB dopo la ricezione. R2, R3 e R4 usano già napi_build_skb nel contesto appropriato. In [skbuff.c](https://github.com/gregkh/linux/blob/v6.12.119/net/core/skbuff.c) sia napi_alloc_skb sia napi_build_skb raggiungono __napi_build_skb nel percorso ordinario a frammenti. Non si può sommare il beneficio completo di R1 al riciclo di R2. Una seconda allocazione di dati porterebbe a una copia, che viene isolata in R3C ed R4C. Per il ripiego su SKB in caso di pool indisponibile si conserva H.

## Geometria e sincronizzazione

R4 ed R4C sono limitate a MTU 1.500, pagina da 4.096 B, linea e NET_SKB_PAD da 32 B, NET_IP_ALIGN di 2, allineamento DMA compatibile, spazio riservato allo shared info verificato a compilazione nel calcolo SKB_WITH_OVERHEAD. Un'incompatibilità o un errore nella creazione del pool seleziona H fino alla chiusura. Anche R3C verifica la compatibilità dell'allineamento. Entrambe le soglie includono la dimensione esatta del limite.

| Intervallo relativo nella pagina, estremo destro escluso | Prima metà | Seconda metà |
|---|---:|---:|
| Frammento, sincronizzazione verso CPU | [0, 2048) | [2048, 4096) |
| DMA del descrittore | [32, 1568) | [2080, 3616) |
| Primo byte del frame | 34 | 2082 |
| Area riservata allo shared info | [1792, 2048) | [3840, 4096) |

[pairs.c.inc](pairs.c.inc) salva nel puntatore per slot l'indirizzo virtuale basso del frammento. Si usa page_pool_alloc_frag in ordine zero senza HIGHMEM. La pagina si ricava con virt_to_page, l'offset con offset_in_page. Nessun puntatore aggiuntivo per descrittore. La dimensione hardware resta 1.536 B. A ogni presa di possesso, anche su pacchetto errato o chiusura, il driver sincronizza per CPU la metà relativa allo slot. Il controllo della lunghezza e gli accessi allo SKB si svolgono nella metà assegnata.

Il pool imposta DMA_FROM_DEVICE, PP_FLAG_DMA_MAP, PP_FLAG_DMA_SYNC_DEV, offset zero e max_len PAGE_SIZE. Il rilascio usa page_pool_put_full_page, oppure skb_mark_for_recycle seguito dal normale rilascio dello stack. Come indicato nel [contratto per i frammenti](https://docs.kernel.org/6.12/networking/page_pool.html), il sync per il dispositivo copre la pagina intera quando il core può riutilizzarla. In [Linux 6.12.119](https://github.com/gregkh/linux/blob/v6.12.119/net/core/page_pool.c) page_pool_alloc_frag gestisce internamente i riferimenti senza richiedere un flag aggiuntivo per il frazionamento. Sul target ARM il valore iniziale BIAS_MAX è 1.073.741.823. Il core sconta i riferimenti non emessi quando passa alla coppia successiva o chiude il pool. Se alla richiesta della pagina successiva i due frammenti sono già tornati e la pagina è riciclabile, page_pool_drain_frag può sincronizzare la pagina e riutilizzarla direttamente. Se resta un riferimento lo stack può continuare a usarlo. Alla chiusura page_pool_free_frag rilascia il credito residuo. Lo scrub rimuove i mapping residui anche se la fine degli ultimi riferimenti arriverà dopo.

A regime con coppie complete riciclate e senza errori vengono chiesti 2.048 B di sync verso CPU per frame e 4.096 B verso dispositivo ogni due frame. In media sono 4.096 B per frame complessivi, contro 3.072 per R2 in condizioni ideali. Questo aumento di un terzo nelle dimensioni richieste alle API va confrontato con i minori mapping e con gli aggiornamenti atomici dei riferimenti. Le richieste alle API non misurano il traffico effettivo sul bus.

## Ipotesi ulteriore da falsificare

Per 128 slot il primo riempimento R4 richiede 64 pagine dati anziché le 128 di R2. Sono 256 KiB contro 512 KiB, escluse cache di ritorno, allocazioni in lotti e metadati. Il risparmio sulle pagine a lungo trattenute dipende dall'ordine delle durate. Su 128 rilasci, 64 lunghi e 64 brevi, quando i brevi sono già terminati rimangono 32 pagine occupate se i lunghi sono raggruppati a coppie e 64 se sono alternati. Il secondo caso annulla il risparmio sulle pagine consegnate e ancora occupate. Servirebbero coppie osservabili con identità locale di pagina, generazione e indice della metà fino all'ultimo rilascio. MEM-T0 per R2 è inadeguata a distinguere questi casi e viene esclusa dai due prototipi frammentati.

Con lo stesso [layout ARM](../driver/truesize.json) lo SKB sulla metà ha truesize di 2.240 B, contro 2.016 di R0/R1, 4.288 di R2 e 1.216 di una copia NAPI piccola riuscita. In assenza di GRO la soglia per pareggiare la carica media R0 con R4C è di 7/32, cioè il 21,875% di copie riuscite se le durate sono uguali. Sale a 14/19, circa 73,68%, se le copie piccole vivono un decimo degli altri frame. Il modello considera soltanto la carica iniziale allo stack. Con R4C rimane da verificare la compatibilità GRO di SKB con pp_recycle diverso e il vincolo imposto dal vicino più lento.

## Controllo host

[check.py](check.py) riusa le prove C su C2, estrae dal kernel il frazionamento, lo scarico del credito e il conteggio dei riferimenti. [pool.h](pool.h) fornisce operazioni atomiche serializzate, mapping simbolici e controlli di ownership. Il primo riempimento deve pubblicare 128 slot distinti su 64 mapping per R4 ed R4C. [probe.h](probe.h) esercita ritorni fuori ordine, riciclo locale dopo scarico del credito, compagno ancora in uso e dismissione dopo una sola metà emessa. La fixture rilascia subito al sistema le pagine restituite fuori dal percorso di riciclo della coppia corrente. Cache e ptr_ring sono trattati separatamente nel simulatore. Per R3C ed R4C il test prova la soglia esatta e i due vicini a 64, 96, 128, 192, 256, 384 e 512 B. I contatori comprendono anche errori e teardown. Le prove non certificano la concorrenza Linux, la coerenza fisica, la latenza, l'affidabilità su silicio o il throughput.

Dalla directory side, con TREE che indica la base prodotta da base.sh e LINUX la sorgente 6.12.119 effettiva.

```bash
set -euo pipefail
out=$(mktemp -d)
for v in R3C R4 R4C; do
    python3 -B fragments.py "$TREE" "$v" > "$out/$v.patch"
    patch --dry-run --batch -d "$TREE" --fuzz=0 -p1 < "$out/$v.patch"
done
CC=cc python3 -B check.py "$TREE" "$LINUX" > "$out/pairs.json"
cmp "$out/pairs.json" pairs.json
```
