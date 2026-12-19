# Samba ARM926 sulla root r4

**Esito funzionale positivo per le otto taglie.** Il limite lato server modifica la dimensione delle risposte e l'avanzamento locale. Il client mantiene in volo tutti i 16 MiB del file di prova. Per una verifica fisica terrei il riferimento 8 MiB e darei priorità a 256 KiB per il confronto applicativo e a 128 e 120 KiB per osservare la selezione del provider. Non consiglio un cambio di default sulla base del guest. La combinazione tra C2, READ da 8 MiB e implementazione incrementale rimane da misurare fisicamente.

## Perimetro

QEMU 10.2.1, VersatilePB, ARM926EJ-S, una CPU, 256 MiB, kernel 6.12.119-arm926-md-lab SHA-256 `2c0e1ba396acbaff5b01d05bbde7bfcb185c194026034667d1f4860631116819`. Root r4 del banco SHA-256 `65c00ffdad2cb00efa58563571c1eae24d9935d3dbcceafa3640c78368f345fc` verificata prima dell'avvio e dopo le prove. Snapshot temporanei con root in sola lettura, stato e RAID1 ext4 sintetici. Il controllo termico usa la fixture del banco r3. La rete di test QEMU usa solo inoltro locale ristretto. Il guest dichiara `/sys/bus/pci/drivers/8139cp`, verificato nella console del guest. Il percorso Ethernet C2, l'acceleratore CESA, le IRQ Kirkwood e i tempi dei dischi del NAS restano fuori dal modello. Nessuna operazione di rete verso il NAS e nessuna modifica alle sue impostazioni.

Server Samba 4.22.11 e client nativo `smbclient` 4.23.6 con protezione encrypt, taglie I/O e timeout predefiniti. Il wrapper prepara la share sintetica data con cifratura obbligatoria. In ogni serie cambia esclusivamente `smb2 max read`. Confronto di template ed effettivo tramite testparm, 8192 crediti configurati. Nuova connessione di negoziazione separata per ogni variante, SMB 3.1.1 con firma obbligatoria, WRITE e TRANS di 8 MiB. Il listener diagnostico passa l'indirizzo del guest nel file invece dell'identica opzione da riga di comando del wrapper. Verifica del resto del file effettivo e delle mappe delle librerie. Tutte le serie includono il ritorno al template iniziale.

Sono stati ammessi **78 GET completi da 16 MiB**, 1248 MiB verificati con SHA-256 e zero timeout. Sono nove GET isolati, 32 misti più un controllo di ripristino, nove nel fallback del wrapper e 27 con i tre launcher di laboratorio. Nei primi nove il contenuto è zero. I rimanenti usano la fixture deterministica non uniforme con hash `745daafd6dd42ebd4cfdb44b04cf756ab60fff3dcf7af638ddd8ea8847addfbb`. Si tratta di download, senza qualifica delle scritture o del percorso CIFS del kernel.

## Framing, crediti e provider

Il [riepilogo del traffico](smb-server-data/smb-arm926-read/wire.json) contiene lunghezze e conteggi ottenuti dal riassemblaggio TCP della serie isolata. I nove NEGOTIATE reali confermano AES-128-CCM, AES-128-CMAC, firma obbligatoria e i tre massimi. Si osservano transform in entrambe le direzioni. OriginalMessageSize esclude i 52 B del transform esterno e include 80 B per la risposta READ singola. Il conteggio esclude i controlli. Somma dei payload ricostruiti, lunghezze dei callback lato client e conteggi delle chiamate lato server concordano fra le rispettive serie. L'associazione è tra istogrammi di taglia, senza correlazione puntuale fra connessioni distinte.

| READ | Messaggio completo B | READ per GET | Chiamate encryptv2 dati/MiB | Picco READ client | Crediti addebitati | Saldo minimo |
|---|---:|---:|---:|---:|---:|---:|
| 8 MiB | 8.388.688 | 2 | 0,125 | 2 | 256 | 7936 |
| 2 MiB | 2.097.232 | 8 | 0,5 | 8 | 256 | 7936 |
| 1 MiB | 1.048.656 | 16 | 1 | 16 | 256 | 7936 |
| 512 KiB | 524.368 | 32 | 2 | 32 | 256 | 7936 |
| 256 KiB | 262.224 | 64 | 4 | 64 | 256 | 7936 |
| 128 KiB | 131.152 | 128 | 8 | 128 | 256 | 7936 |
| 120 KiB | 122.960 | 137 | 8,5625 | 137 | 273 | 7919 |
| 96 KiB | 98.384 | 171 | 10,6875 | 171 | 341 | 7851 |

