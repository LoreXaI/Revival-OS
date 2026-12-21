# SYS-01 · Censimento temporaneo dei descrittori per il banco

Il limite di 25 s comprende la chiusura delle due guardie. Un censimento a riposo del gruppo di prova da 68 descrittori e cinque socket richiede almeno 73 letture di link. La shell lancia ripetutamente readlink. Questo lettore riunisce le stesse operazioni in un processo per istanza. Il costo su H3 rimane da misurare. Nessuna modifica al servizio Samba, al guardiano C o al firmware.

## Contratto

Il chiamante mantiene i lock, i controlli del gruppo, le firme iniziali, l'attestazione di file e mappature, l'assenza di sessioni estranee, le verifiche di cifratura e l'ordine dei campioni.

- `listener PID INDIRIZZO:PORTA ESEGUIBILE` emette una sola riga `pid:start:inode` per l'unico socket in ascolto sull'indirizzo IPv4 esadecimale di procfs. Le due porte ammesse sono 445 del servizio ordinario e 1445 dell'istanza RAM. Riuso del [lettore FD](../fd/README.md) per enumerazione completa e ricerca in ordine lessicografico. Al primo riscontro richiede una seconda lettura uguale. Un link illeggibile incontrato prima della conferma arresta la prova.
- `fds PID START ESEGUIBILE` vale solo per il gruppo di laboratorio. Visita tutti i descrittori e conferma ogni socket due volte. Richiede lo stesso elenco di nomi al termine e controlla identità di processo ed eseguibile ai bordi. Restituisce il numero di descrittori seguito dagli inode dei socket separati da spazi e da un LF finale. Il massimo è 21.509 B per 1.024 descrittori con tutti gli inode a 20 cifre. Nel campione attivo resta a carico del chiamante il trattamento storico dei campi di conteggio e RSS.
- Il chiamante verifica l'impronta del programma prima dell'uso, scarta l'intera risposta su errore, dati incompleti o fuori contratto e verifica rimozione e ripristino. Nessun recupero automatico tramite la vecchia shell. Le verifiche ai bordi non forniscono una fotografia atomica.
- Il binario di banco usa solo procfs reale e percorsi degli eseguibili previsti. Il binario di test richiede un albero sintetico assoluto. Le mutazioni entrano solo nei test compilati con l'intercettore di readlinkat. Nessuna operazione di rete.

## Riproduzione

Richiede Python 3, GCC, dash, BusyBox ash, compilatore ARM Linux EABI5 con libc statica e qemu-arm. Usare ARM_CC e QEMU con i percorsi dei relativi eseguibili. Con la toolchain Buildroot del laboratorio, dalla cartella del test eseguire

```sh
set -eu
sha256sum -c SHA256SUMS
sh verify.sh > replay.json
cmp replay.json regression.json
```

Per una verifica con toolchain diversa conservare separatamente il risultato e confrontare anche l'impronta dell'eseguibile. Un cambio di binario richiede nuova qualifica. [verify.sh](verify.sh) compila il profilo device senza eseguirlo. I programmi di prova per host e ARM926 operano su file sintetici.

Il [risultato](regression.json) comprende 124 casi statici per implementazione, 13 casi con e senza mutazioni per architettura e 40 casi worker su host. I limiti aggiuntivi della tabella TCP sono 4.096 righe e 2.047 byte per riga, LF finale incluso e obbligatorio. Superarli invalida la lettura anche se la shell continuerebbe. La modalità worker rifiuta pure inode non canonici, percorsi troncati e variazioni osservate durante il censimento. Nessun dato di throughput o qualifica sotto carico deriva da questa suite.

## Controlli fisici senza GET

Il [replay](replay.py) legge gli estratti pubblici del secondo esame, della quiete in rotazione e delle due finestre senza lettura Samba. Per queste ultime la sigla C indica il controllo temporale. Entrambe usavano il censimento shell e le guardie C. Nessuna delle due ha utilizzato il nuovo lettore compilato.

Da qk01 eseguire

```sh
python3 -B -m eth06.observer.census.replay ../../../wiki/docs/testing/evidence/eth06
python3 -B -m unittest eth06.observer.census.test_replay
```

Gli intervalli sono limiti di visibilità della cache rispetto alla fine del comando. Il replay ricostruisce le due quieti senza aggregare le calibrazioni, verifica gli intervalli comuni, riconta i descrittori e mantiene distinti i margini all'arresto e il tempo di chiusura. Una variazione di contatori o di stato va esaminata nel suo lotto. Nessun aggiornamento dei coefficienti.

Nel controllo con negoziazione il GET successivo deve partire da un nuovo riferimento della stessa istanza. Confrontare con il nuovo riferimento anche gli inode dei socket e le identità dei processi. Un numero assoluto di descrittori ricavato da un altro avvio non sostituisce questo controllo.
