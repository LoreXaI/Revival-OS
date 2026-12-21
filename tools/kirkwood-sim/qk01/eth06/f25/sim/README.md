# ETH-06 F2.5 · Che cosa resta prima del primo evento?

**Esplorazione offline su Linux 6.12.119 H3 e strumentazione sperimentale.** L'anello garantisce un numero di eventi a condizioni esplicite. Un orizzonte in millisecondi richiede la distribuzione locale osservata dei timestamp. Nessuna taratura, autorizzazione di carico o qualifica fisica di T0 + SATA-01B.

## Replica

Python 3.10+, libreria standard. EVIDENCE è la directory `wiki/docs/testing/evidence/eth06` del ramo sperimentale Kirkwood. Le cinque impronte obbligatorie sono in PINS e in budget.json.

```sh
python3 -B -m unittest -v test_ring_budget
python3 -B ring_budget.py "$EVIDENCE" > replay.json
cmp budget.json replay.json
(cd decoder && python3 -B -m unittest -v test_poll_decode)
sha256sum -c SHA256SUMS
```

Il decoder poll è indipendente dalla stima e documentato nella sua directory. Gli allegati usati sono pubblici. Gli stessi dati non costituiscono una riserva.

## Osservazioni e lacune

ETH-T0 v4 sulla sorgente H3 con patch t0-h3-v4.patch (SHA-256 f1014ccdbdb7d92784d1e83ce1725d891086dc237423adc307f36d91ec814237), risultato a894b9a0af02c577bdecca4cf29d3d36c6cd40d5f2bb5ce04a9945c308014d6a.

* Righe 497–716 e 2571–2659. Il contatore IRQ e le 17 classi non datano ingresso, fine, decisione di scheduling o fronte elettrico. La raccolta dell'handler passa NULL per il campione. Una lettura MAIN e l'eventuale EXT condizionale sono consecutive. Un bit ripetuto può riguardare lavoro già visto.
* 2730–2910. Il poll selezionato ha budget, crediti, residui, ingressi IRQ cumulati ai bordi e solo le ultime due letture. Un ritorno pari a budget può indicare crediti esauriti. Il riarmo della maschera segue anche un completamento negato. Il timestamp dopo writel non data la deasserzione. Nessuna ulteriore dereferenziazione di mp o napi dopo il completamento.
* 801–898 e 1346–1400. RX conta anche descrittori scartati. Registrare metadati validi dopo l'eliminazione dei due byte di allineamento e del CRC, prima della consegna GRO. Un ACK osservato a TX precede l'esito di submit, inclusi BUSY, scarto o nuovo tentativo. Un TX GSO può produrre più trame. Mancano consegna sul filo, punto di perdita, istante di formazione dell'ACK, eventuale ritardo TCP e ricezione o elaborazione al peer. La sola assenza di un ACK nella traccia non identifica una perdita.
* Linux 6.12.119, net/ipv4/tcp_input.c:3964,4705,5810–5883, tcp_timer.c:308 e tcp_output.c:4203,4298. Elaborazione ACK, DSACK, decisione di differire e timer sono punti diversi. Il formato IP/TCP essenziale non contiene gli intervalli SACK. ACK ripetuto, DSACK e ritrasmissione non sono equivalenti.
* tcp_output.c:2954–3014 e 3337–3467. Un loss probe può inviare dati nuovi o ritrasmettere. I due eventi supplementari 6/7 attorno all'invio in __tcp_retransmit_skb seguono i contatori aggiornati con segs già ricalcolato. Sono possibili esiti d'errore successivi e ritorni anticipati senza questa coppia. Una chiamata può contare più segmenti. La traccia non distingue TLP e RTO. In ricezione NAS il percorso di ritrasmissione del mittente remoto resta esterno.
* Senza modifica TCP, possibili trigger alternativi sono una ripetizione di intervallo di sequenza nel flusso già ancorato, l'esaurimento ripetuto dei crediti o un fallimento refill. Occorrono sequenze modulo 2³², trattamento dei buchi, dei BUSY e delle ripetizioni, lunghezze e direzione. Questi trigger osservano sintomi. Nella variante esaminata il primo tipo 7 è il trigger, anche in caso di esito negativo.
* GE0 e GE1 richiedono identità fisiche stabili e distinte. Entrambi possono avere port_num zero. Vincolare a init_net, ifindex univoci e tuple distinte. T0 v4 da solo confronta solo ifindex. Conservare limiti di avvio e arresto per ciascuna sonda, eventuali flussi esclusi, errori, mancato ancoraggio, code troncate e sovrascritture. L'intersezione temporale dei poll ed eventi va misurata. Il congelamento globale dei due canali di eventi non congela automaticamente il campionamento dei poll.
* ktime_get_ns è monotono locale. In drivers/clocksource/timer-orion.c:147–164 il contatore grezzo discendente è a 32 bit. Verificare sorgente attiva e frequenza f, monotonia estesa oltre due giri da 2³²/f secondi, zeri, minimo positivo e quantili delle letture adiacenti. La coppia finale non misura il costo dell'intera sonda. In t0/clock il passo 5 allinea 206 delta nulli su 206 per costruzione. Confrontare passi e fasi diverse. Conservare l'ordine per canale, le parità di timestamp fra porte e gli ID locali, senza imporre un ordine tra clock distinti.

