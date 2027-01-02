# ALIGN-01 · Quale intervento regge al cambio di domanda?

**Conservare il NAS 1.91 H3 GROW512 di [48dbb568](https://github.com/LoreXaI/Revival-OS/tree/48dbb568ffedd322ef8634f4c25f8de92a6c4c49).** La scelta client con più riscontro è ottenere READ NFS effettive da 256 KiB. Per il kernel il confronto più informativo è W256 contro GROW512, subordinato alla verifica che il percorso cresca davvero. Il profilo di latenza del Feroceon resta fuori dalla capacità predittiva del modello. Nessun aggiornamento del firmware.

[Protocollo](PLAN.md) · [Dossier e risultati](../../../wiki/docs/testing/align-01.md) · [Trasporto e controlli negativi](NETWORK.md) · [SMB](SMB.md) · [Servizi concorrenti e MD](MIXED.md) · [PIPELINE-01](../pipeline01/README.md)

## Cosa si trasferisce fra le campagne

Il metodo di main 0be6f890 e il simulatore 2603869b precedono questa estensione. Il target è il Feroceon single core. VersatilePB ARM926 controlla i percorsi software. La griglia gira sul PC. Il calendario è condizionato all'emissione dei blocchi, con variabili separate per le risorse che si possono sovrapporre.

* [READ-01](../../../wiki/docs/testing/raid1-read-01.md), [02](../../../wiki/docs/testing/raid1-read-02.md), [03](../../../wiki/docs/testing/raid1-read-03.md), [03B/C](../../../wiki/docs/testing/raid1-read-03b.md) e [04B](../../../wiki/docs/testing/raid1-read-04.md) spiegano il ruolo di geometria, convenienza dei cambi di membro, perdita del marcatore e allocazioni speculative. Conserviamo il selettore nativo e la base MD128. Il modello a due flussi richiama la coppia di READ-04, quello a flusso singolo calibra la sorgente sulla lettura locale. Nessuna somma fra queste due capacità. Il vecchio 60,34 MiB/s dipende dalla consegna sincrona. La distanza di 384 KiB di quel calendario non misura una finestra TCP.
* [ETH-06](../../../wiki/docs/testing/eth06.md), [SIM-07](../../../wiki/docs/testing/sim07.md), [SIM-07B](../sim07b/geometry.py), [SIM-07C](../../../wiki/docs/testing/sim07c.md), [MEM](../../../wiki/docs/testing/mem04-tcp.md), [SIM-09](../sim09/ethernet.py), ASYM, HR, TCP-CREDIT e TX-RECLAIM danno controlli di geometria, direzione e plausibilità. L'originale trattenuto 30 ms e l'ACK tardivo 60 ms possono entrambi dare DSACK. I tentativi non sono un conteggio di perdite. Valgono le precedenti esclusioni di finestre e gli usi consentiti delle misure. La biforcazione CPU/TCP e le sensibilità MAC sono condizionali. Nessun prezzo di DMA, IRQ, CESA o verifica RX viene aggiunto al costo globale di una dose che già lo paga.
* [MEM-04C](../../../wiki/docs/testing/mem04c.md) e [SCHED-00](../sched00/README.md) distinguono tempi di attesa, uso del core, banda del bus e attività autonoma. OPT-03/04 e SMART cambiano il carico di fondo. Quiete, standby e autotest restano categorie distinte. La CPU a riposo di RC2 non viene sottratta alla dose o aggiunta al servizio caldo. GROW si ritira durante il check, la contesa MD è valutata a parte. Nessuna riduzione della copertura SMART, BBL o delle protezioni.
* NFS-READ-01/B, le consegne per MiB e i tempi caldi dei servizi entrano attraverso [replay](../pipeline01/replay.py) e [services](../pipeline01/services.py). Confronti retrospettivi su dati noti, senza riadattamento alle dosi lasciate fuori. Restano fisicamente non osservati profondità istantanea e residenza al singolo marcatore. Le due condizioni di cache parziale sono escluse dalla taratura del disco continuo.

## Contratto dei modelli

1. [engine.py](engine.py) e [grid.c](grid.c) usano celle da 64 KiB, tempi interi in ns e 264 MiB utili. Per ogni RPC il primo worker libero può incontrare un marcatore già inserito, anche se la pagina è ancora in volo. Attende i dati precedenti nella medesima RPC. La produzione termina con le pagine pronte. Il worker si libera all'accodamento, la posizione client alla fine della risposta, il credito di trasporto alla conferma. La consegna è ordinata. Il calendario non ricostruisce il riordino fra worker, extents, NCQ, le singole transizioni di cwnd o il consumo dopo la ricezione. Il p99 è il terzo intervallo più lento fra i 263 successivi al primo MiB. Il massimo successivo è separato dall'avvio.
2. La taratura impiega il tratto locale B da 97,978 MiB/s dopo il primo MiB, con setup assunto di 50 µs per operazione e servizio continuo equivalente a 98,948 MiB/s. La prima lettura paga 10 ms nel modello. Consegna per protocollo da BDI caldi, HTTP caldo e due profili TLS caldi. In [challenge.py](challenge.py) il secondo orologio sostituisce entrambi i tempi di servizio con intervalli misurati, interpolati entro ciascun MiB. Ruota la fase dei 263 intervalli di consegna senza cambiare l'ordine ciclico. Il primo intervallo è escluso dai due ingressi. Ripetere campioni non crea nuove osservazioni. Restano 4/14 bande successive e 2/14 p99 dentro l'inviluppo. Il modello medio è verificato prima della ricerca contro 192 controlli del calendario precedente e 15 dosi tenute separate. I riferimenti N256 RAM successivi al primo MiB, 110,21 e 112,18, delimitano la scala del servizio caldo. Non sono un ulteriore server in serie.
3. [search.py](search.py) usa larghezza e residuo al rinnovo in KiB. Dopo il tratto nativo, B o G512 vale 512/128, W256 256/128, E384 512/384. Il residuo è nella finestra ancora da consumare. Non è un credito da sommare a ogni RPC. Le etichette riportano politica, KiB/RPC, profondità e worker. La domanda è imposta e la crescita ideale. Un veto prima della prima crescita rende identici gli interventi che cambiano solo la finestra larga. In particolare il modello non certifica l'eleggibilità di una READ NFS da 256 KiB. N128 è il controllo senza crescita. La pressione interrompe nuove finestre larghe dal fronte di emissione al MiB 96. La prova concorrente usa il marcatore come confine e drena anche il lavoro in consegna. Nessuna stima di reclaim reale.
4. Si conta una sola volta l'intervallo logico fra prima cella non confermata e fine dell'ultima acquisizione al momento dell'emissione. Include dati solo richiesti. Sono esclusi storico residente, copie private, strutture TCP e XDR. `ios` conta concessioni prima di eventuali fusioni. `tail_KiB` misura il lavoro oltre la dose, su un file che continua. Non equivale alla coda a EOF. Il calendario valuta una volta la geometria e la riusa per il costo CPU. Le due passate contano come un trasferimento. Il costo è la scala globale calda più un supplemento ipotetico per MiB e per operazione. Si usa il massimo fra tempi di core e servizio, oppure uno stadio CPU seriale davanti al solo limite di linea e bus. Nessun guadagno ARM ricavato dal tempo di esecuzione x86.
5. Il fattoriale `broad` comprende tutte le 135 coppie da 128 a 1.024 KiB in passi di 64 con residuo da 64 alla larghezza, RPC da 64 a 512, profondità 1/2/3/4/6/8, worker da 1 a 4, quattro fasi, otto crediti e tre ritardi ACK. Le RPC oltre N256 sono controlli strutturali. La prima emissione larga ideale è a 16.768 KiB con scarti −128, −64, 0 e +64. La cadenza al marcatore può cambiare senza cambiare la dimensione delle RPC. L'insieme `env` esplicita velocità e setup disco, CPU, quota disponibile, bus e passaggi, ritardo client, conferme, pressione e discontinuità. I valori estratti hanno scopo di sensibilità, non frequenze empiriche. Nessun modello di ML necessario.
6. `grid.final.rows` massimizza banda mediana e p10. Minimizza p90 dei p99 per dose, peggior intervallo, CPU mediana, massima esposizione, operazioni mediane, massima coda e numero di controlli cambiati. E pesa due per la transizione iniziale e il rinnovo. Si conservano i pari. `pareto` confronta a cinque decimali, le righe pubblicate a quattro. `summary.nas_fixed_demand` ricalcola sui valori pubblicati a domanda bloccata. `knobs` confronta con G512.128.2.2, colonne minimo, p10, mediana, p90, massimo in MiB/s, frazioni sotto −0,01 e sopra +0,01. `local_delta` confronta con G512 a pari domanda e due worker, colonne minimo, p10, mediana, massimo, due frazioni, massime differenze di p99, CPU ed esposizione. `factorials` sottrae i due effetti individuali dal congiunto prima dei percentili. In [robust](robust.py) il rimpianto è la differenza dal massimo di banda per ambiente fra le sole scelte ammesse. Si pubblicano media e massimo per entrambe le metà e per l'intero insieme. `additional_user_max_ms` è una controprova indipendente per sola geometria del readahead, comune a più etichette RPC. Nessuna conversione di quel ritardo in probabilità.
7. Le varianti della concorrenza si confrontano separatamente per servizio. [paired](paired.py) e [offsets](offsets.py) riusano lo stesso modello con due lettori e variano l'istante di apertura. Non sommare la banda di due misure con finestre diverse. I client [Linux CIFS e generico](clients.py) sono limiti ipotetici su 640 combinazioni. Del [client Linux](https://github.com/gregkh/linux/blob/v6.12.119/fs/smb/client/smb2ops.c#L246-L300) si recupera solo la riserva di otto crediti quando possibile. Unità uniforme arrotondata per difetto a potenza di due, profondità limitata dai crediti, produttore protetto seriale. Con 16 crediti e richiesta massima 8 MiB si hanno 528 READ da 512 KiB contro 264 da 1 MiB nel controllo senza riserva. Nessuna identificazione di geometrie Windows, macOS o di un mount reale.

## Riproduzione

Dalla radice del worktree sperimentale, con storia Git comprensiva di 48dbb568 e sorgenti dell'albero, usare Python 3 con NumPy (prova con 2.3.5), GCC con OpenMP e shell POSIX. Il replay compila solo il calendario in una directory temporanea. Usa fino a sei thread per la ricerca e confronta i dodici JSON pubblici byte per byte.

~~~sh
cd tools/kirkwood-sim
nice -n 19 sh align01/replay.sh
nice -n 19 python3 -B -m unittest discover
python3 -B runner.py validate examples/sample
python3 -B -m pipeline01.concurrency | cmp - ../../wiki/docs/testing/evidence/pipeline-01/v1/concurrency.json
~~~

Per il laboratorio privato vedere i [prerequisiti ARM926](../pipeline01/arm/README.md). `R` indica la radice della macchina di laboratorio, `D` una cartella temporanea esterna a Git. Usare output nuovi. Il percorso report rilegge solo i dati esistenti. I boot generano tempi, scheduling e impronte console propri. Confrontare contenuti, marcatori e invarianti, senza richiedere identità degli istanti.

~~~sh
nice -n 19 sh align01/lab.sh "$R" "$R/out/lab-results/align-01" report
nice -n 19 sh align01/lab.sh "$R" "$D/objects" objects
nice -n 19 sh align01/lab.sh "$R" "$D/guest" boot
~~~

Le patch autonome sono il campo `patch` di `object.json` (W256), `object-early.json` (controesempio E384), `object-fixed.json` (E384 riallineata). Per estrarre il confronto minimo, da tools/kirkwood-sim

~~~sh
python3 -c 'import json,sys; print(json.load(sys.stdin)["patch"],end="")' < ../../wiki/docs/testing/evidence/align-01/v1/object.json > "$D/W256.patch"
~~~

Base Linux 6.12.119 con GROW512 già applicata. Solo oggetti separati, nessuna immagine da installare. La strumentazione del guest resta separata dalla patch. Il rientro è l'uscita dal guest e il riuso della build H3 originale. Per riprodurre lo stato precedente del simulatore usare 2603869b. I file privati restano nel deposito align-01. Il trasferimento dei risultati a main compete ad A al consolidamento.

## P99 e ordine delle scelte

[tails.py](tails.py) è una riduzione retrospettiva separata, applicata dopo il congelamento dei confronti. Legge soltanto validation.json, challenge.json e i quattro archivi originali tramite Git. Da tools/kirkwood-sim

~~~sh
python3 -B -m align01.tails ../../wiki/docs/testing/evidence/align-01/v1
~~~

Gli intervalli sono differenze fra traguardi da 1 MiB. Il p99 è al rango superiore di 0,99 × 263, cioè 261 in ordine crescente, con primo MiB a parte. Controllo alternativo lineare all'indice 259,38 in base zero. Il campo after16 considera i 248 intervalli dal 17º al 264º, without_over350 omette solo gli intervalli oltre 350 ms e ricalcola il rango. Sono controlli descrittivi. Si decide sulla dose originale. I 5 massimi riportano MiB finale e durata.

Segno dell'errore uguale a modello meno dato, percentuale sul dato. Per la banda delle quattro fasi si pubblicano entrambi gli estremi del residuo e la distanza minima, ottimistica. La stessa regola vale per l'inviluppo a orologi ruotati. Non si presume nota la fase del singolo trasferimento. Per ordinare A e B serve che il minimo di B superi il massimo di A o viceversa. Tutte le coppie della stessa classe di input sono indistinguibili. I confronti primari di NFS-READ-01 usano esattamente i riferimenti di chiusura del dossier. Le 12 combinazioni fra classi riutilizzano le stesse sette dosi. Non sono repliche indipendenti. Nessuna regressione sui residui e nessuna nuova simulazione.
