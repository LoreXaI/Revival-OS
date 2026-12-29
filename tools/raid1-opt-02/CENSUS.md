# Quanto costa dimostrare l’identità del socket SMB?

RAID1-OPT-02, REF 96, prima prova mista esclusa. **Il censimento PRE dura 5,451 s. Il POST scade durante uno scambio SSH con limite 8 s.** L’intervallo comprende l’avvio di un nuovo client SSH, il trasporto, il lavoro remoto e il drenaggio dei flussi. Il punto preciso del ritardo resta sconosciuto. La consegna locale dei 49 MiB precede il veto e non basta a qualificare la prova. Vedi [criteri](PLAN.md) e [riduzione dell’esclusione](retrospective.py).

## Dal PC al worker e ritorno

1. Il runner registra l’identità del boot e i controlli preliminari, allestisce il listener isolato, avvia i due osservatori persistenti health e IRQ. Il conteggio `host_ssh_started=40` dell’intero figlio SMB include i tentativi del suo trasporto fino al postflight. `wire.py` incrementa il contatore prima della creazione dei processi, per i comandi e i canali persistenti. Il custode MD ha un canale separato.
2. Il client cifrato apre la sessione attraverso il proxy. Dopo `ls`, prima del GET, `Runtime.point(0)` chiede il censimento PRE. Il PC verifica la coppia di estremi TCP e prepara il comando. Un’unica invocazione di `ssh` per censimento, in modalità batch, con verifica della chiave e senza riuso del canale. `Transport.checked` fissa la scadenza prima di `Popen`. Il selettore gestisce in parallelo stdin, stdout e stderr. Sono richiesti invio completo, EOF, assenza di stderr, risposta entro 4.096 B ed esito del processo.
3. Il caricatore remoto riceve lo script su stdin. Codifica base64, elimina i ritorni a capo, controlla il digest della codifica, decodifica preservando la terminazione, controlla il digest del testo e sostituisce la shell tramite `exec /bin/sh -c`. Seguono le fasi della tabella sotto. I programmi di una singola pipeline possono procedere insieme. La fase seguente attende i risultati della precedente.
4. Dopo la risposta completa PRE il PC registra l’identità e lega la tupla al listener. Segue un altro RPC per lo stato MD attivo con il socket connesso. Solo allora parte via SSH l’helper TCP del NAS. Il suo avvio ripete i controlli sulle directory, sulla quiete e sui due master, più un altro controllo di assenza di client ordinari e il digest del binario. Il PC avvia localmente il proprio helper TCP. Dopo il primo campione della coppia apre un altro canale SSH per il campionatore del worker. Questi canali persistono durante il GET. Il costo di avvio è esterno ai 5,451 s.
5. Il GET si svolge con una sola READ in volo. Dopo l’ultimo dato, la chiusura del file e la sua conservazione, il runner completa il campionatore del worker. Il POST ripete il censimento sulla stessa connessione SMB mediante **un nuovo SSH**. La sequenza attesa è censimento, confronto esatto con PRE, campione MD connesso, ultimo campione TCP, controlli finali del client e chiusure. Qui manca la risposta valida del censimento. Anche il campione MD connesso finale e l’ultimo campione TCP mancano.
6. Il proxy viene annullato 0,385 ms dopo l’errore client. Gli osservatori vengono interrotti, il listener termina per EOF del canale e il ritiro è verificato. Il veto successivo `74` sul bordo MD esterno di chiusura segnala il cambio della prova di protezione. Va conservato separatamente dal primo errore. L’annullamento MD verificato documenta il rientro.

## Quali comandi esegue un censimento completo?

Quantità **per un singolo percorso riuscito**, caricatore incluso. Le due posizioni dei descrittori cercati negli elenchi ordinati dei master partono da 1. La loro somma K è compresa fra 2 e 2.048. G conta le invocazioni di `awk` per controllare i gruppi dopo i due `pidof`, comprese eventuali letture fallite per processi già usciti. Il master della prova deve essere stato visto, quindi G ≥ 1. K e G possono cambiare fra i due censimenti.

