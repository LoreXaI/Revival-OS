# DIAG v3 finale · riduzione fuori banco

Esperimento 1.91 del 1 gennaio 2027, TS-419P+, Linux 6.12.119. C prepara
il replay. A e B verificano composizione e installato. Solo B al banco.
Questo codice legge archivi locali. Non comunica col NAS, non firma pacchetti
e non sostituisce le ammissioni, le scadenze o il ripristino di B.

## Prima della prova

Il [congelamento](forecast.json) deriva da [SIM-09](../../../../wiki/docs/testing/sim09.md)
d79626c9. Dati di sviluppo immutati. Le nuove misure restano in file
separati. Il comando size usa la dispersione A/A **assoluta** in tick
occupati sulla medesima dose, profilo, osservatori e boot. Leggere solo
la riga della dose a cui appartiene A/A. Uno zero nell'esempio mostra
il limite strumentale. Soglia stretta oltre il maggiore di due tick e A/A.
Usare gli interi dei due ordini, includendo il drenaggio definito dal
protocollo e l'incertezza dei bordi. Non detrarre il 5,75% di riposo.

Da tools/kirkwood-sim nel checkout del simulatore, con gli oggetti Git
della candidata 0e5b5064 disponibili localmente, eseguire

```sh
python3 -B -m diagv3.final verify
python3 -B -m unittest diagv3.final.test_final
python3 -B -m diagv3.final size 0 --repeats 6
python3 -B -m diagv3.final size 3 --cb128 185440 2428
python3 -B -m diagv3.final control "$ARCHIVE/end.bin"
python3 -B -m diagv3.final reduce "$ARCHIVE/lot.json"
```

## Decisioni di servizio

**GROW512 su MD128.** Misura primaria delle letture lunghe in locale e
NFS separati, MiB/s utili del lettore principale. Primaria per gli stop,
settori dei membri oltre i byte utili dopo drenaggio. A/A e confronto
REF/GROW e GROW/REF, MD512 globale facoltativa con propria verifica BDI.
Verificare p95, p99, massimo, secondo lettore, elenco, CPU, interruzioni,
continuità, memoria, integrità e ritorno. I segnali in regression_flags
sono motivi di revisione. Classificare come regressione rilevante ogni
perdita ripetuta oltre A/A e come inconcludente i risultati discordi.
Una concessione conta prima dell'allocazione. Zero concessioni nella
dose lunga richiede una verifica della geometria e poi la classificazione
di percorso non esercitato. Lo stop a 16 MiB è un controllo negativo.
Lo stop a 16 MiB + 192 KiB attraversa il marcatore a pagina relativa
4.128 nel modello ideale. Rispetto al riferimento quantificare il costo
della crescita abbandonata, senza confonderlo con una perdita di dati.
Il guest NFS apre più tardi (pagina 6.528 su quella prova). Le medie
delle READ e gli hit NFSD non provano la sequenza di f_ra. Se solo il
locale migliora e NFS regredisce, tenere MD128. Il controllo per inode
può intercettare anche NFSD e gli alias. Non è un'esclusione per protocollo.

**Guard.** Chiudere senza dose aggiuntiva. Con le 622 occasioni su
255 × 64 KiB della traccia diagnostica e 500 ns ipotetici si avrebbero
4,996 ms su 256 MiB e 19,982 ms su 1 GiB, già sotto soglia.
[La lettura TXQ_COMMAND](../sync/README.md) può drenare la scrittura MAIN
precedente. Orion non dimostra quell'ordinamento. Per riaprire servono
una garanzia equivalente e sensibilità misurabile. Contratto storico
dei soli controlli in [BANK](../BANK.md), senza riuso delle vecchie
autorizzazioni. 8 e 4 senza sonde, maschera 451 solo per diagnosi separata.
La sospensione, GROW1024 e TX64 sono fuori lotto.

**RX2 ridotta.** Primaria CPU globale su dosi equivalenti. Prima 0 e 20,
poi 23 contro 20 e contro 0. Sei prime scritture da 16 MiB + 37 B
a 1,5 µs di reintegro netto superano appena due tick in entrambe le
sensibilità. Con A/A di tre tick ne occorrerebbero otto nello stesso
scenario. Non aumentare automaticamente. Se trattenuti insieme sei
file usano almeno 100.687.872 B di dati tmpfs, oltre a cache, servizi
e strutture. Controllare margine, allocstall e scansioni. In alternativa
procedere una prima scrittura alla volta, disarmo, verifica di entrambi
i lati dopo fsync e smontaggio client, ritiro del solo file di prova e
recupero delle risorse fuori tempo. Sommare tick grezzi. Rilevare offerte,
adozioni, reintegri, ripieghi e attese. Distinguere riscrittura e 64
pagine già residenti. Il contributo ALIGN a 128 B è una sensibilità di
copia che non stima la coda da 37 B.

