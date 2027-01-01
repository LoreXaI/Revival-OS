# Separare preavviso e risposta

Dopo la replica dello sviluppo e prima di aprire la riserva. Nel caso
da 1.800 µs la prima offerta di ideal può precedere il blocco se la fase è
positiva. Sospendere un ACK di aggiornamento può cambiare il mittente anche
senza annunci ridotti. Per spiegare il meccanismo riusare le sei fasi
di sviluppo, senza cambiare la regola di ammissione.

1. Ritardare la sola pubblicazione ideale dal ventesimo ms fino all'inizio
   della prima perturbazione, a ritiro invariato. Affiancare una prova
   tenendo ferma la fase del concorrente e variando solo quella del blocco.
2. Variare il clock del mittente a 1 ms e la gestione ACK (ramo defer
   storico). Applicare separatamente 12 ms di attesa ACK come sensibilità
   MEM-04B. Ripetere il confronto a credito iniziale caldo da 1 MiB per
   distinguere il massimo del buffer dallo spazio inizialmente concesso.
3. Separare le differenze nella sequenza degli invii da offerte cambiate
   e da ACK soppressi. Contare le perdite prima del primo segnale e dopo.
   Verificare che un cambio di profilo senza modifica di pacchetti non
   sia conteggiato come vantaggio.

Queste verifiche sono descrittive. Nessuna selezione di una nuova soglia,
di una nuova durata del profilo o di una politica diversa nella riserva.

## Controprova dopo la riserva

Le sei fasi di sviluppo con attesa ACK 12 ms a partire da 20 ms hanno
superato il criterio di protezione con recupero guidato dagli ACK.
Verificare il carattere circoscritto di questa eccezione a blocco
invariato di 1.800 µs ogni 8 ms. Esaminare attese di 4, 8, 10, 12, 14,
16 e 20 ms, ai due ritmi di rientro (insieme o almeno quattro slot fra ACK
alla riapertura, con ordine conservato). A 12 ms ritardare inoltre l'inizio
del blocco ACK di 2 e 4 ms. La durata del blocco CPU rimane uguale.
I quattro slot, circa 49 µs, sono una perturbazione del modello. Nessuna
ipotesi sul router. Non cambiare politica, durata, criterio o riserva.
