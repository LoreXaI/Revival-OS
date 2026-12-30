# OPT-03 · Verifica del ciclo di recupero

La domanda del [piano](PLAN.md) riguarda il costo di un giro sano alla
scadenza nativa. Il caso ordinario della 1.91 N256 effettua il controllo e
poi attende 15 s. Quindici secondi non sono la durata del giro completo.
Due acquisizioni precedenti su DIAG v2, GE0 RX128, REF con osservazione
di S7/S8, mostrano entrambe 70 creazioni e circa 441 ms correnti nella
famiglia dopo aver tolto l'unione dei vettori e dei tick visibili. Usarle
per progettare, senza attribuire la stessa durata alla quiete. La seconda
è anche fuori fascia di perturbazione di RX84. Le operazioni dedotte
dalla forma dell’albero sono ipotesi da confrontare con la fixture.

## Quali variazioni distinguere?

1. Misurare il servizio nativo, con monitor LCD nativo, sul medesimo boot.
   Separare tempi a riposo e con ricevitore eseguibile. Legare il
   processo alla nascita, agli argomenti, all'interprete e alla reale
   titolarità del lock. S7 registra il creatore, non il nome del figlio.
2. Provare per primo il solo refresh di Discovery con dati invariati.
   Previsione su rete pronta e pubblicazioni invariate, almeno sei
   creazioni in meno nel ramo di 27. Ripetere tutte le verifiche di
   provenienza e congruenza della pubblicazione, identità dell'ascoltatore
   e vita dei demoni. Controllare anche variazione di indirizzo,
   cambi di stato HTTPS/SMB e ritiro.
3. Separare i rami recover. Verificare che ogni modifica eviti almeno
   una creazione nel suo ramo e non sposti il lavoro in un altro ramo.
   Previsione complessiva di sette creazioni evitate nei quattro percorsi
   sani. Mantenere lock e scadenze locali, policy, budget dei tentativi,
   verifica di processo, generazione, intenzioni e facoltà di recupero.
   Un errore di lettura non equivale a un servizio sano.
4. Conservare ciclo nativo, ramo in background della protezione,
   pubblicazione atomica e tutti gli interlock. Un solo fork della
   valutazione MD non giustifica da solo un passaggio sul banco.
   Nessun riuso di una decisione positiva attraverso un intervallo.
   Un evento di morte non segnala che un listener è diventato inutilizzabile.
   Le modifiche che richiedono un diverso protocollo di recupero restano
   escluse fino alla verifica di tutti i consumatori.

## Come si decide?

- Conservare almeno due giri integri per confronto con i rispettivi
  bordi di riposo e la stessa maschera. Se più cicli cadono nella
  stessa acquisizione, riconoscerli separatamente. Nessuna deduzione
  dalla coda di un giro incompleto. Come unità usare un ciclo ordinario,
  senza conteggiare l'avvio iniziale del worker. Riportare tutti i figli,
  le riattivazioni, il tempo corrente e il residuo in ns. Senza S8 il
  residuo include i tick. Non attribuire a una shell il tempo dei figli
  per poi sommarlo di nuovo.
- Valutare il numero di creazioni a parità di percorso e l'andamento
  del costo del ramo e della famiglia intera rispetto alla dispersione
  dei controlli. La rimozione deterministica di lavoro ridondante vale
  indipendentemente da una soglia di banda. Una regressione ripetuta
  oltre la dispersione dei controlli o lavoro spostato va spiegato
  prima di scegliere. Nelle misure sotto carico verificare la presenza
  del ciclo nel trasferimento. Un confronto privo del ciclo non ne
  misura l'effetto sulle pause.
- Prima della RAM, riprodurre le forme attese e i guasti a sorgenti e
  lock. Solo B sostituisce un processo, con recupero indipendente da SSH,
  prima della scadenza nativa e mai a controllo in corso. Non usare
  quiesce per simulare una pausa. Non variare maintenance, shutdown,
  protezione, persistenza o client. Qualsiasi intervento di protezione,
  perdita di eventi, rilancio inatteso, ambiguità di identità o difetto di
  rientro esclude il risultato. Separare la qualifica del ritorno e del
  trasporto dal giudizio sui tempi.
