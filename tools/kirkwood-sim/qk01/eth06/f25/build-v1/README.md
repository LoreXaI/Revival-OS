# ETH F2.5 su T0 v4 + 01B · Controlli ARM e guest

La coppia sperimentale di Linux 6.12.119 rispetta i vincoli statici H3 con DTB SATA-01B. Il guest separato ARM926 ha eseguito i comandi della sonda a riposo e ha liberato le allocazioni vmalloc contabilizzate. Restano aperti il comportamento sul MAC Marvell, il costo con traffico e la compatibilità fisica. Nessuna immagine per NOR è conservata o distribuita. Nessun dato entra nella calibrazione.

## Ricostruzione e ingombro

La ricetta ripete il controllo H3 e T0 con DTB originale, il controllo H3 con DTB 01B e il risultato T0 + 01B già congelato. Ricompila in spazio temporaneo i soli oggetti Ethernet e TCP dalle righe Kbuild archiviate, con dipendenze in scrittura eliminate e trattamento degli avvisi come errori. Prima del delta gli oggetti devono coincidere byte per byte con i riferimenti. Sono conservati 939 altri membri, gli ingressi del collegamento e il decompressore. L'oggetto Ethernet include CONFIG_MV643XX_ETH_T0, entrambi includono CONFIG_MV643XX_ETH_F25. I due simboli di raccordo hanno definizioni nel driver, riferimenti in TCP e nessuna nuova esportazione di modulo. Le sette strutture dei parametri riportano 0600. Il passo T0 e lo stato di attivazione F25 iniziano a zero in BSS. Il record ARM di campionamento misura 184 B, inclusi quattro byte all'offset 92 per il puntatore interno sostituito dal codice di motivo nell'export.

| Byte | H3 + 01B | T0 + 01B | F2.5 + 01B |
| --- | ---: | ---: | ---: |
| zImage | 1653560 | 1655976 | 1658656 |
| Contenitore con 64 B di intestazione e 11828 B di DTB | 1665452 | 1667868 | 1670548 |
| Margine sui sette blocchi | 169556 | 167140 | 164460 |
| Residente | 5358192 | 5470160 | 5470288 |

Il nome del contenitore F2.5 è `ETH-F2.5 + 01B`, timestamp zero. I controlli coprono 4 alterazioni nella zImage, 8 nel contenitore, i CRC, le identità, gli intervalli, il margine di 2885552 B verso lo staging, la coppia di rientro, i 6301 nomi esportati e la risoluzione di 1831 import forti distinti su 49 moduli. Il loader reale, le riserve live e l'ABI in esercizio richiedono altre prove. Rispetto a T0 la sezione text classificata da GNU size cresce di 5192 B, data di 480 B e BSS di 96 B. Con gli allineamenti del collegamento il residente cresce di 128 B. Le banche T0 statiche occupano ancora 95552 B, anche prima dell'allocazione facoltativa. Il frame massimo riportato da GCC per il driver cresce da 168 a 200 B. Queste cifre escludono l'uso annidato della pila e il costo CPU. Spegnere la raccolta lascia in esecuzione i controlli aggiuntivi.

H3 ha FTRACE e PRINTK ma FUNCTION_TRACER, TRACING, EVENT_TRACING, TRACEPOINTS, KPROBES, NETFILTER, BPF_SYSCALL e BPF_JIT sono assenti. L'ELF conferma l'assenza del tracepoint di ritrasmissione. INET_DIAG e INET_TCP_DIAG sono abilitati. I timestamp socket software e ktime_get sono disponibili, senza dimostrazione di timestamp hardware. Nel sorgente base net/ipv4/tcp_output.c alle righe 3413–3418 il tentativo carica i totali prima dell'esito. Il tracepoint di riga 3451 richiede successo. TLP chiama direttamente la funzione interna a riga 3001. I campioni prima e dopo l'invio vanno quindi riconciliati con l'esito e i segmenti, tenendo distinti i ritorni anticipati, le sovrascritture e gli eventi privi di riferimento iniziale. TCP_INFO restituisce aggregati.

## Guest senza rete o dischi

VersatilePB, ARM926, 256 MiB, un core, PREEMPT_NONE, initramfs temporaneo BusyBox statico. Per il kernel guest distinto sono identici al controllo vmlinux, mappa, Image e zImage. Il collegamento sperimentale sostituisce tcp_output.o e aggiunge l'oggetto del driver tramite KBUILD_VMLINUX_LIBS. Il driver non era selezionato nella configurazione guest. La ricetta deriva le opzioni Ethernet dalla regola Kbuild guest di 8139cp cambiando percorso e nome del modulo. I due oggetti usano gli stessi sorgenti della ricostruzione H3. Il guest non presenta una NIC al driver. Le due destinazioni sono indici fittizi. Il collegamento è registrato separatamente dall'avvio.

Il giro controlla 7 file sysfs 0600 e 4 file proc 0400. Comprende capienze errate, ingressi duplicati o incompleti, cattura doppia, rilascio durante l'armamento, apertura durante la raccolta e rilascio con lettori attivi fino alla chiusura dell'ultimo. Gli export congelati restituiscono EOF con zero eventi. Non si dimostrano i record dati, le corse durante traffico, il comportamento sotto pressione né l'incidenza dinamica delle sonde.

