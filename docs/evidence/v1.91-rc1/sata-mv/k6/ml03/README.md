# ML-03 · costo di una copia e durata del prestito di pagine

**Ipotesi sperimentale** — Saltare una copia intermedia potrebbe alleggerire il bus, al costo di rendere meno pagine recuperabili dalla cache. Un intervento indipendente è distanziare nel tempo le letture della manutenzione per limitare l'attesa della rete. Si cerca un controesempio all'idea che ridurre il traffico di memoria migliori necessariamente anche la pressione RAM.

## Protocollo prima delle prove

Su PC, riuso di [arbiter.py](../arbiter.py) congelato in e59c357c24b91d59f337e7b0a034f603fa247321. Le ipotesi sono sintetiche. Nessun dato del banco o addestramento. L'insieme dei trasferimenti è invariato fra quattro alternative.

| Braccio | Trasmissione GE0 | Letture 7042 |
|---|---|---|
| copy | Copia intermedia | Simultanee |
| pace | Copia intermedia | Seconda porta posticipata di 200 µs |
| loan | Prestito di pagine immutabili | Simultanee |
| both | Prestito di pagine immutabili | Seconda porta posticipata di 200 µs |

Ogni 400 µs per 64 volte le due porte del 7042 ricevono una richiesta da 128 KiB ciascuna. In parallelo un produttore offre 16 KiB già residenti per la prima LAN. Il traffico risultante è di 16 MiB per manutenzione e 1 MiB per invio, con dati indipendenti. La prima domanda GE0 ha uno sfasamento fisso di 0, 40, 150 o 300 µs. La domanda di ogni porta parte sempre dall'inizio del periodo, anche quando si differisce l'invio della seconda richiesta. La seconda porta resta sempre la stessa per rendere visibile il costo dell'asimmetria. Il p99 è il massimo su 64 richieste per flusso. Il criterio di dominanza richiede CPU, picco di byte vivi, p99 GE0 e p99 per ciascuna porta tutti uguali o migliori del controllo e almeno un miglioramento stretto. Una scadenza disco mancata indica più di 400 µs trascorsi dalla domanda nominale. Conteggi su una griglia deterministica, privi di significato probabilistico.

Il [modello della risorsa condivisa](../README.md) offre quattro profili, con code DMA autonome di 2 µs per GE0 e 20 µs per SATA. A parità di istante si servono in ordine le due porte, la richiesta del produttore e GE0. Le richieste del produttore si serializzano su un solo core. La copia legge e scrive i 16 KiB in una sola prenotazione da 32 KiB. Trattiene il core durante l'attesa FIFO e il servizio della memoria, seguiti da 6 µs di lavoro residuo. Questa ipotesi pessimistica amplifica l'effetto della contesa. Il prestito sostituisce la copia con 1 µs fisso e 0,5 o 8 µs per pagina, inclusa una quota anticipata dei costi di rilascio. Niente ulteriori richieste di memoria per i metadati. GE0 legge sempre 16 KiB dopo il produttore. Le due alternative trasferiscono lo stesso payload utile. Il servizio cumulativo sul bus non va sommato al tempo CPU. Il consumo CPU riguarda solo il produttore. Sono assenti IRQ, NAPI, CESA, crittografia, protocollo, mapping DMA, contesa della cache, overhead di scheduling, meccanica dei dischi e retroazione degli arrivi.

