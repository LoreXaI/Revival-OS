# G3 · Quanto pesa la scelta della FIFO?

Dopo G, prima della serie di sensibilità. Il primo 9 del guest è un prodotto atteso di 16 arrivi prioritari su 8 posti, con ingresso concorrente coincidente. Non costituisce riscontro del 9 fisico. Manteniamo il ponte e il carico dei guest per isolare questa convenzione. Due versi, stessi estremi e controlli, una nuova connessione per intervento. Nessuna replica di una validazione fisica.

- Con servizio deterministico senza interruzioni e trame piene, se il concorrente precede di 1 ns, prevediamo scarti dati pari a max(0, 17 − capacità) con capacità 4, 8, 16, 24. Scarti dati rispettivamente 13, 9, 1, 0. Se segue di 1 ns, prevediamo lo stesso totale ma sul concorrente. Contare gli scostamenti inclusi eventuali vuoti nella raffica e conservare gli scarti dei due ingressi.
- Aggiungiamo sorpassi di 2 e 8 trame, senza perdita, usando il ritorno immediatamente dopo il sorpasso. Ci aspettiamo ancora originale al primo riempimento, senza incremento TSval sul primo salto. Una replica può essere già partita prima del riscontro. Tenere separati ordine di consegna al ponte, emissione e DSACK. I contrari restano nel risultato.
