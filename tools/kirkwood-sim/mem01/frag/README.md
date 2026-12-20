# Due teste per pagina e durata dell'ultimo riferimento

Questa estensione usa il percorso Page Pool di Linux 6.12.119 con pagine di ordine zero. R4 divide la pagina in due teste da 2 048 B. R4C copia i frame con lunghezza fino alla soglia inclusa, fra 64 e 512 B. Il fallimento della copia conserva il percorso R4. Nessuna modifica ai dati storici M1.

## Riproduzione

Dalla radice di MEM-01, con `K` puntato al sorgente Linux 6.12.119 e un compilatore C host con ASan e UBSan, eseguire i tre controlli.

```sh
python3 -B -m unittest frag.test_frag
python3 -B -m frag.diff "$K" | diff -u frag/diff.json -
python3 -B -m frag.panel | diff -u frag/panel.json -
```

Per verificare anche gli stati intermedi usare `frag.simulate(events, "R4C", 64, copybreak=128, audit=True)`. Con R4 omettere la soglia. Gli eventi e i domini contabili seguono [model](../model/README.md). Ogni evento di ricezione ha lunghezza in byte senza allineamento e FCS, durata di possesso in ns, indicatore di rilascio remoto e indicatore di clone. La simulazione richiede la proprietà persistente della mappatura e disabilita il riciclo automatico locale. Le prove con un ulteriore riferimento ordinario oltre l'ultimo SKB sono escluse esplicitamente in R4/R4C. Restano coperte dal modello delle pagine intere.

## Proprietà verificate

* Ogni testa conserva una pagina, una generazione e un indice. La pagina possiede un solo mapping. Il controllo completo riconcilia la maschera delle metà, i descrittori, i ritorni attesi, la cache locale, il ptr_ring, le copie e i cloni. I cloni prolungano la stessa concessione fino all'ultimo rilascio.
* La prima metà impegna gli offset [0, 2048), la seconda [2048, 4096). La finestra del descrittore è rispettivamente [32, 1568) o [2080, 3616). La coda allineata per skb_shared_info inizia a 1792 o 3840. Il modello richiede linee da 32 B, una sincronizzazione CPU di 2048 B per testa ritirata e una sincronizzazione per dispositivo di 4096 B all'inizializzazione o al riciclo della pagina. Un rilascio intermedio conserva l'altra metà. Le lunghezze sincronizzate esprimono intervalli di indirizzi, il traffico effettivo sul bus richiede una misura.
* Come in `net/core/page_pool.c`, un'unica pagina corrente riceve il bias ARM32 di 1 073 741 823. La seconda metà usa il credito esistente. Soltanto la richiesta successiva che eccede lo spazio rimuove il bias residuo. Se i due utilizzatori hanno già restituito le teste, la pagina può essere sincronizzata e riusata direttamente. Altrimenti la riciclabilità dipende dall'ultimo ritorno. In chiusura `page_pool_free_frag` rimuove anche un bias parziale e libera senza una sincronizzazione di riuso.
* Il percorso di copia restituisce subito la testa. Solo l'ultimo riferimento effettivo può restituire la pagina alla cache locale nel poll. I ritorni dallo stack seguono il ptr_ring. Sono ereditati i limiti di bulk, la liberazione differita degli slot, il rifiuto periodico del riciclo e il limite delle pagine. L'allocatore di teste piccole usa quattro unità da 1 KiB per pagina. Il costo di un tentativo di copia fallito resta separabile tramite `copy_fallback`.
* L'occupazione RAM include pagine fisiche uniche, metadati SKB, pool, slot e stima dei nodi XArray come in M1. `peak_refs` conta oggetti fisici del pool, frammenti di copia e cloni. `peak_leases` conta le teste del pool concesse. `peak_stranded` conta pagine con una sola metà ancora attiva e l'altra già restituita. `little.pool_area_ns` misura l'integrale delle teste concesse allo stack e `little.unique_page_area_ns` quello delle loro pagine uniche. I rispettivi campi tail separano il ritardo dopo la finestra. Cache, descrittori e copie restano distinti.
* `fragment_get` e `fragment_put` contano le teste, `bias_drain` le rimozioni del bias, `bias_recycle` i riusi diretti durante il drain e `last_return` gli ultimi rilasci fuori bias. `pp_atomic_sub` e `pp_last_fast` distinguono i due rami di `page_pool_unref_netmem` nel modello seriale. Il consumo di cicli, la contesa e la coerenza DMA sul Kirkwood restano da qualificare.

## Controprove

Il differenziale importa a esecuzione avviata `page_pool_alloc_frag_netmem`, `page_pool_drain_frag`, `page_pool_free_frag` e `page_pool_unref_netmem` dal tree locale. Usa primitive seriali, una pagina nuova per allocazione a freddo e ritorni attraverso una FIFO con prelievo a lotti. Confronta a ogni evento identità della pagina, offset, totale mappato da inizio prova, contatore reale con bias, utenti della pagina corrente, sincronizzazioni dispositivo, sottrazioni atomiche e occupazione del ptr_ring. Le prove OOM, ring pieno, clone e ritardo appartengono ai test del simulatore.

Il pannello usa un ptr_ring da 64 elementi, 128 descrittori e dodici poll a distanza di 1 ms. R3 e R4C copiano fino a 128 B. Le operazioni riportate includono gli ultimi ritorni oltre l'orizzonte e tengono separati avvio e chiusura. `ack` e `data` impongono rilascio immediato. `odd-mixed` alterna 17, 31 e 63 frame con durate miste e cloni. `pair` e `alternate` conservano esattamente lo stesso traffico e la stessa distribuzione dei ritardi, disponendo i 32 rilasci lenti di ciascun poll su 16 o 32 pagine. Questo confronto isola il costo della dipendenza fra vicini. Il segnale utile per una futura misura è la distribuzione congiunta delle durate di due descrittori consecutivi, insieme agli offset di refill e al tempo fino al ritorno effettivo.

## Risultati e limiti

I 1 003 confronti su otto campi non hanno evidenziato divergenze. Le 20 righe del pannello sono simulazioni. Su 768 ACK immediati il picco di R4 scende da 128 a 64 pagine rispetto a R2. Gli intervalli sincronizzati in ciascuna direzione crescono da 1 179 648 a 1 572 864 B. Con rilasci lenti disposti a coppie e poi alternati, R4 passa da 806,4 a 1 612,8 pagina·ms in stack. Il picco sale da 192 a 256 pagine e i nuovi mapping da 128 a 192. R4C usa 144 pagine in entrambi i casi copiando tutti gli ACK. Questa sensibilità giustifica il controllo dell'ordine dei rilasci prima di scegliere una soglia statica.

Il picco è campionato ai confini degli eventi. In R3 e R4C una copia che alloca una pagina e causa nello stesso evento lo scarto della vecchia pagina può nascondere una sovrapposizione transitoria di una pagina più metadati. Il modello chiude la coda dopo aver esaurito i ritorni attesi. La distruzione anticipata con SKB ancora in volo segue un percorso diverso di rimozione dei mapping, coperto dal banco host del driver. Le ipotesi DMA restano da qualificare fisicamente.
