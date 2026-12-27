# F6 · Diagnostica indipendente della cache NAPI

Revisione 91 R4 per H3 UP, Linux 6.12.119. Alternativa offline al kit 89, senza componenti da installare da questa directory. Il [dossier F6](../../../../../../wiki/docs/testing/eth06-f6.md#quanto-costa-osservare-la-cache-napi) distingue riscontri fisici storici e controlli funzionali. Solo il responsabile del banco può raccordare la variante scelta all'avvio autorizzato.

## Riproduzione

Dalla radice del simulatore, con TREE e BUILD Linux H3 originali, MAC89 sorgente T0.c generato col profilo 89, CC e QEMU come per [i ring](../README.md), WORK nuova cartella privata esistente. Lasciare intatti gli ingressi. I due oggetti di controllo devono riprodurre le impronte di 89.

```sh
cd tools/kirkwood-sim/qk01/eth06/f6_driver/cache91
python3 -B build91.py "$TREE" "$BUILD" "$MAC89" "$WORK/arm" > "$WORK/build.json"
python3 -B verify91.py "$WORK/arm" "$WORK/build.json" > "$WORK/fixture.json"
python3 -B -m unittest test_decode91
python3 -B clocks85.py "$ARCHIVE85" > "$WORK/clocks85.json"
```

L'ultimo comando richiede l'archivio privato di B con i manifesti originali. Confrontare i digest delle cinque coppie con l'estratto 91. La finestra 15 rimane esclusa. Il collegamento richiede il materiale privato 89, sostituisce solo i due oggetti sotto `arm/probe` e verifica esportazioni, importazioni e coppie di ritorno. Il codice del prototipo 90, la previsione e i selettori 89 restano immutati.

## Contratto per porta

`f6_cache91` è un attributo del netdev 0600, con verifica CAP_NET_ADMIN. Controllo serializzato con RTNL. Il valore iniziale 0 non acquisisce. Dallo stato spento il passaggio a un modo attivo azzera i dati e incrementa la generazione. Ripetere lo stesso valore conserva i contatori. Passare direttamente fra due modi attivi è rifiutato. Azzerare congela i dati. `f6_cache91_stats` (0400) restituisce un'intera pagina a sonda ferma. Prima della prima acquisizione restituisce ENODATA. Durante la misura restituisce EBUSY. Il cambio di `f6_mode` della stessa porta è escluso durante la cattura. L'operatore deve mantenere invariata anche l'altra porta. Le due scritture sono distinte.

| Modo | Attività aggiuntiva rispetto a 0 | Campionamento |
|---|---|---|
| 1 | Contatori di teste, dati e rami TX | Tutti i turni ammessi |
| 2 | Come 1 e durata del turno in tick | Primo e poi ogni 31 per direzione |
| 3 | Come 1 e costi specifici di allocazione bulk, free bulk e passaggio di pagina in tick | Primo e poi ogni 7 per evento |
| 4 | Come 1 e coppia immediata read_current_timer | Primo e poi ogni 7 turni, tick |
| 5 | Come 1 e coppia immediata sched_clock | Stesso passo, ns |
| 6 | Come 1 e coppia immediata ktime_get_ns | Stesso passo, ns |

La combinazione dei modi 2 e 3 in un'unica acquisizione è deliberatamente esclusa per evitare cronometri annidati. Il passo è deterministico, con possibile alias. I costi campionati includono interruzioni e lavoro strumentale entro i due bordi. Evitare la sottrazione automatica della coppia vuota. Nessuna disabilitazione IRQ per il cronometro. La differenza nativa usa aritmetica u32, valida solo per operazioni più brevi di un giro. Le coppie non attestano un clock esterno indipendente. Mantenere separati valori zero, chiamate fallite e campioni assenti.

## Riduzione

Conservare il testo originale del file sysfs in archivio riservato. Usare `python3 -B decode91.py PAGE IFINDEX PROFILE GENERATION MODE` con valori decimali fissati dal controllore, profilo 0–7. Primo campo cache91-v1 seguito da ifindex, profilo, generazione, modo, frequenza MAC, tick del delay timer per jiffy e HZ. Verificare anche sul boot corrente identità della sorgente Orion, rate e stabilità del contesto. Un riscontro discordante impedisce la conversione dei tick. I tempi non sono cicli CPU.

Le righe reclaim e refill conservano le [24 colonne della revisione 90](../cache90/README.md), ora su tutti i turni NAPI ammessi senza dipendere dai campioni T0. Invariante di stock su ogni direzione, somma delle occupazioni iniziali più teste ottenute e depositi uguale a somma delle occupazioni finali più prelievi e 32 per scarico. Il bilancio affianca i conteggi diretti. Un callback annidato può contribuire al medesimo turno. Nessun identificativo di pacchetto.

Per ciascuno di tx e rx seguono i campi di `EXTRA` in [decode91.py](decode91.py). Le pagine contano tentativi, fallimenti, cache priva di pagina, spazio insufficiente, cambio di indirizzo su successo, successi da pagina da 4 KiB e da riserva. Solo i due percorsi NAPI ordinari sono osservati. Stesso indirizzo dopo un passaggio può significare riciclo o nuova assegnazione. Nessuna deduzione sull'ultimo riferimento. L'indirizzo rimane locale alla funzione. Le decisioni TX comprendono chiamate NAPI, stock, SKB mancante ed errore cumulato a fine SKB (sovrapponibile agli altri esiti). Sono esclusi teardown e forza. Per depositi effettivi ed esclusioni interne usare puts, referenced, fclone e poison del core.

Sei righe ordinate per direzione contengono numero, somma, minimo, massimo, errori e zeri. Indici 0 e 1 per turni ordinari e turni con bulk, scarico o frontiera di pagina. Seguono allocazione bulk, rilascio bulk, cambio di frammento a frontiera e coppia di controllo. La misura del free bulk inizia dopo l'unpoison. Le righe w0 e w1 riportano get, put, richieste pagina e SKB TX trattati nei soli turni cronometrati con successo. La presenza di più eventi nello stesso turno impedisce l'attribuzione univoca. Un'operazione fallita può includere tempo realmente speso. I coefficienti dei soli successi richiedono carichi privi di fallimenti.

## Rientro

Acquisizioni sotto custodia esclusiva. Perdere la sessione deve comportare lo spegnimento dei soli modi posseduti, con verifica di boot, interfacce, generazioni e stato finale. La sonda non scade da sola. Conservare il protocollo 89 per transizioni sysfs, rollback e salute. Nessuno script qui effettua accessi al banco. Il replay esercita il C estratto su ring fittizi, incluso controllo dopo disarmo, modo T0, errori e uscita testuale. Sostituisce primitive kernel, tempo, pagine, lock, hardware e registrazione sysfs. Richiedere la verifica del custode reale prima del carico.

### Come si confrontano i quattro profili del turno 94?

Dal percorso qk01, eseguire `python3 -B -m unittest eth06.test_f6_cost92 eth06.test_f6_cost94`. Il [riduttore di blocco](../../f6_cost94.py) usa la [riduzione appaiata](../../f6_cost92.py) sulle due direzioni previste, GE0 TX e GE1 RX, 16 MiB per flusso a 2 MiB/s. I confronti cambiano una leva alla volta mantenendo fisso il profilo sull'altra porta. Il riarmo resta a zero. La sonda di validazione resta esclusa.

Dopo riscontro del registro privato, della copertura e del rientro, eseguire `python3 -B -m eth06.f6_cost94 BLOCCO.json`. L'ingresso completo si ricava dalle sole finestre ammesse della caratterizzazione. La [fixture](../../test_f6_cost94.py) mostra lo schema con dati sintetici. Per il silicio usare `phase=characterization`, identificativo di blocco e impronta di avvio, indici delle due porte, frequenza Orion verificata sullo stesso avvio oppure `null`. Conservare in ordine di acquisizione le 29 posizioni con profilo, modo, stato e pagine originali con SHA-256. Le due posizioni a sonda spenta hanno liste vuote. Per le altre, il decoder verifica la progressione della generazione su ciascuna porta.

I turni ordinari e quelli con eventi speciali restano distinti. Si confrontano solo esposizioni con lo stesso numero di turni e uguale lavoro positivo. Il modo 4 consente di calcolare una sensibilità alla distanza fra letture sullo stesso timer. Con una sola finestra per cella manca una stima della sua variabilità fra finestre. La pendenza per operazione e l'intercetta restano indeterminate. I modi 5 e 6 forniscono controlli separati. La riduzione completa rifiuta i blocchi incompleti. Il decoder singolo conserva i dati disponibili anche quando il confronto manca.

### Quali osservazioni restano utilizzabili dopo un'interruzione?

Se una generazione è stata consumata e la chiusura del trasferimento manca, conservare l'esclusione nel registro. Verificare la progressione su entrambe le porte prima di riprendere. Un disarmo riuscito da solo non attesta integrità e chiusura del trasferimento. Senza riscontro della generazione non completare il blocco per inferenza.

Il [replay parziale](../../f6_partial94.py) usa lo stesso ordine delle 29 posizioni. Le righe escluse hanno `status=excluded`, `pages=[]`, un motivo in `reason` e la conferma esplicita `generation_consumed`, vera solo per le sonde armate. Lanciare `python3 -B -m eth06.f6_partial94 BLOCCO.json` dopo la verifica delle ricevute. Il risultato conserva per ogni pagina ammessa i contatori e le letture nelle unità native, compresi zeri ed errori. Non produce coefficienti, conversioni da tick o stime delle finestre mancanti. Verificare il rifiuto del medesimo blocco da parte del riduttore completo con `python3 -B -m unittest eth06.test_f6_partial94`.
