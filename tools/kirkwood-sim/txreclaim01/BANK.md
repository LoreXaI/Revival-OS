# TX-RECLAIM-01 · scheda per A e B

Solo pianificazione. B ha l'esclusiva sul banco. Nessun comando di rete nel kit.
Conservare il guardiano, i veti, la via di gestione indipendente e il piano di
rientro della finestra autorizzata. Se la cattura HR basta, riusarla per REF.
Non tenere DIAG in servizio per provare le patch.

## Quale codice si può confrontare?

* H3 o DIAG attuali, REF e T1 tramite ethtool solo se supportato, valori riletti.
  Prima acquisire in locale dal banco la configurazione originale completa
  con `ethtool -c "$DEV"`, `ethtool -g "$DEV"`, `ethtool -k "$DEV"`,
  registro delle due porte, clock, IRQ, qdisc e identificatore di boot.
  Con la base confermata RX250/TX0, il solo delta proposto è
  `ethtool -C "$DEV" tx-usecs 64`. Prima verificare che la versione utenti
  conservi gli altri campi. Rileggere ogni volta. Tornare immediatamente
  al valore TX salvato (qui `ethtool -C "$DEV" tx-usecs 0`), verificare anche
  RX, link, offload, ring e traffico di servizio, anche dopo errore. Omettere
  il braccio se non disponibile, se cambia RX o se mancano le garanzie di ritorno.
* Per le patch serve un diverso kernel. Il driver è incorporato. A applica
  un solo delta per volta dopo H3/96 con `patch -p1 --fuzz=0 < guard.patch`
  alla radice del sorgente Linux preparato. Verificare hash e `patch -R` su
  copia isolata. Ricompilare tramite la procedura candidata di A, conservare
  configurazione, DTB, moduli, root, offload, clock e identità del riferimento.
  La patch ha come ingresso H3 pulita, il driver DIAG strumentato richiede
  il riporto e un nuovo controllo di equivalenza a sonde spente.
  Nessuna commutazione a caldo del codice. Il rollback richiede il ripristino
  della composizione H3 salvata e la conferma di avvio e servizi da B.

## Quali acquisizioni discriminano?

1. Condizioni di ammissione e identità identiche in ciascuna coppia. Prima e dopo
   ogni dose conservare le sorgenti già lette dal kit HR per intero nel deposito
   privato, anonimizzate, con clock, intervallo, intestazioni, unità e perdite.
   Separare conteggi della porta, del socket e dello stack. Distinguere il
   momento dell'ultimo byte da quello di DRAINED. Senza bordo valido, dose
   descrittiva. Nessuna deduzione da differenze fra finestre non coincidenti.
2. Diagnostica breve separata. Riutilizzare S1 e il campionamento S9 già
   disponibili dove ammessi, con il relativo controllo OFF. Cause IRQ e raccolta
   nel poll distinte, ordine delle notifiche, TX_END, completamenti, RX,
   riattivazioni, repoll, errori, stop/wake e residuo. Se manca OWN in ingresso
   lasciare la quota recuperabile ignota. Servono TX singolo e bidirezionale
   per controllare che le occasioni RX sopravvivano. Una traccia per campioni
   non identifica tutti gli intervalli fra poll. Nessuna sonda MMIO aggiuntiva.
3. Per costo e servizio, osservatori invasivi spenti. Prima controllo corto
   di coda vuota e pacchetto isolato, pause superiori a due tick, piccole
   raffiche, TSO, drenaggio e ripresa. Quindi RX SPLICE e COPY, TX dati e
   bidirezionale con lo stesso volume utile e verifica contenuti separata.
   Per una finalista ripetere in due ordini, includere GE1 solo a link sano
   e verificare una lettura N256 e HTTP con secondo flusso leggero. Nessun
   cambio del mittente. Se mancano dati comparabili fermarsi alla discriminante.
4. Per ogni lato, byte utili, durata, tempo CPU globale/MiB nello stesso
   intervallo, softirq e progresso applicativo, p99 e massimo delle pause,
   IRQ/MiB, TCP_INFO, TcpExt (DSACK, LossProbes, LossProbeRecovery, FastRetrans,
   SpuriousRtxHostQueues), errori MAC, byte verificati, code drenate. La
   ripresa TSQ richiede una traccia dedicata per socket se diventa decisiva.
   Non attribuire un TLP al NAS dal solo incremento dei contatori del peer.
5. Fermare per mancato drenaggio, storm o nuova riasserzione, riarmo perso,
   watchdog, perdita di link, errore d'integrità, arresto della coda senza
   ripresa, errore MAC o veto del banco. Non allentare soglie. Tornare a REF
   e controllare il servizio prima di altro carico. Sul banco di sviluppo
   isolato di A coprire anche down/up, riallocazione ring, MTU, timeout e stop
   in corsa prima di qualsiasi proposta di integrazione. Non provocare guasti
   sulla porta di gestione. Decisione secondo PLAN.md, separando la regressione
   da una misura illeggibile.
