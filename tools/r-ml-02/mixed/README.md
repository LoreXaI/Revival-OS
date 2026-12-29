# R-ML-02 · Carichi concorrenti e integrità in loopback

Esperimento secondario a dose uguale nel guest Linux 6.12.119 ARM926 UP, HZ 100, PREEMPT_NONE, RAM 256 MiB, senza interfaccia di rete esterna. Il [piano](PLAN.md) precede gli esiti. Per trasferire una scelta sul NAS rimangono indispensabili le comparative fisiche. Nessuna modifica al firmware. Sono riusati la matrice FIEMAP, il worker e il riduttore di R-ML-01, la verifica dei moduli e i servizi di RAID1-OPT-01. Base 877b5ef9f40f741ed0ed07fb0ba9ff4078f9bb2d, Metodo 1.1 di main 9b23c442bbd9886ce3a7eca41c83107bad93c1a0, [impronte dei binari](../transfer.sha256).

## Ricalcolo numerico senza guest

Dalla directory corrente, Python 3.11 con pexpect importato dal runner. Il primo file contiene l'estratto con i contatori e le impronte delle console. Il secondo si ricava interamente dal primo. Per ripetere anche l'estrazione occorre il deposito privato.

```sh
set -eu
E=../../../wiki/docs/testing/evidence/r-ml-02/v1
python3 -B report.py "$E/mixed_samples.json" | cmp - "$E/mixed.json"
MIXED_SAMPLES="$E/mixed_samples.json" python3 -B -m unittest test_mixed
```

Per una nuova esecuzione su PC libero seguire local/BUILD.md e il coordinamento del laboratorio. Usare l'albero privato dei due helper già verificati. Il runner crea le sole immagini sintetiche in directory nuove, controlla il modulo e la nota di build, rifiuta hash e ABI errati, verifica l'array prima e dopo e spegne il guest. Al termine le immagini temporanee vengono rimosse e rimangono start.json, console ed end.json. L'attuale serie ha usato nice 19 e affinità 4,5, con possibile attività di altri guest su core distinti. I tempi dipendono anche dall'host.

```sh
set -eu
umask 077
OUT=$(realpath "$(git rev-parse --path-format=absolute --git-common-dir)/../out")
TREE=$(cat "$OUT/lab-results/r-ml-02/tree")
X=$(mktemp -d "$OUT/lab-results/r-ml-02/mixed-XXXXXXXX")
taskset -c 4,5 nice -n19 python3 -B panel.py "$OUT" "$TREE" "$X" C4-start LDMIA-start LDMIA-return C4-return
taskset -c 4,5 nice -n19 python3 -B services.py "$OUT" "$TREE" "$X" C4-A LDMIA-D LDMIA-A C4-D
python3 -B report.py "$X/mixed_samples.json" "$X" > "$X/mixed.json"
MIXED_SAMPLES="$X/mixed_samples.json" python3 -B -m unittest test_mixed
```

## Misure e limiti

Ogni cella conclude 130.944 settori da 512 B (63,9375 MiB) sugli ultimi 1.023 blocchi del RAID1, metadata 1.0, due membri, senza bitmap. Soglia quattro blocchi da 64 KiB, profondità interna 32, sync_speed_max a 200.000 KiB/s. La modalità light mantiene le osservazioni sulle barriere, sugli oggetti e sui drenaggi. Entrambe le politiche leggono i segnali. L'assenza del costo delle sonde non è verificata.

