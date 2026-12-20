# ML-01 · preregistrazione K6

H1. Una finestra precedente C2 permette di raccomandare offline una build per
una seconda finestra stazionaria, con risparmio medio oltre 1% contro la
migliore fissa train a lavoro uguale e senza violazioni aggiuntive. H0 conserva
il fisso. Non si modella la sostituzione a caldo. Credito TX 64 su C1/C2,
budget 64, refill concreto di SIM-05, TX/RX timer 0/250 µs.
Nessuna decisione per callback, né azione su hardware.

## Dati e separazione

Il censimento storico delle 771 run SIM-05 usa matrix.tsv del replay verificato
da A0. I risultati e le riserve K5 già consultate, inclusi i quattro controlli
prospettici, non entrano in addestramento o test. SIM-06 identifica un controllo
separato di sensibilità della graduatoria senza prefisso. I digest in split.json
identificano gli input dei due censimenti.

Ogni famiglia del pilota appartiene interamente a una partizione in split.json,
con tutte le repliche correlate. Coppie di semi ordinate come profilo C2 e
misura comune alle tre build. Nessun riciclo degli eventi del profilo. Nessuna
ipotesi di indipendenza fra condizioni della stessa famiglia. Il test OOD
contiene un solo regime, insufficiente per inferenza di popolazione.

Prodotto dei costi, delle fasi TX rispetto a RX, posizione del riarmo, condizioni
e coppie famiglia/semi. Le condizioni sono [scala, debito RX iniziale, traffico
7042, primo tentativo di refill fallito nel primo poll]. Disegno frazionario,
senza attribuzione causale dei singoli fattori. Otto coppie famiglia/semi per
144 configurazioni danno 1.152 confronti, 4.608 run incluso il profilo.
Otto periodi da 500 µs con jitter uniforme intero 0–4999 ns per periodo e
ulteriore jitter TX della stessa ampiezza. Base (TX,RX) scalata per periodo
(48,4), (4,40), (32,24) per train. Validazione (96,8) nei periodi pari e
(8,8) negli altri. Test alterna (88,8), silenzio, (8,56), (24,16). Produttore
128 B a +251 µs ogni periodo attivo, SATA opzionale su due porte a +20 e +35 µs.
Le raffiche e il debito modificano pressione e occupazione. Nessuna modifica
al simulatore. Stato iniziale e domanda identici fra i tre controfattuali.

Input interi del solo profilo precedente C2 di 6 ms, aggregati TX completati,
RX processati, quota RX per mille, poll, IRQ Ethernet, IRQ SATA, massimo debito
all'ingresso poll ed errori allocazione. Seconda lettura senza segnali interni
con soli TX, RX, quota e IRQ. Profili falliti causano astensione. Nessun nome,
ID, seme, fase, parametro di costo, istante del riarmo, informazione futura
o stato privato del simulatore. Costo atteso in operazioni e limiti nelle card.

## Criteri e confronto

Servizio completo di tutte le richieste entro 6 ms, stato success, nessuna
perdita o errore di mappatura, refill concluso. Per ogni servizio attivo
p95 nearest-rank TX, RX, app e SATA entro max(110% C2, C2 + 10 µs).
Se C2 incompleta manca il riferimento e si esclude l'intera tripletta.
Conservare i motivi e la domanda insoddisfatta. Mai usare validità futura per
correggere una predizione. La CPU attiva si confronta solo su coppie valide.

Fisso train con meno violazioni, poi minor costo relativo a C2 sui confronti
comuni alle tre build, poi C2, C1, r4. Etichetta di pareggio se il fisso è
valido e guadagno sul fisso ≤1%, con astensione sul fisso. Euristica C2 se
quota RX ≥500 per mille, altrimenti r4. Albero intero Gini profondità 3 e
foresta bootstrap di 17 alberi profondità 5, seed 761. Classe a maggioranza,
parità voti implica astensione. Baseline r4 e C2 e oracolo a minima CPU fra
ammissibili. Predittore primario albero, foresta esplorativa.

Pubblicare copertura, violazioni, astensioni, risparmio relativo, distanza
dall'oracolo, regressioni e peggior caso per gruppo. Curva train su 25/50/100%
delle condizioni con verifica su validazione. Chiudere senza estensione se spazio
oracle ≤1%, fisso vincente, guadagno ≤1%, violazioni aggiuntive, saturazione o
vantaggio non robusto ai costi, segnali ridotti e riarmo. Unica lettura finale
del test con modelli bloccati, anche per documentare un esito negativo.
Nessuna ritaratura o interpretazione come risultato fisico.
