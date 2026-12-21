# ETH-06 F2.5 · orologi e segmenti

Questo controllo offline verifica il formato e la possibilità di abbinare eventi di una singola connessione TCP osservata in due punti. Le prove incluse sono sintetiche. Non stabiliscono il costo delle sonde, la presenza di perdite fisiche, il motivo di un recupero TCP o la latenza del NAS. Nessuna taratura. I tempi e le geometrie di esempio sono convenzionali.

## Riproduzione

Dalla directory dei moduli, con Python 3.10 o successivo e la sola libreria standard, eseguire:

~~~sh
python3 -B -m unittest -v test_f25
python3 -B example.py | cmp - example.json
~~~

`example.py` costruisce in memoria record little endian, un controllo per il lato che emette i dati e un secondo per il lato che li riceve. Per entrambe le direzioni del flusso il margine residuo fra le due osservazioni è 10–30 ns nella fixture. Senza riferimenti di sincronizzazione il risultato temporale è null. Il ritorno −11 della prima fixture riguarda un tentativo TCP distinto.

## Dal file di una porta al rapporto

`python3 -B decode.py PORT.bin --header LINE.txt` legge il file già congelato e una sola riga di controllo, completa di LF. In alternativa `python3 -B decode.py PORT.bin PORT.json` accetta gli stessi dieci campi con circular e trigger booleani. La riga è `f25-v1 port capacity seen saved lost unanchored errors circular trigger tail_remaining`. Il chiamante attesta che file e intestazione appartengano alla stessa porta e generazione. Il file non contiene tale identità. Conservare il rapporto completo e i tempi monotoni di boot solo nell'archivio privato.

- Ogni record è lungo 32 byte, formato `<Q6I` per ns, poll_id, irq_id, seq, ack, length e tag. I record sono già in ordine cronologico, anche nell'anello. Sono ammessi timestamp uguali. Le capacità 4096, 16384, 32768 e 65536 sono per porta. `seen = saved + lost`. Il modo lineare perde la coda, l'anello perde il prefisso. Il contatore unanchored indica osservazioni 6 o 7 senza base e non rientra in seen. Un errore di ispezione o formato invalida la decodifica ordinaria.
- I tipi 1, 2 e 3 marcano IRQ, ingresso poll con budget e uscita con lavoro restituito. Gli identificativi rappresentano l'ultimo ingresso per porta. Per RX pre-GRO (4), l'appartenenza a un poll richiede il suo inizio osservato. Un ingresso mancante al bordo resta esplicito. Un TX (5) indica presentazione al driver, anche prima di un possibile errore di linearizzazione. Non prova accettazione o uscita sul cavo.
- I tipi 6 e 7 delimitano il tentativo e il ritorno della chiamata TCP successivi al conteggio di ritrasmissione. Si conservano seq, lunghezza dello skb, numero di segmenti, stato di congestione e codice di ritorno con segno. Non sono due trasmissioni. La lunghezza skb non sostituisce la lunghezza del payload osservata sul cavo. Il collegamento 6→7 verifica i campi invarianti e l'ordine senza annidamento. Un TX fra i due eventi non viene attribuito automaticamente al tentativo.
- Il primo 7 attiva la coda globale di 64 eventi condivisa tra le porte. Il trigger può essere vero senza 7 nel file, anche per saturazione lineare. A zero eventi residui l'intestazione da sola non fornisce una prova indipendente della causa di arresto. Il decoder non riempie le lacune.
- `decode.export(report, receiver=False, error_ns=...)` conserva i dati TX e gli ACK di ritorno. Con receiver vero conserva dati RX e ACK TX. Altri eventi TCP sono segnalati in omitted_ids. La copertura locale restituita è necessaria e non attesta da sola che l'intero trasferimento sia nella finestra. Il chiamante deve verificare il perimetro, il clock, gli eventuali estremi incompleti e le perdite di entrambe le fonti.

## Due orologi e due spazi di sequenza

`sync.Clock` usa scambi distinti e ordinati, almeno uno prima e uno dopo gli eventi. Una riga contiene [invio esterno e0, ricezione locale l1, invio locale l2, ricezione esterna e3]. Le quattro osservazioni devono appartenere al medesimo scambio. Per F(e) tempo locale simultaneo a e, la causalità impone F(e0) ≤ l1 e F(e3) ≥ l2. Si allargano questi due vincoli di sync_error_ns, errore massimo già espresso in tempo locale, comprendente posizionamento e quantizzazione degli istanti. La variazione dell'offset F(e) − e è limitata da drift_ppm × distanza / 10⁶. Intersezione degli inviluppi, arrotondamento verso l'esterno e inversione monotona non presuppongono cammini simmetrici. Fuori dagli scambi di copertura si restituisce null. Vincoli incompatibili sono respinti. Senza limiti indipendenti sugli orologi non è lecito stimarli dagli eventi che si vogliono associare.

La prima osservazione 4 o 5 con ACK valido stabilisce insieme L0 e E0. TX usa (seq−L0, ack−E0) e RX (seq−E0, ack−L0), modulo 2³². L'altra osservazione deve essere ricondotta al medesimo pacchetto di riferimento e alla stessa connessione. Non usare il primo evento di ciascuna traccia separatamente. Se manca il prefisso non assumere un nuovo zero. Escludere ambiguità di giro e limitare le distanze seriali a meno di 2³¹ byte con riferimenti esterni verificati.

`sync.associate` richiede per ogni lato eventi ordinati con id locale univoco, ns, error_ns, kind tx/rx secondo l'orientamento locale, seq, end escluso e ack relativi. Gli intervalli di percorso [min,max] in ns locali riguardano il verso dati (tx_path_ns, anche in ricezione) e gli ACK puri (ack_path_ns). Con sola causalità usare [0,null]. In TX il segmento esterno segue la presentazione, in RX la precede. L'intervallo restituito comprende tutti i passaggi tra questi punti. Un timestamp di completamento TX non è adatto a questo vincolo.

Il conteggio GSO non determina i confini. Con più segmenti servono lunghezze `segments_B` attestate indipendentemente, che sommino alla lunghezza completa con le stesse informazioni ACK. Una cattura esterna deve già rappresentare segmenti individuali. Se manca la geometria di un evento, l'intera direzione resta indeterminata. Lo stesso vale se manca l'ACK. L'assenza di SACK nella sonda rimane null. Il contenuto SACK interviene solo se noto su entrambi i lati. Non si acquisiscono opzioni, identità né payload.

Unione delle sole compatibilità su direzione, intervallo di sequenza, ACK e finestra causale. Si richiede un unico candidato in entrambi i sensi. Le ripetizioni con più candidati restano ambigue. La compatibilità temporale è marginale per evento, senza una stima comune dei ritardi né garanzia di causalità. Mancate associazioni non indicano perdita di pacchetti. Il conteggio usa estremi ordinati, senza materializzare tutte le coppie di ACK duplicati.

`qk_consumer.consume` usa i campi relativi di `eth06.sequence.analyse` per una sola connessione osservata integralmente, con origine SYN e finestra di lavoro allineata prima della riduzione. Il clock di riferimento esterno è quello del ponte nella stessa coordinata dei suoi eventi. La cattura al ponte precede eventuali interventi del condizionatore. Quando le due basi mancano, la cattura è incompleta o una coppia è ambigua, la serie di ritardi non è disponibile. Escludere il proxy SLIRP che termina TCP. Il simulatore Kirkwood può usare i limiti come sensibilità dichiarata, senza trasferire tempi TCG o inferire costi di IRQ, DMA e ritrasmissione.
