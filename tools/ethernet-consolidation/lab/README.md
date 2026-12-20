# Sonde opzionali e telemetria di riapertura

Tutte le sonde richiedono un profilo distinto. L'estremo OFF si ricostruisce dal genitore senza overlay né definizioni diagnostiche. ETH-T0 e MEM-T0 usano la sorgente C2 con overlay C0 e attivano anche i contatori C0. MEM-T0 qui è solo la variante su R0. Per formato, fasi e limiti vedere il [protocollo congelato](https://github.com/LoreXaI/Revival-OS/blob/29214f170259a58575da8ffac3a038b355db3cd1/tools/kirkwood-sim/mem01/LAB.md). L'istogramma R1/R1B è un altro esperimento e non incorpora C0.

## Turni di refill

[Contatori](hist.c) · [Derivazione e prova degli intervalli](derive.py) · [R1](R1-hist.patch) · [R1B](R1B-hist.patch). Disponibili solo nel profilo LCD UP PREEMPT_NONE senza NETPOLL. Le porte dei due controller possono entrambe avere port_num zero. La sonda considera solo la rete iniziale e l'ifindex fissato per l'intera finestra. Congelare anche nome, identità del device e topologia per escludere un riuso dell'indice.

Il parametro privato `refill_hist` è creato solo dalla patch di laboratorio. A riposo vale zero come selettore. Per una futura prova un operatore seleziona un ifindex positivo prima del carico, termina con zero dopo il drenaggio e legge solo da fermo. Un secondo avvio senza arresto e una lettura in cattura restituiscono EBUSY. Un nuovo avvio azzera i dati. Unità di osservazione è la **chiamata terminata**, inclusi ritorni anticipati. Escludere finestre con cambi di interfaccia o chiamate aperte al confine. Nessuna lettura MMIO aggiuntiva. Il kernel serializza l'accesso al parametro e il lock BH protegge la tabella. Non usare durante le prove di B.

| Colonna | Significato |
|---|---|
| n | Successi pubblicati dalla singola chiamata, 0…16 esatti, 17 indica oltre 16 |
| calls | Chiamate, compresi zero, primo errore e riempimento incompleto |
| open | Chiamate con budget INT_MAX |
| full | Chiamate con n esattamente pari al budget reale |
| fallback | Tentativi con netdev_alloc_skb, compresi quelli non riusciti. Nessuna seconda allocazione dopo un fallimento NAPI |
| alloc_fail, map_fail | Chiamate terminate al primo errore del tipo indicato |
| attempts | Successi effettivi più i due conteggi di errore, anche nel gruppo oltre 16 |
| full_napi | Chiamate a budget positivo consumato interamente sulla via NAPI senza fallimenti o fallback |

Eseguire `python3 score.py cattura.txt` sui dati congelati. Il lettore rifiuta esportazioni incomplete e relazioni di conteggio impossibili. Restituisce una stima nulla se manca il sottoinsieme coperto. Non decide il vincitore.

Per ogni riga 0…16 controllare `attempts = n × calls + alloc_fail + map_fail`. Le colonne si sovrappongono e hanno unità differenti. Solo per i turni `full_napi` con 1…16 successi l'audit ARM precedente stima il risparmio di parole come somma di `full_napi[n] × (7n − 13)`. Pubblicare anche la quota coperta su tutte le chiamate e su tutti i tentativi. Tenere separati i turni vuoti, le chiamate parziali, le riaperture e gli errori. Nessuna estrapolazione di cicli. La formula richiede disassemblato equivalente e non si applica al percorso strumentato. Con effetto stimato trascurabile o copertura insufficiente mantenere R1.

[Oggetti ARM](../arm.json) confronta separatamente memoria e codice delle due sonde con i rispettivi genitori. Anche con selettore inattivo la variante strumentata esegue lavoro, incluso il lock. Per il costo temporale servono bracci OFF, sonda inattiva e sonda attiva a pari traffico, con esportazione esclusa dalla finestra e ordine alternato. Ripetere infine OFF. Se il disturbo cambia la distribuzione osservata, scartare l'inferenza. Nessuna stima di tempo sul NAS è disponibile da questa build.

## Contratto per il Page Pool

Conservare per campione identificativo opaco, generazione, ordine del descrittore, lunghezza L2 con definizione di FCS, coda, clock, istante di consegna, ultimo rilascio, disponibilità in cache o ptr_ring, eventuale riuso, stato finale, perdita e motivo di indisponibilità. Per una coppia di frammenti servono anche ID comune della pagina e ordine di rilascio delle due metà. Non pubblicare indirizzi o dati dei pacchetti.

Il rilascio dell'ultimo riferimento di uno SKB ordinario può essere inosservabile. Tenerlo distinto da una pagina ancora in volo alla chiusura, censurata a destra, e da un evento perso. Il rientro nel pool non garantisce riuso immediato. Rilevare perdite, saturazione, collisioni, generazioni miste, aliasing del campionamento e risoluzione dell'orologio. I campi di riuso e correlazione fra frammenti sono requisiti futuri oltre la copertura di MEM-T0 su R0. Associare la distribuzione congiunta a misure di sync DMA, allocazioni, CPU, picco, RAM a riposo e memoria effettivamente addebitata al socket prima di riaprire la ricerca.
