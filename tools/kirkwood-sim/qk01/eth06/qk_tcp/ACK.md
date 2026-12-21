# Quale ACK era visibile al primo segmento corto?

**Osservazione retrospettiva.** Sono le stesse otto connessioni W02 e W03 già aperte. Le 72 READ dalla seconda alla decima condividono un andamento. L'ACK sulla tratta virtuale prima della raffica che contiene il primo taglio conferma tutti i byte già emessi della risposta. Le tracce non datano la sua elaborazione da parte del TCP mittente.

Il calcolo parte dagli allegati qk-window-v1 e qk-window-v2 e usa i due verificatori esistenti. Ogni raffica è una successione di trame TX senza alcuna RX interposta fino al taglio incluso, senza soglia di durata. Può coprire più SKB. Le sequenze sono contigue e le lunghezze concordano coi dati TCP. La finestra W è quella del proxy usernet resa visibile al guest. L'MSS M vale 1.448 B. L'origine è il primo byte Direct TCP di ogni risposta.

| W in B | Bracci | TX consecutivi | Ultimo ACK relativo B | Spazio visibile dopo il taglio B | Ultimo ACK → prima TX successiva in µs virtuali |
|---:|---|---|---:|---:|---:|
| 65.535 | W02 A, D | 22, 22, 2 | 63.712 | 63.712 | 235–415 |
| 49.152 | W02 B | 16, 16, 2 | 46.336 | 46.336 | 272–388 |
| 32.768 | W02 C, W03 A, D | 11, 11, 23 | 31.856 | 0 | 379–936 |
| 31.728 | W03 B | 10, 10, 2 | 28.960 | 28.960 | 220–382 |
| 31.984 | W03 C | 11, 11, 23 | 31.856 | 0 | 400–476 |

Ciascun braccio contribuisce nove risposte alla tabella. Delle otto prime READ, tre non hanno taglio interno e cinque iniziano con i gruppi 5, 5, 10, 10. Rimangono separate. Sulle 80 risposte lunghe si vedono complessivamente 37 primi tagli dopo un tratto finale di due TX e 40 dopo 23 TX. Le otto code di 16 byte sono solo verifiche della fixture.

## Cosa si può delimitare

- Prima della prima TX si vede la richiesta di 223 B. L'estratto non conserva il suo numero ACK. Con dati ordinari, finestra costante, senza eccezioni e senza ACK di dati futuri, il credito necessario a emettere la prima raffica lunga L implica un avanzamento cumulativo tra L − W e 0 B rispetto all'origine. Un valore negativo indica byte precedenti alla risposta. Questo vincolo sul credito è condizionale e non ricostruisce il numero nel pacchetto.
- Immediatamente prima dell'ultima raffica il parser ha conservato indice e spazio dell'ultimo ACK visibile. Sottraendo W dalla somma di offset finale e spazio si ritrova il prefisso emesso. Ogni volta questo prefisso coincide con la somma delle lunghezze TCP già inviate prima di quell'ACK. Da lì al taglio non compare un'altra RX. Il numero sul collegamento è quindi lo stesso a entrambi i punti.
- Con le stesse ipotesi e taglio a E, l'avanzamento necessario per ammettere i dati fino a E è almeno E − W. Il prefisso emesso prima dell'ultimo ACK è il massimo già confermabile. Per W di 31.984 e 32.768 B gli estremi coincidono a 31.856 B. Negli altri casi della tabella il limite inferiore è zero. Non si può dire se l'ACK visibile sia già stato applicato quando è stata scelta la dimensione dello SKB.
- Le sole differenze temporali usano t_us del PCAP QEMU. Il costo host del filtro misura lettura conclusa fino alla consegna al socket, esclude accodamenti e presa in carico lato VM. Non si sottrae a un intervallo QEMU. La disposizione degli ACK può cambiare per scheduling, anticipazione dei pacchetti preparati, NAPI e backlog del socket.

## Ipotesi da verificare

Nei 72 casi K = floor(W / (2M)) coincide con ciascuna delle prime due raffiche. Linux 6.12.119 in net/ipv4/tcp.c, righe 911–940, usa tcp_bound_to_half_wnd con max_window per calcolare size_goal, vincolato anche dai limiti GSO. L'associazione richiede max_window pari a W, obiettivo ampio consentito e limiti GSO non attivi. Per la terza raffica, se snd_una è ancora all'origine, il credito residuo è R = W − 2KM. Se R ≥ M e lo SKB è lungo, tcp_snd_wnd_test consente il primo segmento e tcp_mss_split_point può includere il resto. Se R < M lo stesso test richiede altro credito. Un avanzamento di 2KM riapre W e rende compatibile il taglio a 2KM + W. Le condizioni sono compatibili con 72/72 risposte già osservate. È una lettura a posteriori. Restano possibili vincoli di cwnd, Nagle, pacing, quota GSO, disponibilità in coda, tcp_tso_should_defer e tcp_small_queue_check.

## Misura successiva proposta, non eseguita

Sul guest r4 la configurazione da0aea5b ha FTRACE, KPROBES e BPF_SYSCALL disattivati. INET_DIAG consente fotografie del socket, ma non un'osservazione atomica della decisione di taglio. Usare una build ARM926 di sola ricerca su albero distinto, stesso profilo e limiti. Una sonda statica facoltativa, spenta per default, può conservare in un buffer limitato in RAM record senza payload o indirizzi del solo flusso sintetico. Nessun log per evento. Se il buffer deborda, escludere l'analisi temporale. Confrontare originale, build con sonda spenta e accesa nello stesso disegno prima di trasferire una conclusione.

1. Registrare avanzamenti relativi di snd_una e aggiornamenti snd_wnd in tcp_ack, includendo il ramo veloce di tcp_input.c:4038 e quello lento a 4048. tcp_ack_update_window da sola perde il primo. Usare il numero di evento monotono del singolo flusso e tempi locali guest.
2. In tcp_send_mss registrare mss_now, size_goal, max_window e limiti GSO. In tcp_write_xmit rilevare prima del test finestra la sequenza relativa, lunghezza dello SKB dopo tcp_grow_skb, snd_una, snd_nxt, snd_wnd, tcp_wnd_end, cwnd_quota, pacchetti in volo e max_segs. Distinguere il rifiuto a tcp_output.c:2808, il rinvio, il limite effettivo dopo 2827 e l'invio riuscito. Usare la decisione già calcolata evitando chiamate ripetute.
3. Collegare i record ai segmenti via intervalli di sequenza TCP relativi all'inizio dei dati e ai confini verificati delle risposte. Evitare di sottrarre clock guest, host e PCAP. Verificare separatamente dati nuovi e ritrasmissioni. La coincidenza di una traccia con una singola geometria non dimostra l'identità col Marvell.

Riproduzione dalla directory qk01 con la sola libreria standard.

~~~bash
python3 -B -m eth06.qk_tcp.ack_runs ../../../wiki/docs/testing/evidence/eth06
python3 -B -m unittest test_eth06_ack
~~~
