# DIAG-V3-RX · Chi può accedere alla coda del buffer?

**Proposta offline su 1fb35a120c25b855d1a21fdc19e540585aff7cc5, Linux 6.12.119, H3/96, MTU 1500.** Conservare il riferimento. Per isolare il riuso dei buffer durante TX, valutare in una sorella separata la copia delle trame brevi con entrambe le sincronizzazioni complete. Lasciare disattivata RX-SYNC sullo SKB consegnato. Questa revisione di sorgenti e risultati preesistenti non qualifica alcuna immagine né misura il MAC.

## Riscontro del contratto

Nel simulatore a `258e5d8422b94901dc077da18a8e95a4d0bef497` vedere [audit DIAG](https://github.com/LoreXaI/Revival-OS/tree/258e5d8422b94901dc077da18a8e95a4d0bef497/tools/kirkwood-sim/diagv3/sync) e [CB128](https://github.com/LoreXaI/Revival-OS/tree/258e5d8422b94901dc077da18a8e95a4d0bef497/tools/kirkwood-sim/asym01/copybreak). Il prototipo CB128 ha SHA256 `1e3580717c4744fab22e26295c6b8186b55ac00a93b0148ac8944b493b4f4221`. I suoi oggetti ARM e il ritorno esatto in arm.txt riguardano il sorgente H3 8686333b. Ho riletto anche il sorgente strumentato DIAG v2 del deposito HR-SOFTIRQ-01, mv643xx_eth.c 47b1b71c. I numeri di riga seguenti si riferiscono a quest’ultimo.

* **REF.** Righe 610–665, il map streaming DMA_FROM_DEVICE copre il tratto fino a skb_end_pointer. Riserva iniziale di due byte dopo la pubblicazione, senza cambiare indirizzo DMA o dimensione. Righe 514–580, OWN restituito, rmb, unmap completo, poi consegna o scarto. Su H3 ordinario si tratta di 1536 B allineati a 32. Righe 459–468 e 2044–2056, disabilitazione con attesa ed unmap di ogni slot occupato.
* **RX-SYNC con SKIP.** Il sync parziale è ammesso per una mappa contigua (Documentation/core-api/dma-api.rst 429–461, include/linux/dma-mapping.h 395–406). Unmap con SKIP omette però il ritorno CPU della parte rimanente (kernel/dma/direct.h 68–82 e 115–124). Anche supponendo scritture MAC esatte, con byte_cnt 96 il primo SKB finisce a 92. L'append TCP di 64 B tramite skb_try_coalesce scrive fino a 156 escluso. Restano 60 B oltre il prefisso. Il rilascio del frammento presenta lo stesso problema di proprietà anche senza append. Allungare il prefisso di una linea non basta. Sync CPU completo e unmap con SKIP non riducono la superficie e complicano il contratto. Nessuna abbreviazione dell’unmap.
* **CB128 originale.** La coda resta mappata sul dispositivo. Al GRO va esclusivamente una copia indipendente. Il controesempio TCP non si applica. Il prefisso CPU è arrotondato alla linea e il ritorno device copre tutti i 1536 B. Prima di scegliere il prefisso verificare anche la copia effettiva nella build finale. skb_copy_to_linear_data chiama memcpy, il template ARM arch/arm/lib/copy_template.S contiene allineamenti e PLD. Distinguere accessi effettivi e suggerimenti di prelievo. La sola lunghezza C non è un audit dell'oggetto. Nessuna evidenza qui di letture fuori limite o di corruzione.

## Variante minima da discriminare

1. Stessa selezione CB128, senza parser TCP. Dopo OWN restituito e rmb ammettere solo FIRST e LAST insieme, ERROR_SUMMARY assente, byte_cnt fra 20 e 128 inclusi, finestra 1536, indirizzi CPU di base e DMA allineati a 32, nessun pfmemalloc. Prima di toccare dati allocare lo SKB indipendente con netdev_alloc_skb_ip_align. Su fallimento o riserva liberare l’eventuale copia e ripiegare sul riferimento, compreso lo scarto dei frame errati.
2. Sostituire nel prototipo il solo sync CPU parziale con dma_sync_single_for_cpu sull’intera mappa. Stesso device padre, handle, dimensione e direzione. Copiare esattamente [2, byte_cnt − 4) dalla base nella copia. Nessuna scrittura CPU nei dati originali. Conservare sync integrale per device prima del riarmo. Per 72 B si consegnano 66 B e si contabilizzano 70 B come in REF. Conservare checksum, eth_type_trans e GRO sulla copia. Nessun secondo skb_reserve sull’originale.
3. Contare un RX, parcheggiare lo slot mappato e rifornire in ordine da rx_used_desc al credito ordinario. Mai saltare un buco per allocazione fallita. Un posto riarmato consuma un credito, rimangono i quanti da 16 e l'addebito OOM (2187–2197). Preservare entrambe le wmb attorno a OWN. Con coda quiescente, attivi più parcheggiati equivalgono alle mappe vive, un solo unmap completo per ciascuna prima di liberare. Non disattivare la gestione dei parcheggiati mentre esistono. Preferire ritorno a REF con arresto della coda e ricreazione completa.

## Costo e condizione di riapertura

Il confronto utile separa REF, copia con due sync completi e solo dopo la verifica della copia CB128 con prefisso. Il primo confronto isola riuso e copia a parità di superficie. Il secondo isola la superficie. Non attivare contemporaneamente modifiche TX, RX-PAGE, RX-ALIGN o anticipazione del refill. Sul Feroceon non coerente si prevedono ancora entrambe le passate esterne e la passata L1 al ritorno device. La copia completa risparmia il nuovo map e l'allocazione grande, ma paga allocazione piccola, copia, due sync e gestione dei parcheggiati. Per le 17 posizioni sintetiche a passo 1824 e byte_cnt 72, expected.json stima 76 coppie L2 in REF contro 55 nel prototipo con prefisso, con sync completi sulla stessa geometria restano 76. Nessuna conversione lineare in cicli, transazioni o beneficio di servizio.

Per riprodurre le verifiche finite dal simulatore indicato, eseguire separatamente dalla radice di quel checkout.

```sh
cd tools/kirkwood-sim/asym01/copybreak
python3 -B test.py | diff -u expected.json -
```

Per l'altro caso seguire il README di diagv3/sync. I 109 casi positivi del modello CB128 e gli anelli fino a 12 slot non esercitano il driver. Questa nota riusa i loro risultati, senza nuova esecuzione. Prima di qualificare una variante restano tre controlli.

- Controllo dell'oggetto ARM ricomposto e della proprietà di ciascuna linea, incluso l'ultimo byte per 95/96/97 e 127/128/129. Marcatori in ogni linea, append TCP e riciclo. Distinguere il limite delle scritture del 6282, non osservato, dalla dimostrazione di restituzione CPU. Per RX-SYNC 20–1024 con SKIP manca quest'ultima anche se le scritture fossero esatte.
- Ring misto fino al wrap con un buco prima di un parcheggiato, errore di map, allocazione fallita e riserva, budget zero e pieno, OOM e ripresa, ultimo pacchetto senza altro traffico, cambio MTU e arresto a ogni prefisso. Verificare assenza di doppio unmap, dati persi, riarmo anticipato e stallo.
- Confronti in ordini inversi su TX, RX a dati pieni e misto. Separare trame brevi idonee, copie riuscite, ripieghi e ACK identificati. Un frame corto può trasportare dati. Il 2,178% storico sui segmenti dati non stima la quota ACK. Misurare costo del ramo anche sugli esclusi, CPU per MiB utile, latenze e pressione. Senza vantaggio ripetibile o con regressione conservare REF.
