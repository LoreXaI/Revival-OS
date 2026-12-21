# F2.5 · intervallo interno anteriore al trigger

Solo controllo offline con un flusso e una porta armata. Il suffisso cronologico di un anello saturo è utilizzabile per associazioni **locali** solo a condizioni più restrittive della normale decodifica. Il report integrale conserva `local_complete=false`. L'esempio ha 307 eventi sovrascritti e 4096 conservati. Dà due coppie univoche, entrambe con ritardo sintetico 8–32 ns. Produce `null` se manca il riferimento indipendente oppure se un TX concorrente subito prima dell'intervallo usa le stesse coordinate.

Collocare i moduli accanto a `decode.py` e `sync.py` oppure indicarne la directory in PYTHONPATH. Verificare con

```sh
python3 -B -m unittest -v test_inner
python3 -B inner_example.py | cmp - inner_example.json
```

La funzione `inner.interior(**case())` accetta gli ingressi illustrati in `inner_example.py`. Per v2 passare anche `decoder=decode_v2`. Una registrazione manuale satura è esclusa. Occorrono tutti i seguenti riscontri.

* Chi prepara la prova verifica l'identità di un solo flusso da capo a capo, assenza di proxy, epoca dei contatori, direzione, geometria e continuità effettiva di entrambi gli osservatori sull'intervallo dichiarato. Il riferimento indipendente deve identificare le origini locali e remote L0/E0 del primo ACK valido nelle coordinate relative esterne. Dopo la sovrascrittura il driver da solo non può dimostrarle. Nessuna ricerca del migliore allineamento. `anchor_sha256` individua la fonte indipendente già verificata. `scope_sha256` lega gli ingressi al suo digest. Questi digest permettono controlli d'identità, la certificazione resta a carico del chiamante. In assenza di prova non impostare i flag.
* `wire` riporta ogni segmento del flusso considerato nell'intervallo esterno, in ordine, con coordinate relative unwrapped e `end` esclusivo. TX e RX sono orientati come al driver. Una direzione trasporta dati e l'inversa ACK puri. `receiver=true` indica dati RX. Ogni distanza dalle origini deve stare strettamente entro mezzo spazio seriale. I segmenti aggregati senza confini osservati restano ignoti.
* Usare nanosecondi relativi, scambi bilaterali di sincronizzazione a cavallo della traccia, limiti superiori verificati agli errori di clock, deriva e cammino in entrambi i versi. `tx_path_ns` riguarda i dati anche per RX, `ack_path_ns` gli ACK. Il bordo utile è l'intersezione garantita sulla scala locale, delimitata dalla fine più precoce fra trigger tipo 7, ultimo evento e ultimo istante esterno, e dal più tardivo degli inizi possibili. Il tipo 7 è il ritorno lato stack e non l'istante del tentativo.
* L'intervallo di interesse, esteso ai due lati del massimo dei due tempi di cammino, deve rientrare **strettamente** in tale intersezione. L'associazione include tutti i candidati i cui intervalli temporali incerti toccano l'estensione. Una riga che tocca un bordo dell'intervallo di interesse, un concorrente compatibile anche fuori da esso o un abbinamento che lo attraversa impediscono l'esito. In entrambi i versi servono singleton reciproci e copertura completa per le righe dell'intervallo di interesse. L'assenza di un peer nella fascia esterna non elimina alcun candidato e non è un esito sulla fascia.

Il test non attribuisce cause TCP, confronta le coordinate disponibili senza inferire SACK, non abbina i tentativi dello stack a trame, non recupera il prefisso e non autorizza fit. Tempi e geometria della fixture sono inventati.
