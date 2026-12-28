# SIM-07C · Come cambia la consegna di uno stesso GET da 49 MiB?

## Attese fissate prima del confronto

Rianalisi retrospettiva. SIM-07B e il turno 92 hanno già pubblicato le pause e alcuni intervalli a dose comune. La nuova verifica usa tutti i 49 traguardi, insieme ai diversi punti di osservazione. L'unità è il GET. Nessun fit o uso come validazione indipendente.

- Con READ da 1 MiB ci aspettiamo una prima consegna e una pausa massima nativa inferiori a 8 MiB a QD1. Il vantaggio può sparire ai sei multipli comuni di 8 MiB e a fine GET. Contare i sorpassi in entrambi i versi. Un solo caso opposto smentisce il vantaggio universale.
- Definire il tempo al MiB *k* come il primo completamento in ordine sul client (sink) che raggiunge o supera *k*, con origine al begin. Conservare separatamente il massimo intervallo fra sink, il massimo includendo l'avvio e tutte le pause ≥500 ms. Nessuna interpolazione. Otto traguardi coincidenti valgono una sola consegna. Per il confronto delle durate usare i sei tratti da 8 MiB e isolare l'ultimo MiB.
- Confrontare entro supporto, attività MD, scheda e politica di accodamento. Oltre a QD1, distinguere la finestra predefinita con profondità osservate diverse. Mantenere entrambe le esposizioni esterne di riferimento e tutti gli incroci 1×8 compatibili. Le coppie che riusano un GET sono dipendenti.
- Usare gli estratti pubblici del guest 86, B03 e B04, dei guest 93 e del fisico 92. Controllare separatamente la visibilità nel solo 94 ON. Senza una coppia a pari condizioni escludere B05 dalla comparativa. Non dedurre il primo byte in rete dal primo completamento della READ. Il primo payload TCP nella finestra del GET può includere controlli. Tenere separati intestazione e drenaggio della risposta dati al proxy, callback e completamento locale.
- Verificare dose, ordine, orologi, profondità e riscontro con le riduzioni già disponibili. Se mancano dati, nessuna imputazione. Nessuna inferenza di produzione Samba, tempo di transito puro o ritrasmissioni dalla posizione di una pausa.

## Risultati sui dati pubblicati

**1 MiB migliora la continuità in questi campioni.** In tutti i 16 confronti il primo sink arriva prima e il massimo intervallo scende, sia includendo sia escludendo l'avvio. Il GET da 49 MiB termina più tardi in 13 confronti. Si tratta di 26 GET, con riuso dei controlli, più un solo riscontro separato di osservabilità. Le frequenze descrivono gli incroci effettuati e non stimano probabilità.

Numero di traguardi anticipati da 1 MiB su 49, poi sui sei multipli cumulativi da 8 a 48 MiB. Δ GET indica la durata totale a 1 MiB meno quella a 8 MiB, in ms. Le barre separano i riferimenti in ordine. Gli indici B03 e B04 partono da zero.

| Contesto | Riferimento 8 MiB | Su 49 | Su 6 | Δ GET ms |
|---|---|---:|---:|---:|
| Guest 86 QD1 | g1-9 | 37 | 0 | +186,57 |
| Guest 86 predefinito | g1-0 | 48 | 5 | −1,96 |
| B03 ext4 a riposo | 0 / 4 | 34 / 31 | 0 / 0 | +199,86 / +337,99 |
| B03 ext4 check | 3 | 36 | 0 | +480,74 |
| B04 tmpfs a riposo | 0 / 4 | 41 / 36 | 0 / 0 | +128,94 / +232,46 |
| B04 tmpfs check | 3 | 38 | 0 | +231,64 |
| Guest 93 8139cp QD1 | 1 | 40 | 3 | +231,45 |
| Guest 93 8139cp predefinito | 4 | 34 | 1 | +193,69 |
| Guest 93 virtio-net QD1 | 1 | 46 | 4 | +205,75 |
| Guest 93 virtio-net predefinito | 4 | 42 | 3 | +191,52 |
| P4 92 B1-r3 | A8 / A2 | 39 / 49 | 0 / 6 | +127,73 / −1.122,39 |
| P4 92 B2 | A8 / A2 | 39 / 49 | 0 / 6 | +325,22 / −924,90 |

