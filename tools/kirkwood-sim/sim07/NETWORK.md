# SIM-07 · Domanda di rete per pubblicazione

Esperimento TS-419P+, ARM926 singolo core. `cost(service, size_bytes, port="GE0", variant="base")` restituisce lavoro per quantità utile, in µs. `cost(service, 1 << 20)` restituisce i costi per MiB eccetto l’attesa fissa, addebitata una sola volta per chiamata. GET dal NAS in TX, `rx` verso il NAS. GE0 e GE1 hanno code distinte, prezzi uguali e CPU condivisa. Simmetria GE1 e trasferimento alla composizione 96 sono ipotesi.

Usare una chiamata per richiesta servita. `batch_bytes` suggerisce la dimensione da pubblicare. Modellare l'ultima richiesta corta con la sua taglia effettiva. Una chiamata cumulativa da 49 MiB conserva le operazioni CESA ma perde le attese intermedie. Le quote del pianificatore non creano nuove richieste. Se il calendario è intero, arrotondare una sola volta all'ingresso del calendario.

| Servizio | Pubblicazione | CPU processo di base | Attesa esterna | Percorso |
|---|---:|---:|---:|---|
| smb1 / smb8 | 1 / 8 MiB | 38.000 µs/MiB | 250 µs | S1 Direct120 cifrato, READ QD1 |
| https | 16 KiB | 6 ns/B | 20 µs | TLS software ipotizzato |
| nfs | 64 KiB | 2 ns/B | 20 µs | lettura NFSv3 ipotizzata |
| tx / rx | 64 KiB | 4.000 / 12.000 µs/MiB | 0 | TCP in RAM |

Questi prezzi sono scenari dichiarati, scelti conoscendo gli ordini di grandezza storici. HTTPS e NFS riprendono le ipotesi di [F6](../qk01/eth06/f6_factor.py). Nessuna misura prospettica del servizio ordinario. La CPU processo comprende le syscall, le copie sincrone e la preparazione AF_ALG. Evitare di aggiungere nuovamente questi costi. `network_us` somma IRQ, NAPI e TCP fuori processo. Attese, serializzazione dati e ACK nei due versi, motore CESA e memoria appartengono a risorse distinte. Non sommare tempi sovrapposti per ricavare una durata.

- [MEM-03](../qk01/mem03/socket/utility.py) conta i lotti CBC ed ECB da 120 KiB. Per 49 MiB risultano 441+441 oppure 423+423 operazioni. CESA autonomo a 8/14/20 ns per byte di ingresso comprende i prefissi dei due passaggi. Questi prezzi ipotetici escludono lavoro CPU e attesa in coda. Sotto soglia S1 il motore riceve zero lavoro, con prezzo CPU del worker ancora estrapolato. L'eventuale ripiego software richiede un altro profilo.
- Dati da 64 KiB, MSS 1.448 B, ACK ogni 11 segmenti in TX o 19 in RX e a fine blocco. Sono ipotesi di compressione da [F6](../qk01/eth06/f6_cal89.py), senza identificazione degli ACK dalle sole statistiche dei descrittori. Provare `ack_every=2` a parità di domanda. Ethernet full duplex a 1 Gbit/s con overhead di 90 B per frame, senza VLAN o ritrasmissioni simulate. Nessuna inferenza su cwnd, RTO, jitter o causa delle pause.
- Solo le finestre 2 e 6 del [derivato di sviluppo 89](../../../wiki/docs/testing/evidence/eth06/freeze-89-v1/calibration.json) ancorano IRQ e poll per 23.552 segmenti su GE0, 4 MiB/s, 32 MiB, T0. Assumere proporzionalità fuori dose è esplorativo. Per piccoli blocchi l'arrotondamento per chiamata e il minimo di un evento possono sovrastimare il lavoro. Lo stride ACK alternativo modifica lavoro e frame, con frequenza IRQ congelata salvo limite di budget. Il [profilo F5](../../../wiki/docs/testing/evidence/eth06/f5-84-v1/network.json) fornisce i prezzi ipotetici low/mid/high. `variant=low/base/high` varia anche il worker del −25/0/+25%. Prezzo TCP ipotetico di 1.200 ns per ACK e gruppo RX fino a 16 segmenti. TX dati a due descrittori per segmento, turno di recupero 16, crediti RX e TX 64. Mancano pressione dei ring, tempi DMA, errori di refill, arbitraggio Orion e costo esatto delle sonde. Nessun vantaggio attribuito a R1, riciclo TX o riarmo condizionale.

## Controlli storici separati

Da `tools/kirkwood-sim` eseguire

```sh
python3 -B -m unittest sim07.test_network
python3 -B -c 'from sim07.network import history; print(history())'
```

Le impronte sono in `network.PINS`. `history()` legge solo estratti storici, esclusi dal calcolo dei costi. [84a](../../../wiki/docs/testing/evidence/eth06/turn84-v1/plateau-84a.json), H3/P4 in RAM a domanda libera, registra in RX 69,557 MiB/s aggregati e 403 cambi di porta fra i 512 avanzamenti da 1 MiB ordinati sullo stesso clock NAS. Sovrapposizione delle durate 99,68%. In TX 152,898 MiB/s e 254 cambi. È incompatibile con il completamento integrale di un trasferimento prima dell'altro. Restano possibili serializzazione a granularità fine, contesa CPU e memoria. Conservare separatamente pause e progresso per porta. I contatori CPU globali dei due flussi si sovrappongono.

[92](../../../wiki/docs/testing/evidence/eth06/live-92-v1/physical.json), listener D su H3/P4, 49 MiB RAM, QD1, fornisce quattro GET ammessi. Due da 8 MiB con sei intervalli di almeno 500 ms ciascuno, due da 1 MiB con zero. È un sottoinsieme del patrimonio storico. Conservare separati la banda, gli intervalli di consegna e le ritrasmissioni. Nessuna apertura di riserve, nuova validazione, promozione o riuso dei casi interrotti.

La sigla ETH-02G del mandato non risulta attribuibile con certezza a un estratto nei riferimenti consultati. Riaprire con commit e manifesto identificabili. I dati documentati qui provengono da ETH-06.
