# SCHED-00 · discriminante fisica prima dei risultati misti

Candidata 4734d02, Linux 6.12.119, LDMIA-U, CTR. Piano descrittivo di C.
Nessuna variazione al banco. B decide ammissione e rientro.

Controlli precedenti con GET cifrato di 49 MiB, RAM, READ da 8 MiB,
QD1. CTR da solo offre 12,437 e 13,273 MiB/s, massimi 768 e 653 ms,
166 e 164 tick worker (10 ms). Il primo ha 452 ritrasmissioni lato NAS,
il secondo zero. Il contatore globale include i bordi esterni al GET.
U-02 isolata dà 76,580 MiB/s, 12,852 ms CPU/MiB. Sono boot distinti.

## Cosa deve distinguere il primo misto?

Dopo progresso del check sano nativo, stesso GET, poi ritorno al solo
check. Niente limite aggiunto. Previsione strutturale per un GET su tmpfs
senza altra attività sul volume: nessun drenaggio 0009 attribuibile ai
dati del file. Il limite di 200000 KiB/s supera la capacità misurata.
Dai soli contatori non si osserva il numero reale di drenaggi.

Ipotesi di costo costante, da tentare di smentire. A 32 MiB/s il check
impegnerebbe 41,13 punti CPU, lasciandone 58,87. A piena banda CTR il
solo worker richiederebbe 42,13–44,42 punti. Margine nominale 14–17
punti per tutto il resto. A 48 MiB/s il worker non entra più al ritmo
isolato. A 64 MiB/s il tetto ottimistico è circa 5,3 MiB/s. Verificare
solo su intervalli allineati. Una somma CPU stimata sopra 100% oltre
l'incertezza dei bordi respinge il trasferimento dei costi, senza
invalidare il trasferimento del file.

Per decidere se proseguire con il nativo, soglia esplorativa di servizio
80% del più lento dei due CTR (9,95 MiB/s), massimo entro 1,25 volte il
peggiore (960 ms), progresso MD almeno 32 MiB/s durante il GET. Il 20%
di tolleranza lascia margine rispetto allo scarto del 6,7% fra i due
controlli. Il fattore 1,25 è il reciproco. Non è uno SLA. Per il recupero
verificare se il ritmo dopo il GET rientra entro il 10% di quello prima
a pari carico osservativo. Riferire anche i valori senza classificazione.

Un solo esito sfavorevole richiede diagnosi (ritrasmissioni, differenze
di fase, lavoro amministrativo), non giustifica una patch. Con bordi
mancanti o troppo larghi lasciare indeterminato il singolo indicatore.
Nessun riuso di una finestra esclusa come misura primaria.