Su B04 sotto check, il client riceve il primo MiB a 199,2 ms contro 1.012,6 ms. A 8, 16, 24, 32, 40 e 48 MiB è sempre indietro. Le pause ≥500 ms passano da sei su sette consegne a zero su 49. Il vantaggio intermedio misura la disponibilità di porzioni più piccole. La progressione interna della READ da 8 MiB è ignota al sink. B03 è solo descrittiva. Con finestra predefinita la profondità cambia da 2 a 16 e su 8139cp a 1 MiB resta un avvio di 750,6 ms. Gli otto GET 93 non presentano ritrasmissioni dei dati dal guest.

Sul P4 fisico B1-r3 senza ritrasmissioni e B2 con 526 danno lo stesso conteggio ai traguardi. L'ordine di arrivo rispetto ad A8 e A2 da solo non distingue l'episodio. Restano diversi i tempi, compresa la massima pausa fra sink di 112,75 e 307,43 ms. L'inversione rispetto ai due riferimenti, il cambio congiunto del limite server e del buffer client e il maggior costo del worker nel [turno 92](../../../wiki/docs/testing/eth06-f6.md) sconsigliano di attribuire a 1 MiB un vantaggio generale di banda o di promuoverlo come rimedio TCP.

## Quando si vede il primo byte?

Istanti dalla partenza del GET sul clock del PC, in ms. La callback indica il completamento della prima READ. Il sink registra la conclusione della scrittura locale dei suoi dati. Il proxy vede una risposta cifrata di dimensione coerente con la READ.

| P4 | Primo evento nella risposta dati pre-GRO | Header proxy | Fine drenaggio proxy | Callback | Sink |
|---|---:|---:|---:|---:|---:|
| 92 A8 | — | 527,091 | 607,385 | 621,588 | 624,053 |
| 92 B1-r3 | — | 67,711 | 78,841 | 80,724 | 81,074 |
| 92 B2 | — | 68,316 | 80,993 | 82,911 | 83,269 |
| 92 A2 | — | 765,716 | 932,434 | 946,022 | 948,531 |
| 94 ON | 67,805 | 67,853 | 78,297 | 80,185 | 80,538 |

Nel 94 ON il primo pacchetto che interseca l'intervallo della risposta dati si osserva circa 48 µs prima dell'header al proxy. La corrispondenza usa le sequenze di [receive94](../qk01/eth06/peer92/receive94.py). È un GET distinto a 1 MiB. Nessuna estensione del ritardo al turno 92. L'intervallo header–drenaggio può sovrapporre ulteriore invio, transito, recupero e lavoro del proxy. Non si aggiunge ai tempi TCP. Il primo byte utile in chiaro e l'istante di produzione sul server restano inosservati.

Nel [guest 93](../qk01/eth06/peer92/reduce93.py) il primo payload TCP nella finestra precede il primo sink. A QD1 sui quattro GET la finestra contiene esattamente il payload della READ più 136 e 129 B, compatibile con un controllo aggiuntivo. L'estratto non identifica quale messaggio arrivi per primo. Con la finestra predefinita la stessa misura può includere altre READ. Su virtio-net il primo payload a 1 MiB arriva dopo quello a 8 MiB (18,358 contro 16,980 ms) pur anticipando il primo sink (305,324 contro 1.633,345 ms). Le tracce 86, B03 e B04 osservano solo submit, callback e sink.

## Riproduzione

Dalla directory tools/kirkwood-sim eseguire offline

```sh
python3 -B -m unittest sim07c.test_progress
python3 -B -c 'from sim07c.progress import report; import json; print(json.dumps(report(),sort_keys=True))'
```

[progress.py](progress.py) verifica sette SHA-256 sotto wiki/docs/testing/evidence e riusa [delivery](../sim07b/geometry.py) e [chunks](../qk01/eth06/f6_smb/physical92.py). Il digest del piano copre il prefisso fino alla riga precedente la sezione Risultati. I campi temporali del JSON sono in ns. Per ogni GET `reached_ns` ha 49 valori, `native_gaps_ns` comprende l'avvio, `pauses_ge500` contiene le posizioni da 1. `common_delta_ns` confronta istanti cumulativi e `bin_delta_ns` durate dei sei tratti. `null` segnala una misura assente. B05 contiene solo READ da 1 MiB. I due tentativi esclusi prima di B1-r3 restano fuori.
