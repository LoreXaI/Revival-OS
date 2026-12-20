# XOR-DMA-01 · Linux 6.12.119 su TS-419P+

**Esperimento offline.** Nella coppia LCD Lab con C2 senza sonde basta ASYNC_TX_DMA per cambiare la ricerca del canale. L'abilitazione richiede la nuova coppia kernel/moduli. Gli archivi qui descritti sono materiale per la review. Non sono stati verificati avvio, DMA Marvell e prestazioni sul TS-419P+.

## Dove cambia il codice

| Misura in byte | [REF](reports/REF.json) | [OFF](reports/OFF.json) | [ON](reports/ON.json) |
|---|---:|---:|---:|
| zImage | 1.653.264 | 1.653.400 | 1.653.424 |
| DTB generico compilato | — | 11.620 | 11.620 |
| uImage, intestazione da 64 B inclusa | — | 1.665.084 | 1.665.108 |
| Margine sui sette blocchi qualificati | — | 169.924 | 169.900 |
| Margine sullo slot da 2 MiB | — | 432.068 | 432.044 |
| File moduli e indici nel profilo p1 | 3.185.225 | 3.185.989 | 3.191.903 |
| dmaengine.o, .text | 7.192 | 7.272 | 7.288 |
| async_tx.o, .text | 948 | 948 | 960 |
| async_tx.o, .init.text | 32 | 32 | 36 |
| async_raid6_recov.o, .text | 472 | 472 | 4.512 |
| raid6_pq.o, .init.text | 368 | 776 | 776 |

