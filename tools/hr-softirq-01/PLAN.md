# HR-SOFTIRQ-01 · Protocollo prima delle misure

Su TS-419P+ 88F6282, candidata 95fa192b, verificare se una scadenza di 2 ms
migliora le pause di consegna senza sottrarre CPU ai servizi. B è il solo
responsabile del banco. A valida immagine, ritorno ed evidenze. Questa
scheda non autorizza un carico. C prosegue la ricerca indipendente.

Il riferimento fisico è la p1 N256 809b8018, H3 ae6beb31, DTB SATA-01B
5864b79f, 100 Hz periodici, due worker, RAID1 LDMIA-U, CTR e MC-14.
L'archivio ASYM-01-PHY v2–v5 conserva le due COPY in finestre diverse e
tutte le otto dosi GE1, sei ammesse. Gli indici 8–13 senza dati suggeriscono
un ordine inverso e un ultimo ritorno a RX128. Non riaprire i vecchi turni.
La prima RX128 con errori è un caso diagnostico distinto. RX-PAGE, RX-SYNC,
TX shaping, anticipo e interventi sui crediti rimangono esclusi.

## Cosa potrebbe distinguere le cause?

1. GE0, sul medesimo endpoint e su dati in RAM, misurare COPY e controllare
   FULL con confronto integrale. Conservare tempi a 64 KiB e origine
   CLOCK_MONOTONIC, poll di custodia attivo. Confrontare 16 e 13 solo se
   la fase per byte resta plausibile. Conservare gli errori e i casi a zero.
   Fra i risultati validi tenere distinti avvio, regime e coda finale.
2. Una terna OFF/ON/OFF a dose uguale ridotta (64 MiB consigliati) misura
   il costo di osservazione. Il profilo 963 OBS comprende IRQ e cause,
   errori RX, scheduler, tick, poll e decisioni. Se si perdono eventi
   ridurre la finestra o separare i gruppi, senza sommare le esposizioni.
   Interrompere l'attribuzione quantitativa se il costo ON supera entrambe
   le OFF di oltre il 5% sul tempo o l'inviluppo di variabilità se maggiore.
   Confrontare le uscite effettive e virtuali con gli inizi delle pause,
   anche sotto 2 ms. Separare le uscite comuni imposte da need_resched,
   ultimo giro o nessun pendente. Se mancano cambi reali di decisione
   nelle pause, non attribuire le code al limite generico.
3. Per ogni passaggio contare superamenti a 2 ms al primo controllo,
   azioni NET_RX per ciclo e poll per azione. Localizzare gli sforamenti
   prima di considerare un limite interno. Distinguere IRQ da lavoro
   trovato durante il poll, ACK da completamenti TX, segmenti da descrittori.
   Cercare le mode di tutte le classi con bin da 8 µs e conteggi esatti,
   verificando la stabilità tra ordini, porte e rispetto ai dati del mittente.
   RX250/TX0 invariati. Una prova separata TX richiede costo attribuibile
   ai completamenti TX e ritorno nativo dimostrato.
4. Con sonde spente e a dose piena confrontare REF e HR sullo stesso ring,
   prima su GE0. Su GE1 isolata confrontare RX128 riaperto e RX256,
   con due ordini speculari e controllo della riallocazione. A pari domanda
   libera e a raffiche distinguere pause interne e attese imposte. Se HR è
   convincente verificare l'interazione anche a RX256 e il ritorno. Tenere
   GE0 di gestione. Mai riconfigurare una porta in esercizio. RX160 riserva.
   Rilevare contatori MIB differenziali prima e dopo anche alle transizioni.
5. Richiedere progressione TX, bidirezionale, NFSv3 N256 RAM (lettura,
   WRITE sostenuta, fsync e contenuto verificato), HTTP, CTR e concorrenza
   per la finalista. Controllare anche progresso MD e servizi estranei
   alla rete. Confermare la decisione in immagine ordinaria senza sonde.

## Come si decide?

Unità indipendente è il trasferimento completo. Non contare come repliche
i 4.095 intervalli. A 256 MiB confronto primario su somma di max(0, gap−2 ms)
per GiB e p99, con mediana, p95, massimo, p99,9 descrittivo e soglie ASYM.
Riferire separatamente CPU globale e processo per MiB, disponibilità e
frammentazione, ritrasmissioni per GiB e latenza concorrente.

- Fissare una fascia di rumore per carico e metrica dal divario tra i
  riferimenti intercalati, includendo due tick sul costo CPU e la risoluzione
  temporale. Ripetibilità minima in due contrasti di ordine opposto e segno
  concorde, beneficio mediano oltre la fascia. In caso ambiguo tenere REF.
- Per continuità cercare almeno 20% in meno di eccesso e 10% in meno di
  p99, oppure una riduzione ripetuta di scarti reali con controllo non
  nullo. Per capacità o CPU usare guadagno ripetuto oltre rumore e almeno
  2% di banda o 0,25 ms CPU/MiB. Soglie orientate alle code GE1 e al
  costo dei tick per dose. Valutare a parte richieste brevi e capacità
  concorrente. Nessun vantaggio dedotto da due zeri.
- Escludere regressioni ripetute oltre rumore di banda oltre 3%, CPU
  oltre 0,25 ms/MiB, eccesso oltre 10% o p99 concorrente oltre 10%.
  Dato troppo variabile o copertura mancante implica decisione sospesa.
  Richiedere per HR anche un meccanismo osservato, per RX memoria
  compatibile con circa 509 KiB su due porte, nessun fallimento di refill
  o di ripristino. Scegliere l'intervento più ristretto a risultati equivalenti.
- Veto su integrità, perdita di progresso, errore di servizio, mancato
  rientro, identità o protezioni incerte. Conservare separatamente dati
  diagnostici, integrità, ammissibilità, copertura e rientro. Mai usare
  come confronto una dose con errore MAC nuovo, mancato drenaggio o
  copertura insufficiente del modo richiesto. Non ripetere una prova
  interrotta senza spiegare il veto e verificare la correzione.