| Fase | Utility invocate | Sostituzioni `$(…)` | Pipeline | Stadi |
|---|---:|---:|---:|---:|
| Caricatore SSH | 5 | 5 | 4 | 8 |
| Proprietà e quiete | 18 | 10 | 2 | 6 |
| Due listener e gruppi | 16 + K + G | 17 + K + G | 0 | 0 |
| Condivisione, worker e socket fino a `EDGE` | 9 | 9 | 4 | 8 |
| Due verifiche `MAP` | 22 | 14 | 2 | 4 |
| Ricontrollo e `complete` | 3 | 3 | 0 | 0 |
| Totale | **73 + K + G** | **58 + K + G** | **12** | **26** |

Il minimo formale è **76 invocazioni di utility**. La ripartizione è `awk` 24 + G, `stat` 15, `readlink` 10 + K, `cat` 7, `sha256sum` 5, `tr` 3, `base64`, `cut` e `pidof` 2 ciascuno, `grep`, `ls` e `smbstatus` 1 ciascuno. Sono esclusi i comandi interni come `test`, `printf`, `echo` e `read`, l’avvio delle shell e tutto il lavoro interno delle utility. Due gruppi espliciti in sottoshell racchiudono i controlli `MAP`.

Le colonne si sovrappongono. Sommarle sovrastimerebbe i processi. Il numero di `fork`, `vfork`, `clone` ed `execve` dipende anche dalle ottimizzazioni della shell, dalle applet BusyBox e dai processi interni dei programmi. I grezzi non registrano queste chiamate, K, G o l’ultima istruzione completata dal POST. Il minimo vale per il PRE concluso, non per il POST interrotto. Una misura esatta richiederebbe una traccia di processo separata con la shell e i programmi effettivamente installati.

## Ordine delle consultazioni remote

- **Proprietà e quiete.** Due verifiche di `/proc/sys/kernel/random/boot_id` e `/proc/mounts`, una per la proprietà e una per la quiete. Fra le due sono controllate tre directory temporanee con la rispettiva identità, prova di proprietà e una scansione di `/proc/self/mountinfo` per ciascuna. Seguono `/proc/net/tcp` e, se leggibile, `tcp6` per la porta ordinaria.
- **Listener.** Dopo il PID di produzione, il primo master viene verificato sulla porta ordinaria. Per il master isolato si leggono anche `comm`, `stat` e `maps` prima della verifica sulla porta di prova. Per ciascuno si tiene aperta la directory `/proc/PID` sul descrittore 9, si verificano identità, nascita da `stat`, inode da `/proc/net/tcp`, nomi degli FD ed `exe`. Il ciclo esegue un `readlink -n` alla volta fino al primo FD corrispondente e lo ricontrolla. Il limite è 1.024 voci per master. Una seconda apertura sul descrittore 8 ricontrolla directory e nascita. I due `pidof` e le verifiche di gruppo su `/proc/PID/stat` seguono entrambi i master.
- **EDGE.** `smbstatus -n -S` sulla configurazione isolata deve produrre una sola riga ammessa, con condivisione e cifrari attesi. Si estraggono PID e digest della riga. Seguono `stat` del worker, `/proc/net/tcp` per la tupla stabilita e il listener, `ls -ln` dell’intera directory FD del worker e verifica del suo FD tramite `readlink`. Il numero di FD esaminati internamente da `ls` resta ignoto.
- **MAP.** Prima il master isolato, poi il worker. Per ciascuno si verifica due volte la coppia `stat` ed `exe`, prima e dopo l’esame di ambiente, dispositivo e inode di eseguibile e DSO e delle mappature in `maps`. La prova esclude anche selettori di tracing e sostituzioni di librerie.
- **Conclusione.** Ancora FD, `stat` del worker e `/proc/net/tcp`, poi `complete`. In totale cinque scansioni esplicite della tabella TCP IPv4. Restano esterni al conteggio gli accessi interni di SSH, Samba, `pidof` e delle altre utility.

## Tempi e discriminante

