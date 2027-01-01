# TCP-CREDIT-01 · Selezione guest

Sessione con due reti isolate nel solo ARM926. Un collegamento socketpair, nessun accesso esterno.
La controprova iniziale verifica meccanismi e finestre nelle tracce, prima della serie di servizio.
Campioni da 64 KiB, prima parte da 1 MiB, trasferimento principale e ritorno su 2 MiB.
Lettura COPY verificata integralmente dopo la dose. FULL confronta durante ogni avanzamento.
Il concorrente è un treno di 160 andate e ritorni, a domanda continua sullo stesso peer, porta distinta.
Valutare p99 e massimo del treno e completamento del fondo incluso drenaggio. Le due serie
senza cattura usano ordini inversi e una coppia REF adiacente in ogni avvio. Beneficio minimo
superiore alla massima differenza assoluta A/A per metrica, in entrambi gli ordini. Respingere
per perdita di integrità, blocco o peggioramento oltre la fascia A/A del fondo o del massimo.
Per la sola RX escludere inoltre il peggioramento ripetuto a carico singolo. Una sola A/A è
descrittiva, senza equivalenza statistica. Non trasferire al silicio i tempi del guest.
Riferimenti per il pacing in trasmissione separati per kernel e per ruolo TCP. Applicare gli
stessi criteri. Verificare sempre sul filo e nel socket prima di attribuire il risultato.

Discriminante complementare dopo il primo replay. La traccia iniziale attiva il
profilo prima della fase e il lettore si arresta dopo 1 MiB. Resta ignoto se
si ottenga una nuova decisione mentre il lettore tace. In una coppia distinta
attivare dopo il riscaldamento, prima del primo recv della nuova fase, trattenere
il lettore per almeno 100 ms e contare adjust e selezioni nello stesso intervallo.
Preservare separati i dati strumentati. Nessun nuovo confronto di prestazione.
