# Cosa rivelano i contatori WRITE?

Riprodurre con `python3 -B geometry.py samples.json` oppure senza argomento da un
checkout contenente il commit fissato. L'ingresso [OPT-02-PHY v6](https://github.com/LoreXaI/Revival-OS/blob/9b26a3348e6188a10e50f35fa5820e375d6f7bf5/wiki/docs/testing/evidence/opt-02-phy/v6/samples.json)
è verificato per SHA-256. I sei trasferimenti di 1.048.613 B danno 50 WRITE
senza trasmissioni supplementari RPC. I 6.618 B eccedenti il payload valgono
132,36 B per WRITE. Assumendo richieste piene e coda di 37 B, lo XDR richiede
tre byte di padding per trasferimento. Restano 132 B medi, compatibili con
marker 4 e intestazione 128. Gli aggregati non dimostrano l'uguaglianza dei
prefissi, la distribuzione individuale delle richieste o la segmentazione TCP.

Il modello considera un record per WRITE, frame TCP da 1.448 B utili con
ultimo corto e inizio record su segmento nuovo. In `body` il marker è già
consumato, la prima copia inizia a +104 includendo intestazione e padding.
Il payload comincia a +232 nella stessa cella. In `file` il vettore parte
a +128 e il file a zero. Si taglia alla prima frontiera fra segmento e
pagina BVEC, oppure fra vettore sorgente e pagina del file. La seconda copia
ha 513 parti in tutti i casi. `body_continuous_calls` fa proseguire la fase
TCP anche fra record. I numeri di pagine sono conteggi logici senza
frammentazioni aggiuntive, distinti da allocazioni, BIO e cache miss.

`src`, `dst` e `length` contano le chiamate per resto modulo 4, 8, 32 e
4.096 di indirizzo sorgente, destinazione e lunghezza. Zeri omessi. La fase
sorgente dei segmenti modulo 4.096 usa celle contigue da 1.824 B e riparte a
ogni RPC. È una sensibilità sintetica, non una mappa fisica. Dati a parola
anche quando le fasi a 32 B differiscono. GRO, letture corte, indirizzi reali
e dimensioni folio possono cambiare il conteggio.