La [migrazione a MD completo](reports/compare.json) porta le dipendenze in Kconfig anche per il codice incorporato nella zImage. In [dmaengine.c](https://github.com/gregkh/linux/blob/v6.12.119/drivers/dma/dmaengine.c#L1027) cambiano già in OFF le condizioni di `device_has_all_tx_types`. Anche il benchmark di inizializzazione RAID6 introduce lavoro rispetto a REF. Resta fuori dal delta OFF→ON.

Nella coppia C2 il passaggio a ON aggiunge 24 B alla zImage. `async_tx.ko` importa `dmaengine_get` e `dma_find_channel`. La [ricerca diretta DMA_PQ](https://github.com/gregkh/linux/blob/v6.12.119/crypto/async_tx/async_raid6_recov.c) spiega gran parte del codice aggiuntivo nei moduli. Con OFF il compilatore può escludere i rami che dipendono da quella ricerca. Con ON la chiusura di async_raid6_recov in modules.dep passa da due a sei dipendenze. Il controllo della capacità P+Q resta necessario a runtime. Il provider Marvell non dichiara tale capacità.

Tra i 18 oggetti confrontati solo dmaengine, async_tx e async_raid6_recov cambiano digest tra OFF e ON. Restano identici anche i chiamanti async_memcpy, async_xor, async_pq, raid456 e il provider mv_xor. Per questi cinque oggetti la sezione .text misura rispettivamente 584, 2.292, 2.964, 91.600 e 3.684 B. Gli export restano 7.362, di cui 6.301 del kernel. Il controllo accetta i tre inventari e rifiuta entrambe le mescolanze simulate di async_tx.ko a parità di vermagic.

## Perché il trasporto CESA ha richiesto tre prove

Il selettore di Revival verifica digest oltre all'ABI. Il trasporto di LCD Lab è esterno e registra in .rodata.str il nome del sorgente usato in compilazione. Una build M= diretta su un'altra directory ha prodotto un oggetto da 8.240 B nel primo checkout. Questo valore dipende dal percorso locale. La ricetta conserva anche una variante di controllo con nome neutro riproducibile, per confrontarla tra checkout.

| Compilazione di algif_skcipher.ko | Byte | Esito rispetto al manifesto r4 |
|---|---:|---|
| Esterna con nome neutro | 8.204 | Digest diverso |
| In-tree con intree=Y | 8.248 | Digest diverso |
| Esterna con nome storico verificato | 8.256 | Identica byte per byte |

[identity.sh](identity.sh) controlla prima il digest fissato del modulo storico. Usa il nome sorgente ricavato da quell'ELF solo come destinazione di `-fmacro-prefix-map` durante la compilazione dello stesso sorgente Linux. Il nome privato non è pubblicato né usato per accedere al filesystem. La verifica finale confronta l'intero oggetto con l'originale e con il manifesto della root. **Le directory di lavoro, inclusi i file di comando Kbuild, vanno mantenute private.** Il controllo ha verificato tutti e sette i file del manifesto sulla p1 r4. Restano da provare il caricamento e l'attribuzione del provider sul banco fisico.

Il controllo delle sezioni aiuta a distinguere codice e provenienza. Per l'originale e tutti e quattro i prodotti di ogni profilo, i byte di .text (1.584 B), .init.text (28 B) e .exit.text (36 B) coincidono prima delle rilocazioni. Cambia invece .rodata.str. Il test non sostituisce la verifica dell'intero ELF. Ripeterlo dopo la build in Bash.

~~~bash
set -euo pipefail
work=$PWD/out/xor-arm
tmp=$(mktemp -d "$work/sections.XXXXXX")
for section in .text .init.text .exit.text; do
    "${CROSS_COMPILE}objcopy" -O binary -j "$section" "$INCUMBENT/extra/revival/algif_skcipher.ko" "$tmp/ref"
    test -s "$tmp/ref"
    for trial in "$work"/ext-{OFF,ON}/{stripped,portable,intree,exact}.ko; do
        "${CROSS_COMPILE}objcopy" -O binary -j "$section" "$trial" "$tmp/trial"
        cmp "$tmp/ref" "$tmp/trial"
    done
done
rm "$tmp/ref" "$tmp/trial"
rmdir "$tmp"
~~~

## Limiti di avvio e recupero

La RootFS1 minimale compressa occupa 1.518.513 B e lascia 7.918.671 B sui 9 MiB. Il packer seleziona per l'opzione USB gli stessi 25 moduli, tutti identici ai corrispondenti moduli REF. Per i file dei due alberi compatibili p1 servono rispettivamente 811 e 812 blocchi da 4.096 B. La root di riferimento dispone di 1.597 blocchi liberi al netto della riserva. Sono stime separate, una per profilo.

La prova è interamente su file sacrificabili. Il soccorso in RAM mantiene il kernel NOR. Un ripristino della sola p1 non risolve un problema nel kernel incorporato. Prima di prove fisiche serve una procedura verificata per recuperare la coppia del dispositivo, inclusi RootFS1 e accesso indipendente, come da [piano di recupero](../../ethernet-consolidation/inventory/RECOVERY.md). Le copie dei dati e della configurazione vanno protette separatamente.

## Riproduzione

Le sei compilazioni di laboratorio hanno usato quattro job per kernel. La replica REF, OFF e ON da [checkout pulito 1cc2d9d](https://github.com/LoreXaI/Revival-OS/tree/1cc2d9d60e43b19789fff39cbc44b0726d6bfd8c/tools/async-tx-dma/arm) ha riprodotto byte per byte i cinque rapporti e l'estratto `arm.json` (SHA-256 `2b29c67750367007a96c4700b0ef875935d09b9b4a3abe2e9b962723ec924003`). Verificati 63 file di staging per profilo, inclusi gli indici. Le build in pausa sono state riprese nel medesimo gruppo di processi. Non si confrontano i tempi di compilazione.

Usare un clone Git che contenga la base [8862a08](https://github.com/LoreXaI/Revival-OS/tree/8862a08a48305f1b35a0b4e94f209da9ad6551fb), una directory locale nuova, Bash, GNU make, GNU patch e tar, xz, bc, Bison, Flex, m4, GCC host, Python ≥3.11, kmod, e2fsprogs e la toolchain Bootlin ARMv5 Buildroot GCC 13.3.0 con binutils 2.41. Servono i normali prerequisiti di compilazione Linux ed ELF. Non serve installare moduli sull'host. I file locali sono identificati nel [manifest](reports/inputs.json).

| Variabile da esportare | Ingresso, in sola lettura |
|---|---|
| `CROSS_COMPILE` | Prefisso assoluto Bootlin che termina in arm-linux- |
| `LINUX_ARCHIVE` | [Tarball Linux 6.12.119](https://cdn.kernel.org/pub/linux/kernel/v6.x/linux-6.12.119.tar.xz) |
| `LCD_NET` | linux.config originale LCD Net per la conversione ufficiale a LCD Lab |
| `INCUMBENT` | Directory moduli LCD Lab pre-r4 di nome 6.12.119-lcd-lab-revival-direct-services, inclusi extra/revival e indici |
| `BUSYBOX` | Eseguibile statico ARMv5TE per la RootFS1 minimale |
| `P1` | Immagine ext4 r4 B da 128 MiB, digest 65c00ffd…345fc |

Configurare anche PATH, BISON_PKGDATADIR e M4 se i tool non sono di sistema. Usare percorsi assoluti senza spazi. La build si ferma se cambiano gli input rispetto alla fase precedente. Per la riproduzione esatta il confronto finale controlla i digest, inclusi gli strumenti host registrati nel manifest. Il profilo di distribuzione della toolchain conta anche se la stringa della versione coincide.

~~~bash
set -euo pipefail
T=tools/async-tx-dma/arm
export JOBS=4
mkdir -p out
bash "$T/build.sh" "$PWD/out/xor-arm"
python3 -B "$T/verify.py" "$PWD/out/xor-arm" "$T/reports"
python3 -B "$T/excerpt.py" "$T/reports" > "$PWD/out/xor-arm/arm.json"
~~~

Per eseguire una sola fase alla volta, aggiungere come secondo argomento, in ordine, REF, pair, OFF, ON, transport o review. Il file di completamento nella directory di lavoro segnala il superamento della fase. In caso di build parziale ripartire da una directory nuova. La seconda riproduzione deve usare un checkout pulito e un altro output vuoto. I confronti si eseguono contro la medesima directory di rapporti. Le immagini, i moduli e i DTB rimangono in locale.

## Controlli

- [Ricetta REF](../../../buildroot/full-system/kernel/build-raid-modules.sh) tramite [kit](../../../kit/build-kernel.sh). Il kit controlla l'archivio e applica le nove patch in ordine. La ricetta conserva il profilo LCD e compila oggetti aggiuntivi forzando opzioni in Kbuild. Il kernel in NOR su un esemplare specifico non è attestato da questa ricostruzione. [Limiti del confronto storico](../../../docs/evidence/v1.91-rc1/storage-raid-modules.md).
- [Serie C](../../ethernet-consolidation/manifest.json) su una seconda vista privata dei sorgenti. I file immutati sono hardlink. Il solo driver Ethernet viene copiato prima di applicare C1 e C2, poi verificato contro R0. Niente C0, ETH-H, MEM-01, SATA-01, modifiche CESA aggiuntive o cambi di coalescenza. Tutti gli oggetti sono separati tramite O=. REF → OFF comporta due cambi di contesto, Ethernet e configurazione MD. Il confronto causale è OFF → ON.
- Le quattro personalità sono moduli e MD è abilitato. In [drivers/md/Kconfig](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/Kconfig) RAID456 seleziona RAID6_PQ, LIBCRC32C, ASYNC_MEMCPY, ASYNC_XOR, ASYNC_PQ e ASYNC_RAID6_RECOV. Ne derivano ASYNC_CORE e XOR_BLOCKS. RAID6_PQ_BENCHMARK è il default automatico per selezionare la routine P+Q al caricamento. FTRACE è già y nel profilo storico, FUNCTION_TRACER, DMATEST e debug DMA sono spenti. Il profilo comune viene copiato due volte, imponendo una sola differenza con scripts/config. Controlli su .config, auto.conf e autoconf.h. In presenza di ASYNC_TX_ENABLE_CHANNEL_SWITCH la ricerca ordinaria usa il tipo richiesto. Con OFF la ricerca ordinaria restituisce NULL. Il riuso del canale di una dipendenza può precederla in entrambe le configurazioni.
- Kbuild genera zImage, DTB, tutti i moduli e gli intermedi usati da A2. Lo staging usa strip dei simboli di debug e depmod con System.map. Il [selettore Samba](../../../buildroot/full-system/revival-smb-read-only) verifica il manifesto CESA per intero, inclusa la posizione extra/revival/algif_skcipher.ko. La prima prova ricompila crypto/algif_skcipher.c come modulo esterno con M=. La controprova seleziona lo stesso oggetto in-tree mediante la sola opzione Kbuild `CONFIG_CRYPTO_USER_API_SKCIPHER=m` nella chiamata modules. Si verificano .config invariata, stessa Module.symvers e un solo oggetto in più in modules.order. Nel profilo LCD resta `# CONFIG_CRYPTO_USER_API_SKCIPHER is not set`. Tutti i digest del manifesto vengono riletti sulla p1 in sola lettura.
- La prima review ha respinto l'albero integrale rispetto all'inventario p1. I simboli CRYPTO_SHA256 e CRYPTO_LIB_SHA256 erano già m in REF ma la sua ricetta conserva il sottoinsieme preesistente. I due moduli sha256_generic e libsha256 restano in full-OFF e full-ON con indici verificati. La seconda destinazione stage-OFF o stage-ON segue la selezione storica. Si escludono solo quei due oggetti e le relative voci di modules.order, poi si rigenerano gli indici e si verifica che tutti gli altri moduli e le loro dipendenze coincidano con l'albero completo. I digest del trasporto sono un vincolo ulteriore rispetto all'identità ABI. I moduli di avvio selezionati dal packer sono controllati separatamente.
- [Controllo MD](../../../buildroot/full-system/kernel/check-raid-modules.py) anche sul readback p1 per REF. Per ciascun profilo si verificano vermagic, ordine delle dipendenze MD, copertura degli import forti sugli export di Module.symvers, indice e contenuti dell'intero albero. In assenza di MODVERSIONS i CRC non certificano la compatibilità delle strutture. Vermagic e release identici non impediscono il caricamento di un oggetto sbagliato. Mantenere indivisibili kernel, RootFS1 e albero p1 del medesimo profilo. Nessun caricamento sperimentale sulla root esistente, nessuno scaricamento di moduli.
- La uImage locale unisce zImage e DTB pubblico kirkwood-ts419-6282 generato dai sorgenti con patch di scheda. Formato legacy del [kit](../../../buildroot/full-system/kernel/build-direct.sh), controllo di intestazione, CRC e spazio tramite [rescue_pair](../../../kit/preflight-nor.py). Si verificano [allineamento DTB e decompressione](../../../recovery/phase4/check_ram_map.py) rispetto agli ELF del kernel e del decompressore. L'immagine residente parte da 0x8000 e deve terminare prima di RootFS1 a 0xa00000.
- Il [packer](../../../buildroot/full-system/direct-rootfs1/pack.py) produce una RootFS1 minimale di laboratorio. Il suo init prevede la console seriale, ma il profilo LCD forza `console=ttynull`. La fixture è priva di avvio USB automatico e di un canale di ripristino utilizzabile. **Non installare queste immagini.** Il rapporto verifica a parte dipendenze e contenuti dei moduli dell'opzione USB. Restano fuori l'ambiente di manutenzione reale, i materiali privati, la mappa NOR fisica, il DTB individuale, l'avvio e il test di recupero.
- Per p1 si contano i blocchi dei file nel nuovo albero, arrotondando ogni file al blocco ext4 successivo e senza liberare quelli vecchi. La stima si confronta con i blocchi liberi al netto della riserva e con gli inode liberi. Non comprende le directory e l'eventuale crescita di metadati. Restano necessarie una root dedicata e le verifiche di creazione, lettura, avvio e rollback. Per il ritorno usare solo gli artefatti originali della procedura di recupero già qualificata, con kernel, RootFS1 e p1 corrispondenti.
