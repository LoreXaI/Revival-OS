# TX-RECLAIM-01 · Quando il reclaim può cambiare un ACK?

**Conservare il percorso H3.** A parità di ingresso, anticipare il reclaim rispetto alla consegna RX può ritardare il riscontro. Una notifica TX durante la moderazione RX può invece anticiparlo. La posizione del lavoro nel poll e l'istante che apre il poll sono due variabili diverse. Nessuna stima della frequenza fisica, nessuna modifica dei timer.

## Riproduzione

Dalla radice del simulatore, con Python 3.10+ e la wiki del ramo a disposizione, eseguire

```sh
kit=tools/kirkwood-sim/txreclaim01/probe
python3 -B "$kit/test_probe.py"
python3 -B "$kit/probe.py" | sha256sum
```

Il risultato `probe.json` ha SHA-256 `cc661689008e863b71f37ba3293ce328ea7e360b733412f5d9eca6014138dd37`. La sezione `guest` ricalcola con `sim07c.mss.report` e `sim07c.timers.report` gli estratti pubblici congelati in `wiki/docs/testing/evidence/sim07c/v1`. I digest sono verificati prima del riuso. Le altre sezioni sono sintetiche. Riferimento del simulatore e0ba53ce, candidata H3/96 9a8e73e1, metodo 1.1 su main cde24dfb. Non serve avviare guest o accedere al NAS.

## Quali rami sono già dimostrati?

G6 in ARM926 con kernel di riferimento dà 0/24 connessioni con replica a lettore pronto, 20/24 con pausa produttore e ACK trattenuto, 18/24 con lettore sospeso. Nel terzo gruppo tutte le 26 copie a credito esaurito precedono la finestra nulla.

G7 usa un altro kernel ARM926 con diagnostica sul mittente. Su 33.447 eventi, 64 scatti LOSS_PROBE danno 18 repliche a dati esauriti, 27 repliche a credito esaurito e 19 sonde con un MSS nuovo. Nel gruppo con ACK trattenuto, sei armamenti con un solo segmento e termine a 21 tick non producono copie. Gli altri 18 con più segmenti e termine a un tick producono una replica. A MSS 1.024 entrambi i tipi di replica hanno la stessa dimensione. Queste classificazioni si basano sugli eventi kernel del guest. Nessuna inferenza della fase dei tick del peer fisico.

## Quale differenza può introdurre il poll?

`asym01.budget.simulate` tratta un dato RX e un prefisso TX simultaneo di 0, 1, 16, 64, 75 o 94 descrittori, con un solo termine di skb. I costi precedenti del simulatore comprendono 650 ns per descrittore TX e 120 ns per turno, incluso l'eventuale controllo a vuoto. `delivery_ns` è il termine del servizio del dato nel modello. Non identifica la consegna sopra GRO. `drain_ns` comprende refill e repoll fino a esaurire il lavoro.

| Ordine con 75 pronti | Termine RX in ns | ACK al peer se subito in ns | ACK al peer se dopo drenaggio in ns |
|---|---:|---:|---:|
| RX prima del lavoro TX | 4.370 | 15.090 | 67.510 |
| H3 con TX pendente | 46.450 | 57.170 | 67.510 |
| Fino a 16 extra prima di RX | 53.720 | 64.440 | 67.510 |
| Extra escluso con RX pronto | 46.450 | 57.170 | 67.510 |

`rx_first` è lo scambio ideale dei due lavori a parità di costo totale e istante d'ingresso. Il limite anticipato assume che l'ACK possa partire subito, con coda TX utilizzabile. Il limite differito richiede di completare prima tutto il lavoro modellato. Nessuna delle due ipotesi misura la politica GRO, la coda qdisc o l'attesa del socket. Il ritorno fisso di 10.720 ns riprende la serializzazione e il tragitto di `asym01.study.run`. Il confronto con 75 pronti rappresenta un TX dati coincidente, senza attribuire una catena TSO agli ACK puri.

Con un dato precedente 32 µs prima, la regola di moderazione di ASYM-01 sposta il termine RX senza TX a 222.290 ns. Se la notifica TX apre subito il poll, con 75 descrittori si torna a 46.450 ns. Un controllo opportunistico all'interno di un poll già aperto non può anticiparne l'inizio.

## Quando cambia il ramo sul peer?

La scadenza residua è un parametro esterno al modello, riferito all'ultimo arrivo RX. Con ACK immediato, solo una scadenza strettamente tra 15.090 e 57.170 ns separa i primi due ordini. La parità rimane indeterminata. Gli esempi a 32 e 60 µs illustrano due posizioni della scadenza già armata. Non sono valori del timer TLP. Il modello non somma orologi fisici.

- Un buco precedente ritarda il cumulativo fino al riempimento. I SACK intermedi non confermano il byte finale in modo cumulativo. Se il riordino induce un diverso recupero si esce dal caso TLP. Il modello non predice RACK.
- Il ritardo relativo di 1 ms e la griglia ipotetica del peer di 191.971 ns sono sensibilità distinte. La griglia può assorbire lo scarto locale o spostare l'ACK al turno seguente. Il lettore può restituire spazio dopo l'ACK cumulativo. `usable_window_ns` ipotizza che l'aggiornamento sia emesso appena possibile.
- Con scadenza prima dell'ACK, si suppongono TLP eleggibile, nessuna sonda precedente pendente e invio riuscito se la testa entra nella finestra. Si verifica il minore tra testa e MSS. Se mancano dati o credito, è possibile ripetere l'ultimo segmento. Un clone ancora nella coda del mittente può causare solo riarmo. Vedere Linux 6.12.119 `net/ipv4/tcp_output.c` 2145–2155 e 2883–3014. Restano ignoti i timer, le code e lo stato del mittente fisico.

## Le lunghezze identificano la causa?

Con MSS 1.448 e scrittura allineata isolata da 64 KiB il resto è 376 B. Senza tagli fra scritture, i primi multipli con resto 1.056, 1.184, 1.128 e 112 B sono rispettivamente 153, 7, 3 e 8. Un'altra costruzione parte dentro l'ultimo blocco, saltando rispettivamente 768, 640, 696 e 264 B. Un ultimo tratto breve già inviato può essere seguito sia da dati assenti sia da dati accodati senza credito. Tre copie per 3.552 B ammettono sia tre da 1.184 sia 1.128 + 1.184 + 1.240. Sono controesempi aritmetici. Per le osservazioni aggregate vedere il riduttore separato `tlp`.

Riaprire soltanto con una sequenza che collochi sul mittente armamento, azione, dati e finestra al bordo, e sul ricevente la consegna e l'ACK utile. Preservare il completamento autonomo TX e le protezioni di H3.
