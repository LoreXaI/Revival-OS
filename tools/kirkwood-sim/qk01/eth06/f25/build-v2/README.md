# ETH F2.5 V2 su T0 v4 + 01B · Controlli ARM e guest

La coppia sperimentale di Linux 6.12.119 rispetta i vincoli statici H3 con DTB SATA-01B. Il guest separato ARM926 ha eseguito i comandi della sonda a riposo e ha liberato le allocazioni vmalloc contabilizzate. Restano aperti il comportamento sul MAC Marvell, il costo con traffico e la compatibilità fisica. Nessuna immagine per NOR è conservata o distribuita. Nessun dato entra nella calibrazione.

## Ricostruzione e ingombro

La ricetta ripete il controllo H3 e T0 con DTB originale, il controllo H3 con DTB 01B e il risultato T0 + 01B già congelato. Ricompila in spazio temporaneo i soli oggetti Ethernet e TCP dalle righe Kbuild archiviate, con dipendenze in scrittura eliminate e trattamento degli avvisi come errori. Prima del delta gli oggetti devono coincidere byte per byte con i riferimenti. Sono conservati 939 altri membri, gli ingressi del collegamento e il decompressore. L'oggetto Ethernet include CONFIG_MV643XX_ETH_T0, entrambi includono CONFIG_MV643XX_ETH_F25. I due simboli di raccordo hanno definizioni nel driver, riferimenti in TCP e nessuna nuova esportazione di modulo. Le sette strutture dei parametri riportano 0600. Il passo T0 e lo stato di attivazione F25 iniziano a zero in BSS. Il record ARM di campionamento misura 184 B, inclusi quattro byte all'offset 92 per il puntatore interno sostituito dal codice di motivo nell'export.

| Byte | H3 + 01B | T0 + 01B | F2.5 v2 + 01B |
| --- | ---: | ---: | ---: |
| zImage | 1653560 | 1655976 | 1658192 |
| Contenitore con 64 B di intestazione e 11828 B di DTB | 1665452 | 1667868 | 1670084 |
| Margine sui sette blocchi | 169556 | 167140 | 164924 |
| Residente | 5358192 | 5470160 | 5470288 |

Il nome del contenitore F2.5 è `ETH-F2.5 v2 + 01B`, timestamp zero. I controlli coprono 4 alterazioni nella zImage, 8 nel contenitore, i CRC, le identità, gli intervalli, il margine di 2885552 B verso lo staging, la coppia di rientro, i 6301 nomi esportati e la risoluzione di 1831 import forti distinti su 49 moduli. Il loader reale, le riserve live e l'ABI in esercizio richiedono altre prove. Rispetto a T0 la sezione text classificata da GNU size cresce di 5288 B, data di 480 B e BSS di 96 B. Con gli allineamenti del collegamento il residente cresce di 128 B. Le banche T0 statiche occupano ancora 95552 B, anche prima dell'allocazione facoltativa. Il frame massimo riportato da GCC per il driver cresce da 168 a 200 B. Queste cifre escludono l'uso annidato della pila e il costo CPU. Spegnere la raccolta lascia in esecuzione i controlli aggiuntivi.

H3 ha FTRACE e PRINTK ma FUNCTION_TRACER, TRACING, EVENT_TRACING, TRACEPOINTS, KPROBES, NETFILTER, BPF_SYSCALL e BPF_JIT sono assenti. L'ELF conferma l'assenza del tracepoint di ritrasmissione. INET_DIAG e INET_TCP_DIAG sono abilitati. I timestamp socket software e ktime_get sono disponibili, senza dimostrazione di timestamp hardware. Nel sorgente base net/ipv4/tcp_output.c alle righe 3413–3418 il tentativo carica i totali prima dell'esito. Il tracepoint di riga 3451 richiede successo. TLP chiama direttamente la funzione interna a riga 3001. I campioni prima e dopo l'invio vanno quindi riconciliati con l'esito e i segmenti, tenendo distinti i ritorni anticipati, le sovrascritture e gli eventi privi di riferimento iniziale. TCP_INFO restituisce aggregati.

## Guest senza rete o dischi

VersatilePB, ARM926, 256 MiB, un core, PREEMPT_NONE, initramfs temporaneo BusyBox statico. Per il kernel guest distinto sono identici al controllo vmlinux, mappa, Image e zImage. Il collegamento sperimentale sostituisce tcp_output.o e aggiunge l'oggetto del driver tramite KBUILD_VMLINUX_LIBS. Il driver non era selezionato nella configurazione guest. La ricetta deriva le opzioni Ethernet dalla regola Kbuild guest di 8139cp cambiando percorso e nome del modulo. I due oggetti usano gli stessi sorgenti della ricostruzione H3. Il guest non presenta una NIC al driver. Le due destinazioni sono indici fittizi. Il collegamento è registrato separatamente dall'avvio.