CB128 prima 31 contro zero, poi 32 contro 31 solo dopo revisione DMA.
PAGE e ALIGN spenti. Preferire TX dal NAS, verificare anche RX e misto.
Usare conteggi reali esaminati e copiati come argomenti di --cb128.
I 14.140 ritorni TCP e il limite condizionale di 2.428 frame brevi
in RX sono scenari. Misurare il costo netto compresi i controlli sui
ripieghi. A zero copie la soglia è indeterminata. Escludere per difetti
di proprietà DMA, progresso, link, reset o recupero incerto.

## Contratto del riduttore GROW512

Il file è JSON con p1 e notes complete (P1 e NOTES in reducer.py),
profile e doses. Profili local, single e tandem con 264 MiB utili,
stop16x64 e stop16plus192 rispettivamente 256 e 259 letture da 64 KiB.
Il locale lungo usa 128 KiB. Volume ext4 md0 atteso, inode freddo,
5 GiB, offset 1 GiB, NFSv3 TCP N256 con due worker. Secondo lettore
su altro inode da 1 MiB e directory in tandem. Ogni dose è un oggetto.

- arm è AA1, AA2, REF1, GROW1, GROW2, REF2 in questo ordine.
  Per MD512 aggiungere MD1 e MD2 fra GROW1 e GROW2. Una sola dose è
  ammessa senza graduatoria. Verificare fuori banda la sequenza, i
  sigilli originali, la cronologia e il diritto d'uso del file.
- receipt è il digest SHA-256 del verbale anonimizzato della singola
  dose. boot, inode, target, inode_after e per tandem second_inode
  sono digest stabili delle identità già verificate. Vincolare volume,
  inode, ruolo, generazione, lunghezza e contenuto. offset_B e size_B
  sono i byte della geometria effettiva. I flag esclusivi del custode
  exclusive, drained, integrity e disarmed devono essere veri. Richiedere
  md_after_kib a 128 dopo il ripristino anche per MD512. Nessuna firma
  o attestazione fisica è sintetizzata dal riduttore.
