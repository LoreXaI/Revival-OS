# SATA-02 · come leggere i sette avvii di QK-01

Le due repliche con il solo callback di emissione e le due con tutti i callback consegnano un avviso per membro e completano il distacco del callback di emissione. Nel controllo con il primo identificativo obsoleto rimane un avviso per il secondo membro e il callback resta attivo. I controlli senza callback rimangono a zero. Il banco usa Linux 6.12.119 su ARM926 UP virtuale con dischi SCSI sintetici e RAID1. La prova non esercita i dischi fisici, H3, il bus SATA o la politica termica.

## Letture e verifica

In ogni avvio il programma richiede 304 letture sincrone da 4 KiB con O_DIRECT, per 1.245.184 byte complessivi, e una INQUIRY a parte. Apre dischi e RAID in sola lettura. Il banco crea e monta file system temporanei, assembla il RAID e scrive i risultati. Si verifica la lunghezza restituita da ogni lettura e l'esito del comando SCSI, senza controllo del contenuto dei dati letti.

I primi due caratteri numerici indicano modo e simulazione di identità obsoleta. La lettera distingue le repliche. Il controllo esige l'insieme dei sette casi, le impronte del modulo e del lettore, la configurazione dei membri e le istruzioni di avvio, i segnali di avvio e chiusura del guest e la struttura esatta dei risultati. Le impronte distinguono i file ricevuti. L'uscita del modulo non espone direttamente i valori degli argomenti caricati. L'associazione si basa sul materiale preparato per ciascun avvio e sugli esiti coerenti della prova.

| Caso | Somma tempi letture, ms | CPU processo, ms | Emissioni osservate | Latenza 1 / 2, µs | Distacco osservato |
|---|---:|---:|---:|---:|---|
| io00a | 27,277 | 26,638579 | 0 | – | disabilitato |
| io00b | 27,144 | 26,601080 | 0 | – | disabilitato |
| io10a | 27,634 | 26,780748 | 281 | 1332 / 72 | sì |
| io10b | 27,355 | 26,750039 | 280 | 72 / 73 | sì |
| io20a | 27,673 | 26,893708 | 280 | 543 / 51 | sì |
| io20b | 27,622 | 26,899246 | 280 | 1133 / 72 | sì |
| io21a | 27,566 | 26,917626 | 311 | – / 625 | no |

I conteggi sono cumulativi all'ultimo campione, prima della chiusura del guest. La latenza parte dalla lettura del clock nell'emissione già riconosciuta e termina nella funzione di lavoro differito. Comprende gli effetti della pianificazione. Le cifre riportano il dato registrato, senza garantire pari accuratezza.

* I cinque avvii con callback osservano già sei emissioni estranee prima delle letture. Nella fase di 256 letture sul terzo disco dati, io10a ne registra 257, le altre prove 256. I contatori sono globali. L'origine dell'evento aggiuntivo non è determinabile.
* Il comando INQUIRY aggiunge un'emissione ignorata e nessun avviso. Il filtro controlla tipo di operazione, dispositivo e identità. Il contatore di scarto riunisce più motivi e non decodifica l'opcode. In modo 2 la INQUIRY comporta un completamento e nessun bio osservato.
* Nelle quattro repliche valide con callback, il primo membro aggiunge 16 emissioni e un avviso. Il secondo aggiunge una sola emissione e un altro avviso. Il distacco è visibile al campione successivo. Nel modo 2 continuano i callback dei bio e dei completamenti. Durante il RAID si aggiungono 32 bio, di cui 16 MD, e 16 completamenti. Dopo il distacco le emissioni restano ferme. Non si può sommare il traffico logico e quello dei membri come lavoro indipendente.
* In io21a lo scarto cumulativo passa da 1 a 17 sul primo membro e a 33 sul RAID. Il disallineamento è artificiale. Mancano estrazione reale del disco e nuova generazione. Tutti i casi di modo 2 chiudono con 326 bio, 311 completamenti, zero errori di completamento. Nessun callback di completamento è installato negli altri modi.

## Costo e limiti

I tempi sommano soltanto le quattro sezioni pread di qk_io.c, righe 55–59. Aperture, INQUIRY, chiusura, letture della sonda e attesa esplicita di flush_work sono esterne. CLOCK_PROCESS_CPUTIME_ID riguarda il lettore. Non misura la CPU totale, il lavoro del worker o il costo isolato del callback. Una parte del lavoro differito può proseguire durante le letture o dopo. La configurazione 0 carica lo stesso modulo e legge gli stessi punti di controllo.

La distanza tra i due tempi totali della stessa modalità vale 133, 279 e 51 µs rispettivamente per 0, 1 e 2. Per la CPU del lettore le distanze sono 37,499, 30,709 e 5,538 µs. Considerando tutti i quattro incroci tra le repliche, in µs si osservano i seguenti intervalli.

| Confronto | Trascorso | CPU lettore |
|---|---:|---:|
| 1 meno 0 | +78…+490 | +111,460…+179,668 |
| 2 meno 0 | +345…+529 | +255,129…+298,166 |
| 2 meno 1 | −12…+318 | +112,960…+149,207 |

Questi intervalli descrivono il campione. Due avvii per modalità e traffico estraneo non consentono una stima causale per evento o una soglia di convenienza. La prova con identità obsoleta ha una durata di osservazione diversa ed è esclusa dai confronti.

## Review statica

* qk_first.c, righe 25–48 e 84–99, usa un passaggio atomico per membro e un lavoro condiviso. Due notifiche possono essere raccolte nello stesso giro. Lo stato 1 di detached è scritto dopo la rimozione dell'osservatore di emissione e la sincronizzazione. La rimozione richiede entrambi gli avvisi. Se un membro non emette richieste idonee il filtro resta attivo fino allo spegnimento, anche in presenza di traffico estraneo. Manca una scadenza per armare nuovamente o annullare una richiesta.
* Le registrazioni dei bio e completamenti in modo 2 precedono ready. La funzione show, righe 102–111, drena il lavoro già accodato e legge contatori separati. Nuove richieste possono intervenire durante il campionamento. Non esiste un'istantanea globale. Prima dell'uso su periodi lunghi servirebbero anche controllo di overflow e validazione della copertura.
* Il modulo verifica un solo processore possibile. Conserva timestamp a 64 bit separati dallo stato atomico e non offre un protocollo di pubblicazione per CPU concorrenti. Il presupposto è il guest UP di questa prova. Il percorso di errore in inizializzazione ritira le iscrizioni già riuscite e sincronizza. La prova non forza errori di registrazione o disarmo.
* qk_block.py raccoglie le identità dal vero sysfs del guest prima della sostituzione con la vista sintetica. Nessun evento osservato prova il risveglio fisico di un disco, la disponibilità di SMART o l'esecuzione di una misura termica. L'eventuale consumatore deve riconfermare stato e identità.

## Riproduzione

Richiede Python 3 e i due sorgenti Python per le verifiche di regressione. Solo l'estrazione richiede l'archivio privato di ciascuna cella con events, console e directory input-io corrispondente, file0…file3 e pins.json. La replica pubblica parte da qk-inputs.json e verifica digest degli eventi, struttura e vincoli. Le console restano private, con le sole impronte nell'estratto.

```sh
python3 -B qk_results.py --extract "$ARCHIVIO" | cmp qk-inputs.json -
python3 -B qk_results.py --replay qk-inputs.json | cmp qk-results.json -
python3 -B -m unittest -v test_qk_results
```
