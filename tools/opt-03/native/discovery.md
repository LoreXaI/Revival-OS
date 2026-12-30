# SUPERVISE-NATIVE · Discovery

Sulla candidata 1.91 N256, [discovery.c](discovery.c) dimostra il caso
ordinario in cui `revival-discovery refresh` lascerebbe invariati i due
annunci già pubblicati. Il valore 1 vale soltanto per il controllo in
corso. Incertezza, cambiamento, contesa o lavoro necessario restituiscono 0.
Il supervisore decide il ripiego completo nella shell originale.
Il codice di laboratorio non modifica i servizi della candidata.

## Contratto

Il chiamante mantiene il lock del controllo, le ammissioni, l'identità
della radice e degli eseguibili e la verifica che Discovery sia eseguibile.
Il riferimento è `buildroot/full-system/revival-supervise`, righe 66–125,
con `buildroot/full-system/discovery/revival-discovery` e
`discovery-smb-listening.c`. Sul ripiego conservare la scadenza TERM di
10 secondi, l'ulteriore secondo prima di KILL e la chiusura di FD 8 e 9
verso il launcher. Avvio, arresto, modifiche, rimozioni e ricarica SIGHUP
restano allo script. Il prototipo shell descritto nel
[primo replay](../discovery/README.md) resta separato.

La funzione richiede entrambe le pubblicazioni e lo stato ordinario.
Il lock già esistente in `/run/revival-discovery/lock` deve essere un file
regolare, singolo, 0600, vuoto e di proprietà attesa. Il controllo usa
`flock(LOCK_EX|LOCK_NB)`, verifica l'identità del file e chiude il
descrittore prima di restituire il risultato. Evita la creazione e il
troncamento del lock. I tempi del lock possono quindi differire da quelli
lasciati dalla redirezione della shell. Il protocollo usa l'esclusione,
senza consultare quei tempi.

## Prove richieste nel percorso positivo

- Record LAN canonico per eth0 o eth1, protocollo previsto, IPv4 privata
  o link-local, carrier attivo, indirizzo primario confermato da
  `SIOCGIFADDR` e nome host valido. L'ioctl è locale e non invia pacchetti.
  Gli indirizzi secondari passano alla shell, che esamina l'elenco completo.
- Identità della rete coerente con `current` e contenuto completo atteso di
  `avahi.conf`, `smb.service` e `https.service`. Il confronto integrale
  è più selettivo del controllo della singola riga nella shell.
- SMB richiede due letture concordi del PID gestito. Il descrittore della
  directory del processo resta aperto durante la ricerca. L'eseguibile
  coincide prima e dopo con smbd ordinario, CESA o S1. Una riga LISTEN
  sull'IPv4 esatta e porta 445 deve corrispondere al link socket di un
  descrittore del processo. È la prova dell’helper della candidata.
- HTTPS richiede endpoint regolare 0644 con unico link, al più 96 byte,
  interfaccia e indirizzo coerenti, cinque campi e porta 1024–65535.
  Anche il valore `-` è ammesso per l'alias. La stessa scansione IPv4
  deve trovare il listener sulla porta corretta con l'UID non nullo di
  `revival-web`. Si usa il file account, coerentemente con
  `passwd: files` nella radice di riferimento. Il limite è di 256 voci
  account, 1024 righe TCP, quattro tentativi di attribuzione del socket
  SMB e 1024 voci di directory per tentativo. Il primo riscontro positivo
  di entrambi gli ascolti consente di terminare la scansione.
- Avahi e WSDD2 richiedono ciascuno il PID registrato e l'identità del
  rispettivo eseguibile per dispositivo e inode. Lo script usa
  `start-stop-daemon -S -b -m` e non contrattualizza PPID o generazione.
  La prova riguarda la decisione dello script. Restano fuori dal suo
  significato la risposta sulla rete, l'autenticazione e il traffico.
- Controlli finali sui metadati dei file, indirizzo, carrier e hostname
  riducono la finestra di incertezza. Non costituiscono un'istantanea
  atomica di rete, procfs e filesystem. Uno stato che cambia dopo la
  verifica resta competenza del normale ciclo successivo.

## Replay senza banco

Dalla radice del checkout servono Python 3, GCC, patch, BusyBox host e
le utilità locali del [replay Discovery](../discovery/README.md). Per
ARM indicare il compilatore Linux ARM con libc statica e qemu-arm.

```sh
python3 -B tools/opt-03/native/discovery_test.py
python3 -B tools/opt-03/native/discovery_test.py --arm-cc "$CC" --qemu "$QEMU"
```

[discovery_test.py](discovery_test.py) ricava i file pubblicati dallo
script di riferimento in una directory temporanea, con rete, procfs,
identità, avvii e segnali simulati. `seed(root)` accetta una directory
vuota. Il prefisso `SN_ROOT` non vuoto indica solo questa fixture, con
proprietario e gruppo dell'utente di prova e indirizzo da
`sys/class/net/ethX/ipv4`. Nella compilazione ordinaria il prefisso è
vuoto e i controlli richiedono root.

Esito per ciascuna architettura, host e ARM926 in qemu-user, 10 casi
positivi e 84 ripieghi. [discovery_test.c](discovery_test.c) controlla
il riuso del primo descrittore libero e permette la sostituzione atomica
di nove diversi record durante la prova SMB. Il replay comprende lock
occupato, cambi LAN e UID, endpoint anomali, eseguibili estranei,
annunci alterati, FIFO, input troncato, 256 righe TCP aggiuntive, perdita
dell'ascolto SMB e ritorno con la shell. Le prove non attivano demoni
o connessioni. Nel caso sano la funzione C non crea processi. Restano i
costi delle verifiche locali e del chiamante. Il tempo sul Kirkwood e il
comportamento dell'ioctl reale richiedono verifiche distinte.
