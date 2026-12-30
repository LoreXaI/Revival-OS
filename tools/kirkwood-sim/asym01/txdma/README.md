# ASYM-01 · Si possono riusare i mapping TX attraverso più segmenti?

**Tenere il percorso sperimentale fuori dalla candidata.** Con la geometria
MEM-02 il tetto è 44 coppie map/unmap evitabili per 64 KiB. Restano tutti i
descrittori, il controllo dei completamenti e la necessità di dimostrare
la proprietà dei buffer su errore e caduta del collegamento. Nessuna
misura del tempo risparmiato. Il replay non attiva alcuna modifica.

## Riproduzione

Eseguire `./check.sh` da questa directory con Python 3 standard, oppure
`./check.sh /percorso/assoluto/mv643xx_eth.c` per il riscontro aggiuntivo
sulla copia H3/96 della build. Il secondo controllo verifica il digest e
gli ancoraggi del sorgente. Il programma è un modello di proprietà, senza
compilazione, DMA, accessi al dispositivo o rilevazioni di traffico.

* Baseline Linux 6.12.119, candidata 87030aa, ricetta
  `kernel/candidate-191/build.sh`, sorgente MAC `8686333b` e oggetto
  `79f6b2c8` come nel manifesto pubblico HW-TX-01 v1. Riscontro storico
  ETH-06 F6 del simulatore 7f28d58, sezione MEM-02.
* Il driver in `drivers/net/ethernet/marvell/mv643xx_eth.c` righe 738–902
  usa `tso_start` e `tso_build_data` di `net/core/tso.c` (SHA-256
  `e9fdc4b66eac571137a67741527ebd44aa24379403d58b492c35be1519fc541d`).
  Il taglio avviene a ogni fine segmento o fine area sorgente. Le aree
  reali seguono testa lineare e frammenti dello SKB. Le campate da 4096 B
  allineate sono un ingresso sintetico. La sola lunghezza del file non le
  dimostra. Con frammento disallineato di massimo otto byte il driver può
  copiare nella zona delle intestazioni. Il replay esclude questo caso.

## Conteggi e proprietà

A MSS 1448, 65536 B danno 45 segmenti pieni e 376 B residui. Assumendo
32 segmenti per il primo SKB e 14 per il secondo, il confine a 46336 B
divide una delle 16 pagine. Risultano 46 intestazioni coerenti, 61 fette
di dati, 107 descrittori. Accorpare soltanto entro ciascuno SKB richiede
12 + 5 mapping. Con un segmento per gruppo si torna a 61 campate.
Quest'ultimo è un controllo di geometria, senza simulare la funzione
non GSO. Il limite di ammissione conservativo di `tso_count_descs` resta
distinto dal conteggio finale. L'interrupt è richiesto sull'ultimo
descrittore dell'SKB. Due SKB rilasciano due riferimenti, senza che questo
determini il numero di IRQ fisici.

Il ring logico da 512 slot attraversa il bordo. Ogni campata ha identità
propria, base, lunghezza originaria e un solo rilascio dopo l'ultimo uso.
Il replay esamina 17 guasti, uno per posizione di mapping, prima di
pubblicare il primo descrittore. Rilascia in ordine inverso e conserva
l'indice. In 107 tagli la coda residua viene recuperata dopo arresto DMA
assunto. Quattro controlli negativi rifiutano unmap prematuro e recupero
forzato senza arresto. Servirebbe conservare per ciascun ultimo uso tipo
di API, indirizzo DMA e lunghezza originari anche attraverso più poll,
con tutte le sincronizzazioni e i vincoli di cache. Le intestazioni
coerenti non entrano nella lista di unmap.

## Perché il veto rimane

In H3/96 `txq_reclaim` scarica per descrittore dati. Riutilizzare lo
stesso mapping cambiando solo l'indirizzo consegnato non è corretto.
Inoltre, `txq_put_data_tso` incrementa il cursore prima di verificare la
mappatura. Se fallisce la seconda, nell'esempio sono avanzati quattro slot,
il primo comando resta in attesa, un mapping precedente richiede rilascio.
Il ramo `err_release` mantiene un TODO e ritorna al chiamante che libera
lo SKB. È un controesempio statico al riuso diretto della gestione errori.
Non documenta un guasto osservato sulla macchina.

Su stop, `port_reset` attende il trasmettitore prima del teardown.
Su link down, `handle_link_event` forza il reclaim e poi riposiziona il
puntatore hardware. Manca una prova indipendente dello stato DMA in quel
punto. Prima di proporre codice servono garanzie su entrambi i percorsi,
sul ritiro di ogni mapping fallibile, sull'accesso CPU e sulle barriere,
oltre alla frequenza reale delle campate idonee e al costo netto rispetto
alla contabilità aggiuntiva. Nessun beneficio viene sommato a MAP2.
