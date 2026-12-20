# ML-03 · registrazione prima dei replay

**Domanda primaria** — Quanto lavoro di rete si può evitare mantenendo la stessa domanda, gli stessi crediti massimi e la stessa protezione della latenza? Separare una modifica all'organizzazione del lavoro da una riduzione ipotetica del suo costo. K5 e ML-01/02 congelati. Nessun NAS. La generazione usa solo i parametri aggregati di s12 già pubblicati.

## Disegno bloccato

500 sequenze distinte in dieci famiglie. Per ogni famiglia 50 semi, 5 fasce di carico incrociate con fasi, jitter, costo per operazione e ritardo di propagazione. Venti prove per sequenza, per 10.000 replay. I due modelli di visibilità dei descrittori e le dieci alternative condividono la stessa sequenza. Non sono repliche indipendenti. Sviluppo su sei famiglie, validazione su due, altre due riservate. Pubblicare prima i limiti di sviluppo e validazione. Non scegliere politiche sulla riserva.

1. C2 64/64/64, RX/TX 250/0 µs.
2. Quattro strategie causali congelate in napi.py. Le rispettive decisioni sono gratuite nel modello, con conteggi per imputare il costo reale in seguito.
3. Quanto interno 32 invece di 16 a crediti invariati. Valutare invocazioni di reclaim, massima dimensione del blocco sotto lock, callback e latenza. Nessuna omissione di letture MAIN o ACK.
4. Aggregazione RX 100/0 o TX 250/50 µs, tenute costanti in ogni episodio. Nessuna riprogrammazione di registri sotto carico.
5. Due sensibilità di costo con la sola componente refill_attempt ridotta del 25 o 50%. Escluse da qualunque selettore, tengono fermo il numero dei buffer e il lavoro di pubblicazione DMA. Servono a valutare il rendimento di una eventuale riduzione delle allocazioni.

Sul modello storico il lotto diviene visibile al driver alla scadenza del timer. Sul modello alternativo l'arrivo occupa subito il ring, mentre soltanto la causa è differita. Si ammette una causa tardiva anche quando il descrittore è già stato recuperato. In entrambi i modelli si contano perdite, deficit, stalli e lavoro parziale. Nessuna delle due ipotesi è telemetria del silicio.

## Criteri

Esclusioni e perimetro di latenza di ML-02. Nessun guadagno imputato ai casi mancanti. Pubblicare le violazioni anche per il controllo. Fra tutti gli episodi con controllo valido, confrontare ciascun braccio con C2, frontiere Pareto e oracolo rispetto alla miglior regola globale ammissibile nello sviluppo. Ripetere per le sole strategie di credito. Riportare gli effetti sulle code a CPU non crescente e separare i miglioramenti senza peggioramento su altri assi. Nessun fit se in uno dei due modelli il vantaggio medio aggiuntivo dell'oracolo sul fisso non supera l'1% in sviluppo **e** validazione, o il fisso viola i vincoli fuori sviluppo. Il fit non usa identità di carico o ipotesi di visibilità come segnali.

100.000 prove solo con tale margine e una variabile causale osservabile per discriminare le azioni, oppure con una nuova ipotesi strutturale indipendente e un nuovo protocollo. Fermare se il primo lotto ha già localizzato un'incertezza fisica che inverte l'esito. Un milione subordinato a nuove famiglie o transizioni Pareto ancora non spiegate nel secondo lotto. Nessun riempimento con semi equivalenti. Prima di suggerire una modifica Linux servono controllo C, clock fisico con overhead, correttezza DMA, OOM, durata dei lock e nuova riserva.

## Diagnostica aggiuntiva prima dell'esecuzione

Misurare la durata simulata tra ingresso della fase tx_lock e fine del blocco tx_desc, comprendendo eventuali IRQ. È una stima del tratto del modello, non il tempo sotto spinlock nel driver. Tracciare il picco di descrittori trattati nel blocco. Le statistiche Pareto standard non comprendono il lock. Pubblicarlo come condizione di veto separata per ogni adozione.

Sul solo controllo valido conservare un bilancio di token a orologio fermo. Supporre una pagina per unità consegnata, capienza di riserva 32 e disponibilità dopo 0, 100, 1.000 o 5.000 µs dal termine della fase rx_frame. Applicare le richieste in blocco all'inizio di refill_attempt. Conservare errori già avvenuti, nessun credito per una restituzione successiva, nessuna retroazione sulla CPU. L'eliminazione teorica di allocazioni richiede sia la disponibilità in tempo sia il diritto di riuso della memoria. Le pagine non sono liberate artificialmente alla fine della finestra.
