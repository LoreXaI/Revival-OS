# Provenienza Ethernet e controllo delle immagini storiche

[Inventario leggibile da macchina](inventory.json) · [Controllo indipendente](audit.py) · [Qualifica fisica della serie C](https://github.com/LoreXaI/Revival-OS/blob/389ded37b221669903200be7f369efce8482325c/docs/evidence/v1.91-rc1/kernel-mv643xx-c-series-results.md) · [Preparazione delle immagini](https://github.com/LoreXaI/Revival-OS/blob/389ded37b221669903200be7f369efce8482325c/docs/evidence/v1.91-rc1/tools/ethernet/c-series-qualification.md) · [Recupero](RECOVERY.md)

## Quale r4

* [r4-firmware](https://github.com/LoreXaI/Revival-OS/tree/8e196b60a6d73fac3d5d5e93a74d8785533a9250) fissa la sorgente. È il punto comune fra [candidate/1.91](https://github.com/LoreXaI/Revival-OS/tree/71e19781e4201df817714b7ea17e2b5a3f271e82) e [experimental/mv643xx-eth](https://github.com/LoreXaI/Revival-OS/tree/389ded37b221669903200be7f369efce8482325c). Il confronto con HEAD è riferito esplicitamente a questa fotografia della candidata. Il delta di 38 file riguarda recupero storage, dashboard e documentazione. Le sorgenti che governano la serie Linux e la ricetta del kit coincidono sui percorsi elencati in `same_paths`. Rimane separata la compatibilità funzionale del sistema completo, in particolare la sequenza di avvio e importazione di MD.
* [r4 operativa](https://github.com/LoreXaI/Revival-OS/blob/8e196b60a6d73fac3d5d5e93a74d8785533a9250/docs/evidence/v1.91-rc1/storage-r4.md) usava il kernel LCD già in NOR e il modulo `md-mod.ko` ricompilato per la root USB B. Per il ritorno storico si dispone del kernel con zImage di 1.652.936 B e prefisso SHA-256 di `.notes` `d96df2bd`. Il kit generico produce anche un profilo services diverso, con propria configurazione, ABI e identità Kbuild.
* **r4 OFF della serie C** è il controllo ricostruito LCD Lab. zImage di 1.653.264 B e prefisso `04cb150c`. Solo questa ricostruzione consente di confrontare r4 OFF con la r4 strumentata a parità di build. Il kernel in NOR ha il driver incorporato. Cambiare il solo modulo MD o la root USB lascia il codice Ethernet invariato.
* **R0 MEM-01** è C2 senza sonde. Il confronto fisico principale r4 → C1 → C2 ha C0 attivo su tutti e tre i bracci. Le evidenze trasmesse a B con `.notes` `7c25219c…` riguardano C2+C0. Il comportamento di C2 OFF resta da misurare sul banco. [MEM-01 congelata](https://github.com/LoreXaI/Revival-OS/tree/29214f170259a58575da8ffac3a038b355db3cd1/tools/kirkwood-sim/mem01) separa l'audit R1, le sensibilità ibride e il piano hardware.

## Serie di scheda

Linux 6.12.119, archivio `linux-6.12.119.tar.xz`, SHA-256 `143b287965acb9e270095b95894e59e2eba306d7e1f6b260d4ba74fca70c0333`. La serie di scheda nel manifest segue l'ordine di [Buildroot e kit](https://github.com/LoreXaI/Revival-OS/blob/8e196b60a6d73fac3d5d5e93a74d8785533a9250/kernel/patches/6.12/series). Nessun diff della serie modifica mv643xx_eth. Nel profilo LCD le correzioni dei driver modulari raggiungono il sistema tramite i moduli dell'ABI corrispondente. La sola zImage non ne certifica la presenza.

| Ordine | Provenienza | Dipendenza e funzione |
|---|---|---|
| 0001 | Revival, ereditata | Mantiene in sola lettura le sei partizioni NOR nel DTS. Verificare anche il DTB effettivo |
| 0002 | upstream `23073a888ba1` | Rilascio cache DMA CESA in errore |
| 0003 | upstream `e3e30b405e0b` | Rilascio del padding alla preparazione DMA fallita |
| 0004 | upstream `f523d3ccd581` | Richiede 0003. Estende il rilascio al rifiuto della richiesta |
| 0005 | backport v2 3/8 | Ultimo blocco SRAM completo nel percorso hash TDMA |
| 0006 | backport v2 4/8 | Hash esterno HMAC. Unità di compilazione con 0007 su questa base |
| 0007 | adattamento Revival | Richiede 0006 e adatta shash import alla 6.12 |
| 0008 | correzione locale r4 | MD chiude la contabilità anche a timestamp zero. La proposta mainline è separata |
| 0009 | esperimento MD incluso in r4 | Richiede 0008 per la qualifica. Check nativo ARM32 con profondità quattro |

Classificazione e riferimenti upstream provengono dal [catalogo r4](https://github.com/LoreXaI/Revival-OS/blob/8e196b60a6d73fac3d5d5e93a74d8785533a9250/kernel/patches/6.12/catalog.json). Gli URL di origine di 0008 e 0009 sono riferimenti tecnici. Le patch addizionali firstboot DTS e handoff Feroceon L2 hanno indice nullo nel presente inventario. Restano esterne alla serie ordinaria. Il DTB r4 resta congelato con GE1 su MPP20–23. Nessun recupero SATA-01.

## Varianti Ethernet

Le undici patch e il generatore C0 del ramo storico sono inventariati con sorgente, SHA-256 e ultimo commit che ne cambia il contenuto. Solo C1 e C2 entrano nel profilo di integrazione. Non aggiungere la vecchia serie come prerequisito.

| Variante | Base e contenuto | Destinazione |
|---|---|---|
| ETH-00 → 01 → 02 → 03 → 04 | r4, vecchia diagnostica, credito TX, credito refill, riordino, rimborso del debito RX | Archivio. ETH-04 può arrivare a 80 tentativi e usa un percorso IRQ distinto dalle alternative successive |
| ETH-05A o ETH-05B | Alternative su ETH-04. ACK in IRQ con lock, oppure mascheramento di entrambe le banche | Escluse dopo arresti sul ferro. Per A la condizione esatta del guardiano rimane ignota. Per B si sono osservati 2.143 IRQ in 2,03 s per 25 pacchetti in quiete |
| C1 `4d6984b` | r4, TX ordinario fino a 64 descrittori per callback positiva in turni da 16. Recupero forzato su perdita link distinto | Prerequisito di C2 |
| C2 `3d40776` | C1, fino a 64 **tentativi** di refill condivisi fra code in turni da 16. Include il fallimento OOM. Usa il residuo anche quando RX raggiunge il budget | R0 senza diagnostica. Base per ETH-H e poi R1 |
| C3 | C2 con fino a 16 tentativi supplementari per debito idoneo | Esclusa. Cambia il tetto di lavoro per callback |
| C0 `3d40776` | Overlay su r4, C1 o C2. Definizione per oggetto `CONFIG_MV643XX_ETH_IRQ_DIAG` | 40 contatori originari più 28. Nelle campagne base le quattro letture MMIO aggiuntive per azione erano spente |
| ETH-T0 `e173fdb` | Dopo overlay C0 su C2, `CONFIG_MV643XX_ETH_T0`, GE0 integrata senza NETPOLL | Laboratorio. Anche MEM-T0 richiede una costruzione dedicata. Escludere entrambi dai confronti OFF |

[Arresti ETH-05](https://github.com/LoreXaI/Revival-OS/blob/389ded37b221669903200be7f369efce8482325c/docs/evidence/v1.91-rc1/kernel-mv643xx-physical.md) · [Overlay originale](https://github.com/LoreXaI/Revival-OS/blob/389ded37b221669903200be7f369efce8482325c/docs/evidence/v1.91-rc1/tools/ethernet/c0/overlay.py)

Il valore RX 64 indica il peso ordinario `NAPI_POLL_WEIGHT` di `netif_napi_add`. Il limite effettivo è il budget passato dal kernel. Il lavoro di link consuma anch'esso unità nel contatore ereditato. C2 lascia intatta la configurazione iniziale di `set_rx_coal(mp, 250)` e `set_tx_coal(mp, 0)`. La rilettura fisica conferma 250/0 µs su C1 e C2. La variazione temporanea di tali valori appartiene a un altro esperimento. Nessuna scrittura aggiuntiva proposta. Le guardie DMA, OOM e teardown di ETH-H e la scelta dell'allocatore R1 si valutano su alberi distinti.

## Configurazione e confronto

LCD Lab, little-endian ARM, `6.12.119-lcd-lab-revival-direct-services`. La build storica riporta GCC 13.3.0 Buildroot 2021.11-12449-g1bef613319, binutils 2.41, `revival@lab` e `#1 Mon Nov 30 16:28:36 CET 2026`. Le immagini hanno `CONFIG_MV643XX_ETH=y`, HZ 100, PREEMPT_NONE, MD e CESA modulari, senza kexec. Le definizioni diagnostiche passano da CFLAGS per oggetto e non sono desumibili dal solo hash di `.config`. La verifica NETPOLL richiede una configurazione separata e resta una verifica di compilazione.

| Immagine | zImage B | Wrapper B | SHA-256 oggetto, prefisso | SHA-256 .notes, prefisso |
|---|---:|---:|---|---|
| r4 OFF | 1.653.264 | 1.665.020 | `018c068d` | `04cb150c` |
| r4+C0 | 1.653.584 | 1.665.340 | `2cf4c6a2` | `f1bc8ad9` |
| C1+C0 | 1.654.064 | 1.665.820 | `a7e56efd` | `d7484001` |
| C2+C0 | 1.653.696 | 1.665.452 | `5a3b884b` | `7c25219c` |

## Esito e riproduzione dell'audit

**4/4 build storiche verificate.** Ricalcolate le 36 impronte degli artefatti dei quattro manifest, confrontate con il riepilogo di laboratorio e con le identità zImage e `.notes` pubblicate. Estratta la sezione `.notes` da ogni ELF e verificato il contenuto contro il file separato. Per i quattro wrapper verificati hash privati, CRC di intestazione e dati, dimensione e prefisso zImage. Le quattro configurazioni coincidono (SHA-256 `e6f1dd0846f208efe38330dc95c6bc0ce3b46c450e68a847b108ae424d547d06`) e coincidono le 6.301 righe di `vmlinux.symvers`. Senza errori nei log depmod conservati. La verifica del log non esegue nuovamente depmod.

A partire dal sorgente archiviato di r4 OFF l'audit ha riprodotto il sorgente C1 e quello C2, senza fuzz o offset, e tutti e tre gli overlay C0 presenti nelle immagini di laboratorio. Il confronto è byte per byte sui sorgenti. Gli hash completi inclusi oggetti e zImage sono in [inventory.json](inventory.json). L'audit storico non stabilisce da solo l'identità di una nuova build, del suo DTB o del firmware completo.

Dalla directory di questo documento, con Python 3.10+ e Git, indicare un clone con la storia completa dei due rami fissati. La modalità pubblica legge solo gli oggetti Git locali e il manifest. Verifica base comune, percorsi congelati, ordine, dipendenze, digest delle patch e riscontro documentale delle quattro identità zImage e delle quattro sezioni `.notes`. Per il confronto locale aggiungere il percorso dell'archivio privato originale, con `images.tsv` nella directory superiore a `images`. Questa seconda modalità richiede anche GNU patch e crea i sorgenti di confronto in una directory temporanea. Nessuna delle modalità rigenera le immagini.

```sh
python3 -B audit.py --repo "$REPO"
python3 -B audit.py --repo "$REPO" --images "$CAMPAIGN/images"
```
