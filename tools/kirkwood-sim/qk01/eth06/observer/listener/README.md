# ETH-06 F0 · Master Samba e controllo dei client

Prototipo C per H3 stock S1 con due listener, in quiete oppure durante un GET privato. Verifica funzionale host su dati sintetici. Il codice non avvia servizi, non crea processi e non apre socket. Non esiste un profilo implicito senza listener. Il chiamante attesta la radice e il contesto, conserva le firme attese stabilite prima del campione ed esegue le fasi precedenti e successive della salute.

## Interfaccia

`listener_check(rootfd, &cfg)` riceve in prestito il descrittore della radice e una configurazione immutabile. `address_hex` è il campo IPv4 Linux con otto cifre esadecimali maiuscole, `scope` identifica la directory temporanea ammessa dal banco, `prod` e `listener` sono firme decimali canoniche PID:inizio:inode dei due master. L'inizio è espresso in tick dalla partenza. `fd_limit` è il limite esplicito per ciascun master. Il valore 64 è solo una scelta della fixture.

* `LISTENER_FAIL` arresta allo stadio listener. Si richiedono PID gestito corrente, due righe LISTEN IPv4 univoche per indirizzo e porta 445 e 1445, inode attesi, eseguibili esatti e riscontro degli FD su entrambi i master. Il master privato deve avere il nome previsto, coincidere con il proprio gruppo ed esporre la libreria GnuTLS della configurazione. Il riscontro in maps è per sottostringa come nella shell e non certifica il provider in uso.
* L'enumerazione dei processi verifica gruppi e presenza dei master. L'alias privato deve appartenere al gruppo del master privato. Un processo smbd non deve appartenervi. Si consultano comm in stat, nome base di argv0 e del link exe. Per il nome privato di quindici caratteri, il solo comm troncabile segue il riscontro su argv1 della BusyBox di riferimento. Se cmdline è vuota è prevista l'assenza del link exe per thread kernel o zombie. L'uscita di un altro PID durante il controllo è tollerata solo se ne viene confermata l'assenza. Ogni altro errore di lettura interrompe lo stadio. Si rilegge infine il PID gestito.
* `CLIENTS_FAIL` arresta allo stadio client. Si verifica nuovamente la tabella TCP IPv4 inclusi gli inode dei listener. Sono vietati client ESTABLISHED sulla porta 445 sia IPv4 sia IPv6. TCP6 è facoltativo solo se assente. Come nel controllo di origine sono consentite le connessioni private sulla 1445. Il campionamento separato della quiete resta necessario per verificare l'assenza di connessioni sul listener privato in quello scenario.
* `LISTENER_OK` autorizza soltanto la prosecuzione dei controlli. Bootstrap, sequenza, scadenze, precauzioni sull'origine della radice e risposta al supervisore restano responsabilità del lettore salute. Non esporre i dati letti da cmdline o le firme nella telemetria pubblica.

## Differenze e limiti

Il controllo C effettua una passata per entrambi i gruppi, anziché due invocazioni di pidof. I nomi si basano sul sorgente locale BusyBox 1.37.0. Si rifiutano troncamenti ambigui di argv0 o di argv1 quando necessario, input non canonici, errori di accesso non riconducibili a sparizione del processo e righe incomplete. Il censimento richiede che entrambe le firme siano ancora presenti. Gli errori della funzione FD sono sempre propagati. Questi arresti e le letture ripetute possono produrre esiti differenti dalla shell storica. I campioni non sono atomici. Una transizione fra osservazioni può sfuggire.

Il budget di enumerazione è 2.048 chiamate readdir incluso il controllo di fine directory. I file TCP e maps hanno ciascuno un limite di 1 MiB e 4.096 righe. Le righe TCP devono entrare in un buffer di 1.024 byte, quelle maps in 2.048. Stat è limitato a 4.095 byte, cmdline legge un prefisso di 1.023 byte. Il limite FD va da 1 a 1.024. I limiti sono arresti di prudenza del prototipo, da qualificare prima dell'impiego sul banco. Nessun tempo massimo di completamento è garantito. Mancano ancora prove su processi reali, concorrenza, visibilità dei thread, BusyBox esatta del sistema e costo di monitoraggio complessivo.

## Riproduzione

Eseguire nella cartella con compilatore host C11 e Python, passando il percorso relativo della copia FD v3. Il test usa una radice temporanea nuova con marcatore e verifica due volte ogni caso sullo stesso descrittore. I link exe contengono le stringhe dei percorsi attesi, sono letti con readlinkat e non vengono seguiti. Le tabelle TCP sono sintetiche. Non vengono interrogati processi o interfacce di rete reali.

```sh
python3 -B test_listener.py ../fd | cmp - result.txt
sha256sum -c SHA256SUMS
```

68 casi host comprendono le due firme, listener privato con o senza GET, client gestito IPv4 e IPv6, forme ambigue e troncate, limiti, inode discordanti, processi rinominati, gruppi errati e sparizione dei master. Per comporre altre fixture, importare `create_listener(root)` da `listener_fixture.py`. I PID aggiuntivi sotto la stessa radice richiedono stat, cmdline e, per i processi utente attivi, il link exe. Il PID del guardiano e il frame della prima risposta sono fuori da questa fixture.

## Fonti e impronte

* `isolate.py` righe 19–72, SHA-256 `b0a1e75af6cae0d6ff71a3772ab6d56d2f60ca2367a69340e545f88d3ed5436c`. Corpo originario e firme dei due master. La sostituzione S1 dell'eseguibile gestito è prevista dall'adattatore del banco H3.
* `compare-mac.py` 138–154, SHA-256 `971bb94d2d8b577cd67d16a646252ce52abe50e4247dc490bb283b299087bc15`. Ordine listener e client nel controllo salute.
* Oracolo cat sintetico del gruppo A, SHA-256 `448976f796ae1754d96cffbb376374c403b5acd7bc30d69d65fe9f59734b32c3`. La nuova fixture sostituisce le liste PID simulate con un albero di file e conserva i due insiemi di 16 descrittori a riscontro finale.
* BusyBox 1.37.0, `libbb/find_pid_by_name.c` e `libbb/procps.c`, rispettivamente SHA-256 `9c3dca219c32dbe8972fb57c45e9fe6a084e0546d5b222d350d504cfe41be220` e `070633eba0b4dfe7f9ee29f02dd1ace6f368acdbe5802c7b1ea570aa2873e70c`. Riferimento di semantica, senza attestazione del binario avviato.
* FD v3 usato dai test, `listener_fd.c` SHA-256 `01fe046256025822f2a09dd5c8a573261a1865ae6d3a3dcacaf0115d118fd6c8` e `listener_fd.h` SHA-256 `3300d9edabdf453e7dd78e26528ddf2baafc6aa529ddbffb877aa4ffc41f1b97`.