| Record per banca | Dati KiB | Aumento VmallocUsed KiB | pgfree durante rilascio, pagine |
| ---: | ---: | ---: | ---: |
| 4096 | 1728 | 1728 | 432 |
| 16384 | 6912 | 6912 | 1728 |
| 32768 | 13824 | 13840 | 3460 |
| 65536 | 27648 | 27672 | 6918 |

Due banche da 184 B e due da 32 B per posizione. Il giro crescente alterna wrap 0/1, parte da 0 e chiude 763 controlli, inclusi 111 rifiuti. VmallocUsed torna ogni volta a 20 KiB. MemFree e MemAvailable scendono di 25200 KiB fra inizio e fine. Le pagine libere nei pageset per CPU aumentano di 6274, equivalenti a 25096 KiB. Il residuo di 104 KiB concorda con il saldo globale di 26 pagine fra pgalloc e pgfree. Le righe di meminfo, zoneinfo e vmstat sono lette in sequenza e non costituiscono uno snapshot atomico.

Un secondo avvio della stessa zImage ripete 32768 a wrap spento. Un riscaldamento e cinque cicli, 1113 controlli con 163 rifiuti. VmallocUsed descrive ogni volta 20 → 13860 → 20 KiB. Il saldo globale di pagine allocate meno liberate è +7 nel riscaldamento, poi +7, +8, 0, 0, 0. Dopo il riscaldamento sono 60 KiB cumulati. Gli ultimi tre cicli risultano stabili nella finestra osservata. Il saldo include le attività del kernel e del controllo stesso. Non è attribuibile interamente al driver e non esclude perdite su percorsi diversi.

La prima prova di sviluppo aveva completato il carico ma la BusyBox di soccorso non offriva echo nello script di chiusura. L'uscita di init ha provocato un panic confinato al guest. La console iniziale ha SHA-256 `a3cff6fef81a3126571067b136bf91d2f0b58fd32af5b3218fed8e2caa756183`. Dopo la sostituzione con cat un controllo intermedio è uscito regolarmente, SHA-256 `e6f9bcb26ec8d014ab6655eecc56bf84955562d7da7a413db4692751d664c15d`. I due avvii di misura successivi includono i contatori di pagine e l'uscita verificata.

## Replay

Dalla directory degli estratti, `sha256sum -c SHA256SUMS` e `python3 -B verify.py` ricontrollano le identità di sorgente fra i due collegamenti, l'ingombro, le righe aggregate e dieci controprove di replay.

La ricostruzione richiede gli ingressi privati di T0 + 01B. Impostare TREE, BUILD, H3, H3DIR, HISTORIC, FIXTURE e B01 secondo la ricetta T0 + 01B. FIXTURE è la radice eth06/t0 del simulatore, con wrapper.py SHA-256 `7fda2dbc46780ecf924c5340fc424c49d1887d67308cd463c2ff69a34729e3c0`. La verifica usa il risultato di T0 + 01B `4e644f7f259d3a060fd505f225b878dfbc67f0265ee302b1a9e6a89f54486eb3`. Preparare T0.c originale accanto alla copia H3.c per layout.py. F25_DIR deve essere una directory privata nuova con T0.c e tcp_output.c modificati, F25_ETH_SHA e F25_TCP_SHA i digest completi dei due sorgenti riportati in build.json, sezione observer_objects. Usare percorsi assoluti come variabili esterne. In una nuova copia scrivibile della sola fixture, con Python 3.10+, GNU readelf e toolchain GNU Buildroot 13.3.0, eseguire i comandi seguenti.

```sh
set -eu
umask 077
export TMPDIR="$PWD" PYTHONDONTWRITEBYTECODE=1 LC_ALL=C
python3 -B capabilities.py > caps.new
python3 -B layout.py > layout.new
python3 -B f25.py > build.new
cmp build.json build.new
```

Per il solo guest indicare in GUEST_BUILD la build VersatilePB conservata con il collegamento source e in GUEST_TOOLS i tre strumenti busybox, guest-exit e gen_init_cpio della fixture di soccorso. Il primo è statico, il secondo chiede il reboot del solo guest con RB_AUTOBOOT. CC, DTB e QARM indicano il compilatore incrociato, il DTB VersatilePB e QEMU system ARM. Le impronte delle console sono negli estratti. Cambiamenti di versione o temporizzazione possono modificare console e contatori. L'initramfs è riservato al guest temporaneo senza dispositivi dati.

```sh
python3 -B guest_link.py > guest-link.new
cmp guest-link.json guest-link.new
bash boot.sh sizes-run
bash plateau.sh constant-run
python3 -B observations.py "$F25_DIR/sizes-run" > sizes.new
python3 -B observations.py "$F25_DIR/constant-run" > constant.new
```

Nei record F25_MEM seguono capacità, fase, MemFree, MemAvailable, VmallocUsed e Slab in KiB, totale count e high dei pageset, pgalloc e pgfree in pagine da 4096 B. La fase settled segue due secondi di riposo guest. Gli hash completi di zImage, eseguibili e initramfs restano nei JSON. Le immagini e i log integrali sono esclusi dagli estratti.
