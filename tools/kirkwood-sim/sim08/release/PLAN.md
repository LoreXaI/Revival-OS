# SIM-08 · Addendum sul lavoro per ripresa

Metodo 1.1 main 6e61704, base ad5be86. V1 resta immutabile.
Analisi retrospettiva di 18 tracce, ipotesi e soglie prospettiche
qui sotto riservate ai nuovi modelli e ai nuovi avvii. Due vincoli
prima di selezionare la variante. CGROUPS assente in R4 e 96,
blk-throttle sui membri può ritardare la liberazione di barriere già
alzate. Escludere la ricompilazione con blkcg dal confronto sul core.

- Confrontare scadenza sui completati, sui già emessi e credito con
  saturazione, prima di emettere la prossima finestra di 128 KiB.
  Un limite di due finestre copre nominalmente 4 blocchi da 64 KiB.
  La soglia di contesa di 0009 resta indipendente. La scadenza sul
  solo completato può costringere a una seconda attesa. La ruota
  dei timer a HZ 100 può erodere il rendimento con credito corto.
- Confrontare obiettivi da 1, 2, 5 e 8 tick. Scegliere per il guest
  il maggiore fino a 8 che nel modello a 96/32 mantiene velocità
  entro 5%, almeno 95% di riprese con lavoro e picco in 100 ms
  inferiore a 7 MiB, anche con due tick di ritardo alla ripresa.
  Escludere credito senza limite, lunghe attese non interrompibili,
  regolazione del check sulle scritture utente e cambi di recovery.
- Riferimento nel guest, controllo fine a 100 ms con le stesse
  sonde del candidato. Due confronti invertiti, fasi nominali 5,25 e
  5,75 s. Verificare anche senza scritture aggiuntive. Una ripresa
  conta come utile se emette prima della prossima sospensione
  per velocità o del drenaggio. Attesi meno di 200 arresti per
  check, almeno 95% utili. Richiedere velocità MD entro 5% da 32,
  banda GET almeno 95% del riferimento e massimo SMB entro +5%
  in entrambi gli ordini. Scartare come vantaggio universale se
  crescono le attese di scrittura o si perde lavoro concorrente.
  Registrare anche i risultati negativi. Misurare il servizio
  globale e il rientro, distinguendoli dal costo del solo loop.
- Sui due kernel con scritture sintetiche, misurare gli intervalli
  di barriera e la latenza all'ingresso del percorso RAID1.
  La presenza di richieste dello stesso bucket è condizione per il
  contrasto. Senza collisioni sospendere il giudizio. Nessuna
  simulazione di blkcg costituisce una prova della configurazione.
  Stop per output incompleto, mismatch, perdita di record, mancata
  chiusura o rientro. Conservare separatamente i tentativi.
