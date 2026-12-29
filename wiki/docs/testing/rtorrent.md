# rTorrent e risoluzione dei magnet

[MC-14](opt-01.md#quali-file-cambiano) corregge il precaricamento esplicito nella 1.91. Il valore predefinito resta zero.

Per distinguere la mancata partenza del servizio al boot dalla ricerca dei metadati, vedere [Avvio di rTorrent in P4](p4.md#avvio-di-rtorrent).

## Annullare un download

**Candidata 1.91, da `9c82e36`.** [Annulla download](../flows/torrent-update.md#come-si-eliminano-i-file-di-un-download-incompleto) propone la cancellazione dei soli file attribuibili a una nuova sessione incompleta. **Rimuovi dalla coda** conserva i dati. Un magnet con destinazione libera continua a partire in autonomia. Il pannello **File trovati sul NAS** distingue quanti file esistono da quanti dati sono stati verificati.

### Perché ci sono file prima di ricevere i dati?

Nella prova ARM926 un magnet sintetico risolto aveva zero file nella destinazione finale. Al primo avvio dei dati rTorrent ne ha creati 581 con zero byte ricevuti e zero pezzi validi. Rimossa la voce conservando i file, il successivo inserimento ha trovato tutti i percorsi e chiesto conferma. La presenza dei nomi può derivare da un precedente avvio. Il conteggio da solo non rivela la provenienza e non identifica aggiornamenti remoti.

### Come si decide cosa eliminare?

La scelta esplicita segue il precedente di [qBittorrent](https://github.com/qbittorrent/qBittorrent/blob/master/src/gui/deletionconfirmationdialog.cpp#L38-L78). Da [Transmission](https://github.com/transmission/transmission/blob/main/libtransmission/torrent-files.cc#L248-L333) deriva l’idea di isolare i file selezionati prima della cancellazione. Rakshasa rTorrent gestisce la voce tramite [d.erase](https://github.com/rakshasa/rtorrent/blob/v0.9.8/src/command_download.cc#L660). Revival aggiunge una prova di creazione per evitare di includere file riutilizzati. Una scansione per nome, dimensione o estensione temporanea non offre questa garanzia.

- Per ogni sessione abilitata il gestore apre un registro privato con una generazione di 40 byte. La libreria registra 20 byte per ogni creazione accertata. Usa apertura esclusiva per i file, controllo di proprietario, tipo, percorso, inode e data di nascita. Non serve un osservatore permanente. Se manca il registro o il filesystem non fornisce l’identità necessaria, i file privi di prova restano sul volume.
- L’anteprima calcola gli elementi eliminabili e quelli da conservare. La conferma è vincolata alla generazione e all’insieme selezionato. Il gestore risolve i percorsi dai metadati di sessione, esclude sovrapposizioni e collegamenti e ricontrolla il piano dopo l’arresto e la chiusura. Una conferma superata richiede una nuova lettura.
- La pulizia sposta un file per volta in una directory privata sullo stesso volume e ricontrolla l’identità prima della rimozione. Elimina solo directory registrate e vuote. Rivalida la protezione del volume per lotti di 32 e rimuove la sessione per ultima. Un’interruzione può lasciare file già eliminati o un file isolato nella directory `.revival-cancel-…`. Controllare coda e cartella prima di procedere. Non c’è ripetizione automatica.
- Il registro riguarda la creazione. Una modifica esterna sullo stesso inode può restare indistinguibile da una scrittura del download. Evitare scritture concorrenti e scegliere la sola rimozione dalla coda in caso di dubbio. Il ritorno alla p1 precedente non ripristina dati eliminati.

### Quali controlli sono passati?

RT-MAGNET-05 ha usato rTorrent ARM in qemu-arm su loopback, destinazioni sintetiche e Firefox sul PC. Dopo il riavvio del demone, eliminati 581 file su 581. Con un file preesistente e uno sostituito, eliminati 579 su 581 e conservati entrambi e un file estraneo. Verificati anche protezione storage, registro troncato, link, cartella di isolamento occupata e conferma scaduta. La prima prova con la maschera del servizio impediva di attraversare la directory. La creazione ora applica 0700 e ripristina subito la maschera precedente.

In Firefox i comandi restano distinti, la finestra riporta i conteggi e **Indietro** riceve il fuoco iniziale. Il conteggio aggregato non elenca i nomi. L’operatore ha confermato il pulsante anche durante il [collaudo funzionale sul NAS](#collaudo-funzionale-della-candidata-sul-nas). I conteggi della cancellazione selettiva restano quelli delle prove ARM926.

[Esiti](evidence/rtorrent/magnet-v5/results.json) · [Manifesto](evidence/rtorrent/magnet-v5/manifest.json) · [Impronte](evidence/rtorrent/magnet-v5/SHA256SUMS.txt)

## Richieste dei magnet nella candidata 1.91

**Dopo la 96, da `ca65e7d`.** Download Station raggruppa le richieste dei metadati in chiaro quando il peer è già disponibile. L’intervento riduce alcune attese fra richieste. La ricerca di un peer disponibile, il controllo dei file esistenti e la decisione di avvio restano invariati. La composizione iniziale 96 e la stabile 1.90 precedono questa modifica.

Con un peer sintetico e 590.000 byte di metadati in 37 blocchi, abbiamo invertito l’ordine delle prove in due avvii di QEMU ARM926. I tempi vanno dalla prima richiesta completa all’ultima risposta inviata dal peer.

| Ritardo aggiunto per domanda | Libreria 96 | Libreria candidata |
|---|---:|---:|
| 10 ms | 133,5 / 115,8 ms | 101,4 / 93,3 ms |
| 80 ms | 755,4 / 748,3 ms | 589,6 / 584,0 ms |
| 250 ms | 1.910,9 / 1.910,9 ms | 1.777,4 / 1.801,1 ms |

Con una banda di 128 KiB/s entrambe impiegano circa 4,58 s. A 250 ms il guadagno resta sotto la soglia sperimentale di un giro intero. I tempi osservati non prevedono la durata di una ricerca su Internet.

- La libreria conserva la finestra nativa e rispetta un limite positivo inferiore dichiarato con `reqq`. Con un annuncio di una richiesta, la versione precedente poteva averne sei pendenti. Un peer che accetta più di quanto dichiara può risultare più lento.
- Per i peer che si presentano come `-lt0D80-` viene inviata una richiesta in chiaro alla volta. Nel confronto locale con un seed rTorrent con libtorrent 0.13.8, tre trasferimenti su tre sono arrivati a 37 blocchi. Il controllo si è fermato al primo entro gli 8 s osservati.
- Un secondo peer può fornire un blocco rifiutato dal primo. Con un solo peer che lo rifiuta, la ricerca può restare pendente. Nessun nuovo ciclo di tentativi.
- Nella prima integrazione in chiaro il percorso cifrato MSE manteneva il comportamento precedente. Entro 8 s la coppia di rTorrent cifrati non ha completato la ricerca né con la 96 né con il nuovo richiedente. La correzione sperimentale lato seed è separata. Non occorre cambiare la configurazione di cifratura.

### Perché la prima risposta cifrata poteva andare persa?

**Candidata 1.91, da `51f5e37`.** La correzione del richiedente è stata integrata dopo la prova locale `ff8f146`. Gli allegati descrivono quella fase rispetto alla base `8bdba75`. Il banco usa due processi rTorrent in qemu-arm ARM926 su loopback, 590.000 byte di metadati sintetici e arresto prima dei dati. Anche con il seed P4 originale il richiedente aggiornato riceve tutti i 37 blocchi.

**Stallo a zero blocchi.** In libtorrent 0.13.8 il bitfield indica quali
pezzi possiede il peer. Al richiedente dei metadati basta scartarlo. Se è
arrivato in più letture, i byte già presenti nel buffer hanno già attraversato
il normale percorso MSE. Quelli letti direttamente dal socket in
`read_skip_bitfield()` venivano invece scartati senza far avanzare il flusso.
La correzione segue `down_chunk_skip()` e tratta una sola volta i nuovi byte
effettivamente letti. Non cambia la negoziazione o il formato dei messaggi.

Con il corpo del bitfield ritardato di 120 ms dal solo seed di prova,
il client con una richiesta pendente scrive 25 byte di corpo. Il seed
elabora la richiesta del blocco 0 e scrive i 16.430 byte del corpo della
risposta. Il client scarta separatamente 1 byte e legge altri 64 byte,
ma non elabora il primo blocco. Con lo stesso limite e la correzione
elabora tutti i 37 blocchi. Le tracce riguardano il laboratorio. Mancano
quelle dei due estremi per il magnet originale.

**Stallo dopo il primo blocco.** Con la sola correzione di lettura, il
seed P4 può ancora sospendere le letture quando arrivano più richieste e
la prima risposta è in attesa di scrittura. Il client riusa anche in MSE
il limite di una richiesta già applicato in chiaro al solo prefisso
`-lt0D80-`. Gli altri identificativi conservano la finestra cifrata nativa.
Il backport sul seed resta un controllo di laboratorio.

| Seed con bitfield separato, MSE obbligatoria | Blocchi completati entro 8 s |
|---|---:|
| Client della candidata in chiaro, percorso MSE originale | 0/37 |
| Solo limite a una richiesta | 0/37 in entrambe le prove |
| Solo lettura corretta | 1/37 |
| Entrambi gli interventi | 37/37 in entrambe le prove |

Il confronto fra il solo limite e i due interventi ha ordine A/B/B/A.
In chiaro entrambi completano il trasferimento. Senza ritardo indotto,
il controllo da 65 byte con il solo limite si ferma a zero. Il client
corretto gestisce anche 59 byte già nel buffer e 6 letti separatamente.
Il caso da 129 byte passa anche con 18 letture da 7 e l’ultima da 3.

**Conferma separata senza sonde o ritardi imposti.** Tutte le 16 coppie
hanno risolto il nome, ricevuto 37 blocchi e rispettato la pausa prima dei
dati. Quattro connessioni MSE usano il seed P4, quattro il seed con la
variante upstream e quattro la nuova libreria su entrambi i lati. Altre
quattro usano P4 in chiaro. Verifiche aggiuntive su memoria, file ordinari,
padding, ripresa, hash errato e scritture brevi sono riportate nell’estratto.

**Costo e limiti.** Il limite può rallentare un peer funzionante con lo stesso
prefisso. Con 80 ms per domanda, senza vincolo di banda, il simulatore stima
2.960 ms con una richiesta contro 560 ms con la coda nativa, assumendo che
entrambe progrediscano. È un costo teorico. Nessuna previsione sui tempi
del NAS, sulla scoperta dei peer o sui rifiuti. Non sono stati aggiunti
timer, tentativi o processi. Il [collaudo sul NAS](#collaudo-funzionale-della-candidata-sul-nas)
copre un magnet con peer reali. Il caso di rifiuto con una sola sorgente
resta da verificare sul dispositivo.

**Riproducibilità.** La sola aggiunta di `magnet-mse.patch` dopo `magnet-batch.patch` ha prodotto due librerie ARM identiche da 944.400 byte. L’inversione del delta ha riprodotto la prima versione in chiaro. Dopo l’aggiunta di `created-files.patch` due ricostruzioni parziali sugli archivi P4 hanno prodotto la stessa libreria `afb9dce6` con 989 simboli esportati, sette dipendenze e SONAME invariati. Altre otto coppie hanno completato 37 blocchi ciascuna, quattro in chiaro e quattro MSE. Sono le prove di [RT-MAGNET-05](#annullare-un-download), separate dalle 16 precedenti.

[Confronti e controlli](evidence/rtorrent/bep9-mse-v2/results.json) ·
[Manifesto](evidence/rtorrent/bep9-mse-v2/manifest.json) ·
[Impronte](evidence/rtorrent/bep9-mse-v2/SHA256SUMS.txt)

### Verifica della build e prova sul NAS

La ricetta `apps/rtorrent/cesa/build.sh` applica `magnet-batch.patch` dopo `magnet-buffered-bitfield.patch`. Per preparare la p1, includere anche le patch MSE e di registrazione dei file, aggiornare insieme launcher, gestore, broker e dashboard, ricostruire la libreria e passarla con `REVIVAL_CESA_LIBTORRENT`. Verificare che `/usr/lib/libtorrent.so.21.0.0` nell’immagine corrisponda all’artefatto appena prodotto. Il riuso diretto della libreria della 96 salterebbe la modifica. La ricostruzione ARM delle unità interessate ha riprodotto il binario testato, con la stessa interfaccia ELF e le stesse dipendenze. Superati sette controlli di protocollo, tre cicli di rilascio della memoria e quattro prove su dati ordinari, padding e ripresa.

Dopo l’aggiornamento della p1, verificare la versione avviata e provare un magnet nuovo con una sorgente disponibile. Annotare separatamente il tempo fino al nome, l’avvio dei dati, eventuali richieste di conferma e il comportamento di un normale file torrent. Una voce già risolta può riutilizzare i metadati. Per il ritorno usare il pacchetto della [composizione di riferimento](p4.md#come-si-passa-dalla-96-alla-191-consolidata). La patch non richiede conversioni delle sessioni o modifiche della NOR.

[Misure e regressioni](evidence/rtorrent/bep9-191/results.json) · [Manifesto](evidence/rtorrent/bep9-191/manifest.json) · [Impronte](evidence/rtorrent/bep9-191/SHA256SUMS.txt)

### Collaudo funzionale della candidata sul NAS

**28 dicembre 2026 · TS-419P+ · candidata 1.91 `596a925`.** Dopo l’aggiornamento ordinario della p1, il controllo dell’installazione ha confermato la libreria rTorrent aggiornata in uso. L’operatore ha confermato **Annulla download** e ha osservato che i metadati del magnet sono arrivati in pochi secondi e che il download è partito a pieno regime.

Il riscontro è funzionale. La durata è indicativa, la portata non è stata misurata e il trasporto dei metadati è rimasto indeterminato. I risultati distinti in chiaro e con MSE provengono dalle [prove ARM926 con peer controllati](#perche-la-prima-risposta-cifrata-poteva-andare-persa).

[Esito](evidence/rtorrent/magnet-v5-nas/results.json) · [Manifesto](evidence/rtorrent/magnet-v5-nas/manifest.json) · [Impronte](evidence/rtorrent/magnet-v5-nas/SHA256SUMS.txt)

## Avvio automatico dopo la ricerca

**Candidata 1.91 · RT-MAGNET-04 · 7879199.** **Aggiungi** autorizza il download del nuovo magnet nella destinazione scelta. Chiudere la pagina non interrompe la ricerca. Al ricevimento dei metadati il NAS riusa il controllo dei percorsi dei file torrent. Una destinazione libera permette l’avvio immediato. Se ci sono dati o sessioni sovrapposte resta la [scelta sulla destinazione](../flows/torrent-update.md). I magnet precedenti senza richiesta di avvio restano fermi. Per quelli già risolti basta **Avvia download** se la cartella è libera.

Nella 1.90, finché la finestra restava aperta, la dashboard chiedeva al NAS lo stato della ricerca ogni cinque secondi. In 4ea6c1b la finestra si chiudeva subito, ma anche per una destinazione libera occorreva riaprire il modulo. Ora il servizio gestito avvia un processo aggiuntivo con l’utente di rTorrent. Rimane in attesa su inotify e filtra le rinomine nella directory della sessione. Solo la pubblicazione di un manifesto statico con nome valido avvia il controllo. I salvataggi periodici dei file di ripresa possono svegliare il lettore, senza interrogazioni SCGI per quei file. Nessuna scansione a intervalli. Costo sul TS-419P+ da misurare.

Il gestore conserva nella sessione la richiesta esplicita, la sottocartella e la modalità di completamento. Serializza l’ammissione con le altre importazioni. La composizione P4 conserva il controllo di accesso del volume, acquisisce un nuovo permesso per evento e lo ricontrolla prima di sostituire la ricerca e prima dell’avvio. Per il rientro usare il bundle firmato della base 5692ce4. La versione precedente può richiedere nuovamente **Continua**.

### Prove e limiti

Con il banco di riuso ARM eseguire `apps/rtorrent/web/test-rtorrent-reuse.py` con `--extended` e poi anche `--automatic`. Due trasferimenti da peer locale verificati byte per byte senza browser, anche in una sottocartella con genitore assente. File preesistente conservato. `python3 -B ui/phase4/test-settings.py` verifica il flusso Firefox con API simulate. Dal registro privato RT-MAGNET-04, in guest, eseguire `python3 -B run.py nuova-prova`. In ARM926 la prova 5 verifica l’avvio reale e una seconda ricerca trattenuta dalla protezione attivata prima della risposta del peer.

Il primo guest con meno di 500 MiB liberi attivava la protezione nativa di rTorrent. Un veto durante la sostituzione ha lasciato la coda sintetica vuota. È stato aggiunto un controllo prima della rimozione. La sostituzione SCGI rimane composta da più chiamate. Un arresto o un cambio di permesso tra rimozione e caricamento può richiedere il reinserimento del magnet. L’ultima prova non simula un’interruzione in quel preciso intervallo. La prova in macchina virtuale usa una directory temporanea con limite di 2 GiB e arresta il client prima dello smontaggio. Nessun aggiornamento fisico in questa prova.

[Esiti](evidence/rtorrent/magnet-v4/results.json) · [Manifesto](evidence/rtorrent/magnet-v4/manifest.json) · [Impronte](evidence/rtorrent/magnet-v4/SHA256SUMS.txt)

## Verifica sul TS-419P+

**Candidata 1.91 · P4 · `5692ce4`.** La ricevuta del banco conferma l’installazione della correzione dei permessi. Nella successiva osservazione in sola lettura, due ricerche erano aperte e attive. Entrambe riportavano solo la DHT. Una ha ricevuto i metadati da un peer e ha mostrato la dimensione del contenuto. L’altra era ancora in ricerca all’ultima lettura. La durata dipende anche dalle fonti disponibili. Queste letture non misurano le prestazioni della rete.

Su questa versione la pausa dopo la risoluzione richiede **Continua**. L’avvio automatico di `7879199` è stato verificato in laboratorio. La ricevuta copre l’aggiornamento. L’osservazione della coda è separata e non include collegamenti, nomi, indirizzi o identificativi dei torrent.

[Esito dell’installazione](evidence/rtorrent/magnet-v3-nas/results.json) · [Manifesto](evidence/rtorrent/magnet-v3-nas/manifest.json) · [Impronte](evidence/rtorrent/magnet-v3-nas/SHA256SUMS.txt)

## Cartella del magnet inaccessibile

**Candidata 1.91 · RT-MAGNET-03 · 5692ce4.** Sul TS-419P+ con P4 e 4ea6c1b la cartella del magnet fermo era vuota, di proprietà di rTorrent e con permessi `0640`. Mancava al proprietario il diritto di attraversarla per aprire il file `.meta`. La dashboard indicava avvio richiesto e verifica iniziale, con sessione chiusa e nessuna verifica attiva. Un file `.torrent` contiene già i metadati e salta questa fase.

Il gestore ereditava dal broker la maschera `0117` osservata sul NAS. Applicata a `mkdir(0755)` produce `0640` nel caso riprodotto. [rTorrent 0.9.8](https://github.com/rakshasa/rtorrent/blob/v0.9.8/src/core/manager.cc#L456-L514) può conservare lo stato iniziale dopo un errore di apertura. Il comando di 4ea6c1b interpretava anche quel fallimento come una verifica in corso.

Entrambe le istruzioni sono già in 9679191 e in v1.90. La gestione dei gruppi SMB di dc10323 non le cambia. A parità di maschera il gestore estratto dalla 1.90 riproduce il problema. Rimane ignoto quali condizioni fossero diverse sulla stabile dell’utente. Il controllo di ammissione P4 e la correzione TCP di 9170e64 restano attivi. Configurazione DHT, porte UDP e binario rTorrent coincidono nelle immagini confrontate.

Il gestore usa ora `0077` solo per creare la cartella privata `0700` e ripristina subito la maschera ereditata. Su richiesta esplicita, **Riprova ricerca** può aggiungere il solo bit di attraversamento del proprietario (`0640 → 0740`) per la cartella vuota attesa `Torrent-<hash>` del servizio. Richiede metadati in attesa, apertura fallita, sessione chiusa e inattiva, nessuna verifica in esecuzione o sospensione protetta. Rifiuta cartelle non vuote. Nessuna scansione periodica. In 5692ce4 il download richiedeva ancora conferma.

### Riproduzione e limiti

Eseguire `apps/rtorrent/web/test-rtorrent-reuse.py` con il gestore compilato per ARM, `--extended` e poi anche `--automatic`. Le 13 verifiche estese e le 3 automatiche sono passate. Il confronto con maschere 0117 e 0077 riproduce il blocco prima della modifica con entrambe le librerie solo con 0117. Dopo la modifica la ricerca parte in tutti e quattro i casi.

Nel registro privato RT-MAGNET-03 eseguire da guest `python3 -B run.py nuova-prova` con gli ingressi attestati. ARM926 VersatilePB usa tmpfs, tracker UDP e peer TCP locali, senza scheda di rete e con DHT disabilitato. La prova 4 ripete l’errore della candidata precedente, recupera il magnet e risolve anche un nuovo inserimento. In entrambi i casi arriva il nome corretto e i dati restano fermi. La 1.90 con 0077 completa il controllo con messaggi separati. Due tentativi con messaggi accorpati sulla stabile non sono conclusivi. Il controllo cambia anche la temporizzazione. Per il confronto dedicato al buffer vedere RT-MAGNET-01.

La composizione offline sostituisce solo il gestore web su P4. Per il rientro usare il bundle precedente verificato. Il rientro del firmware conserva i permessi già presenti sui dati. Restano da verificare il recupero sul NAS e la rete pubblica. Nessuna modifica alla coda fisica durante la diagnosi.

[Esiti](evidence/rtorrent/magnet-v3/results.json) · [Manifesto](evidence/rtorrent/magnet-v3/manifest.json) · [Impronte](evidence/rtorrent/magnet-v3/SHA256SUMS.txt)

## Blocco dopo la connessione al peer

**Candidata 1.91 · RT-MAGNET-01.** Il client di P4 può restare su un nome provvisorio `.meta` anche con un peer connesso che offre i metadati. In QEMU ARM926 la correzione risolve il nome senza attendere un altro messaggio e conserva la pausa di [Download Station](../domains/applications.md). Questo caso richiede una connessione già aperta. La base P4 osservata con la dashboard 858ce2c include già questa correzione.

## Magnet fermo con rTorrent in esecuzione

**RT-MAGNET-02 · candidata 1.91, 4ea6c1b.** Due letture della coda sul TS-419P+ hanno mostrato un magnet in attesa con avvio richiesto, sessione chiusa e nessun peer. rTorrent rispondeva, con 181 nodi DHT. Il numero di nodi non dice se un peer possiede i metadati di quello specifico magnet. La prova successiva RT-MAGNET-03 identifica il problema di accesso.

Con rTorrent ARM e un peer locale, chiudere deliberatamente la sessione dei soli metadati riproduce lo stato osservato. Ripetere il solo avvio la lascia chiusa. **Riprova ricerca** riallinea lo stato con arresto e avvio della singola ricerca. La richiesta è esplicita e il gestore ricontrolla lo stato dei metadati. Restano esclusi i trasferimenti attivi, le verifiche e le sessioni protette. In 4ea6c1b, dopo l’arrivo dei metadati, **Continua** mostrava il piano dei dati. Vedi [procedura](../flows/torrent-update.md) e [prove della candidata](../domains/dashboard.md#dischi-e-volumi).

Il test ARM usa il gestore della candidata. La composizione offline per P4 riapplica la modifica al gestore con il controllo di ammissione di e4630be. Dopo l’[aggiornamento del TS-419P+](../domains/dashboard.md#verifica-sul-ts-419p) la coda conteneva ancora una ricerca chiusa in attesa dei metadati. Il codice servito via HTTPS include **Riprova ricerca**. Il comando non è stato inviato. Sul NAS il successivo tentativo dell’utente ha restituito un avviso di verifica in corso.

## Perché il file .torrent può funzionare

Il file contiene già il dizionario `info`. Nel caso magnet provato, rTorrent 0.9.8 deve ottenerlo dal peer tramite `ut_metadata`. Il peer invia insieme il bitfield e il messaggio che annuncia l’estensione. Nella lettura breve libtorrent 0.13.8 passa allo stato di scarto del bitfield ed esce dal ciclo con il messaggio successivo ancora nel buffer. Se il peer aspetta la richiesta, entrambe le parti rimangono in attesa.

La [patch della candidata](https://github.com/LoreXaI/Revival-OS/blob/9170e640eb2e3137ee2b610603de262355ed75fd/apps/rtorrent/cesa/magnet-buffered-bitfield.patch) consuma subito il corpo del bitfield quando è già completo. Per un corpo incompleto mantiene lo scarto progressivo. Restano invariati i controlli sulla lunghezza, la validazione dei metadati e la politica di avvio. Il keepalive è uno stimolo del test sulla versione precedente.

## Confronto funzionale

Un guest VersatilePB ARM926 con Linux 6.12.119, senza scheda di rete, esegue il client, un tracker e un peer sintetici su loopback. Il canale di controllo è SCGI locale. Il peer invia 56 byte in un’unica scrittura. Sulla P4 originale il socket resta aperto per almeno 3 s senza richiesta. Dopo un keepalive il client chiede il blocco zero. Con la libreria corretta lo chiede spontaneamente. In entrambi i casi il nome finale è `Case`, con `is_meta=0`, `active=0` e `metadata_only=1`.

La matrice in QEMU user usa lo stesso client ARM e lo stesso contenuto per i due ingressi. Il ritorno alla libreria P4 riproduce i sette esiti iniziali.

| Flusso | P4 originale | Correzione |
| --- | --- | --- |
| Bitfield seguito dall’annuncio, 56 o 63 B | Richiesta dopo keepalive | Richiesta spontanea |
| Lettura da 64 B, bitfield spezzato o ordine inverso | Nome risolto | Nome risolto |
| Peer che tace dopo la richiesta | In attesa | In attesa |
| File .torrent | 16.384 B verificati | 16.384 B verificati |

Sulla variante sono passati anche tre cicli di acquisizione e rimozione di metadati da 2.049 file e quattro casi di trasferimento, padding, ripresa e rifiuto di padding errato.

## Cosa misura la simulazione

Il modello del lettore enumera i tagli in uno, due o tre intervalli di consegna dei messaggi da 56, 63 e 64 byte. Su 5.512 disposizioni, 22 richiedono un evento ulteriore con il codice precedente e zero con la correzione. Sono casi sintetici del ciclo di lettura. Non indicano la probabilità del blocco su Internet, la latenza del NAS o la disponibilità dei metadati presso altri peer.

## Replica e rientro

La ricostruzione ARM con GCC 13.3, `-O2`, `_FORTIFY_SOURCE=1` e serie `hardware-direct` ha riprodotto byte per byte la libreria P4 prima del delta. È stato ricostruito il collegamento storico e rimosso RPATH prima dello strip. Il laboratorio ha ricompilato da sorgenti per l’assenza del precedente albero già compilato. La ricetta di rilascio conserva le verifiche di origine. SONAME, dipendenze dinamiche ed esportazioni coincidono.

Dalla radice del checkout usare il client ARM di P4, QEMU user, la root di riferimento e la directory con la nuova libreria e il suo collegamento `libtorrent.so.21`. Il test apre soltanto peer e tracker sintetici. Il replay del guest completo richiede anche il materiale privato indicato nel manifesto.

```sh
python3 -B apps/rtorrent/web/test-magnet-wire.py "$RTORRENT" "$QEMU" "$TARGET" --expect-stall
python3 -B apps/rtorrent/web/test-magnet-wire.py "$RTORRENT" "$QEMU" "$TARGET" --lib "$FIX"
python3 -B apps/rtorrent/web/test-magnet-memory.py "$RTORRENT" "$QEMU" "$TARGET" "$CC" --lib "$FIX"
python3 -B apps/rtorrent/cesa/test-padding-wire.py "$RTORRENT" "$QEMU" "$TARGET" --lib "$FIX" --optimized
python3 -B apps/rtorrent/web/simulate-magnet-reads.py
```

Per replicare il rientro ripetere la prima prova. Nel firmware conservare il pacchetto di ritorno della build verificata e il collegamento relativo alla libreria. La prova virtuale riguarda la sostituzione della libreria. Aggiornamento e rientro del sistema combinato spettano al turno coordinato con B. Alla promozione il responsabile della candidata riconcilia la guida applicazioni e i collaudi di main con il commit indicato nel manifesto.

[Esiti delle prove](evidence/rtorrent/magnet-v1/results.json) · [Manifesto e impronte delle fonti](evidence/rtorrent/magnet-v1/manifest.json) · [Verifica SHA-256](evidence/rtorrent/magnet-v1/SHA256SUMS.txt) · [Indice dei collaudi](index.md)