- row conserva la singola riga JSON dei formati
  [locale](https://github.com/LoreXaI/Revival-OS/tree/0e5b5064e5a1bcd48c7fad2f4c060167e79d7d52/wiki/docs/testing/evidence/raid1-read-phy/local-v1)
  o [NFS](https://github.com/LoreXaI/Revival-OS/tree/0e5b5064e5a1bcd48c7fad2f4c060167e79d7d52/wiki/docs/testing/evidence/raid1-read-phy/nfs-v1).
  Si riusano tre sorgenti vincolati per SHA-256. Per stop16plus192 il
  controllo locale in memoria aggiunge reader.tail_B 196608 e tail_ns
  positivo ai 16 step_ns per MiB intero. I percentili escludono primo
  MiB e coda. La banda li include. tcp opzionale conserva i delta interi
  per client e nas, inclusi DSACK e TLP se disponibili, null se ignoti.
  Mai attribuire i contatori TCP globali a un solo flusso.
- tx registra [tx,mask,owner] da /proc/revival_v3 prima, durante e
  dopo la custodia RA. Attesi [0,0,0], [0,0,1], [0,0,0]. Esclusione
  comune col controllore HR. In REF e MD512 tenere il custode RA senza
  armare la crescita. Non riusare i vecchi gate.
- ra contiene cinque liste di otto u32 little endian. Unica lettura
  da 32 B ad ogni bordo di /proc/revival_ra, versione 3, mode, hits,
  grant, first, breaks, conflicts e other. Il comando control decodifica
  un singolo file binario archiviato. Seguire il [contratto RA](../ra/README.md)
  con la [variante 512](../grow512/README.md). Prima lettura disarmata.
  In GROW il custode invia la coppia binaria (3,fd) con fd locale
  O_RDONLY del file autorizzato. Seconda lettura a modo 3 con contatori
  azzerati. Terza dopo la dose e prima del disarmo. Dopo (0,0), quarta
  a modo zero. Quinta dopo chiusura e nuova apertura, poi rilasciare
  anche questa e verificare owner zero. La chiusura non ritira I/O in
  volo. Nessun fd ereditato, scadenza esterna obbligatoria. I contatori
  persistono fino alla nuova attivazione. In REF e MD tutte e cinque
  le letture sono identiche e i conteggi sono storici. Escludere conflitti
  BDI, attribuzione dubbia con altra apertura, mutazioni e ripristino
  incerto. Separare first assoluto dalle pagine relative all'offset.

I bordi NAS separano attività durante il frame e dopo il termine fino
al drenaggio. Per i tempi lato lettore sono indicate anche le posizioni
dei passi oltre il doppio della mediana inferiore a regime. Questo è
un ausilio descrittivo. Gli orologi client e server sono distinti.
I contatori dei membri non identificano la sovrapposizione di richieste.
Il riduttore non abilita la promozione. Conservare scarti e risultati
inconcludenti con i verbali originali.

Le regressioni riusano le righe storiche solo per verificare il formato.
I controlli RA aggiunti dai test sono sintetici. Nessuna misura DIAG v3
è incorporata nelle previsioni.

## Caso separato GROW512 + RX2R

Su questa immagine mancano i controlli TX e HR. Usare `firmware` uguale
a `rxra` a livello lotto e la coppia esplicita di impronte p1 e notes
in [unified.py](unified.py). In assenza della coppia revisionata il
riduttore rifiuta il lotto. Conservarla distinta da TX-RA e dalle p1 H3.
I cinque bordi arrivano dal campo `keeper_log` di ogni dose, testo ASCII
integrale del verbale ra3 del custode B. Ogni riga termina con LF e ha
fase, CLOCK_MONOTONIC in ns e otto parole decimali separate da uno spazio.
Fasi before, active, end, off, reopen. Modi ammessi 0 e 3. Omettere
`tx` e la lista `ra` ridondante. Se presente, quest'ultima deve coincidere
con il verbale.

Il lotto include una sola `admission` separata con lo stesso digest
`boot`, un digest `receipt` proprio e l'oggetto `rx2r`. Quest'ultimo
conserva le due letture di sette u32
`before` e `after` a controllo libero e disarmato, prima di aprire RA e
dopo averlo richiuso, rispettivamente. Il primo u32 è 0x52583252, i
sei successivi devono valere zero alla nuova apertura. Conservare anche
gli errno positivi `busy_errno` e `off_errno` per l'apertura concorrente
O_RDWR del proc RX2R che deve fallire con EBUSY (16) durante la custodia RA
e ancora in off, prima della chiusura. Anche per REF verificare l'esclusione
da apertura a chiusura. Nessuna scrittura sul controllo RX durante questi
riscontri. Le prove sono esterne alla finestra prestazionale.
Nel caso di evidenza incompleta il replay conserva i dati e segnala
`missing_exclusion_evidence` sul lotto. Una contraddizione respinge la dose.
Il disarmo attende le richieste di anticipo in fase di invio. Il custode
resta responsabile del drenaggio di I/O, lettori e filecache NFSD e del
ripristino del BDI. Le concessioni storiche NFS non fissano una soglia di
accettazione per il firmware combinato.

## Come distinguere l'innesco dalla prosecuzione?

[duration.py](duration.py) è una controverifica offline del guest e di
istantanee normalizzate. Il protocollo e il riduttore fisici restano di
A e B. Separare ogni diagnosi dalle misure primarie. Nessuna nuova open,
nessun cambiamento alle cinque righe canoniche del custode e nessun
orologio del client da confrontare con il NAS.

```bash
python3 -B -m diagv3.final.duration guest "$L/diag-v3-final/c/one/bridge3/run/console"
python3 -B -m unittest diagv3.final.test_duration
python3 -B -m diagv3.final.duration sidecar "$ARCHIVE/normalized.json"
```

Per il guest, dopo il controllo della digest della console si cumulano
i byte dei ritorni di nfsd_read, evento 2, prendendo il primo bordo
che raggiunge ogni soglia. Nessun timestamp. Per la sola diagnosi
NFS singola, dopo validazione indipendente del lotto e del profilo
da parte di A e B, un eventuale derivato JSON contiene keeper_log
originale, profile single, isolated true, nfsd_delta_B finale e
edges in ordine. Ogni riga è [ns monotoni NAS, delta byte letti da NFSD
dal riferimento iniziale, otto interi del controllo]. Non usare sul
tandem, con altri client o con identità incerta. Registrare anche i
tempi di inizio e fine delle letture nel grezzo originale. Le due letture
sono separate, quindi il progresso associato al campione ha incertezza.

L'ultimo incremento è compreso fra due campioni. trailing_without_grants_ns
misura solo il tratto senza incrementi dopo il bordo destro, inclusa
eventuale attesa prima di end. Per interpretarlo richiedere avanzamento
dei byte e delimitare il termine della lettura. Non attribuire l'attesa
finale alla lettura. Zero significa che manca una coda risolta. Un
incremento non garantisce continuità entro l'intervallo. Con soli bordi
iniziale e finale, nessun dato sulla durata.
