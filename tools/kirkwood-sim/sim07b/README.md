# SIM-07B · Quale attesa si può anticipare?

Approfondimento di [SIM-07](../sim07/README.md) per il ramo di ricerca. Il controllo RAID isolato aiuta a prevedere la capacità del **guest**. La geometria delle consegne limita le pause SMB. La relazione temporale fra ritrasmissioni e pause sul Kirkwood resta specifica della singola acquisizione. Nessun parametro di produzione o di SCHED-01 cambia.

## Come verificare

Da `tools/kirkwood-sim` con Python 3.11 o successivo, nel checkout che contiene gli [estratti v2](../../../wiki/docs/testing/sim07.md). Il replay pubblico è offline.

```sh
python3 -B -m unittest discover
python3 -B runner.py validate examples/sample
python3 -B -m sim07b --verify
```

Per una seconda riduzione usare `python3 -B -m sim07b --out "$NUOVA_DIRECTORY"`. Le sette tabelle si rigenerano senza riavviare il guest. Le impronte individuali controllano gli ingressi. Il manifesto e l'inventario sul ramo collegano i risultati al codice. La verifica del contenuto dei supporti e dei flussi originali richiede i depositi privati. Archivi precedenti, riserva, profili e verdetti di SIM-07 restano separati. Per tornare alla valutazione precedente usare `python3 -B -m sim07 --verify --jobs 4`.

## Da dove provenivano i 29 punti di errore?

Il vecchio bilancio del servizio ipotizza un motore autonomo e lavoro MD a basso costo. In B04 il GET nel guest satura quasi da solo il core. [raid.py](raid.py) riesegue il modello originario e misura l'aumento dei tick globali sullo stesso avvio. Il valore per MiB usa il progresso logico grossolano di B04. Il rapporto 8 MiB usa la **media delle due velocità** a riposo. Per i delta cumulativi si sottrae la media dei rispettivi tempi o conteggi.

In [B05](guest/README.md) il primo intervallo senza GET né controllo misura la frazione di CPU occupata di fondo `b`. [forecast.py](forecast.py) calcola il tempo CPU netto del controllo isolato dividendo per la media dei MiB letti sui due membri. Si ottiene `c` in secondi/MiB. Con tetto nominale `v` in MiB/s si prevede una frazione residua di banda `max(0, 1 − c v / (1 − b))`. È un'approssimazione per lavoro limitato dalla CPU. Il modello e i criteri sono [congelati](freeze.json) prima della sessione. Le misure iniziali sono ingressi condizionanti. Il confronto lineare ai tetti inferiori è un riferimento aggiunto prima di B05, non una previsione originaria di SIM-07. Il trasferimento inverso B05 → B04 è retrospettivo.

Le colonne `audit` confrontano il tempo CPU in eccesso rispetto alla media dei due riposi della stessa fase per MiB medio letto. Queste colonne usano anche dati successivi al GET e non entrano nella previsione. I tick occupati comprendono tutto il sistema e il costo degli estremi. I settori sono cumulativi e non attribuiti a un solo chiamante. Il passaggio di cinque secondi include l'avvio di MD. Clock ospite, estremi PC e durata del GET sono distinti.

Confronto di sorgente con Linux 6.12.119 [md.c](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/md.c) e [raid1.c](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid1.c). L'albero del build con la stessa zImage di B05 conserva la [variante ARM del controllo MD](../../../buildroot/board/ts419/patches/linux/0009-md-check-depth-4.patch). La diramazione per il superamento di `speed_max` resta prima del controllo di attività ordinaria. La regolazione verifica il ritmo e può attendere 500 ms. Il tetto non assicura velocità costante su finestre brevi. Il progresso logico si aggiorna a scatti. Il confronto delle pagine su RAID1 comporta lavoro CPU anche con il GET su tmpfs. Non si può ripartire il tempo fra confronto, I/O virtuale, scheduler, cifratura e costo della strumentazione.

## Come si distinguono produzione e recupero?

