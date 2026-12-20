# RC-INT-01 v2 · Kernel LCD e avvio USB

**Verifica offline sul TS-419P+ come destinazione.** Le cinque build producono un kernel ARM, una copia invariata della RootFS1 di manutenzione e l'albero moduli da abbinare alla p1. Il [rapporto](result.json) contiene le impronte complete. Nessuna immagine privata è distribuita qui. Le verifiche non includono accensione, rilevamento dei dischi o recupero fisico.

| Profilo | p1 verificata | zImage, byte | uImage, byte | Margine 7 blocchi | Margine slot 2 MiB | SHA-256 .notes, prefisso |
|---|---|---:|---:|---:|---:|---|
| R0 | S0, S1 | 1.653.272 | 1.665.028 | 169.980 | 432.124 | ffc080d08956009b |
| ETH-H | S0, S1 | 1.653.552 | 1.665.308 | 169.700 | 431.844 | 31ead43686152413 |
| R1 | S0, S1 | 1.653.000 | 1.664.756 | 170.252 | 432.396 | 9b1c68bf28a3071b |
| X0 | X0 | 1.653.400 | 1.665.156 | 169.852 | 431.996 | d76035e3900c7991 |
| X1 | X1 | 1.653.424 | 1.665.180 | 169.828 | 431.972 | d9938e57a29dc079 |

