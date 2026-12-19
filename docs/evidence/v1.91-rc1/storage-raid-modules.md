# Personalità Linux MD per la candidata 1.91

La root r3 di partenza ha SHA-256 `413d575b91b29f64b27ed91e7b89fe8dea033c3cdaa856d5dc831cda0cc590e6`. L’inventario della macchina di prova indica Linux `6.12.119-lcd-lab-revival-direct-services`. Il kit pubblico usa `6.12.119-lcd-net-revival-direct-services`. La candidata aggiunge i moduli a entrambe le directory in p1, lasciando intatte le directory storiche `6.12.119` e `6.12.119-hw1-revival-direct-services`. Per queste ultime la prova non attesta la disponibilità dei livelli aggiuntivi. [Inventario r3](storage-concurrency-data/r3-inventory.tsv) · [Costruzione con il kit](../../../kit/README.md#add-md-modules-to-an-existing-lcd-root)

## Ricostruzione e verifiche ABI

La [ricetta di build](../../../buildroot/full-system/kernel/build-raid-modules.sh) verifica la configurazione originale LCD Net e usa Linux 6.12.119 con le patch TS-419P+ del repository e il compilatore ARMv5 Buildroot GCC 13.3.0. Il nome della directory dei moduli determina il profilo. La build LCD Lab rimuove le modifiche di `lcd-network.config` e imposta l’identità di compilazione osservata in `/proc/version`.

Il confronto di due build LCD Net ha identificato una differenza in `drivers/dma/dmaengine.o` quando Kconfig abilita le dipendenze della parità. Per mantenere la configurazione di p1 compatibile con il kernel già in NOR, la ricetta seleziona gli oggetti aggiuntivi nella chiamata a Kbuild e verifica che la configurazione resti invariata. Il controllo confronta anche `md-mod.ko` e `raid1.ko` con i file di r3. Gli oggetti ricompilati già presenti sulla root restano esclusi dall’installazione. La ricetta conserva i moduli originali di ciascun profilo e rigenera gli indici con `depmod`.

| Controllo | LCD Net | LCD Lab |
| --- | --- | --- |
| SHA-256 dello zImage ricostruito | `8c8124b7252b5b8cc8614fd55860aa0667a3dd246879f65a3d19586d899bea37` | `58fe7dd5eb837bd23ace00593e7da98313b056f8d6b993fd4469dba8e6d54039` |
| Corrispondenza con il riferimento | zImage identico al kit pubblico | Tutti i 37 moduli preesistenti sotto `kernel/` identici alla r3 |
| SHA-256 di `modules.dep` dopo la build | `88f14461198d91c73e33d46de24a2da0a78a8a1c1cdbe7b2f80e552a2db8c26f` | `c7fbee1d60ef5740d316d4f10321fc4ef15a6dd1acfd7594d864799b74ff53b1` |
| `depmod -e -F System.map` | Nessun simbolo irrisolto | Nessun simbolo irrisolto |

**Limite della ricostruzione LCD Lab.** La sezione ELF `.notes` ricostruita ha SHA-256 `04cb150c538379d65dd46de961c9aaef2b87b7242089ff43d123776ae929b007`. Il NAS espone 84 byte in `/sys/kernel/notes` con SHA-256 `d96df2bd67adf6a263bc44f72ab414642bd4700f4267a0a481f391e4efba5c9c`. La configurazione in servizio non è disponibile in `/proc/config.gz`. I confronti sui moduli e sugli export documentano la compatibilità osservabile offline. Restano da verificare il caricamento effettivo sul kernel fisico e l’origine della differenza di build ID. Lo zImage ricostruito serve al controllo della build e rimane fuori dall’aggiornamento.

Si aggiungono 11 file per ABI, per 346.524 byte di oggetti ciascuno. I livelli RAID0, RAID10 e RAID5/6 usano `raid0`, `raid10` e `raid456`. La parità richiede anche `libcrc32c`, `raid6_pq`, `xor`, `async_tx`, `async_memcpy`, `async_xor`, `async_pq` e `async_raid6_recov`. Con MD e RAID1 il [controllo del pacchetto](../../../buildroot/full-system/kernel/check-raid-modules.py) verifica 13 moduli, `vermagic` ARMv5, dipendenze transitive dichiarate e indice. Le prove negative hanno rifiutato un modulo XOR mancante, l’oggetto dell’altro ABI e un indice privo di una dipendenza.

La rilettura di p1 con SHA-256 `2e2fbbcc5c0c31b1ef4026dc140b72f39b995d223a6ac0b68511e7ac7aa6fa28` ha confermato il contenuto dei file di entrambi gli alberi, inclusi gli indici generati. La variante ARM926 usata nella prova di caricamento ha SHA-256 `d2db57382f90cb946cc5c8807672e2e6208ac2fd2449dba366143da561a3194f`.

## Disponibilità e ripristino

[S37revival-sata](../../../buildroot/full-system/storage-layout/S37revival-sata) registra le personalità prima dell’avvio dei volumi aggiuntivi anche senza array configurati. Il [gestore](../../../buildroot/full-system/storage-layout/storage-layout.c) legge le personalità effettive nella prima riga di `/proc/mdstat`. Solo l’avvio e le operazioni esplicite possono richiedere il caricamento. La presenza di RAID4 nel modulo di parità non abilita quel livello nel catalogo. Il disco singolo ext4 resta indipendente da MD. [Perimetro e geometrie](storage-volume-maintenance.md)

Il [test ARM926](../../../buildroot/full-system/storage-layout/test-raid-personalities-qemu.py) con kernel Versatile PB e moduli del guest verifica l’inventario passivo, il rifiuto di livelli estranei, l’errore con moduli indisponibili, la richiesta esplicita di RAID5, il riconoscimento di RAID6 e la ripetizione di S37 senza assemblaggi. Nel test a freddo il guest parte con il solo RAID1. I profili Buildroot di servizio per Versatile e TS-419 conservano RAID1 integrato e selezionano gli altri livelli come moduli. Il kernel compatto per lo slot NOR da 2 MiB include tutte le personalità nei moduli di p1. La prova del compatto con DTB LCD Net ha prodotto una uImage di 1.651.276 byte.

La root di rollback rimane la copia esatta di r3. Con il ripristino e il riavvio ritorna il catalogo offerto dai moduli presenti su quella root. Un volume nei nuovi livelli può rimanere offline. Prima di tornare a r3 conservarne i dati e il registro ed evitare di ricreare l’array. Per accedervi occorre riavviare una root verificata che contenga la personalità richiesta. La NOR rimane invariata. Il confronto con la funzione `module_files` del [packer di soccorso](../../../buildroot/full-system/direct-rootfs1/pack.py) ha confermato per entrambi i profili gli stessi gruppi e gli stessi 25 file selezionati per RootFS1, identici byte per byte alla r3.
