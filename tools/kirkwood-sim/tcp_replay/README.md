# Ammissione TCP e chiusura

Estensione offline del simulatore, senza boot o acquisizioni. [Decisioni e classificazione](../../../wiki/docs/testing/tcp-replay.md). Le campagne MEM-04 e MEM-04B restano riproducibili nei moduli originali.

## Quanto accetta la prima scrittura?

Dalla directory tools/kirkwood-sim, Python 3.11 o successivo.

```sh
python3 -B -m tcp_replay predict 1360 50680 1048576 1048712
python3 -B -m tcp_replay predict 1360 50680 1048576 1048712 --delay-us 12000
```

L'API `tcp_replay.predict(mss, window, budget, size, delay_us=0)` prende MSS effettivo, max_window iniziale, budget TX **effettivo** pari e dimensione della richiesta in byte, poi ritardo imposto agli ACK in µs. Restituisce la mappa statica di mem04.admission e la previsione dinamica di mem04b.gate. Qui l'esempio sintetico produce 1.017.280 e 1.041.760 B. A 12 ms le due previsioni coincidono a 1.017.280 B.

Solo primo invio non bloccante sul socket nuovo del guest, cwnd 10 MSS, due suddivisioni, 768 B per SKB, obiettivo iniziale sopra 10 MSS, LOWAT ordinario. La scansione verifica il budget prima di riesaminare gli ACK ogni 16 allocazioni. Ipotesi di copia 2,3 ms/MiB, ponte 100 Mbit/s, servizio 250 µs. L'esempio non misura il NAS. Una variazione di max_window durante la chiamata può smentire la previsione. Il replay di mem04b.ack usa invece gli stati osservati. Non usare la mappa per stimare timer, EAGAIN successivi o il costo di un servizio.

## Come verificare?

```sh
python3 -B -m tcp_replay verify
python3 -B -m unittest tcp_replay.test_replay
PYTHONPATH=qk01 python3 -B -m tcp_replay verify --archive "$LAB_RESULTS"
```

L'ultimo comando richiede la radice privata congelata delle campagne. Non scrive dati. archive.extract rifà i conteggi dai file originali e confronta l'intero estratto, inclusi gli SHA-256. Aggiungere altre prove alle directory di ingresso cambia l'inventario. report.report ricostruisce il risultato dagli estratti pubblici. I dati sono separati per orologio.

- `pairs` conserva le differenze fra fotografie consecutive dello stesso socket, per lato, l'impronta e l'eventuale proxy. Per B2 i tempi sono relativi all'inizio del GET, il transito misura inizio e fine dello stesso frame SMB presso il proxy. I tempi di EOF non identificano un FIN.
- `tx` contiene per ogni coppia ETH-06 impronta, segmenti e byte ritrasmessi dal mittente e variazione globale TCPLossProbes. In `guest` i totali per impronta richiedono corrispondenza con i byte sovrapposti sulle sequenze. Sono inclusi piloti QK, diagnostiche e finestre degradate. Esclusi mock, pilota MEM-04B e HTTP, trattato separatamente.
- `web` ripercorre i due flussi del ponte, controlla unicità e riscontro dei FIN e confronta gli eventi con web.json. `tap` misura gli intervalli dall'ultimo dato del mittente, `igb` dall'ultimo reply_ns del campione PC. Le sequenze igb partono dal primo byte dopo SYN. Il decoder originale richiede copertura integrale. Nessun identificativo di socket o contenuto applicativo pubblicato.
- Tempi in ns salvo suffisso diverso. In report.json gli indici READ partono da 1, gli indici delle finestre B04 e B05 da 0. Le soglie 150 e 200 ms sono esplorative. I conteggi per archivio non sono repliche indipendenti.
