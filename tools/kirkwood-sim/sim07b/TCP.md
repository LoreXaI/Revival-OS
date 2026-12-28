# Quando il recupero TCP può alimentare la coda CPU?

SIM-07B, ramo sperimentale, base SIM-07 `43987b6`. La retroazione può
prolungare una coda su un core quasi saturo. La misura del costo marginale
per recupero e il legame fra carico e riordinamento mancano sul Kirkwood.
Nessuna taratura, modifica al firmware o soglia operativa per SCHED-01.

## Contratto e precedenti

[SIM-07](../../../wiki/docs/testing/sim07.md) conserva le prove originarie.
`historical85` riusa `sim07.tcp.signatures()` con controllo del digest. I totali
sui socket RX sono 66 ritrasmissioni e 66 DSACK. I contatori di host riportano
66 Loss Probe. Su TX risultano 271 ritrasmissioni, 207 pacchetti fuori ordine
e zero DSACK, con 264 FastRetrans e sette Loss Probe sull'host. La somma dei
contatori non identifica i singoli eventi. Nessuno di questi conteggi alimenta
la ricorrenza.

La sequenza del blocco 189 ammette l'ACK provocato dal duplicato. Il replay
QK-92 con stack del Ryzen rende plausibile il meccanismo anche senza Marvell.
Il GET TX con 526 ritrasmissioni rimane privo di cronologia corrispondente.
Nell'altro GET con osservazione sul Ryzen i buchi alla READ 47 e la pausa
massima alla 30 sono distinti. Vedi [ETH-06 F6](../../../wiki/docs/testing/eth06-f6.md)
e la riduzione storica `sim07.tcp.report()`.

* RX riprende la geometria a 4 MiB/s e specializza `qk01/eth06/f6_ack.py`.
  Un burst di 64 KiB, MSS 1.448 B, coda 376 B, 42 segmenti ancora pendenti o
  uno nel controllo. Mittente eleggibile SACK Open, SRTT 1 ms, 1.000 Hz, fase
  zero, cap RTO 200 ms. Scadenza rispettivamente 4 ms o fuori periodo. Nessun
  dato nuovo o SKB ancora in trasmissione, una sola opportunità per burst.
  L'ACK naturale ipotizzato richiede 100 µs di transito, la coda CPU già
  presente, 900 µs di differimento e 200 µs per tornare ed essere applicato.
  Una scadenza strettamente anteriore genera il duplicato. Si suppongono
  originale accettato prima e DSACK abilitato e consegnato. `ack_from_copy`
  conta i casi in cui 50 µs di reazione, dopo l'arrivo della copia e la
  disponibilità dell'originale, anticipano l'ACK naturale. Nessun taglio di
  finestra dedotto dal solo DSACK.
* TX distingue ritardo uniforme, perdita imposta una sola volta al passo 8
  e ritardo selettivo dell'originale posto per ipotesi a metà del lavoro in
  coda. Solo in quest'ultimo caso la contesa può generare sorpassi. Un
  segmento successivo ogni 200 µs, tre oltre il buco e altri 200 µs per
  decidere il recupero. È un'ipotesi di evidenza SACK sufficiente. Linux
  6.12.119 in `net/ipv4/tcp_input.c` usa `tcp_time_to_recover()`, lo stato
  di perdita e RACK o la soglia dinamica di riordinamento. In
  `tcp_output.c` contano sia `tcp_schedule_loss_probe()` sia le condizioni
  di invio di `tcp_send_loss_probe()`. Il modello TX studia il solo recupero
  rapido. DSACK TX, RTO, identità del segmento e luogo della perdita restano
  fuori modello. Le colonne estranee alla direzione sono nulle nel JSON.

## Intervento e controlli

64 passi di 15.625 µs coprono 1 s. Due flussi offrono ciascuno 4 MiB/s,
uno TCP e un concorrente SMB a READ di 1 MiB. `sim07.network.cost` fornisce
tempi CPU worker e rete, ammortizzati per SMB. Il lavoro costante di fondo
porta la domanda combinata all'80, 95, 99, 99,9 o 99,95% della capacità.
L'impulso aggiunge 3 ms ai passi 8 e 9. Il modello offre una quota di CPU
proporzionale al lavoro presente per ciascuna classe, incluso l'arretrato.
`*_useful_MiB` è il volume equivalente al lavoro applicativo servito,
senza contare i duplicati. Consegna al client, attese CESA, temporizzazione
dei veri IRQ e politica dello scheduler restano da misurare.

