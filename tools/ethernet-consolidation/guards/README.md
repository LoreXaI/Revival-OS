# ETH-H · verifica di correttezza e rischi residui

La priorità di ETH-H è indipendente dai tempi dell'allocatore. Il dossier prende le quattro patch storiche H, H-to-R1, R1 e R1B da [MEM-01, 29214f1](https://github.com/LoreXaI/Revival-OS/tree/29214f170259a58575da8ffac3a038b355db3cd1/tools/kirkwood-sim/mem01/patches). La verifica rifiuta input diversi dalla C2 pura, SHA-256 `7473c97b7e578c6c7984bc3245a78ee8523ba1e3ef6a15e0a601081cf55be08d`. Il percorso di prova considera una sola coda RX da 128 descrittori e una coda TX. Nessun accesso al banco.

## Serie e reversibilità

| Input | Delta da applicare con patch -p1 | Risultato | Scopo |
|---|---|---|---|
| R0, C2 senza C0 | H1.patch | H1 | Recupero dell'allocazione, timer, bit residui |
| H1 | H2.patch | H2 | Controllo del mapping e rilascio alla chiusura |
| H2 | H3.patch | H3 | Controllo delle lunghezze e protezione di rx_bytes |
| H3 | H4.patch | H | Riordino meccanico per riprodurre ETH-H esatta |
| R0 | H.patch | H | Percorso cumulativo breve alternativo |
| H | H-to-R1.patch | R1 | Allocatore nel contesto NAPI |
| H | H-to-R1B.patch | R1B | Alternativa di laboratorio con predicato all'ingresso del refill |
| R0 | R1.patch oppure R1B.patch | R1 oppure R1B | Alternative complete |

Scegliere una sola catena. Disattivare un delta invertendo a ritroso con patch -R -p1 e fuzz zero fino all'input desiderato. Per passare da R1 a R1B ritornare prima ad H. Applicare una patch completa di allocatore su H duplicherà le guardie. [split.py](split.py) produce le differenze dai sorgenti esatti e verifica applicazione e inversione separatamente. La serie lunga è utile alla review. La serie corta favorisce il confronto con le campagne conservate. Il nome H4 indica esclusivamente il quarto delta ETH-H. R4-frag rimane nell'archivio MEM-01.

## Matrice dei rischi

| Condizione suggerita dal codice C2 | Comportamento e criterio di prova | Correzione | Rischio da verificare |
|---|---|---|---|
| Fallisce l'allocazione in open alla prima richiesta o dopo tre successi | Il timer avvia NAPI, ma rxq_refill non conserva il bit di lavoro. Senza nuovi eventi il ring rimane a 0 o 3. Una RX successiva può riattivare il caso parziale | H1 conserva il bit anche quando il riempimento non era stato richiesto dal poll | Il retry resta governato da HZ/10 e dall'OOM di porta. La progressione di più code in pressione richiede una verifica propria |
| Budget zero durante un retry da poll ordinario | La pulizia iniziale di oom annulla il timer e non esegue lavoro RX. La fixture osserva il bit pending prima e dopo | H1 esce prima di toccare il timer | Nessun nuovo trattamento TX a budget zero. Rimane il limite C2 per NETPOLL |
| Fallisce txq_init dopo riempimento RX parziale | L'apertura fallita lascia il timer RX pendente benché NAPI sia disabilitato | H1 arma dopo le inizializzazioni riuscite | Verificare su ferro la finestra tra port_start e abilitazione delle maschere, incluse IRQ condivise |
| Arresto subito dopo un poll esattamente pieno | Il bit RX può sopravvivere fino alla nuova open | H1 azzera work_rx, work_rx_refill e oom prima di napi_enable | Un bit residuo non implica da solo perdita o stallo. Servono verifiche di concorrenza durante la riapertura |
| dma_map_single segnala errore | C2 avanza gli indici e pubblica il descrittore malgrado il fallimento. La fixture usa un indirizzo sentinella e osserva soltanto l'ownership | H2 verifica dma_mapping_error prima di impegnare lo slot, rilascia lo SKB e usa il retry H1 | Un guasto persistente di mapping può riattivare il retry indefinitamente. La causa si confonde con OOM nell'attuale bit di porta |
| Chiusura con descrittori popolati | rxq_deinit chiama il rilascio dello SKB senza il corrispondente unmap | H2 esegue unmap della geometria originale e poi libera, azzera lo slot e il puntatore dell'array | Da provare l'arresto effettivo del DMA prima del rilascio. Il costo reale e l'eventuale occupazione di risorse dipendono dal backend DMA |
| byte_cnt incoerente con FIRST e LAST, senza ERROR_SUMMARY | I valori iniettati 1, 19, 1541 arrivano alla chiamata skb_put con dimensione rispettivamente in underflow, insufficiente per ETH_HLEN o oltre la capacità. Con 1 anche rx_bytes va in underflow | H3 controlla i limiti inclusivi [20, 1536] sul target e aggiorna rx_bytes solo da 2 in su | Guardia precauzionale. Nessuna evidenza che il MAC fornisca questi conteggi errati. Le statistiche includono ancora conteggi di descrittori poi scartati |
| Riordino del refill | H3 ha già le correzioni funzionali. H4 estrae mem01_get_skb, anticipa la riserva dei due byte, generalizza il puntatore e sposta le variabili locali | Controllare che H sia identica alla patch completa | void ** riduce la verifica statica del tipo rispetto a struct sk_buff **. Costi e leggibilità vanno riesaminati prima di un'eventuale upstreamizzazione |

