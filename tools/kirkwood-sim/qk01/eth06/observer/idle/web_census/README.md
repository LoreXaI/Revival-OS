# Supervisione web autonoma, laboratorio offline

Il codice resta separato dalla p1. Il percorso misurato è quello con LAN privata stabile, porta 8443 senza bind esplicito, identità locale e listener già pubblicato. Il processo di supervisione rimane in vita. La sessione non include utenti, login o transazioni HTTPS.

## Riproduzione

Usare Python 3 e due checkout di sola lettura. `W` indica experimental/sys01-finalists a `ab2001cca92182ee5bfafc0fa1681532178173c1`, `SYS` indica experimental/sys-01 a `f4f1d65c42e7f3d81e6fda787e8acd41bd773411`. Impostare anche `E` alla directory wiki/docs/testing/evidence/eth06 del ramo simulatore. Da questa directory eseguire

```bash
export W SYS
python3 -B -m unittest -v
python3 -B web_recovery.py
python3 -B sensitivity.py "$E" "$E/web-supervision-v1/guest.json"
```

Per ripetere il censimento occorrono le dodici coppie originali di console ed eventi già archiviate in locale, con le directory near, offset e standby per ref, fan, web e both. Con ARCHIVE alla loro radice eseguire

```bash
python3 -B web_census.py "$ARCHIVE" "$SYS/wiki/docs/testing/evidence/sys-01/operational-v1/integrated.json" --b9 "$W" --sys01 "$SYS"
```

La traccia registra le nascite, gli eseguibili e le uscite. `slots` parte da 1 e `parent=0` identifica il supervisore. La mappa dei comandi e dei builtin deriva dalle sorgenti, dalle relazioni tra processi e dal percorso della fixture. La traccia non contiene gli argomenti. L'intervallo inizia dopo l'uscita di sleep e comprende l'uscita dello sleep successivo. Ogni figlio contribuisce con il proprio sum_exec_runtime al descheduling finale, escluso il tempo addormentato. I frammenti ai bordi e il genitore sono esclusi da queste somme.

## Avvio ARM926 senza uplink

Impostare ARMCC al compilatore arm-linux-gcc della toolchain Bootlin, P1 all'albero estratto contenente BusyBox e le tre librerie, QSYS a qemu-system-arm, ZI e DTB ai due ingressi QK-01 VersatilePB. Le impronte del kernel, del device tree, di BusyBox e degli script sono controllate in ingresso. Servono mkfs.ext4 ed una directory nuova in un percorso senza virgole. Il launcher usa un disco temporaneo in snapshot e un hub isolato con un solo adattatore. Eseguire esclusivamente il launcher Python, lasciando gli script guest nel filesystem virtuale.

```bash
export ARMCC P1 QSYS ZI DTB
python3 -B bench.py "$NEW" > guest.json
python3 -B sensitivity.py "$E" guest.json
```

Il ciclo interno di revival-observer-auto viene estratto dal file verificato e termina dopo uno sleep. PID 1 usa il proprio PID come figlio ancora vivo. Il corpo richiama network-native e revival-web-tls. Il digest usa un file opaco costante da 600 byte. Il guest non ospita un server. Prima del cronometro si caricano policy e script e si esclude il loro cambio di variante. La finestra contiene i controlli, lo sleep di 2 secondi e il costo dei contatori letti tramite builtin. Le creazioni sono il delta globale di processes del guest minimale. Il confronto usa la somma dei tick utime, stime, cutime e cstime di PID 1 con i figli attesi. L'ordine alterna quattro andate e quattro ritorni, a cache e kernel condivisi. Ogni variante deve restituire la selezione iniziale ad ogni giro. I tick e il digest della console dipendono dall'esecuzione.

Le verifiche funzionali seguono le misure. La sostituzione durante la raccolta avviene solo nella copia race, immediatamente prima del digest. Il codice di uscita atteso è 75. Il caso swapped sostituisce invece il file fra due letture complete. Il test di assenza dell'helper deve fallire chiuso. L'esperimento lascia il percorso lento e la gestione dei servizi nel firmware invariati. Mancano ancora prove con servizi reali, uscita selettiva dei processi, TLS bloccato, trial, provisioning concorrente, migrazione e recupero dopo stop sul pacchetto completo.

## Interpretazione

Il lettore C sostituisce solo web_load_autonomous_store nel ramo observer-cycle. Controlla directory e file, proprietario, modo, link, dimensione e lettura canonica e verifica di nuovo l'identità di auto-port. Per bind fuori dal percorso breve delega alla policy originale con uscita 3. La shell stat dipende dal formato esadecimale di BusyBox. La variante C richiederebbe un ulteriore eseguibile senza processo residente. Nessun recupero automatico è stato aggiunto.

Il modello di fase scorre passi di 10 ms con lavoro ipotetico di 0, 250 e 600 ms. Un guasto coincidente con il campione avviene subito dopo di esso. Il P95 usa il rango superiore. Le notifiche consegnate hanno 50 ms di ritardo ipotetico. Ogni gruppo è simulato separatamente. Una perdita di notifica ricade sul periodo di controllo. Un evento può solo anticipare una verifica. Nessun risultato stabilisce un limite al tempo di attesa dei processi.

La sensibilità CPU assume, solo per esplorare gli ordini di grandezza, che la frazione attribuita al web segua interamente il ciclo, che tutto il lavoro sia CPU e che il rapporto dei tick nel guest si trasferisca al NAS. Data la frazione di core r, il lavoro w in secondi risolve r = w / (2 + w). Con il rapporto di costo k e attesa d la nuova frazione diventa kw / (d + kw). Si tiene così conto del fatto che finire prima anticipa il giro seguente. Le quote del 25% e 75% sono scenari arbitrari, non estremi statistici. Il modello non calibra alcun parametro.