A 120 e 96 KiB l'ultima risposta contiene 65.616 B, pari a 64 KiB di dati e 80 B di intestazione. Il costo dei crediti è arrotondato per ciascun READ. Il picco osservato tra invio e callback sul client è 16.777.216 B a ogni taglia, con zero controlli bloccati per crediti. Il picco non misura la coda del server. Su questo file corto tutti i READ vengono inviati prima del primo ritorno. A 8 MiB in entrambi i GET con tracciamento del client il secondo callback precede il primo. L'ordine di consegna al file locale resta corretto. [Trace client ridotte](smb-server-data/smb-arm926-read/credits.tsv) · [Avanzamento isolato](smb-server-data/smb-arm926-read/screen-summary.tsv).

**Fallback del wrapper.** Con la policy CESA richiesta sul solo stato usa e getta, il wrapper seleziona `software (verified CESA transport absent for this kernel)`. Sono stati verificati `/usr/sbin/smbd`, la mappa `/usr/lib/libgnutls.so.30.42.0` e nove copie integre. La scelta avviene prima dell'uso di un trasporto CESA. Non simula il fallimento di una richiesta sul silicio.

**Launcher diagnostici separati.** Gli eseguibili stock, gather e stream96 già disponibili usano il demone privato della root r4, la libreria `/usr/lib/revival/samba-cesa/libgnutls.so.30` e le sonde originali. Stream96 usa CCM incrementale software di Nettle. Il blocco interno da 96 KiB è costante e indipendente da READ. Le 27 copie di questo confronto hanno solo SMB. L'API esterna e la sonda TX concordano per taglia, esito e numero di chiamate. Il conteggio complessivo, inclusi messaggi piccoli e controlli, varia fra le copie ed è separato da quello dati in [providers.tsv](smb-server-data/smb-arm926-read/providers.tsv).

| READ | Copie esplicite gather B/MiB | Richieste allocazione gather/GET | Spazio logico gather B/chiamata | Spazio logico stream96 B/chiamata | Chiamate interne stream96/MiB |
|---|---:|---:|---:|---:|---:|
| 8 MiB | 2.097.172 | 6 | 8.388.736 | 232 | 11 |
| 2 MiB | 2.097.232 | 24 | 2.097.280 | 232 | 12 |
| 1 MiB | 2.097.312 | 48 | 1.048.704 | 232 | 13 |
| 512 KiB | 2.097.472 | 96 | 524.416 | 232 | 16 |
| 256 KiB | 2.097.792 | 192 | 262.272 | 232 | 20 |
| 128 KiB | 2.098.432 | 384 | 131.200 | 232 | 32 |

Per i sei casi riportati stream96 registra zero copie esplicite e zero richieste di allocazione nel livello osservato. A 8 MiB per messaggio gather registra 16.777.376 B di copie, tre richieste di allocazione e una chiamata al provider. Stream96 registra 88 chiamate interne. Il contatore di spazio riguarda il livello vettoriale, esclude il resto del processo e non rappresenta RSS. Gather è la replica strumentata esistente. Nel launcher stock i dati interni di allocazione e copia sono indisponibili. Il banco sintetico ARM storico ha misurato la coincidenza stock/gather a 8 MiB.

**Soglia di 131.072 B.** READ 128 KiB produce 131.152 B e rientra in stream quando si usa stream96. READ 120 e 96 KiB risultano `small` in tutti e tre i launcher, incluse le code finali. La delega al percorso ordinario è confermata, l'uso del CESA fisico rimane da misurare. `NA` nel TSV indica una misura interna non disponibile o una coda assente.

## Concorrenza

La [matrice mista](smb-server-data/smb-arm926-read/mixed-summary.tsv) usa il wrapper software ordinario. NFSv3 TCP è montato internamente al guest con i parametri della fixture di progetto, rsize 32 KiB. Il lettore privato apre in O_DIRECT un file distinto da 16 MiB, scorre ciclicamente blocchi da 1 MiB e confronta ogni byte con la sorgente indipendente. L'offerta limitata attende 125 ms fra partenze quando possibile. La misurazione comprende anche lavoro del client NFS sullo stesso ARM926. I file possono essere in cache sul server. L'intervallo NFS usa il clock del guest appena prima e dopo il GET, con margine per la risoluzione di uptime. I byte interni riguardano operazioni intere. La misura del GET usa il clock monotono host e campionamento a 100 ms. Le due finestre differiscono, quindi non sommo le velocità. Le letture dei membri durante check sono confermate dai contatori settoriali. Nessun tuning dei limiti MD ereditati 1000 e 200000 KiB/s.

