# TX-RECLAIM-01 · Quando torna il credito del socket?

Esperimento offline per H3/96, candidata 1.91 `9a8e73e1`, Linux 6.12.119. **Conservare il reclaim nativo.** Un primo poll può restituire 64 descrittori senza liberare alcun clone TCP. L'effetto sull'invio dipende dal socket, dall'ACK e dalla possibilità di eseguire il tasklet. Nessun tempo di CPU o vantaggio sul 6282 è desumibile da questa matrice.

## Come riprodurre

Dalla cartella del kit, con Python 3 e sola libreria standard, per verificare il risultato allegato eseguire

```sh
python3 -B -m unittest -v test_credit
python3 -B credit.py | sha256sum
```

SHA-256 di `credit.json` con LF finale `675ed0380c2e5fb5796ae6416a5a56bbfabbb8647ded801500dca8b383b4b10e`. Nessun file di input privato. I test coprono anche l'ultimo clone, la soglia stretta, il ricontrollo dopo la barriera, i riferimenti e la mancata duplicazione del tasklet.

## Quale evento sblocca il lavoro?

1. In `net/ipv4/tcp_output.c` 1311–1379 l'invio con clone usa `skb_clone` o `pskb_copy` se già clonato. Si addebita il truesize del pacchetto in uscita. Un ACK puro **emesso** marcato come tale usa `__sock_wfree` (`net/core/sock.c` 2637), che rilascia memoria senza accodare il tasklet TCP. Un cambio di proprietario o di distruttore a valle può cambiare il percorso.
2. In `tcp_output.c` 2598–2664, 2835 e 3546, il confronto riguarda il totale già addebitato, inclusa la referenza di base, rispetto alla soglia del prossimo skb. Si usa il maggiore tra doppio truesize e pacing rate traslato, con tetto sysctl solo in SK_PACING_NONE. Seguono il fattore di ritrasmissione ed eventualmente il termine di tcp_tx_delay. Superamento stretto e almeno due nodi nella coda di ritrasmissione inducono THROTTLED e ricontrollo dopo barriera. La verifica del clone ancora in coda locale a riga 2940 è una protezione distinta, esclusa dalla matrice.
3. Il driver H3/96, SHA-256 `8686333b897d10e6ce4a6503f9dad0fc454e607c0fff950aa093466bda5b342a`, marca la fine dello skb con TX_ENABLE_INTERRUPT (781, 929, 977). Il reclaim (1070–1137) si ferma davanti a OWN e usa quel bit per estrarre e consumare lo skb. Sopprimere il solo bit rompe la corrispondenza. Il poll (2276–2366) separa 64 crediti TX in quanti di 16 dal budget RX. A credito esaurito con work_tx pendente conserva il lavoro e chiede un altro poll. Anche 64 esatti possono richiedere un giro vuoto. TX_END gestisce il kick separatamente.
4. Si assume che il consumo sia l'ultimo riferimento al clone. In `tcp_output.c` 1071–1237, tcp_wfree mantiene una referenza e richiede il tasklet per il socket strozzato e ancora fuori lista. ksoftirqd può differire finché resta in carico almeno SKB_TRUESIZE(1). Il tasklet rimuove QUEUED e prova il socket prima di rilasciare la referenza. Con proprietario utente subentra TCP_TSQ_DEFERRED e la ripresa dipende dal rilascio del socket.
5. In `net/ipv4/tcp_input.c` 3359, 4081, 5801 e 6236–6238 un ACK **ricevuto** che copra il primo skb può ridurre da due a uno i nodi ancora attesi e provocare una nuova prova di invio. Il clone può restare nel driver. Un ACK parziale che lasci due nodi non dà tale eccezione. Restano necessari dati, cwnd, finestra, pacing e condizioni di invio adeguati.

## Come leggere i 280 casi

La chiave è `descrittori A/descrittori B davanti/politica`. Da ASYM-01 `txdma/replay.py` a `f734323e` si riusano le prime lunghezze 37, 75, 94, 107 di `shape(tso=k)` per k 16, 32, 40, 46, con 65.536 B, MSS 1.448, offset 0. Un eventuale skb B da 37 precede due skb A su TX512. Il prefisso pronto contiene B se presente e il primo A. Il secondo A è ancora di DMA. Il modello congela quel prefisso fino al rilascio del primo A. Il credito di B non è trasferibile ad A.

A ha due nodi RTX, due addebiti sintetici da 65.536 B e una referenza, quindi 131.073 contro soglia 131.072 per l'invio successivo, pacing trascurabile. La soglia minima illustrativa per ksoftirqd è 512 B, lontana dai due casi 2 e 65.538. Nessuna di queste dimensioni è una misura del truesize in servizio.

- `native` inizia a tempo zero con lavoro TX segnalato. `plus16` aggiunge al massimo un quanto se i primi 64 non restituiscono alcuno skb. `rx`, `producer` e `timer` sostituiscono il primo servizio con una sola opportunità ipotetica all'arrivo dell'ACK, a un nuovo tentativo esterno del produttore o dopo 10 ms. Ipotizzano un controllo esplicito del ring. H3 ordinario non impone questa attesa. Il timer rappresenta una dose di un tick HZ100, senza garanzia di scadenza reale.
- `quiet` esclude altri stimoli. `producer` offre un tentativo a 64 µs. `peer` e `both` collocano un ACK utile a 191.971 o 441.891 ns. Si riusano la scala endpoint di ASYM-01 e il valore nominale RX 249.920 ns, sommati per il secondo caso solo come sensibilità. Nessuna misura di RTT o di fase dei descrittori. Il repoll sintetico vale 32 µs, salvo `late` con ACK a 191.971 ns e repoll a 249.920 ns. `ksoftirqd` e `owned` isolano le due forme di rinvio.
- `polls_desc` elenca i descrittori recuperati per poll. `release_ns` indica il rilascio del clone A. `eligible_ns` e `via` registrano la prima opportunità ammessa da TSQ. A parità di tempo si trattano poll, ACK, produttore, tasklet, con costo di esecuzione nullo. Si conserva il percorso del clone anche quando l'ACK precede il rilascio. Nessun nuovo skb viene inserito. `null` significa evento assente nel prefisso, senza conclusioni sul futuro.

Con 75 pronti il nativo fa 64+11 e il quanto supplementare ne recupera 75 subito. Con 94 o 107 resta il repoll. Con B davanti, il primo rilascio riguarda B e la regola non scatta. Con 74 pronti su 75 si incontra OWN. Nel caso `75/0/native` con `late`, l'ACK anticipa di 57.949 ns il rilascio. Con `quiet`, affidarsi solo a RX o al produttore lascia il clone senza occasione di recupero. Il test terminale con un unico skb separa l'obbligo di drenaggio da un eventuale risveglio TSQ.

Riaprire l'unico quanto aggiuntivo se un riscontro indipendente mostra attesa dovuta al repoll prima dell'ACK utile, socket effettivamente strozzato e coda pronta, verificando anche ritardo RX e costo di scansione. Conservare il segnale di completamento, l'ordine FIFO, i limiti di servizio e il drenaggio autonomo. Nessuna modifica applicata al driver o al sistema.