Sul monotono PC, PRE impiega 5,450794318 s e il campione MD connesso successivo 4,742670455 s. Il primo errore arriva 8,026117 s dopo il marker di fine GET e 8,012342 s dopo il riscontro di chiusura del file. Sono intervalli comprendenti anche lavoro precedente all’RPC. L’istante iniziale del POST non è conservato. Il limite di 8 s risulta dal sito di chiamata in `Runtime.census` e dal ramo di timeout in `wire.exchange`. Restavano 10,253 s sui 42 s applicativi e 18,253 s sui 50 s del supervisore. La concessione dei lettori era di 55 s. Il timeout relativo di 20 s del client riguarda separatamente la lista e il GET, già conclusi prima dell’ultimo censimento.

Nei campioni avviati durante PRE e poi fra chiusura del file ed errore si vedono rispettivamente 5 e 8 risposte IRQ in circa 50 ms ciascuna, 1 e 2 risposte health in circa 150 ms ciascuna. La granularità del polling limita l’interpretazione. Questi canali preesistenti rispondono anche durante il POST. Non discriminano l’apertura di un nuovo canale, il costo del comando o un ritardo di schedulazione.

La prova meno invasiva registra sul PC, nello stesso RPC, avvio, fine invio, ricezione dei marcatori `EDGE`, dei due `MAP`, di `complete`, EOF e stato finale. Conservare solo tempi, lunghezze e categorie, anche se la risposta è incompleta. Una lettura può aggregare più marcatori. Se il primo manca, piccoli marcatori aggiuntivi all’ingresso della shell e ai bordi di `smbstatus` possono distinguere ulteriori fasi. Preservare il controllo completo della risposta e i veti. Un primo risparmio formulabile è richiedere dispositivo e inode di `exe` con un unico `stat` per processo. Per eliminare i cicli di sottoprocessi conviene prima misurare K e G, poi confrontare un helper circoscritto mantenendo identità, seconda lettura, unicità e gestione delle sostituzioni.

## Tracciabilità

Il [riduttore](retrospective.py) fissa i due manifest della sessione privata. Il PRE ha un corpo di 10.682 B. Il POST genera lo stesso testo a parità di stato, la sua ricevuta verificata manca. La controprova statica estrae con AST le ricette fissate, sostituisce i valori di sessione con segnaposto, espande i due listener e le due mappature e distingue `$(NF-1)` di awk e l’aritmetica della shell dalle sostituzioni di comando. Il risultato sintetico ha la stessa lunghezza prima e dopo il legame della tupla, con caricatore di 507 B. Sono stati ricontati i casi (K,G) = (2,1), (27,4), (2048,1) senza eseguire il corpo shell. Per ripetere il rendering occorrono le ricette dell’archivio privato.

| Oggetto | SHA-256 |
|---|---|
| Corpo PRE registrato | `55c5d1e052b812a66e65f2d0512f4f84ab066cc2572ee8e20f70fd8ca3f25c86` |
| Caricatore PRE registrato | `6d5e7a916670f1efddb076e239307bb651226ba1afca2752988aef41cfc1a947` |
| Corpo sintetico | `9ca2524a84eece6e87d288d9a43300486d171a190ce82792c18ee6dd0c7ef371` |
| Caricatore sintetico | `049ec8df88a72618e6773324a9d8e44f00614592fa133e1586e8cdd0142d929d` |
| `wire.py` | `416e351bfe0e1288bafb9e1faa2db5bc23e0fb66aa73dc89ef6b898f3f2574e9` |
| `transport_body.py` | `599734a91f45a55a8e992bde16259a3f05d4981af501b2433106df92b3f2554b` |
| `ram-turn/listener.py` | `5dc76c831b424592699cf3671c98132faf1834faf55f9979bea0db8dce4d06c6` |
| `listener-v3/listener.sh` | `e8292b5ad806c5da074bb116ce894c359ba66c48436308b9b775c30ab5a3ca39` |
| `diagnostic-client-tree/client.py` | `586d0c8cf9ec1789528318025e899d14511514bc27d1e3e3b690a13e01c552e1` |
| `client_runtime.py` | `dc445c230c48c3dcac8f21b0f5116f5a1feb8e7b70cbfff142bfadd51cb53252` |
| `endpoints_runtime.py` | `39f71c7555759137b2eb2a11f60dc7e4323b739e0ac44959041a65d002a91a66` |
