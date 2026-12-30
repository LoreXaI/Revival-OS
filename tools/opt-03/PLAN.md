# OPT-03 · Lavoro periodico in 1.91

A coordina sviluppo, qualifiche offline, selezione e composizione. B ha
l'esclusiva del TS-419P+. Il piano si appoggia alla finestra DIAG v2 di
[HR-SOFTIRQ-01](../hr-softirq-01/PLAN.md). Stabile 1.90 e simulatore di C
rimangono indipendenti. Nessuna autorizzazione al banco deriva da questa scheda.

## Qual è il punto di partenza?

La root di riferimento è N256 809b8018, il firmware ordinario H3 e la
diagnostica ad72b9b9. Su DIAG, GE0 RX128/TX512 con HR disattivata,
il monitor A125 si è risvegliato dopo 31 tick in 12 intervalli su 14
nelle due COPY da 256 MiB osservate. È corrente in 7/10 e 9/73 pause
oltre 2 ms. La seconda mostra anche un gruppo di processi avviati dal
supervisore di recupero. Non estrapolare la loro incidenza a tutti i
trasferimenti. Separare le attività del controllo termico, che resta invariato.

Prima della controprova LCD in RAM a 500 ms la previsione è registrata
in HR-SOFTIRQ-01, a/lcd/FORECAST.md, SHA-256
`eb469a2e8bc5474e90e5827d284720149e99c1cd424d358637d056f9afac0460`.
Attesi 51 tick fra risvegli, migrazione di parte delle coppie di inizi
da 310 a 510 ms e possibile riduzione dell'eccesso. Usare un controllo a
300 ms dopo riavvio del monitor. Il periodo da 500 è solo diagnostico.

## Quali variazioni confrontare?

- LCD-EVENT usa lo stesso processo, l'esclusiva della seriale e le sorgenti
  in RAM. Confrontare anche il costo di parsing a parità di contenuto,
  rivalutando sempre la freschezza. Verificare su PTY e ARM i tasti,
  schermate, retroilluminazione, allarmi e conferme di arresto. Coprire
  sostituzioni atomiche, perdita delle notifiche, ritorno alla cadenza
  ordinaria, perdita del controllo e recupero dopo uscita anticipata.
- Per accessi remoti, osservatore web e rete distinguere la morte del
  processo dalla salute del listener, dalla validità delle identità e dalle
  scadenze di prova. Individuare il percorso di rete attivo. Un intervento
  sulla connettività di gestione richiede recupero autonomo locale provato.
- Per il supervisore contare anche il lavoro dei discendenti. Conservare
  obblighi di recupero, protezione, lock, durata delle attese e istantanee
  coerenti. Considerare aMule solo se il relativo supervisore è attivo.

## Come si sceglie?

Confrontare ogni finalista indipendentemente con lo stesso stato iniziale
e rientro verificato. Prima il caso singolo, quindi l'insieme dei promossi.
Nessuna variazione al disco dati per provocare un evento. Prima e dopo ogni
prestito attestare generazione e identità, profilo, protezioni e servizio.
Distinguere riavvio e stato luminoso, costo dei figli e scadenze naturali.
Se disponibile raccogliere due bordi a riposo e S7, senza aggiungere
interrogazioni nel trasferimento. Per servizio periodico esigere almeno
due periodi osservabili per confronto, altrimenti riportare solo l'episodio.
Tenere separati RSS, cambi di contesto, tick utente e kernel, permanenza
a calendario e sovrapposizioni IRQ. Non stimare consumi a riposo durante
una copia. Le notifiche perse e il mancato ripristino escludono la promozione.

Per LCD richiedere eliminazione del risveglio ordinario ogni 300 ms,
almeno un dimezzamento dei risvegli periodici in quiete e riduzione del
lavoro a parità di stato in più finestre, oppure un beneficio di continuità
secondo il piano HR. Contare anche risvegli spuri e lavoro indotto.
Per gli altri casi richiedere riduzione ripetuta del lavoro complessivo
oltre la variabilità dei riferimenti, o eliminazione dimostrata di attività
ridondante, conservando tutte le riconciliazioni necessarie. Non chiedere un
incremento minimo di banda per il risparmio a riposo. Verificare la
compatibilità del risultato con CPU e servizio sotto carico.

Per RX84 usare 64 KiB, quantili per dose, somma delle durate oltre 2, 5,
8 ms e relativo eccesso, ritrasmissioni e DSACK. I rapporti causali richiedono
sovrapposizione con attesa del ricevitore eseguibile e controprova, evitando
di attribuire ai singoli servizi l'intera durata di ogni pausa. Si applicano
i veti di affidabilità e regressione di HR. Escludere la diagnostica dalla
composizione ordinaria, conservando il ripristino verificato della base.