Le sorgenti di ogni invio sono disgiunte. Ogni tranche occupa quattro pagine da 4 KiB piene oppure otto pagine da 4 KiB utilizzate a metà, senza doppio conteggio del frammento nei byte trasferiti. La copia trattiene la sorgente fino al termine del lavoro CPU e un buffer aggiuntivo di 16 KiB dall'inizio del lavoro fino al rilascio finale. Il prestito trattiene le sole pagine sorgenti per l'intero intervallo. Il rilascio finale segue il termine del DMA GE0 di 50 o 3.200 µs per rappresentare riferimenti trattenuti. Il picco totale riguarda l'unione temporale dei vincoli sulle sorgenti e dei buffer allocati. Le pagine esistenti vincolate sono memoria temporaneamente non recuperabile. Solo i buffer aggiuntivi simulano allocazioni. Il limite di 31 richieste SATA pendenti per porta si verifica includendo anche il ritardo volontario. La validazione richiede completamento univoco delle richieste, servizio della domanda integrale e nessuna perdita di riferimenti. Questo studio di domanda e risorse termina al DMA e al rilascio. Non prova i meccanismi di ACK e sicurezza del driver o l'integrità dei dati sul filo.

## Riproduzione

Dalla directory della nota, con Python 3.11+ standard. L'archivio completo rimane esterno a Git.

```bash
set -euo pipefail
out=$(mktemp -d)
python3 -B study.py "$out/cases.jsonl" > "$out/results.json"
python3 -B -m unittest -v
cmp "$out/results.json" results.json
```

## Condizioni per approfondire

Prima di qualsiasi intervento identificare in un servizio reale la copia eliminabile, le pagine e i frammenti coinvolti, il tempo di rilascio e il costo dei riferimenti, inclusi scarti, errori e send parziali. Il prestito esige compatibilità del percorso scatter-gather, proprietà e immutabilità dei buffer fino all'ultimo utente, limiti ai byte vincolati, garanzie di coerenza DMA e ritorno sicuro alla copia. Le letture di manutenzione qui imposte non dimostrano che MD consenta di differire un membro senza penalizzare il check o la riparazione. Nessuna indicazione per scritture, cifratura SMB, flush o configurazioni kernel.

## Soglia di convenienza CPU

Per ciascuna coppia a identico sfasamento dischi, indicare con T il costo CPU medio di una singola copia incluso lo stallo FIFO in ns, e con P le pagine per invio. La soglia di pareggio del costo di prestito per pagina è (T − 1.000) / P ns. Una soglia più alta in presenza di contesa può dipendere dal core fermo in attesa, anche senza alcun guadagno di capacità fisica del bus. Sia il prestito sia la copia liberano la pagina solo quando terminano gli intervalli modellati. La convenienza CPU non basta a dimostrare la convenienza del prestito se il suo costo più basso coincide con un maggiore vincolo sulla cache.

## Esiti

[512 replay su 128 gruppi](results.json), rigenerati due volte con digest identici. Sette test. Il prestito senza sfalsamento riduce CPU del produttore e p99 GE0 in 84 gruppi e domina la copia in 64. In 32 gruppi aumenta il picco di memoria complessiva vincolata. La riduzione di 2 MiB sul traffico logico di bus per MiB inviato deriva direttamente dalla lettura e scrittura di staging eliminate. Nessun risparmio CPU di sistema è stato misurato.

Lo sfalsamento isolato anticipa GE0 in 40 gruppi ma ritarda il disco più lento in tutti i 128. Nessuna scadenza disco mancata nella griglia. Un test decisivo dovrebbe alternare la porta posticipata e limitare la crescita della coda di manutenzione.

| Profilo high, fase 40 µs, rilascio 3,2 ms, 8 pagine, 0,5 µs per pagina | CPU produttore ms | p99 GE0 µs | p99 disco più lento µs | Picco KiB |
|---|---:|---:|---:|---:|
| Copia | 19,058 | 318,208 | 314,912 | 176 |
| Sfalsamento | 9,620 | 170,752 | 376,208 | 176 |
| Prestito | 0,320 | 275,344 | 314,912 | 288 |
| Entrambi | 0,320 | 127,888 | 367,456 | 288 |

Qui l'attesa della copia sul bus occupa il core per ipotesi e rende estremo il contrasto. Il prestito elimina l'allocazione di staging ma trattiene più memoria. Senza misurare vita e riferimenti delle pagine su un percorso realmente compatibile, il risultato rimane un limite di scenario.