## Capacità e conservazione

Due porte con N posizioni **ciascuna**, byte dei soli record. I 256 poll statici v4 sono lineari. Il caso 1024 e l'anello eventi 256 sono riferimenti di progetto. Le configurazioni dinamiche considerate partono da 4096. Le allocazioni dinamiche si aggiungono alle banche statiche, agli indici, alle pagine e alle strutture di controllo.

| N | poll 184 B ×2, MiB | eventi 32 B ×2, MiB | eventi prima del trigger, porta del trigger già piena |
|---:|---:|---:|---:|
| 256 | 0,08984 | 0,015625 | 191 |
| 1024 | 0,359375 | 0,0625 | 959 |
| 4096 | 1,4375 | 0,25 | 4031 |
| 16384 | 5,75 | 1 | 16319 |
| 32768 | 11,5 | 2 | 32703 |
| 65536 | 23 | 4 | 65471 |

In modalità ad anello, dopo un singolo trigger e fino a 64 eventi successivi **complessivi**, su una porta restano min(antecedenti, N−trigger_locale−successivi_locali) antecedenti. Vale con inserimenti serializzati, senza overflow del contatore né perdite esterne al modello. Se il secondo canale assorbe la coda, il primo può avere zero eventi successivi. Lo stop manuale può abbreviare la coda. Nessuna garanzia che restino entrambe le estremità di un poll o di un invio. La modalità lineare esaurita può perdere anche il trigger. Il caso sintetico trigger_50pct confronta le due politiche a metà sequenza con tutta la coda locale.

Il simulatore calcola anche cosa accadrebbe **senza trigger fino a fine carico**, per separare capacità e costo massimo di registrazione del flusso ipotizzato. I passi 1/5/17 dei poll selezionano 1+k×passo. Non diradano IRQ o eventi. In circolare si scrive anche dopo il riempimento. In lineare si arrestano le scritture dei record e proseguono i conteggi. Non si azzerano tutti i costi della sonda.

## Dati e ipotesi per finestra

Conteggio ipotetico eventi = IRQ + 2×poll + RX filtrati prima di GRO + TX filtrati all'ingresso + 2×richieste locali di ritrasmissione giunte ai due punti. Le durate sotto usano tasso uniforme e 959 antecedenti. Non sono limiti fisici. Il file riporta sia l'orizzonte nominale a tasso medio sia quello troncato alla finestra.

| Proxy | eventi | millisecondi nominali per 959 |
|---|---:|---:|
| F1 RX b2-C, mezzo ACK | 45593 | 181,733 |
| F1 RX b2-C, un ACK | 64207 | 129,048 |
| TX seg-free | 27584 | 56,669 |
| RAM05 compatto | 34869 | 130,090 |
| RAM05 denso | 143051 | 31,710 |

