# Protocollo A6 · registrazione prima del primo fit

## Perimetro e dati già consultati

Questo studio è offline. B è l'unico operatore del banco, client e router inclusi. A non avvia job sul PC condiviso durante il banco. Le pause autorizzano soltanto il lavoro offline. I run sono rilanciabili in destinazioni nuove. Il [registro delle fonti](sources.json) fissa le basi Git e le serie note. K5 rimane integralmente in sola lettura. Le quattro finestre s3 sono già note e confrontabili come verifica storica. Tutti i lotti fisici restano fuori dal training, inclusi quelli acquisiti in fase 6. Nessuna decisione viene eseguita sul NAS.

| Fase | Attività | Condizione di chiusura |
|---|---|---|
| K6.0 | Riferimenti, contratto, split, casi sintetici | Verifica di provenienza, esclusioni e valori assenti |
| K6.1 | Replay, SIM-06, ML-01 e SATA-06 | Due esecuzioni pulite, review incrociata, hash riproducibili |
| K6.2 | Confronto a taglia fissa | Attribuzione indipendente del provider, byte e intervalli comparabili |
| K6.3 | Sensibilità temporale esterna | ETH-T0 con clock, perdite, costo e una sessione indipendente mai consultata |

## Ipotesi registrate

1. Il completamento di una risposta intera può distanziare gli avanzamenti del file anche mantenendo simile il lavoro totale. Confrontare 8 MiB e 256 KiB a NFS 8 MiB/s e libero, 60 s, 2 o 4 READ concorrenti, credito elementare 64 KiB. Distinguere progressione TCP, READ e file. Per il servizio software di 8 MiB usare i riferimenti pre-K5 1.064.351.600 e 1.144.782.020 ns, senza calibrare sulle quattro finestre. Confrontare per cella pausa massima, throughput SMB/NFS e totale con K4 e proporzionale alla taglia per la pausa. Omettere le normalizzazioni per MiB dove mancano estremi comuni. Trattare l'incertezza di profilo separatamente dalla dispersione tra repliche e dal costo della sonda.
2. Le inversioni CPU dipendono dalla fase TX rispetto alla raccolta di MAIN. Edge-light, semi 601, 607 e 613, 320, 400 e 402 µs ad alti costi. r4, C1 e C2. Variare i punti di osservazione MAIN e scrittura del riarmo a 0, 50 e 100% del rispettivo costo a parità di budget. Confrontare il delta C2 meno C1 per semi appaiati e riportare estremi, inversioni e pareggi. Separare scrittura, propagazione e linea. Caso di controllo SATA con offset di 2 e 60 µs.
3. Una decisione statica su osservabili anteriori può ridurre la CPU a servizio equivalente. La [registrazione ML](ml-plan.md) determina split, varianti, osservabili, vincoli e confronto finale prima del fit. Nessun cambio a caldo di build o etichetta locale dai totali di finestra. Una politica che non generalizza a regimi mai visti o peggiora la sicurezza rimane inadatta.
4. Anche con CPU simile è possibile che aumenti l'attesa di un produttore. FIFO ipotetica con controllo disattivato e isolato, servizio bus 1.024 o 4.096 ns per 4 KiB, memoria 128 o 512 ns. 64 lotti ogni 400 µs, GE0 e opzionalmente GE1 a 16 KiB, due porte per host a 128 KiB, fasi DMA autonome da 2 e 20 µs, entrambi gli ordini simultanei. Confrontare attese e progresso per sorgente, controllo di entrambi gli ACK. I limiti sintetici non identificano la banda fisica. Resta attivo soltanto il 7042 nel riferimento r4. Non promuovere S2–S4.
5. Preflight, confronto libero e confronto a lavoro uguale sono tre domini distinti. Una soglia osservata o gli IRQ CESA aggregati non dimostrano quale provider abbia elaborato una risposta. Per il confronto CPU è necessario distinguere sistema, worker, copertura e lavoro utile. Non sommare tempi inclusi. Le code del file, del messaggio e del provider hanno significati distinti.

## Criteri comuni

Conservare fallimenti e copie censurate. Escludere dalle graduatorie i confronti senza integrità, avanzamento o parità di lavoro. Duplicati per provenienza e identità dell'acquisizione. Un socket sostituito non produce delta TCP. Nessuna conversione degli assenti in zero. Non trasformare sensibilità sintetiche o intervalli min–max in intervalli di confidenza. Spiegare ogni scostamento dal piano e conservare anche gli esiti negativi.
