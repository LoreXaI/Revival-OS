# OPT-04 · Ammissione a una prova in RAM

Solo proposta per A e B. Prima completare la Panoramica 120 s su H3
inalterata. Niente nuova finestra se il banco passa a DIAG. B resta
unico esecutore, previa approvazione e verifica indipendente.

## Cosa portare

Deposito privato `out/lab-results/opt-04/c/r3`. Verificare p1, riferimento,
variante, sorgente e custode usando i due `*-ram/pins.json` e la distinta
della wiki. Rileggere la composizione reale. Rigettare p1 diversa da
`bfbc1f3f`, altro boot, root scrivibile, namespace differenti, mount
concorrenti e ogni divergenza dai pin. Verificare l'assenza di BBL,
layout, aggiornamenti, operazioni di manutenzione e altri interventi
**in corso**. BBL-02 rimane attiva. Il sottocomando BBL può essere chiamato
prima dei lock di campionamento. Servono perciò esclusione operativa
anche di questi chiamanti e controllo finale dei processi.

1. REF ordinario `bf751109`. Campione naturale A/A a parità di stato.
2. Solo policy `ac7760bb`, custode `eb26b31f`. Richiedere le configurazioni
   ordinarie presenti e verificare che la riduzione delle nascite sia osservabile.
3. Solo dopo esito positivo e review separata, policy più energia
   `b3cc6ff2`, custode `9df63ccd`. Prima verificare su entrambi i membri
   fissi interni ro=0, identità, diskseq, WWID, stato running, nessun errore
   o recupero, runtime_status active e power/control on stabili, senza
   cambiare alcun attributo. La sospensione del dispositivo host è un
   veto alla sonda. Il primo confronto sui dischi già attivi deve
   riconoscere entrambi correttamente prima di attendere standby naturale.

La variante energia ha un solo invio SAT16 per controllo, su un figlio
con lock dedicato. Non rimuovere passive.lock durante l'esperimento.
Con figlio bloccato, anomalia di PM, tempo scaduto, classificazione
incerta, comando aggiuntivo, nuovo risveglio, salto del campione o perdita
di continuità, interrompere e verificare il rientro. Non forzare un altro
controllo per confermare il precedente. Il limite di 4+1 s protegge il
padre, non cancella una richiesta già accettata dal kernel.

## Contratto del controllore

Sola directory nuova su /run eseguibile, root 0700, senza altri scrittori.
B vi deposita come /run/opt-04/health il solo ELF della variante (root 0755)
e il custode corrispondente root 0700. Nessuna libreria aggiuntiva. Non
copiare le fixture, non cambiare p1, non riavviare servizi né il PIC.
B verifica i digest prima della prova e conserva il controllo indipendente.
Il custode non valida il firmware globale né sostituisce le ammissioni di B.

- Avviare il custode con limite esplicito da 1 a 300 s, padre stabile e
  pipe esclusiva mantenuta da B. Usare un canale distinto per le risposte.
  Attendere READY prima di inviare il singolo byte A. Iniziare il confronto
  solo dopo ARMED e verifica del singolo mount RO, nodev, nosuid sul file
  /usr/sbin/revival-storage-health-c e dell'impronta attesa.
- Inviare il solo byte Q e tenere la pipe aperta fino a RESTORED e uscita
  0. Un HUP contemporaneo è un rientro anomalo. Niente shell con echo
  che aggiunga LF. Il TTL decorre dall'avvio. Il custode tenta il ritiro
  anche per EOF, perdita del padre, morte del monitor o del figlio.
- Il ritiro attende fino a 35 s per l'eseguibile occupato e i lock. Il
  monitor può riprovare. Nessun umount forzato. Esito anomalo, doppia
  perdita o RECOVERY-REQUIRED impongono STOP, senza nuovi tentativi
  automatici. B riconcilia mount ID, inode e impronta prima di ritirare
  esclusivamente il proprio mount. Mai agire su un mount non identificato.
  Conservare file, log e identità finché il rientro non è attestato.
- A ogni ritorno verificare assenza di overlay, processi residui e worker
  pendenti, impronta REF, supervisore C, rinnovo delle pubblicazioni,
  stato termico, SMART, RAID, BBL, standby e servizi. Solo allora B può
  ritirare i file propri. Nessuna modifica persistente o transizione firmware.

## Misure e arresto anticipato

Due ordini opposti con riferimento tra i bracci. Finestre di 120 s,
stesso stato della dashboard e dei dischi, niente richieste aggiuntive per
provocare i campioni. Se il profilo diverge o manca una coppia comparabile,
registrare il limite. Confrontare CPU globale, processi, IRQ, I/O e
contatori cumulativi di Health fra pubblicazioni naturali. Normalizzare
power_probe_ticks sul numero di sonde effettive e separare smart_acquisition_ticks
da cache_and_policy_ticks. Controllare scadenze, età dei campioni, accessi
Smart, ventilazione, allarmi e continuità dei servizi. Una differenza deve
superare sia due tick sia la dispersione A/A nei due ordini senza veti.
Solo per le varianti ammesse confrontare le pause sotto lo stesso carico
autorizzato, p99 e massimo. Nessuna iniezione di guasti o arresto sul NAS.
Guasti, shutdown e terminazione forzata appartengono al laboratorio.