L'esistenza di un ramo raggiungibile nella fixture non stabilisce frequenza o danno sul TS-419P+. La [DMA API](https://docs.kernel.org/6.12/core-api/dma-api-howto.html) richiede controllo dell'errore e bilanciamento delle operazioni. Un mapping non controllato ha conseguenze potenzialmente gravi anche se raro. In H1/H2 un guasto ripetuto a budget RX esaurito può richiedere un ulteriore giro prima del timer. La semantica del completamento rifiutato e del riarmo è ereditata da C2. Va tenuta distinta dalla correzione del timer a [budget zero](https://docs.kernel.org/6.12/networking/napi.html).

## Geometria dell'allocazione e R1B

Con MTU 1.500 si riservano 1.536 B per il dispositivo. NET_SKB_PAD vale 32, NET_IP_ALIGN 2 e SKB_DMA_REALIGN zero sulla configurazione ARM LCD. H richiede 1.536 B a netdev_alloc_skb. R1 chiede 1.534 B a napi_alloc_skb perché l'helper riserva automaticamente anche NET_IP_ALIGN. In entrambi i casi la destinazione DMA inizia al byte 32, i dati utili al 34 e l'header IP ordinario al 48. Il calcolo della dimensione termina prima dell'area allineata per lo shared info. Il primo riempimento da processo segue H. In softirq la via NAPI richiede anche IRQ locali abilitati, assenza di hardirq e NET_IP_ALIGN uguale a due. Un tentativo NAPI fallito entra nel meccanismo OOM senza tentare una seconda allocazione nello stesso giro.

R1B valuta lo stesso predicato una volta per chiamata. Il turno usa allocazioni atomiche, DMA e pubblicazione. Non ci sono attese bloccanti esplicite tra i tentativi. Un IRQ annidato deve ripristinare il contesto interrotto. Una violazione del bilanciamento IRQ/BH in una funzione chiamata invaliderebbe anche questa ipotesi. Il limite operativo è il backend ARM verificato e lo stesso modello di preemption. Riesaminare il predicato con kernel RT, nuovi callback o cambi al contesto di esecuzione. R1B paga la scelta anche per chiamate a ring già pieno. L'[audit del disassemblato](https://github.com/LoreXaI/Revival-OS/blob/29214f170259a58575da8ffac3a038b355db3cd1/tools/kirkwood-sim/mem01/R1.md) stima sei parole ARM in più per una richiesta e 99 in meno per sedici riuscite su percorsi specifici. Un istogramma delle invocazioni, incluse quelle con zero successi e interruzioni, e misure sulla macchina restano indispensabili.

## Replay aggiunto

[check.py](check.py) usa [cases.c](cases.c) e [inject.h](inject.h) insieme alle fixture di MEM-01 congelate. Attraversa la sequenza di MTU 1500, 3772, 3773, 9500 e ritorno a 1500. A ogni riapertura richiede 128 slot, la stessa geometria di pad, il mapping completo del buffer e la consegna di un frame valido. I limiti osservati nel programma host riflettono un allocatore simulato che arrotonda a 32 B. Il margine reale del buffer dipende dall'allocatore del kernel.

L'altra prova tiene TX reclamabile per 32 poll con budget 64 e un'unica coda di ricezione, con 2.048 frame RX e 2.048 descrittori TX. Il mock TX risponde alla richiesta ordinaria di 16 descrittori e alla pulizia forzata per perdita link. In R1 e R1B l'allocatore NAPI gestisce 2.048 richieste, con 2.048 e 128 valutazioni del predicato di contesto. Le build host con NET_IP_ALIGN forzato a zero verificano il ripiego. La prova non copre il timing dei registri, la concorrenza reale fra CPU, i riordini DMA, gli interrupt annidati né un collegamento fisico. [Esiti per stadio](host.json). Le prove del [driver Linux condiviso](../upstream/README.md) escludono l'ipotesi di equità C2.