* repeats-v1, 16 finestre RX GE0. Le 127 ritrasmissioni del peer non sono chiamate del NAS. Il massimo nel primo scenario è b2-C, 3417 IRQ e 23561 segmenti uscenti del peer su un intervallo esterno di 864 tick a 100 Hz. Si ipotizzano consegna completa, 1 oppure 2 poll per IRQ e un ACK ogni due oppure un ACK per segmento. La comparazione usa la stessa finestra. Per le righe multiconnessione, l'aggregato delle connessioni è una pressione ipotetica e supera il filtro reale a una tupla.
* seg-v1, sei finestre TX ammissibili. Conservato separato lo stop free-02. Free-01 usa il bracket di 163 tick, 6091 IRQ, 6943 trame buone ricevute come proxy RX e 2368 pacchetti TX come proxy SKB contro 92898 trame inviate. Un poll per IRQ. I contatori di porta possono includere flussi non selezionati. Le letture ai bordi non sono atomiche.
* ram05-v1, un GET integro di 49 MiB in 4,730051119 s, 35771 segmenti dati uscenti NAS, 10 entranti e 272 ritrasmessi. Non sono disponibili i conteggi sincronizzati di ACK, SKB, IRQ, poll e invii ripetuti. Si ipotizzano 1000/3000 IRQ al secondo, 1/2 poll per IRQ, aggregazione TX 16/1, un ACK ogni 2/1 segmenti oltre agli ingressi dati e una richiesta per segmento ritrasmesso. Le alternative non racchiudono necessariamente il valore reale. Il caso denso conserva circa 2,165 s nominali a 65536. Nel compatto entrano tutti gli eventi.
* qk-tcp-v1, guest 8139cp e tempi virtuali. Conteggio delle sole trame marcate SMB in finestre mobili semiaperte. A MTU 1488/1500 entrano 1018/1009 trame in 60 ms e 2189/2211 in 200 ms. Già 959 marcature consecutive distano appena 54,621/53,440 ms nei tratti più densi. Si tratta di una prova dell'effetto delle raffiche con una marcatura ipotetica per trama, senza equivalenza a SKB, ACK o silicio.

## Costo condizionale

Il bilancio replica il flusso su entrambe le porte contemporaneamente e mantiene il tempo del singolo flusso. Il profilo nullo e due scenari ipotetici separano lettura clock 0/100/500 ns, costo cache aggiuntivo 0/25/100 ns per linea toccata da 32 B e banda di scrittura infinita/512/128 MiB/s. Si ipotizza base allineata, 6/7/7/6 linee toccate ciclicamente per poll, una per evento. Una lettura per evento scritto, nove per poll salvato come esempio di uscita write con una sola MAIN vuota. I cinque clock del percorso OOM con budget zero non sono universali. Le letture multiple ed EXT possono aumentare il totale.

La somma seriale in ppm è una sensibilità a costi disgiunti, senza sovrapposizione. Se la banda incorpora già il costo cache, leggere i contributi separatamente. La scrittura logica non misura il traffico DRAM. Nel caso RAM05 denso su entrambe le porte, gli eventi soli valgono 9.155.264 B e 11.166/50.712 ppm nei due scenari non nulli. Per contenere entro un punto percentuale il solo costo medio dei record servirebbero al più 165 ns per record. Per i poll in anello a passo 1 si aggiungerebbero 10.444.576 B e 16.863/78.255 ppm, a passo 17 614.560 B e 992/4.604 ppm. Cambiare capacità a parità di modalità circolare non riduce il numero di scritture.

Restano fuori modello parsing e filtro degli SKB esclusi, contenimento IRQ, contatori, ricariche cache e TLB, costo di avvio ed esportazione e variazioni del traffico stesso. Prima di ogni inferenza fisica servono H3, strumentazione spenta, singole sonde e sonde combinate, stessa domanda, ordini bilanciati, guardie e prove indipendenti di stabilità. Ripetere a porte separate, a carico aggregato costante e con i due carichi concorrenti distinti.