Si paga al passo successivo il costo di rete di un solo segmento senza
nuovo lavoro applicativo. Riferimento modellato 11,07 µs RX o 10,21 µs TX,
moltiplicatore 0 per il controllo aperto, 1 di riferimento o 8 di stress.
Anche il controllo a prezzo zero conta gli eventi. Si ripete lo stress senza
impulso per isolare lo stimolo. In TX si valuta inoltre un'attenuazione
ipotetica dopo recupero, riducendo il ritmo a 3/4 con pavimento 1/2 e
ripresa di 1/16 del ritmo iniziale per passo senza recuperi. Questo
controllo rappresenta una possibile risposta stabilizzante. Non replica
la cwnd Linux. L'orizzonte resta fisso. `queue_end_us` e
`terminal_recovery_us` distinguono lavoro residuo e ultimo costo ancora
da addebitare. Un'attesa di un periodo intero rende il modello inapplicabile.

A ritmo costante, dopo l'impulso, con coda positiva e un recupero per passo,
la deriva in µs/passo è `costo − (1 − domanda) × 15625`. Perciò il segno
dipende dal costo scelto e dalla frequenza degli eventi. Una coda ancora
visibile da sola non dimostra l'amplificazione. `late_drift_us_step` misura
la pendenza media negli ultimi otto passi. Il controllo senza retroazione
e quello senza impulso consentono di distinguere lo smaltimento lento.

## Esiti e verifica

* Prima dell'impulso nessuna ripetizione nelle 130 celle. TX ordinato e RX
  con un solo pendente rimangono a zero. La perdita imposta produce un solo
  recupero anche senza impulso.
* A domanda 99%, dal controllo aperto al prezzo base, RX passa da 20 a 21
  eventi e TX con riordinamento da 28 a 29. Le code si svuotano entro 1 s.
  Fra i livelli provati la deriva tardiva diventa positiva al 99,95% a costo
  base e al 99,9% nello stress per questi due percorsi senza attenuazione.
* A 99,9% nello stress TX con riordinamento l'attenuazione riduce gli eventi
  da 55 a 44. SMB sale da 3,962018 a 3,997258 MiB. La somma TCP + SMB cala
  da 7,924036 a 6,529672 MiB. In queste celle non emerge un guadagno
  aggregato abbassando il ritmo. Il carico di fondo non ha una conversione
  in byte. Per trasferire il risultato servono cronologie accoppiate
  per flusso, costo incrementale ed evidenza di sorpasso o perdita.

Da `tools/kirkwood-sim` eseguire `python3 -B -m unittest sim07b.test_tcp` e
`python3 -B -c 'from sim07b.tcp import report; import json; print(json.dumps(report()))'`.
`simulate("rx", .99, 1)` restituisce la sequenza per passo. I test coprono
ordine degli eventi, controlli, conservazione del lavoro, limiti e segno
della deriva. Per il confronto con F6 usare `PYTHONPATH=qk01` e confrontare
`rx_event(w,n)` con `race(probe(1000,1000,n,0),1000*w,900000,200000)`
per ogni intero `0 ≤ w < 15625` e `n` pari a 1 o 42, separando le parità
temporali che F6 codifica come ambigue.

## Ridurre l'offerta rende di più?

La sezione `trim` congela sfondo, SMB, impulso e domanda iniziale al 99,9%.
Per RX e TX con riordinamento, prezzi 1 e 8, si omettono periodicamente 1,
2 o 4 rilasci interi su 64 (−1,5625%, −3,125%, −6,25%). Restano identici
MSS, burst serviti, timer ipotizzati e costo dovuto per eventi precedenti.
Si valutano tutte le 64, 32 e 16 fasi rispettive, incluse quelle durante
l'impulso. Le fasi sono alternative deterministiche correlate. L'omissione
di un burst è una forma di distanziamento a scatti. Restano esclusi un
aggiornamento dinamico di SRTT e i cambi di segmentazione.

Nessun incremento aggregato sulle 448 combinazioni. Occorre distinguere
le 320 in cui la somma dei byte offerti dopo il taglio era già inferiore
al volume servito senza taglio. Solo per 128 (`gain_possible`, un burst
omesso e prezzo ×8) era aritmeticamente possibile migliorare. Anche qui i
delta migliori di TCP + SMB sono −0,035230 MiB RX e −0,037630 MiB TX.
Il guadagno mediano SMB è rispettivamente +0,003792 e +0,001691 MiB.
L'esito vale per un secondo e la granularità scelta. Restano aperti tagli
più piccoli, scale temporali maggiori e variazioni del servizio fisico.
