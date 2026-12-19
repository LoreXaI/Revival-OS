# K5 B3 · Costo delle copie a provider invariato

**Risultato offline.** Con tre iovec e un READ pieno da 8 MiB, entrambe le varianti eseguono gli stessi aggiornamenti Nettle e producono un unico tag. Lavorare sulla risposta privata elimina 16.777.376 B di copie esplicite e un temporaneo di 8.388.688 B. Le 32 righe strutturali coincidono su host e ARM926. I tempi di queste prove singole non selezionano una dimensione per il NAS.

## Cosa cambia nella coppia

[Il test](pairs.c) richiama lo stesso [cursore software](../tx-buffers/stream.h) nelle due varianti. Usa dati sintetici con la geometria di un READ singolo, su tre sezioni contigue di 64 B, 16 B e lunghezza utile. La memoria è scrivibile e privata per richiesta. La preparazione dei buffer e il confronto con GnuTLS avvengono fuori dal tratto cronometrato. Ogni richiesta usa un nonce di 11 B distinto nella serie, 32 B di AAD e 16 B di tag. La fixture confronta integralmente testo cifrato e tag con la propria uscita di riferimento. La [prova Samba](../tx-buffers/README.md) verifica separatamente la costruzione reale della risposta e i vincoli di proprietà.

- `staged` copia i tre vettori in un temporaneo privato già allocato, conserva gli stessi confini e ricopia il risultato solo al successo. Lo spazio di lavoro conteggiato per un READ pieno è 8.388.920 B, inclusi 232 B di contesto e blocco di appoggio. Questo è un controllo sintetico separato da `gather`, che usa GnuTLS e contabilizza 8.388.736 B.
- `direct` usa il buffer della risposta e i soli 232 B del cursore. Entrambi i conteggi escludono risposta, riferimento, dati della sonda, stack generale, metadati dei vettori e allocatore. I byte copiati sommano le lunghezze delle chiamate esplicite ai confini del cursore. Le copie interne delle librerie restano fuori dalla misura.

## Segmentazione osservata

Il linker intercetta nell'eseguibile di prova le chiamate effettive a `nettle_ccm_aes128_encrypt`, registra solo lunghezze e passa alla libreria originale. Il test richiede le prime due chiamate da 64 e 16 B, controlla il primo frammento di dati, ogni lotto pieno e il residuo. Con 8.388.688 B di messaggio si osservano i seguenti valori in entrambe le varianti.

| Lotto KiB | Lotti | Chiamate encrypt | Primo frammento dati B | Ultimo B |
| ---: | ---: | ---: | ---: | ---: |
| 32 | 257 | 259 | 32.688 | 80 |
| 64 | 129 | 131 | 65.456 | 80 |
| 96 | 86 | 88 | 98.224 | 32.848 |
| 128 | 65 | 67 | 130.992 | 80 |

Per 128 KiB di dati, con lotti da 96 KiB, le quattro chiamate sono 64, 16, 98.224 e 32.848 B. Il messaggio è lungo 131.152 B. Aggiungendo un byte ai dati l'ultimo frammento passa a 32.849 B. Il residuo di un file che richiede un altro READ è un messaggio distinto. Sul percorso stock il limite di 131.072 B decide l'ammissibilità al backend privato, senza attivare il cursore.

[Contatori comuni](shape.csv) · [Host con ASan e UBSan](host.csv) · [QEMU ARM926 e librerie r4](arm.csv). Le ultime tre colonne dei due file completi riportano nanosecondi di CPU del thread prima, durante e dopo il cursore. La prima fase include il primo accesso in scrittura al temporaneo di `staged`, la terza la ridistribuzione. Le fasi esterne di `direct` includono il costo degli orologi. L'ordine della coppia si alterna per taglia e lotto. I numeri includono le sonde, i sanitizzatori su host e la traduzione delle istruzioni in QEMU. Una sola coppia per cella, senza campionamento delle prestazioni Kirkwood.

## Errori e cancellazione

Per architettura due ulteriori coppie di thread raggiungono una barriera al primo lotto da 96 KiB. In ogni coppia una richiesta completa il lavoro, l'altra simula una cancellazione con il punto di guasto locale al thread prima del secondo lotto. I ruoli `direct` e `staged` si scambiano. Il test richiede un errore, il tag intatto, il primo lotto trasformato e il resto invariato. In `staged` l'originale resta integro. In `direct` la risposta parziale va scartata. La fixture elimina sempre i buffer e non ha alcuna coda di invio. Non prova una cancellazione asincrona nel demone né la chiusura del socket sul NAS.

Il replay di [tx-buffers](../tx-buffers/README.md) ha ricostruito la libreria originale con digest `c599541dccef6dc73c01e6239ce5703c5cdaae8af41ecdcc4acba45aa5b7f8bd`, verificando anche 88 casi host, tre guasti TX Samba e sei modalità ARM. Il replay [provider](../provider/README.md) con host e ARM ha riprodotto i due vettori RFC 3610, 72 confronti TX, 18 aperture RX e 53 rifiuti per architettura. I file di questa directory lasciano invariati la libreria e il listener del banco.

## Riproduzione

Usare i percorsi assoluti di `HEADERS`, `CC` e `QEMU` e l'output già verificato della [procedura tx-buffers](../tx-buffers/README.md). In questa directory eseguire

```sh
sha256sum -c SHA256SUMS
export REPLAY="$out/tx-replay" O="$out/pairs"
bash verify.sh
cmp shape.csv "$O/arm-shape.csv"
```

Per evitare di riportare risultati temporali come costanti, il confronto ripetibile comprende solo le prime nove colonne. I file CPU variano a ogni esecuzione.
