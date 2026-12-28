# Quale domanda di lettura arriva dai servizi?

**[MEM-04C](mem04c.md) · laboratorio, riferimento 96, Linux 6.12.119.** Prima di anticipare dati conviene distinguere tre casi. Una READ SMB da 1 MiB può già allargare la finestra del kernel. Un trasferimento NFS o DLNA può invece riempire ripetutamente una pipe molto più piccola. Un peer che interrompe il trasferimento può lasciare in cache pagine mai utilizzate. Resta preferibile il comportamento nativo finché il vantaggio su tutto il servizio non supera il costo imposto agli altri lettori.

[Controlli e calcoli riproducibili](evidence/mem04c/v1/services.json) · [MEM-04](mem04.md) · [Controlli TCP](mem04b.md) · [PHY-01](phy01.md). Il rapporto separa i dati fisici **r3**, la memoria storica **H3**, il modello condizionato alle [code della 96](evidence/phy01/resume-v1/queues.json) e una prova funzionale su PC. Nessuna nuova misura dei servizi sul NAS.

## Quando il lettore amplia da solo la finestra?

In Samba 4.22.11 [SMB2 READ](https://github.com/samba-team/samba/blob/samba-4.22.11/source3/smbd/smb2_read.c#L520-L618) tenta la via [asincrona](https://github.com/samba-team/samba/blob/samba-4.22.11/source3/smbd/smb2_aio.c#L305-L384) secondo soglia e idoneità della richiesta. Il [VFS predefinito](https://github.com/samba-team/samba/blob/samba-4.22.11/source3/modules/vfs_default.c#L755-L885) può affidare al pool il conteggio intero. [sys_pread_full](https://github.com/samba-team/samba/blob/samba-4.22.11/lib/util/sys_rw.c#L164-L225) gestisce interruzioni e avanzamento dopo risultati parziali. Sul ramo sincrono [firma e cifratura escludono sendfile](https://github.com/samba-team/samba/blob/samba-4.22.11/source3/smbd/smb2_read.c#L313-L343), resta [read_file](https://github.com/samba-team/samba/blob/samba-4.22.11/source3/smbd/fileio.c#L29-L55). La profondità osservabile dal disco dipende anche da crediti, altre READ pendenti e velocità con cui si liberano i buffer.

**Previsione condizionata.** File da 8 MiB allineato, freddo, un extent, un lettore sequenziale, una domanda buffered per READ salvo coda, tutte le pagine consumate. [filemap](https://github.com/gregkh/linux/blob/v6.12.119/mm/filemap.c#L2536-L2564) presenta il fabbisogno residuo al [readahead](https://github.com/gregkh/linux/blob/v6.12.119/mm/readahead.c#L522-L577). Quando supera la finestra ordinaria, il limite può crescere fino al minore fra richiesta e [io_pages](https://github.com/gregkh/linux/blob/v6.12.119/block/blk-settings.c#L61-L73). Nel modello, N e S indicano NORMAL e SEQUENTIAL. I due conteggi di comandi sono prima di fusioni successive, con RAM contigua o una pagina per segmento, lettura ordinaria RAID1. La prima finestra comprende i dati richiesti.

| Domanda KiB | Letture applicative | Prima finestra N / S KiB | Comandi N contigui / dispersi | Comandi S contigui / dispersi |
| ---: | ---: | ---: | ---: | ---: |
| 120 | 69 | 128 / 256 | 64 / 64 | 32 / 32 |
| 256 | 32 | 256 / 256 | 32 / 32 | 32 / 32 |
| 512 | 16 | 512 / 512 | 16 / 16 | 16 / 16 |
| 1.024 | 8 | 1.024 / 1.024 | 8 / 16 | 8 / 16 |
| 8.192 | 1 | 1.280 / 1.280 | 7 / 19 | 7 / 19 |

**Lettura del risultato.** Con pagine disperse, 8 MiB producono qui tre comandi in più di 1 MiB. Una finestra da 1.280 KiB lascia una coda da 256 KiB dopo due blocchi da 512. Sei finestre intere e una coda da 512 spiegano 19. Il guadagno di S a 120 KiB svanisce già a 256 KiB in queste condizioni. Una READ da 1 MiB frammentata dal produttore in chiamate da 128 KiB sposterebbe la previsione a 64 comandi N e 32 S. La taglia negoziata da sola non discrimina i casi.

Per la finalista SMB 1 MiB servono lunghezze e ritorni VFS per offset, richieste contemporanee, CPU di preparazione e cifratura, consegne a TCP e al client. Un secondo accesso può sovrapporsi alla cifratura del primo se ha già credito e buffer. Separare file freddo, file caldo e RAM, conservando firma, cifratura e autotuning. Il [GET su RAM del secondo turno](evidence/phy01/resume-v1/report.json) mostra perché il tempo di drenaggio della risposta debba restare distinto dal costo storage.

## Quanti RPC e quanti riempimenti della pipe?

**NFSv3, previsione da congelare.** Il [launcher Revival](https://github.com/LoreXaI/Revival-OS/blob/48a762b/buildroot/full-system/revival-nfs-read-only#L258-L271) richiede due thread TCP senza fissare il blocco. Se manca un [limite esplicito](https://github.com/gregkh/linux/blob/v6.12.119/fs/nfsd/nfsctl.c#L872-L923), [nfsd](https://github.com/gregkh/linux/blob/v6.12.119/fs/nfsd/nfssvc.c#L601-L669) dimezza il tetto da 1 MiB fino a rientrare in 1/4.096 della RAM gestita esclusa highmem, minimo 8 KiB. La formula non divide ancora per il numero dei thread. Con la [MemTotal storica H3](evidence/mem04/v1/memory.json) di 514.616 KiB e HIGHMEM disabilitato, l'obiettivo è 128.654 B e il risultato **64 KiB**. A 524.284 KiB rimane 64, a 524.288 passa a 128. Conta la RAM gestita, distinta dalla nominale e da MemAvailable. Manca il valore attivo sulla 96.

**Controllo storico indipendente dalla 96.** Nei [grezzi r3](https://github.com/LoreXaI/Revival-OS/blob/48a762b/docs/evidence/v1.91-rc1/smb-server-data/physical-idle-controls.json) le sette finestre chiuse riportano tutte, prima e dopo, due thread, massimo server 65.536 B, TCP v3 e rsize/wsize 65.536. Il tentativo iniziale senza finestre resta escluso. Il [client diretto](https://github.com/LoreXaI/Revival-OS/blob/48a762b/docs/evidence/v1.91-rc1/smb-server-qualification.md#L173-L210) misura una dose distinta dai contatori RPC.

| 25 s sul client | READ RPC | MiB verificati | Settori letti MD, tutti i servizi |
| --- | ---: | ---: | ---: |
| N · NFS solo | 14.624 | 913 | 1.873.432 |
| D · due file | 11.040 | 689 | 1.515.984 |
| U · stesso inode | 10.112 | 631 | 1.331.544 |
| H · due file residenti | 15.936 | 995 | 0 |

In tutte e quattro, un invio medio per operazione, nessun errore o timeout maggiore registrato, esattamente 65.664 B ricevuti per RPC in media. Il prodotto delle operazioni per 65.536 B supera i byte verificati di **1 MiB esatto** in ciascuna finestra. Scarto compatibile con una lettura client a cavallo del termine. Senza cronologia resta un residuo contabile. H dimostra che migliaia di RPC possono convivere con zero letture MD.

[FSINFO](https://github.com/gregkh/linux/blob/v6.12.119/fs/nfsd/nfs3proc.c#L751-L765) pubblica massimo, preferenza e multiplo di pagina. Seguono scelta del client, count e [limiti RPC, buffer e offset](https://github.com/gregkh/linux/blob/v6.12.119/fs/nfsd/nfs3proc.c#L204-L235), poi EOF. Su ext4 [nfsd_read](https://github.com/gregkh/linux/blob/v6.12.119/fs/nfsd/vfs.c#L1240-L1300) può usare splice, con alternativa iterativa anche per protezioni GSS. Nessuna dipendenza ordinaria da CESA.

**Limite comune con ReadyMedia.** [do_splice_read](https://github.com/gregkh/linux/blob/v6.12.119/fs/splice.c#L962-L985) limita la domanda allo spazio libero, [filemap_splice_read](https://github.com/gregkh/linux/blob/v6.12.119/mm/filemap.c#L2903-L2935) inserisce le pagine disponibili. Con la [pipe](https://github.com/gregkh/linux/blob/v6.12.119/fs/pipe.c#L792-L820) vuota da [16 posti](https://github.com/gregkh/linux/blob/v6.12.119/include/linux/pipe_fs_i.h#L5) e pagine da 4 KiB, il tetto è 64 KiB per riempimento. A parità di MiB allineato, passare da 64 a 128 KiB dimezzerebbe gli RPC da 16 a 8 ma lascerebbe almeno 16 riempimenti. Con offset iniziale di un byte servono almeno 17 per un singolo MiB. Pressione sulle pipe, riempimenti parziali e altri limiti possono aumentare i passaggi. La cache può anticipare oltre ciascun riempimento. Per verificare MC-11/12 acquisire prima il solo massimo server, rsize e contatori client durante una prova ordinaria già prevista. Per attribuire un effetto allo splice occorre distinguerne il ramo dal ripiego.

## Quando l'anticipo resta inutilizzato?

ReadyMedia 1.3.3 con [patch Revival](https://github.com/LoreXaI/Revival-OS/tree/48a762b/apps/media/engine-patches) separa scanner, SQLite e invio HTTP. Nell'albero preparato, `upnphttp.c` (SHA-256 `18475d6bcd5e60193722a0751395f4d4817658e6e8a2a453c0e4d36812c6bcb7`), righe 1.338–1.391, 1.500–1.540 e 1.704–1.765, video e sottotitoli usano `send_file`. HEAD e Range invalido evitano il payload. Il ciclo tenta sendfile, con ripiego read/write a blocchi fino a 64 KiB e abbandono del tentativo per EINVAL/EOVERFLOW. [ETH-06](eth06-f6.md) conserva 18 ritorni positivi per 171.619 B. Le [17 fusioni nelle 17 sessioni con streaming](https://github.com/LoreXaI/Revival-OS/blob/2c5585b/wiki/docs/testing/evidence/sched01/dep-v1/media.tsv) sono sui membri, 13 e 4, zero su 43.161 letture MD. I totali non identificano quale richiesta abbia partecipato al merge.

**Controllo funzionale Linux host.** File ext4 freddo, pagine residenti 50 ms dopo sendfile locale in chiamate da 4 KiB. Due passaggi concordi a ordine invertito. Il primo caso simula l'arresto dopo una sola consegna. L'anticipo esplicito copre 1 MiB una volta sola. La coda host ha entrambi i limiti di readahead e richiesta a 128 KiB, diversi dal profilo 96.

| Dose inviata | NORMAL | SEQUENTIAL | WILLNEED |
| --- | ---: | ---: | ---: |
| 4 KiB | 4 pagine | 4 | 32 |
| 1 MiB | 288 pagine | 320 | 288 |

Dopo 4 KiB, WILLNEED lascia 31 pagine oltre la domanda contro 3. Dopo 1 MiB SEQUENTIAL lascia 64 pagine oltre la dose contro 32. Questa è residenza, senza misura di comandi, tempo CPU o degrado. Per MC-13 conservare NORMAL su sonde brevi, seek e sottotitoli. Confrontare S sul solo descrittore di flussi lunghi dopo continuità confermata, con limiti cumulativi per più lettori. Misurare lettore lento, abbandono, due Range sovrapposti e disgiunti, scanner ammesso e check a pari avanzamento. Veto se crescono riletture, latenza interattiva o tempo a dose completa.

## Il preload di rTorrent percorre davvero le pagine?

**Anomalia confermata nel ramo opzionale, MC-14.** L'[audit RC25](https://github.com/LoreXaI/Revival-OS/blob/48a762b/docs/evidence/storage-native/application-ioprio.md#L62-L76) identifica gli ELF ARM controllati di nuovo. In rTorrent 0.9.8 i [comandi](https://github.com/rakshasa/rtorrent/blob/v0.9.8/src/command_local.cc) `pieces.preload.type`, `min_size`, `min_rate` con i rispettivi setter e `pieces.stats_preloaded`, `pieces.stats_not_preloaded` sono presenti anche nel binario. Il [motore 0.13.8](https://github.com/rakshasa/libtorrent/blob/v0.13.8/src/torrent/chunk_manager.cc#L54-L68) parte con tipo 0, minimo 256 KiB e 5 KiB/s. Nessuna attivazione trovata nella [configurazione](https://github.com/LoreXaI/Revival-OS/blob/48a762b/buildroot/full-system/rtorrent.rc). Resta da attestare lo stato di un pacchetto in esecuzione sulla 96.

Il [loop di upload](https://github.com/rakshasa/libtorrent/blob/v0.13.8/src/protocol/peer_connection_base.cc#L364-L420) richiede tipo attivo, nessun preload recente dello stesso chunk negli ultimi 60 s, coda sufficiente e velocità almeno pari alla soglia per ogni 2 MiB residui o frazione. Il contatore di ammissione avanza **prima** dell'esito. Il tipo 1 chiede [MADV_WILLNEED](https://github.com/rakshasa/libtorrent/blob/v0.13.8/src/data/memory_chunk.cc#L125-L157). Sul percorso esplicito, per esempio tipo 2, [Chunk::preload](https://github.com/rakshasa/libtorrent/blob/v0.13.8/src/data/chunk.cc#L171-L210) incrementa il cursore ma dereferenzia sempre l'inizio del frammento, poi tocca l'ultimo byte. Il [tag 0.16.29](https://github.com/rakshasa/libtorrent/blob/v0.16.29/src/data/chunk.cc#L208-L243) usa il cursore.

Nella [build Revival](https://github.com/LoreXaI/Revival-OS/blob/48a762b/apps/rtorrent/cesa/build.sh), ELF della libreria SHA-256 `9816f3f1ae640468834386e24efaef4ec803ecac264e4c397a66d8605ff6f5b5`, il salto a 0xb4958 entra a 0x6ec8c. Il ramo advice passa per 0x6ed38. Nel ramo esplicito il primo caricamento a 0x6edc0 precede il corpo ripetuto a 0x6edc4–0x6edd0. Il successivo a 0x6edd4 legge l'estremo finale. Due accessi distinti per frammento lungo. Il controllo si ripete con `arm-linux-objdump -d` sull'ELF identificato. L'[helper per l'hash](https://github.com/rakshasa/libtorrent/blob/v0.13.8/src/data/hash_chunk.cc#L66-L83) è separato. Download mmap e writeback, recheck, verifica iniziale e digest dei pezzi condividono altre dipendenze. Preservare ordine, cancellazione, padding, CESA e ripiego, cifratura del peer.

**Controllo dei due schemi di accesso**, singolo frammento allineato di 1 MiB, pagine residenti nel primo MiB / intero file. Fixture equivalente, senza daemon o swarm.

| Percorso | Storico | Passo effettivo 4 KiB | MADV_WILLNEED |
| --- | ---: | ---: | ---: |
| Host con MADV_RANDOM | 2 / 2 | 256 / 256 | 32 / 32 |
| Host ordinario | 49 / 64 | 256 / 288 | 32 / 32 |
| ARM in QEMU user, con o senza MADV_RANDOM | 49 / 64 | 256 / 288 | 0 / 0 |

Il controllo host conferma la previsione 2 contro 256. Nell'uso ordinario l'anticipazione automatica nasconde parte del difetto. Correggere il cursore può anche spostare i fault nel ciclo del peer, rallentando altri upload. Il default spento rimane il riferimento. Prima di proporre una patch verificare tipo in uso, letture effettivamente richieste, fallimenti, pagine consumate e abbandonate, tempo del loop, throughput e pause con seeding e recheck simultanei.

**Errore di trasferimento individuato.** La prima prova ARM si è fermata con 49 invece di 2. Ripetuta la matrice mantenendo la previsione come confronto a posteriori per vedere le altre celle. In QEMU user 10.2.1 [target_madvise](https://github.com/qemu/qemu/blob/v10.2.1/linux-user/mmap.c#L1203-L1275) accetta i due suggerimenti senza applicarli. Nella replica completa la traccia ARM registra sei RANDOM e quattro WILLNEED riusciti. La traccia esterna del processo non contiene nessuno dei due. [fadvise](https://github.com/qemu/qemu/blob/v10.2.1/linux-user/syscall.c#L12872-L12942) arriva invece all'host. Qualificare gli advice su mapping in un guest **di sistema** con kernel pertinente. Il controllo negativo non riguarda l'esecuzione di quel kernel.

## Che cosa anticipare in aMule?

**MC-15.** Il [motore 3.2.0 fissato da Revival](https://github.com/LoreXaI/Revival-OS/blob/48a762b/apps/amule/apply-native-patches.sh#L9-L20) prevede [MMapEnabled spento](https://github.com/amule-org/amule/blob/3.2.0/src/Preferences.cpp#L1237). Con supporto attivo [FileArea](https://github.com/amule-org/amule/blob/3.2.0/src/FileArea.cpp#L255-L287) tenta MAP_SHARED, altrimenti usa un buffer e ReadAt. Il [worker](https://github.com/amule-org/amule/blob/3.2.0/src/UploadDiskIOThread.cpp#L536-L645) può riusare l'apertura del file completo e ritentarla una volta. Gestisce a parte il file in completamento. Sul mapping tocca ogni pagina e **copia tutto il blocco** prima del controllo degli errori e della chiusura. Questo protegge il coordinatore dai fault. Restano controllo della sessione e degli offset prima della consegna, costruzione pacchetti, compressione e cifratura dove previste. Un peer disconnesso può rendere inutile lavoro già svolto.

Il [coordinatore](https://github.com/LoreXaI/Revival-OS/blob/2c5585b/wiki/docs/testing/sched01-produttori.md#amule) privilegia la contiguità per meno di tre letture e meno di 50 ms. Oltre 75 KiB/s per peer la soglia prima dell'ammissione passa da 184.321 a 1.843.201 B. I [default](https://github.com/LoreXaI/Revival-OS/blob/48a762b/apps/amule/defaults.tsv#L12-L13) sono 128 KiB/s in upload e 2.048 in download. Quattro worker possono ancora competere per una sola chiave storage in ambiente confinato. Conservare il confinamento.

Un [blocco](https://github.com/amule-org/amule/blob/3.2.0/src/include/protocol/ed2k/Constants.h#L99-L101) ha 45 pagine allineate, tre ne hanno 135. Il modello su 8 MiB continui produce 46 comandi a 180 KiB N e 16 a 540 KiB N con memoria contigua, 46 e 31 con pagine disperse. Sono confronti fra **taglie già richieste**. Per tre blocchi contigui già in coda provare semmai anticipo limitato ai byte certi, preservando la validazione individuale. Nessuna predizione per peer discontinui. Una parte da 9.728.000 B comprende 52 blocchi più 140 KiB. La [lettura per verifica](https://github.com/amule-org/amule/blob/3.2.0/src/ThreadTasks.cpp#L238-L258) e [AICH diretto](https://github.com/LoreXaI/Revival-OS/blob/48a762b/apps/amule/patches/aich-direct.patch) restano controlli separati dal servizio upload.

## Come discriminare una capacità davvero recuperata?

Riutilizzare il [listing del File Manager](https://github.com/LoreXaI/Revival-OS/blob/48a762b/buildroot/full-system/access/revival-files.c#L583-L603) e una richiesta dashboard HTTPS come controlli interattivi. Distinguere accesso a directory, metadati, lock e journal da una copia locale con sincronizzazione finale. I [precedenti di trasporto](https://github.com/LoreXaI/Revival-OS/blob/48a762b/tools/kirkwood-sim/qk01/eth06/F6-PERCORSI.md) consentono il confronto HTTP statico via sendfile e HTTPS con letture e TLS. Per backup o rsync separare inventario, dati trasferiti e verifica. Nessuna misura nuova di questi servizi. Ripetere solo se il vantaggio locale sopravvive a dose e integrità uguali. Delimitare il credito per lettore prima di anticipare e misurare memoria al rilascio, CPU globale per MiB, p95 e massimo del secondo servizio, tempo di drenaggio e avanzamento RAID. Per SCHED-01, [DOM-02, 07, 08 e 10](https://github.com/LoreXaI/Revival-OS/blob/2c5585b/wiki/docs/testing/sched01-mem04c.md) riaprirebbero il coordinamento generale solo con interferenza residua ripetibile.

## Come si ripete la verifica?

Da `tools/kirkwood-sim`, `python3 -B -m unittest mem04c.test_services` verifica gli ingressi fissati, il modello condizionale e le due tabelle complete `mem04c/services_{host,arm}.txt`. Il [rapporto](evidence/mem04c/v1/services.json) contiene le impronte e le due osservazioni per cella. In `map` le varianti 0/1/2 sono storico, passo per pagina e madvise. In `send` sono N, S e fadvise WILLNEED. Per ciascuna coppia di numeri il primo conta le pagine residenti nel MiB iniziale e il secondo nell'intero file.

La ripetizione facoltativa richiede un'area privata nuova su ext4 in `SCRATCH`, GCC nativo, `CC` ARMv5 e `QEMU` user. Host x86-64 Linux 7.0.0-56-generic, pagine da 4 KiB. Ogni caso crea un solo file sintetico da 8 MiB scollegato subito, fdatasync e DONTNEED sul solo file. Si esigono zero pagine iniziali, controllo di ciascuna consegna e verifica integrale dopo mincore. Ordine 0/1/2 poi 2/1/0, 24 casi per ambiente. Conservare eventuali scarti, soprattutto se cambiano kernel o limiti del disco.

```sh
set -eu
d=$(mktemp -d "${SCRATCH:?}/service.XXXXXXXX")
src=mem04c/services_probe.c
gcc -O2 -Wall -Wextra -Werror "$src" -o "$d/probe"
"$CC" -Os -Wall -Wextra -Werror -march=armv5te -mfloat-abi=soft -static "$src" -o "$d/probe-arm"
nice -n 15 "$d/probe" "$d" > "$d/host.txt"
nice -n 15 strace -qq -e trace=madvise,fadvise64 -o "$d/outer.log" \
    "$QEMU" -strace -cpu arm926 "$d/probe-arm" "$d" > "$d/arm.txt" 2> "$d/inner.log"
sha256sum "$d"/*.txt
```

Dopo l'uscita restano soltanto i prodotti nel percorso privato. Nessun parametro di sistema da ripristinare.