[geometry.py](geometry.py) rilegge le dieci prove cifrate del guest 86. Conta le READ in volo tra submit e recv. Usa le consegne in ordine di offset e controlla la sequenza temporale. Include l'avvio nella prima pausa. Per ogni soglia di 8 MiB usa la prima consegna che la raggiunge, senza interpolare. A 960 e 1.920 KiB una consegna può oltrepassare la soglia. La mediana dei soli intervalli associati a una risposta piena può essere piccola per effetto dell'accodamento. Una singola attesa artificiale di 100 o 200 ms è sommata a turno a ciascun intervallo QD1, una volta per scenario, a parità di byte. Serve a misurare il margine per la soglia di 500 ms. Non stima l'incidenza delle perdite.

Le 24 esecuzioni sintetiche del calendario SIM-05 confrontano il lavoro aggregato di SIM-07 con lo stesso lavoro ripartito in tante frazioni uniformi quante le operazioni S1 stimate. Ogni frazione alterna CPU, trasporto DMA e CESA. La risposta parte dopo l'ultima frazione. Restano invariati volume, servizio CPU, lavoro autonomo e geometria di emissione per ciascuna coppia. Cambiano i punti in cui il worker cede il core, anche rispetto al quanto di 2 ms. Il numero di operazioni non misura IRQ o completamenti reali. Con RX libero si contano i blocchi completi GE1 nell'intervallo del GET e si registra l'ultima attesa anche se incompleta. Il confronto è sensibile al calendario. Evitare di attribuirlo a CESA sul silicio.

[chronology.py](chronology.py) riusa il decoder ETH-T0 per 512 scritture da 64 KiB della finestra 7. Sono tempi locali relativi al primo dato del flusso. Il marcatore di fine poll racchiude il corpo che chiama `napi_complete_done`. Si contano i poll dei 46 segmenti originali per blocco. La quota successiva al poll è la somma delle attese residue positive divisa per la somma delle attese coda → ACK. L'avanzamento finale è misurato a posteriori. Una sola copia osservata non permette di stimare periodicità delle ritrasmissioni. La lunghezza media dei vettori di fase circolare è compresa fra 0 e 1. Si osservano i periodi di 1, 10, 100 e 250 ms e due vicini di 10 ms. I 16 blocchi a ritmo imposto fanno già 250 ms. Il tick H3 è di 10 ms. Manca l'origine assoluta dei timer. Le suddivisioni sono esplorative, senza test di significatività. Per verificare anche la derivazione privata usare

```sh
python3 -B -m sim07b.chronology "$ARCHIVIO/eth-06/b/vendor85" |
  cmp - ../../wiki/docs/testing/evidence/sim07/v2/rx-clock.json
```

Vedi [episodi fisici e granularità dei contatori](EPISODES.md), [modello di retroazione e controlli](TCP.md) e [segnali storici](SIGNALS.md).

## Quanto anticipo si ottiene?

[ramp.py](ramp.py) applica dodici sequenze di 16 secondi, SMB 1 MiB QD1 continuo su GE0 e RX o NFS a offerte crescenti o a salti su GE1. Un'offerta produce blocchi da 64 KiB, serviti in ordine, uno in volo. Ogni secondo registra CPU occupata arrotondata al punto intero, completamenti, arretrato e massimo intervallo SMB inclusa l'attesa ancora aperta. Allo scoccare del secondo si misura prima del nuovo rilascio. Una consegna sul confine dopo la fotografia entra nel secondo successivo. La domanda cumulativa deve uguagliare consegne e arretrato.

Si cerca un nuovo deficit oltre il 10% nel secondo successivo. Si escludono gli intervalli già in deficit o con arretrato oltre il 10% della domanda corrente. Le regole usano soltanto campioni disponibili alla decisione. CPU almeno 80%, oppure almeno 70% con crescita di almeno tre punti, intervallo SMB almeno 110% del massimo dei primi tre secondi, oppure meno del 98% dei byte offerti consegnati. Il controllo resta silenzioso. In questa selezione segnalare solo deficit già in corso darebbe lo stesso risultato. L'offerta è nota al generatore. Un sistema che vede soltanto completamenti non può ricostruirla in generale. Gli intervalli sintetici e le finestre fisiche di 4 MiB misurano fenomeni diversi. Le regole sono controlli di sensibilità senza selezione su una riserva.