Ogni cella indica **MiB/s SMB e massimo intervallo senza progresso osservato in secondi**, incluse le estremità. Una sola copia per cella, ordine dei carichi ruotato, taglie in sequenza. Sono verifiche funzionali. I tempi dipendono anche dal carico dell'host e dalle sonde.

| READ | NFS 8, idle | NFS libera, idle | NFS 8, check | NFS libera, check |
|---|---:|---:|---:|---:|
| 8 MiB | 8,879 / 1,702 | 3,330 / 4,404 | 4,099 / 3,503 | 2,386 / 6,406 |
| 2 MiB | 9,402 / 1,502 | 3,262 / 3,604 | 4,320 / 2,903 | 2,422 / 5,505 |
| 1 MiB | 8,879 / 0,601 | 3,330 / 2,202 | 4,207 / 1,101 | 2,459 / 3,203 |
| 512 KiB | 4,844 / 0,401 | 1,615 / 1,101 | 2,131 / 1,402 | 1,220 / 2,102 |
| 256 KiB | 9,402 / 0,201 | 3,475 / 0,501 | 4,440 / 0,401 | 2,578 / 0,901 |
| 128 KiB | 9,401 / 0,201 | 2,960 / 0,501 | 3,898 / 0,401 | 2,283 / 0,701 |
| 120 KiB | 9,401 / 0,201 | 3,074 / 0,501 | 3,996 / 0,401 | 2,131 / 1,101 |
| 96 KiB | 8,411 / 0,201 | 2,906 / 0,501 | 3,805 / 0,401 | 2,160 / 0,701 |

Nelle 32 celle NFS ha verificato 6351 MiB, con 5601 MiB di letture interamente interne alle finestre. Entrambi i membri risultano attivi ai due estremi delle 16 celle con check, con mismatch e degraded pari a zero. Si tratta di tratti di check, senza attestazione di verifica completa dell'array per ogni cella. A 512 KiB tutte le durate sono anomale e aumentano anche i byte concorrenti osservati. Un solo passaggio non isola l'effetto del parametro. La combinazione 256 KiB ha qui pause contenute e throughput favorevole. Manca una replica bilanciata su silicio.

Il primo guest misto di qualifica ha riutilizzato i membri virtuali in sequenza. A 120 KiB il check è terminato fra gli estremi di una copia, con digest corretto. Escluso l'intero blocco 120 KiB di quell'avvio. Ripetuti 120 e 96 KiB su una nuova coppia sintetica e verificato il ripristino. Il riepilogo conserva i primi sei livelli del primo banco valido, gli ultimi due ripetuti e il ritorno al default. Pilota preliminare e prove interrotte nella predisposizione di NFS e della FIFO di controllo dei launcher restano esclusi.

## Riproduzione e limiti

Riutilizzare le [fixture di avvio e servizi](../../../buildroot/full-system/test-release-qemu.py) e il [banco dei protocolli dati](../../../buildroot/full-system/test-data-write-services-qemu.py). Sul guest ARM926 avviare un RAID1 sintetico, usare file di fixture indipendenti per SMB e NFS e verificare lo stato MD agli estremi. Cambiare esclusivamente `smb2 max read` fra le celle, riconnettere il client, verificare la negoziazione e confrontare ogni trasferimento con il digest della fixture. La serie software ordinaria e quella con i launcher diagnostici sono separate. Le evidenze pubblicate sono riduzioni dei campioni e riepiloghi anonimi. Una nuova esecuzione richiede il materiale di laboratorio e, per la verifica del framing, una nuova cattura autorizzata.

Il [banco fisico C2](kernel-mv643xx-c-series-results.md) usa un controller diverso dal guest e conserva il limite da 8 MiB. L’esito in emulazione consente di selezionare le taglie per un nuovo confronto, senza dimostrare un beneficio prestazionale combinato con C2, coalescenza o CESA.
