# TX-RECLAIM-01 · Quante repliche sono compatibili con le sonde TCP?

**Le 99 e le 279 ritrasmissioni coincidono con i DSACK per socket.**
Gli incrementi di `TCPLossProbes` riguardano il mittente intero.
L'archivio non associa ogni sonda a una sequenza TCP o a un istante.
In v5-7 compare una sonda con zero ritrasmissioni. La coincidenza dei
totali rimane compatibile con duplicati e ACK tardivi. La causa è aperta.

## GE1 · i3 verso NAS, 256 MiB FULL per dose

| Serie | FULL | DRAINED | Ritrasmissioni / DSACK | Byte ritrasmessi | Sonde host | Fast host | RTO socket |
|---|---:|---:|---:|---:|---:|---:|---:|
| ASYM v5-0, esclusa | 1 | 1 | 32 / 2 | 46.336 | 15 | 30 | 0 |
| ASYM v5-1…7 + HR ge1-v1 | 9 | 6 | 99 / 99 | 108.992 | 106 | 0 | 0 |
| Di cui con conferma del custode | 6 | 6 | 58 / 58 | 64.192 | 61 | 0 | 0 |
| HR ge1-v2, ordini A e B | 12 | 12 | 279 / 279 | 309.064 | 311 | 0 | 0 |

Il primo RX128 di ASYM raccoglie 30 errori driver e 30 segmenti dati di
differenza. La MIB cumulativa successiva manca di una baseline iniziale
per i sottotipi. Le nove FULL restanti includono anche v5-5, v5-7 e hr-1,
fermate alla protezione dopo i dati. Il completamento del TCP precede la
conferma del custode. Il sottoinsieme confermato è già compreso nelle nove.

Nelle 21 FULL senza quell'episodio sono nulli `TCPFastRetrans`,
`TCPLossProbeRecovery`, `TCPTimeouts` del mittente, `total_rto` del socket,
differenza fra segmenti dati e fuori ordine sul ricevitore. Il contatore
`TCPDSACKIgnoredNoUndo` aumenta di 98 e 277. Le transizioni NAS a finestra
zero sono 63 e 157 a livello host. I microsecondi `rwnd_limited_us` e
`busy_time_us` appartengono al socket e non localizzano singoli episodi.

Tutte le 99 repliche storiche e 276 delle 279 nuove sono già contate alla
lettura dopo l'accodamento. Nella seconda serie solo b-1, RX256 a raffiche,
aggiunge 3 repliche per 3.576 B e 3 DSACK fra lettura e drenaggio finale.
Un conteggio prima di quel punto può includere la coda di una raffica
precedente. Mancano cronologia dei singoli ACK, segmenti per sonda e S9 GE1.

## Quali taglie sono distinguibili?

Il MSS rilevato ai due bordi è 1.448 B. Solo le dosi con una replica
permettono di ricavarne la taglia dal totale. Ipotesi geometrica di una
sequenza contigua a partire da un confine MSS, senza tagli intermedi.
Per 1…8 blocchi da 65.536 B il resto modulo 1.448 è rispettivamente
376, 752, 1.128, 56, 432, 808, 1.184, 112 B. Il periodo è 181 blocchi.

| Dose | Byte della singola replica | Primo numero di blocchi compatibile |
|---|---:|---:|
| v5-1, raffiche | 1.184 | 7 |
| hr-0, libera | 1.056 | 153 |
| a-2, libera | 1.128 | 3 |
| b-5, raffiche | 112 | 8 |

Il caso libero da 1.056 B esclude la sola geometria allineata da uno a
otto blocchi. La posizione effettiva resta ignota. In hr-1 il totale di
3.552 B per tre repliche ammette 3 × 1.184 B e altre scomposizioni.
Non si ricavano i confini di SKB, TSO, chiamate o raffiche dai soli resti.

## GE0 · copertura separata OPT-03

Le tre dosi COPY, COPY osservata e FULL col supervisore C danno 0, 1 e 2
repliche. Con LCD-EVENT aggiunto danno 0, 3 e 12, sempre con pari DSACK.
Entrambe le FULL cadono senza ciclo completo del supervisore. La prima
COPY del solo supervisore manca la fase richiesta. Nelle COPY osservate
il residuo della famiglia è rispettivamente 10,855 e 11,434 ms e si
sovrappone a 2 e 3 intervalli lenti su 15 e 28. L'intervallo include
lavoro concomitante. Il rapporto conserva separatamente il tempo residuo
e quello trascorso. Mancano TcpExt del mittente e una seconda COPY senza
sonde nello stesso turno. Non attribuire la differenza di ritmo al monitor
o alle sonde TCP. Nessuna taratura o promozione.

## Replay senza rete

Da un clone con oggetti Git completi, Python 3.10+ e la variabile
`allegato` impostata alla cartella contenente il risultato.

```sh
kit=tools/kirkwood-sim/txreclaim01/tlp
python3 -B "$kit/test_tlp.py"
python3 -B "$kit/reduce_tlp.py" --verify "$allegato/tlp.json"
```

Omettendo `--verify` il JSON va allo standard output. Il riduttore legge
gli estratti pubblici della candidata 9a8e73e1 e 32ac9874 tramite
`git show`. In `sources` conserva revisione, percorso e SHA-256. Nessuna
lettura del banco. I dati dei singoli eventi mancanti richiederebbero
una prova separata con tempi di sonda, byte, sequenze, ACK e DSACK.
