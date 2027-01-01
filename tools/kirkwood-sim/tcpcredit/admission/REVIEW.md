# Revisione prima della riserva

Il controllo indipendente rileva che il primo passo da 64 KiB non
coincide con la prima copia e che l'ultimo completamento interattivo
serve al confronto di ammissione. Aggiungere entrambi e applicare
i vincoli anche a ciascun lettore (non solo al peggiore). Separare
domanda ancora futura e arretrato al bordo da 55 ms. Nella pausa
senza lavoro imputare zero attività di fondo e contare i poll
effettivi nella pausa. Nessuna variazione al confronto 02B.
Le prime serie lead e work già viste restano nel deposito privato.
Confrontare le metriche già raccolte. Nessun adattamento alla riserva.

Il bordo di tre ms dopo il primo blocco permette ancora di evitare
gli scarti successivi con ACK trattenuti. Estendere per le stesse
sei condizioni pertinenti (held, spaced) a passi di 1 ms fino a
18 ms dopo il rilascio, senza cercare una soglia di produzione.
Separare prima perdita successiva ed eventuali ulteriori periodi.
Controllo a identica pausa del solo lettore (1,8 ms e 10 ms) con
servizio RX libero, 900 µs o 1800 µs di blocco all'inizio. Nessun
confronto di efficienza fra dosi dal lavoro utile diverso.
