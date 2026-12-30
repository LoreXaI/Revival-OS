# RX2 · CB128 sul driver H3 con selezione per porta

La [patch autonoma](cb128-runtime.patch) si applica al driver H3/96 di Linux 6.12.119, senza i delta precedenti. Richiede il [controllo RX2](../rx2/gate.inc) incorporato nello stesso kernel. La controprova software autorizza a confrontare FULL e PREFIX in una composizione diagnostica. Restano da qualificare la composizione completa, la coerenza fisica sul 6282 e il costo del percorso spento. Nessuna promozione.

[Contratto DMA](../ownership/dma.md) · [Varianti statiche e copia ARM](../dma/README.md) · [Risultato e impronte](result.json)

## Come leggere la prova

La selezione è spenta all'avvio. Per MTU 1500 e budget positivo il driver legge il profilo una volta per chiamata a `rxq_process`, al massimo 16 descrittori nel profilo H3. Sul solo dispositivo selezionato, 31 abilita FULL (1), 32 PREFIX (2). In assenza di corrispondenza o con valore interno fuori intervallo rimane il percorso ordinario. La configurazione spenta mantiene la lettura del selettore e la gestione dei buffer parcheggiati. Per misurare il suo costo occorre anche il riferimento H3 puro.

Il predicato e la copia sono quelli delle varianti statiche. Per descrittore singolo integro da 20 a 128 B inclusi, finestra da 1536 B allineata e senza uso delle riserve, la copia ha lunghezza `byte_cnt - 6`. La sincronizzazione CPU parte dalla base e copre 1536 B in FULL oppure `ALIGN(byte_cnt, 32)` B in PREFIX. La sincronizzazione verso il dispositivo resta completa. Il buffer originale rimane mappato e attende il normale credito di refill in ordine, anche dopo disarmo e dietro un buco per errore di mappatura o allocazione. La rinuncia mantiene il rilascio integrale della mappa. A coda ferma il teardown include tutti i parcheggiati.

Il driver aggrega gli ingressi per chiamata attiva con almeno un descrittore consumato. `seen` include gli errori, `eligible` precede l'allocazione, `copied` conta le copie concluse. La differenza fra gli ultimi due conta i ripieghi. I conteggi comprendono altri pacchetti brevi oltre agli ACK. La lettura dei tre atomici non forma un'istantanea indivisibile. Usare bordi a traffico quieto, verificare profilo e ifindex, chiudere il proprietario prima di riarmare. Un cambio in corso di elaborazione conserva la selezione iniziale fino al termine della chiamata.

## Durata del riferimento

Il gate cerca l'indice sotto RTNL con `__dev_get_by_index` e pubblica il puntatore in prestito prima dello sblocco. Un riferimento trattenuto con `dev_get_by_index` fino alla chiusura utente può prolungare l'attesa di unregister. In Linux 6.12.119 vedere `net/core/dev.c`, funzioni `netdev_wait_allrefs_any`, `unregister_netdevice_many_notify` e `synchronize_net`. Il notifier ritira il puntatore sotto lo stesso lock usato dalla lettura dello stato. Discesa amministrativa, cambio MTU o nome e unregister invalidano il profilo con U32_MAX. Lo stesso file aperto non può riarmare. La chiusura azzera la selezione e attende i lettori di rete prima del nuovo proprietario, anche dopo invalidazione. Il periodo di grazia riguarda i lettori CPU. Il riarmo dei descrittori e lo spegnimento DMA rimangono responsabilità del driver.

La sola perdita di carrier, il watchdog e lo shutdown non garantiscono disarmo. Scartare la misura su questi eventi o su variazioni di porta, interrompere il carico e chiudere il proprietario. Verificare lo stato reale anche dopo un ritorno zero dal cambio MTU, che H3 può restituire se la riapertura fallisce. Lo shutdown esegue reset, la prova distingue il successivo stop con rilascio delle mappe.

## Evidenza e limiti

Il [replay](replay.py) riusa le ricette e il corpus statici sulla base `6e38bb38` con driver H3 `8686333b` e oggetto `79f6b2c8`. Verifica anche l'inversione della patch. Due esecuzioni hanno prodotto lo stesso JSON e lo stesso oggetto ARM `eebbb8d8`, text 22.232 B (+788 B sul driver H3). Gli offset esadecimali delle chiamate sono nel JSON. Il corpo di copia coincide byte per byte con quello dei 14.061 casi ARM precedenti. Nessuna nuova esecuzione ARM.

- [Driver su host](fixture.c) con UBSan, corpi estratti e sostituzioni di MMIO, stack e DMA. Su ciascuno dei tre modi gli aggregati coincidono con la variante statica corrispondente. In ciascun modo attivo si contano 29.907 descrittori, 9.316 idonei, 8.989 copie e 327 ripieghi. Il corpus consuma un descrittore per chiamata utile.
- 288 casi cambiano o confermano il valore presso ciascuna delle 16 posizioni, con arresto o ripresa. Sei casi aggiungono link, watchdog, shutdown e cambio MTU. Su questa parte 6.659 mappe e altrettanti rilasci. Il replay controlla l'ordine nel sorgente di open, stop, reset e start. Ne sostituisce le operazioni in esecuzione e usa il vero `rxq_deinit`. Otto mutazioni della sola fixture sono respinte per il motivo atteso.
- [Gate su host](gate.c) con il codice CB di RX2, tre esiti di inizializzazione, 13 rifiuti, 16 invalidazioni su due porte e due modalità, 20 passaggi per l'attesa di fine lettori. Esclusi i percorsi file e pagina. I controlli sono sequenziali e simulano lock, notifiche e attese. Non provano race reali, NAPI completo, ordine sul bus, visibilità della cache, assenza di pacchetti concorrenti o correttezza dell'hardware.

## Riproduzione

Dalla directory corrente il controllo pubblico verifica gli ingressi versionati, l'estratto del gate e gli invarianti del risultato.

```sh
python3 -B replay.py --verify
```

Per rigenerare il risultato servono il deposito privato di ETH-06 e HR-SOFTIRQ-01, gli strumenti della [ricetta DMA](../dma/README.md), un compilatore host con UBSan e uno scratch vuoto eseguibile. Impostare LAB alla radice degli archivi privati.

```sh
D="$LAB/eth-06/a/napi96/a"
H="$LAB/hr-softirq-01/a/target/src"
TMPDIR=$(mktemp -d /dev/shm/rx2-dma.XXXXXXXX)
export TMPDIR
nice -n 19 python3 -B replay.py "$D/driver.c" "$H" "$D/obj" "$TMPDIR/run" > "$TMPDIR/report.json"
cmp result.json "$TMPDIR/report.json"
```

Per tornare alle sorgenti H3 invertire questa patch e rimuovere separatamente il controllo RX2 dalla composizione. Il replay confronta il driver ripristinato con quello di partenza byte per byte.