La seconda compilazione dal [checkout pulito 1586f225](https://github.com/LoreXaI/Revival-OS/tree/1586f2257b381db4148c8fdb7c76ec078387f61d/tools/rc-int-01/kernel) riproduce 77 file per profilo, 385 su 385. Su entrambe le compilazioni la matrice usa le p1 G2/rev2 con la correzione cron. Tutti gli otto abbinamenti previsti superano il controllo. Vengono respinti quattro scambi di p1 e, in una suite distinta, cinque guasti di avvio iniettati su copie private di R0.

## Confronti riproducibili

La [serie della candidata](../../../kernel/patches/6.12/series) resta completa, comprese le patch MD 0008 e 0009. L'ambiente di laboratorio usa Linux 6.12.119, release `6.12.119-lcd-lab-revival-direct-services`, GCC Bootlin ARMv5 13.3.0 e binutils 2.41. Le differenze del driver sono nell'[inventario Ethernet](../ethernet/README.md).

- R0 impiega C2 senza sonde. ETH-H e R1 cambiano solo il profilo Ethernet. La preparazione usa il kit originale con `--raid-modules`. Le tre ricompilazioni mantengono le stesse undici opzioni aggiuntive passate a Kbuild. Vengono confrontati configurazione, header generato, simboli, intero albero dei moduli ricompilati e albero p1 selezionato. Tutti i 63 file di p1, compresi 49 moduli e gli indici, coincidono fra i tre profili.
- X0 e X1 mantengono R0. Qui MD e le dipendenze RAID sono in Kconfig anche per il codice incorporato, incluso il benchmark RAID6. La sola differenza configurata fra X0 e X1 è `ASYNC_TX_DMA`. Fra i loro alberi p1 cambiano `async_tx.ko`, `async_raid6_recov.ko` e i due indici `modules.dep` e `modules.dep.bin`. Il confronto che isola questa opzione è **X1 contro X0**. Il [rapporto XOR originale](https://github.com/LoreXaI/Revival-OS/blob/69f765eca8aa67ee07dc12d0590006484b780ba4/tools/async-tx-dma/arm/README.md) documenta anche il controllo di provenienza per `algif_skcipher.ko` e le limitazioni dell'ABI senza MODVERSIONS.
- `CONFIG_BLK_DEV_LOOP` è disattivata in tutti e cinque i profili. Nessun albero contiene `loop.ko`. La presenza di `losetup` in userspace non abilita la prova RAID5 su loop. Serve una coppia di controllo con supporto identico e qualificato separatamente prima di considerare quella prova.

Il riepilogo controlla direttamente il manifesto CESA delle quattro immagini p1 e tutti i suoi sette file. Per la release LCD Lab la sola voce di trasporto è `extra/revival/algif_skcipher.ko`, SHA-256 `0f11125fa86b1162ed87dc7609e876474e1312666c5123e66d9441c907e5245f`. I moduli `af_alg.ko` e `marvell-cesa.ko` sono controllati nell'albero dei 63 file. Per S1 il controllo copre anche gli otto file del manifesto dedicato. Ciò documenta la presenza del trasporto. Il provider effettivo di ciascuna richiesta richiede osservazione a runtime.

## Vincoli di avvio e recupero

La coppia storica di rientro e la coppia C2+C0 forniscono lo stesso DTB privato di 11.692 byte e la stessa RootFS1. I nuovi wrapper sommano zImage, DTB e 64 byte di intestazione legacy. Si controllano CRC, indirizzi di carico e ingresso a `0x04000000`, allineamento e spazio per la decompressione. L'immagine residente di 5.358.192 byte parte da `0x8000` e termina prima della RootFS1 a `0xa00000`. Il prefisso storico di 1.835.008 byte usa riempimento a zero. Il riempimento `0xff` del kit generico produce un hash diverso.

La RootFS1 da 9 MiB contiene un archivio compresso da 5.950.238 byte, 16.185.344 dopo espansione. Il controllo esamina i percorsi di avvio USB e manutenzione, confronta le identità senza stamparle e verifica il riferimento a p2 e l'UUID effettivo di p1. Non accede a una p2 reale. Fra i 25 moduli nel CPIO storico, `md-mod.ko` e `marvell-cesa.ko` differiscono dai file in p1. Restano esterni ai 12 moduli della sequenza USB automatica, tutti identici ai corrispondenti moduli del profilo. La verifica lascia aperta la convalida fisica della manutenzione.

Mantenere insieme kernel, RootFS1 e p1, comprese le copie di ritorno. Il soccorso in RAM richiede ancora un kernel NOR avviabile. Una p1 di riserva non ripara la NOR. Prima di ogni eventuale finestra fisica restano da accertare letture correnti concordi, digest del deposito locale, percorso di recupero per l'esemplare e protezione separata dei dati, come da [registro di recupero](https://github.com/LoreXaI/Revival-OS/blob/8862a08a48305f1b35a0b4e94f209da9ad6551fb/tools/ethernet-consolidation/inventory/RECOVERY.md). La seconda copia indipendente rimane un’attività di conservazione separata e non blocca questa campagna. Il passaggio XOR rigenera per confronto anche la vecchia fixture minimale. Questa rimane nella directory temporanea, priva della manutenzione operativa. Non usarla per avviare il NAS.

## Replica in laboratorio

Eseguire da checkout pulito. Servono Bash, GNU make, GNU patch, tar, xz, bc, Bison, Flex, m4, GCC host, dipendenze ELF e Linux, kmod, e2fsprogs e Python 3.11 o successivo. Preparare separatamente il checkout `XOR_REPO` sul commit `69f765eca8aa67ee07dc12d0590006484b780ba4` con la storia fino a `8862a08`. Le variabili esportate `CROSS_COMPILE`, `LINUX_ARCHIVE`, `LCD_NET`, `INCUMBENT`, `P1` e `BUSYBOX` indicano gli stessi input del [manifest ARM](https://github.com/LoreXaI/Revival-OS/blob/69f765eca8aa67ee07dc12d0590006484b780ba4/tools/async-tx-dma/arm/reports/inputs.json). P1 qui è la base r4. Le p1 finali si controllano in seguito.

Esportare anche `RETURN_PAIR` e `C0_PAIR` verso le due directory private con kernel e RootFS1 storici verificati. Lavorare su file locali con percorsi assoluti. `scratch` e `output` devono essere nuovi, sotto directory private esistenti. Il filesystem di `scratch` deve supportare hard link. Per una replica usare altri due percorsi e ripetere da un secondo checkout pulito.

~~~bash
set -euo pipefail
umask 077
export JOBS=7 LC_ALL=C
t=tools/rc-int-01/kernel
bash "$t/prepare.sh" "$scratch" "$output"
bash "$t/ethernet.sh" "$scratch" "$output" R0 ETH-H R1
bash "$t/xor.sh" "$scratch" "$output"
~~~

Per ciascun profilo `output` contiene manifest SHA256SUMS, `receipt.json`, coppia di avvio, ELF per i controlli, configurazione, note, simboli e moduli. Le immagini finali `S0.ext4`, `S1.ext4`, `X0.ext4`, `X1.ext4` sono nella directory `roots`. Prelevare i valori attesi `sha_S0`, `sha_S1`, `sha_X0` e `sha_X1` dal registro della build p1 indipendente. La verifica ripete e2fsck in sola lettura, estrazione, controllo delle note, ricostruzione del wrapper e confronto dei 63 file. I quattro scambi intenzionali devono fallire sui moduli. La prova separata su copie private riscrive il manifest dopo ciascun guasto e richiede il rifiuto di entrambi gli errori CRC, dell'indirizzo, del DTB e della RootFS1 alterati.

~~~bash
python3 -B "$t/check.py" "$output" "$roots" R0 S0 "$sha_S0"
python3 -B "$t/matrix.py" "$output" "$roots" \
  --S0 "$sha_S0" --S1 "$sha_S1" --X0 "$sha_X0" --X1 "$sha_X1" > "$output/matrix.json"
python3 -B "$t/negative.py" "$output/R0" > "$output/negative.json"
~~~

Per un controllo preliminare senza S1 è possibile omettere il relativo argomento. Il riepilogo completo richiede tutte e quattro le p1. Per la verifica delle due compilazioni, identificare con `first` e `second` le due directory di output.

~~~bash
cmp "$first/matrix.json" "$second/matrix.json"
cmp "$first/negative.json" "$second/negative.json"
python3 -B "$t/summary.py" "$first" "$second" \
  "$first/matrix.json" "$first/negative.json" "$roots" > "$first/replay.json"
cmp "$t/result.json" "$first/replay.json"
~~~
