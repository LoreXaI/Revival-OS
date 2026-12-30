# GE0 DIAG · TX singolo e bidirezionale

Due turni fisici in RAM, 16 MiB per flusso a 2 MiB/s, 64 KiB ogni
31,25 ms. Integrità e rientro confermati. Oltre 95% di sovrapposizione
dei corpi sui due host. Ogni clock resta separato.

Il NAS trasmette 11.776 segmenti dati in entrambi i turni, con 1.075
e 1.153 segmenti inversi senza dati. Nessuna ritrasmissione TX. Nel
flusso RX simultaneo ci sono 11.782 segmenti, 6 repliche e 6 DSACK,
zero RTO. I 2.256 B sono compatibili con sei resti da 376 B a MSS
1.448. Mancano taglie individuali. Le sonde TCP sono contatori host.

CPU NAS a 100 Hz, somma user, nice, system, IRQ e softirq in un solo
inviluppo dei bordi socket per turno divisa per 16 e 32 MiB. Si passa
da 39,375 a 49,375 ms/MiB. Includendo preparazione e ritiro si passa da
199,375 a 152,5. I processi endpoint occupano 3,242 e 8,187 ms/MiB.
Mancano tempi degli ACK puri, TSQ, proprietà DMA e sequenza S1/S9.
Non si deduce avanzamento del recupero con soli IRQ RX o costo marginale
TX. Nessuna taratura. I turni non misurano il limite di banda.

Da questa directory usare `python3 -B test_bidi.py` e
`python3 -B reduce_bidi.py --verify "$allegato/bidi.json"`.
Il replay usa gli aggregati in receipts.json. Aggiungere
`--archive "$LAB/hr-softirq-01/b/final-bidi"` per verificare anche
le ricevute archiviate e le impronte di useful, outer-cpu, result e
pair per verso. Nessun trasporto.
