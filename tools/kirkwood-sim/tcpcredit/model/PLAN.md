# TCP-CREDIT-01 · Preselezione a domanda accoppiata

Le prove G5 hanno localizzato le copie osservate, senza stimarne la frequenza.
Le dosi fisiche GE0 danno scala al costo aggregato. Restano da verificare la
distinzione fra apertura e regime, la riduzione del lavoro (incluso quello
rinviato al mittente), la durata del fondo e la risposta all'arresto del lettore.

Ipotesi fissate prima del confronto. Serializzazione nel verso NAS RX come
SIM-07C, richiesta finita immediatamente disponibile, letture a traguardi da
64 KiB, domanda sensibile di 144 job identici sulla CPU da 25 µs ciascuno
(MEM-04), con la stessa fase esterna in ciascuna coppia. Carico applicativo,
inizio e fine della pressione restano indipendenti dall'azione. Non sommare
la CPU a riposo al costo per MiB. Separare FULL. Controllo dell'impulso
rispetto al deficit, più connessioni, cambio del profilo mentre il ricevitore
tace, ritorno esplicito, costo del riempimento, perdita sintetica.
Riserva intera su percorso con ACK tardivi e due flussi sotto pressione,
fuori dalla selezione. Nessuna divisione di finestre adiacenti.

Conservare REF quando il vantaggio è entro la sensibilità di fase o quando
varia di segno. Per proseguire servono integrità del conteggio dei byte,
drenaggio completo, p99 sensibile migliore di almeno il massimo fra due slot
e lo scarto fra i due REF sfasati, massimo non peggiore oltre lo stesso
margine, completamento e cadenza p99 del fondo non peggiori oltre il proprio
scarto o due slot, in entrambi gli ordini. Proteggere COPY e FULL singole.
Le fasi REF misurano sensibilità di discretizzazione, senza inferenza statistica.
Il confronto fra perturbazioni ipotetiche non costituisce un campione di
addestramento fisico. Nessuna distillazione se la decisione dipende da costi
o ritardi non identificati. Calibrare solo gli ordini di grandezza già
osservati. Vietato dedurre probabilità di perdita, DSACK o RTO.

## Addendum TX e apprendimento

Sulle stesse famiglie e fasi confrontare le tre direzioni con REF,
una scelta solo in apertura, una alla prima richiesta a connessione
calda e un limite pubblicato al cambio di contesa. Per ogni direzione
e timer addestrare un albero di profondità uno (decisione a regime)
e una costante. Nessuna azione a regime se manca il segnale di contesa.
Ingressi al tempo 20 ms prima della decisione, per richiesta o socket
attivo nel modello. Nessuna scansione globale di tabelle. Conservare
le sei famiglie di riserva del primo piano inclusa la combinazione di
topologia e pressione. Nessun addestramento sui riferimenti fisici.
Applicare la stessa tutela del servizio RX in ciascun verso. Ottimizzare
il numero di casi utili, poi la semplicità. Una regressione su durata,
p99 o massimo oltre la sensibilità di fase pesa più di tutti i guadagni.
Senza vantaggio fuori campione conservare REF. Azioni sperimentali.