- La chiave caso indica tipo e due posizioni MD in MiB. Tipo 1 aggiunge un processo CPU verificato, tipo 2 un lettore inverso, 3 e 6 uno scrittore diretto, 5 e 7 uno buffered. fsync ogni otto su 3 e 5, al termine su 6 e 7. Le due regioni del file arena sono inizializzate e ricontrollate anche nel caso CPU, che durante la misura legge solo la prima. I dati dei due intervalli sono distinti per posizione, con cache e journal condivisi.
- MAP indica attore, offset logico, destinazione MD, limiti dell'extent in byte e flag prima e dopo l'inizializzazione. Il check usa l'indice 782, i file 782 oppure 0. Le scritture registrate da GATES comprendono journal e metadati. I 30 campi sono descritti in ../../r-ml-01/barrier.py. Non sommare attese del produttore e dei job.
- JOB registra indice, numero di riscontri prima di idle, termine dall'avvio comune e 64 intervalli in ns. Ogni intervallo copre lettura e verifica, preparazione più scrittura ed eventuale fsync, oppure un lotto CPU. I controlli idle fra operazioni rientrano nel termine del job. Il p95 è il quarto valore più alto, max il massimo, pauses il numero di intervalli di almeno 10 ms e pause_ms la loro durata complessiva. MIX comprende attesa finale e campionamento di idle ogni 10 ms circa. I tempi ridotti sono in ms.
- EDGE riporta ns e tick dei contatori globali. B e C sono i 17 valori di stat dei membri. Il denominatore di cpu_ms_MiB e rate (MiB/s) è il lavoro logico di check. Nessuna attribuzione al singolo produttore. PROGRESS è la lettura di sync_completed dopo i due job, prima dell'attesa finale, con scala in settori assoluti. reported_sectors sottrae sync_min. In 36/128 celle il valore pubblicato non è avanzato da sync_min. Non misura con precisione il lavoro contemporaneo. Le distanze in STATES descrivono blocchi logici e le azioni YIELDS sono controllate rispetto alla maschera.
- COUNTS è il pool seguito dai 20 contatori del profilo light. preallocated comprende il primo prelievo. Con 1.023 prelievi e 32 elementi di eccedenza, nessun accesso alla riserva e nessun nuovo oggetto, almeno 991 prelievi riguardano un oggetto già usato. Il conteggio esatto richiede identità per oggetto. In C e D gli 8 MiB di pagine aggiuntivi sono trattenuti per la vita del pool, esclusi BIO e strutture. Mancano estremi temporali del pool e osservazione diretta delle allocazioni per pagina.
- comparisons espone variazioni percentuali candidato/riferimento in ogni ordine. over indica il superamento delle tolleranze, repeated la stessa violazione in entrambi. I prefissi 0 e 1 identificano i due attori. Le sole metriche CPU o la sola velocità libera non selezionano una variante.

## Controesempio a parità di helper

LDMIA, B verso D, lettore e scrittore diretto con fsync ogni otto. A 40 e 52 MiB i tick scendono da 36 a 29 e da 38 a 27. I massimi del lettore salgono da 6,530 a 9,298 ms e da 8,942 a 11,248 ms. A 140 e 152 MiB scendono da 8,446 a 5,594 ms e da 10,547 a 8,536 ms. Si osservano attese di scrittura in 63 delle 64 fasi con scrittore nella regione del check e in zero delle 32 esterne. Cambiano anche le posizioni del lettore. Non è isolata la causa del massimo. Solo la coppia diretta nella stessa regione rispetta insieme in entrambi gli ordini tutti i limiti di servizio e il risparmio di almeno il 5% dei tick per LDMIA D/B.

## Controlli di servizio

Samba richiede cifratura e SMB 3.1.1 sui due lati. La sorgente RAM è tmpfs. Per il secondo GET si usa ext4 rimontato, NFSv3 TCP legge poi lo stesso contenuto già servito. Il risultato è di integrità, con cmp di 8 MiB e rientro, senza inferenze sulle prestazioni. I valori PROGRESS e VOLUME sono raccolti ai bordi e la maschera è verificata a fine check. La cessione può restare fuori percorso sui servizi in RAM o cache.

Sui quattro avvii di controllo A/D i 12 confronti integrali riescono e sync_completed aumenta in tutti i trasferimenti. Differenza dei settori di lettura su md0 sempre pari a 0 per SMB da tmpfs e NFS da cache, 16.386 per SMB da ext4. Su D si registra una cessione in ciascun GET da ext4 e zero sulle altre sorgenti. Non si può attribuire a R un effetto di servizio se la cessione non interviene.

**Avvisi conservati**. In tutti i guest dei servizi il client Samba ripiega da CP850 ad ASCII. I nomi usati sono ASCII. La procedura ereditata ferma prima i thread con `rpc.nfsd 0` sotto `set -e`, poi esegue S60nfs stop. Questo secondo comando stampa `Shutting down NFS daemon: FAIL` per il suo ulteriore `killall -q nfsd`. Il riduttore conserva l'avviso. La lettura dello script in sola lettura con `debugfs -R 'cat /usr/lib/revival/manual-init/S60nfs'` sulla root ARM926 attestata dà SHA-256 a61e880547aac8322593d45eea33dff10094a88e6c842fa49f553287d9b03f1a. Arresti di mountd, export, statd e rpcbind confermati. Nessuna osservazione diretta del numero di thread fra i due comandi. Riassemblaggio in sola lettura, riscontro dei byte, e2fsck e spegnimento del guest completati in tutti gli avvii.
