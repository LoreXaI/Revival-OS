# Verifica del protocollo gate e history

Prototipo per la sola RAM dello stesso avvio. Il servizio resta quello installato dalla ricetta ordinaria. Non installare il binario di prova. Il recupero richiede il nuovo valutatore finché la coda non è vuota e i file transitori sono assenti.

## Riproduzione

Dalla radice del worktree, con le variabili assolute indicate sotto e nessuna directory di destinazione preesistente, eseguire

```bash
set -eu
umask 077
export LEG="$LAB/legacy/buildroot/full-system/storage-protection"
mkdir -p "$LAB/legacy"
git archive ab2001cca92182ee5bfafc0fa1681532178173c1 buildroot/full-system/storage-protection | tar -xf - -C "$LAB/legacy"
cd buildroot/full-system/storage-protection
bash qualification/replay.sh "$LAB/check"
python3 -B qualification/boot.py "$LAB/guest"
```

Per le dipendenze usare le stesse sorgenti del [collaudo della coda](../QUALIFICATION.md) e di [SD1](https://github.com/LoreXaI/Revival-OS/tree/1bd7231983e32995980abd43107f251c578ed679/tools/kirkwood-sim/qk01/eth06/observer/standby_diagnostic). Usare Python con asserzioni attive, Linux, BusyBox, e2fsprogs, git e un compilatore C11. Esportare i percorsi prima della prova.

| Variabile | Contenuto |
|---|---|
| LAB | Directory privata di lavoro esterna al checkout |
| HOSTJSON, ARMJSON | Due prefissi Jansson con include e lib/libjansson.a |
| ARMCC, QARM | Compilatore ARM soft float e qemu-arm. Evitare spazi nel percorso di QARM |
| OBSERVER | tools/kirkwood-sim/qk01/eth06/observer della revisione SD1 |
| HEADERS | Directory degli header Nettle per il lettore |
| P1 | Radice di laboratorio estratta con loader ARM, libc, libresolv, BusyBox e libnettle.so.8 |
| ZI, DTB, QSYS | Kernel zImage e DTB del profilo QK-01, launcher QEMU system ARM con dati macchina configurati |

Il replay esegue il vero valutatore su filesystem temporanei. Gli arresti con uscita 86 richiedono sia la compilazione SYS01_TEST sia la modalità fixture. Gli errori di rename sono iniettati al link del solo test. Le attese introdotte nel test dei lettori bloccano deliberatamente una risposta già campionata. Il C di ammissione usa percorsi e tempo della fixture, con UID del proprietario del test. Ash usa la shell locale su percorsi adattati. SD1 gira nell'architettura del valutatore. Gli identificativi di generazione e gli inode dipendono dall'esecuzione.

## Misura nel guest

Non eseguire guest.sh sul PC. Lo script è il processo iniziale del solo guest usa e getta. Il launcher genera una radice ext4 sintetica, senza rete, in modalità snapshot e con lo stato delle prove su tmpfs. I dati sono della fixture con due dischi in standby, due array e due volumi. La seconda fase ferma il valutatore di test, richiama drain due volte con la build ordinaria e controlla la decisione con il consumatore BusyBox ARM. La sua sola fonte di uptime viene diretta alla fixture. Nessuna azione reale su volumi o alimentazione.

In ciascuno dei due avvii, 32 valutazioni per variante riempiono la cronologia e scaldano la cache. Seguono 32 coppie ad ordine alternato. Il secondo avvio inverte il primo ordine. Il misuratore esegue un processo per valutazione, senza hook sulle due build cronometrate. wait4 fornisce CPU utente e sistema del figlio, massimo RSS e fault minori. Il monotono comprende fork, exec e attesa del padre. Conservare separatamente i due avvii e riferire il costo medio della CPU e la mediana delle durate. Considerare la granularità del kernel e il clock virtuale icount shift 3. L'RSS riguarda il processo. La dimensione di history è quella dei dati serializzati, senza allocatore o metadati tmpfs.

Per ritirare la prova basta rimuovere la radice sintetica e il disco generati nel LAB dopo aver conservato console, impronte, log dei test e guest.json. Non sono richiesti mount sull'host, rete o modifiche al NAS.

## Seconda revisione, permesso locale

La sorgente storica in LEG serve anche per l'oracolo SD1. La nuova shell usa gate-proof. Il replay corrente comprende sei interruzioni nel guest, inclusa la pubblicazione della prova prima del rilascio della coda. Non confrontare come se fossero lo stesso binario le stime del primo prototipo e le misure di questa revisione.

Dalla directory storage-protection, su una macchina di laboratorio con BusyBox e compilatore C++17, eseguire anche i test seguenti. ARM_ROOT indica la radice ARM completa con runtime C++. I test del client compilano i frammenti di decisione e compensazione delle sorgenti effettive. I comandi RPC sono simulati.

```bash
JSON_PREFIX="$HOSTJSON" python3 -B test-client-dispatch.py
QEMU_LD_PREFIX="$ARM_ROOT" RUNNER="$QARM -cpu arm926" CC="$ARMCC" CXX="${ARMCC%gcc}g++" \
    JSON_PREFIX="$ARMJSON" python3 -B test-client-dispatch.py
python3 -B test-shell-revalidation.py
JSON_PREFIX="$HOSTJSON" python3 -B qualification/strategies.py > "$LAB/strategies.json"
```

Per le contese usare Linux, procfs con wchan e un singolo core. La fase work precede la possibile presa breve del lock, acquired rappresenta il tratto subito successivo alla presa e reading include la rivalidazione. I tre interventi sono ritardo, sospensione con ripresa e terminazione. Le durate dipendono dallo scheduler. Gli esperimenti con lock condivisi rimangono nel test. I servizi distribuiti non detengono tali lock attraverso RPC o attività prolungate.

## Attesa di una decisione pendente

Dalla directory storage-protection usare gli stessi prerequisiti della prova transazionale. Le due compilazioni usano la fixture di test, senza rete o accesso a servizi. La shell BusyBox viene eseguita sul sistema ospitante in entrambi i casi.

```bash
JSON_PREFIX="$HOSTJSON" python3 -B qualification/test-pending.py > "$LAB/pending-host.json"
CC="$ARMCC" CFLAGS='-static -D_FILE_OFFSET_BITS=64' JSON_PREFIX="$ARMJSON" \
    RUNNER="$QARM -cpu arm926" python3 -B qualification/test-pending.py > "$LAB/pending-arm.json"
cmp "$LAB/pending-host.json" "$LAB/pending-arm.json"
```

La prova trattiene evaluate.lock per fare accodare una rivalutazione. Il lettore osserva la coda e poi il risultato finale. I controlli interni della prova conoscono anche gli eventi fra le due osservazioni. I valori simulati di uptime determinano ordine e isteresi. Nessun tempo di attesa sul NAS deriva da questi valori.