Il guest verifica 7 file sysfs 0600 e 4 file proc 0400. Un solo avvio comprende nove configurazioni e 1744 controlli, inclusi 262 rifiuti previsti. Il limite complessivo di 16 MiB si applica ai soli eventi. A 32 B per record sono 524288 eventi fra le due porte, con poll da 184 B contabilizzati separatamente. La singola banca da 524288 eventi è ammessa con seconda banca spenta. Due banche da 524288 o una da 524288 con l'altra da 4096 sono rifiutate. I poll oltre 65536 per porta sono rifiutati. Si controllano anche ingressi duplicati o incompleti, cattura doppia, rilascio durante l'armamento, apertura durante la raccolta e rilascio con lettori attivi fino alla chiusura dell'ultimo.

I primi otto casi usano il modo 2 manuale senza sovrascrittura. L'ultimo è un controllo del modo 1 automatico con sovrascrittura. Il campo finale dell'intestazione f25-v2 vale rispettivamente 0 e 1. In assenza di pacchetti tutti i casi sono fermati esplicitamente ed esportano EOF. Questa prova non dimostra lo scatto del trigger, il contenuto dei record, la capienza per un intero GET, l'invasività sul traffico o la disponibilità di memoria reale. Per decidere se la finestra è completa servono anche i contatori di righe viste, salvate, perse, gli errori, gli eventi non ancorati e le attestazioni ai due estremi.

| Caso | Poll per porta | Eventi per porta | Dati KiB | Aumento VmallocUsed KiB | pgfree al rilascio, pagine | Preparazione guest ms | Rilascio guest ms |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| 1 | 32768 / 32768 | 32768 / 32768 | 13824 | 13840 | 3460 | 10.404 | 1.886 |
| 2 | 32768 / 32768 | 65536 / 65536 | 15872 | 15888 | 3972 | 10.107 | 1.875 |
| 3 | 32768 / 32768 | 131072 / 131072 | 19968 | 19984 | 4996 | 12.543 | 8.026 |
| 4 | 32768 / 32768 | 262144 / 262144 | 28160 | 28192 | 7048 | 18.106 | 10.582 |
| 5 | 32768 / 0 | 262144 / 0 | 14080 | 14096 | 3524 | 8.714 | 1.672 |
| 6 | 32768 / 0 | 524288 / 0 | 22272 | 22296 | 5574 | 13.416 | 8.831 |
| 7 | 65536 / 65536 | 262144 / 262144 | 39936 | 39976 | 9994 | 25.309 | 11.462 |
| 8 | 65536 / 32768 | 262144 / 131072 | 29952 | 29980 | 7495 | 18.271 | 3.781 |
| 9 | 32768 / 32768 | 262144 / 262144 | 28160 | 28192 | 7048 | 16.902 | 8.610 |

Per i casi da 1 a 4 i soli eventi occupano 2, 4, 8 e 16 MiB. Le due banche poll richiedono insieme 11776 KiB. I tempi registrati con CLOCK_MONOTONIC includono apertura, scrittura e chiusura del parametro f25_sizes, controlli della fixture e letture del clock. Sono singole osservazioni sul guest TCG. Il costo CPU sul silicio e la durata delle operazioni durante un GET non sono identificabili da queste misure.

VmallocUsed torna ogni volta a 20 KiB. Fra inizio e fine MemFree e MemAvailable scendono di 25020 KiB. Le pagine libere nei pageset per CPU aumentano di 6225, equivalenti a 24900 KiB. Il residuo di 120 KiB concorda con il saldo globale di 30 pagine fra pgalloc e pgfree. L'incremento di pgfree durante ogni rilascio coincide con l'aumento osservato di VmallocUsed in pagine da 4096 B. Le letture di meminfo, zoneinfo e vmstat sono sequenziali. Il saldo comprende anche le attività del kernel e della fixture. La misura in quiete non esclude perdite su percorsi diversi.

## Replay

Dalla directory degli estratti, `sha256sum -c SHA256SUMS` e `python3 -B verify.py` ricontrollano le identità di sorgente fra i due collegamenti, l'ingombro, le righe aggregate e sette controprove di replay.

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
python3 -B observations.py "$F25_DIR/sizes-run" > sizes.new
```

Nei record F25_SHAPE seguono indice, due capienze poll, due capienze eventi, modalità e wrap. I record F25_WALL_NS riportano indice, tempo di preparazione e rilascio in ns. Nei record F25_MEM seguono indice, fase, MemFree, MemAvailable, VmallocUsed e Slab in KiB, totale count e high dei pageset, pgalloc e pgfree in pagine da 4096 B. La fase settled segue due secondi di riposo guest. Gli hash completi di zImage, eseguibili e initramfs restano nei JSON. Le immagini e i log integrali sono esclusi dagli estratti.
