# RAID1-READ-03B · Contatori memoria

Questa verifica riguarda il costo statico sul riferimento 03, sorgente di readahead 80f11054, in due compilazioni Linux 6.12.119. Nessuna frequenza o durata è ricavata da QEMU. Gli estratti privati in vm03 comprendono i disassemblati completi dei due oggetti e le impronte delle quattro estrazioni.

| Voce | H3 Kirkwood | Guest ARM926 |
| --- | --- | --- |
| Compilatore, ARMv5TE AAPCS | -Os -mtune=xscale | -O2 -mtune=arm9tdmi |
| mm/readahead.o SHA256 | f75cb63ebd3ab8f093a7abcb447bad6fff7069c59d258e35038ca2f8ee184c13 | 560edd432e71b551bc6f10ee15c3fb92cd7362db65013ad12bbea97cba6c6f3c |
| mm/vmstat.o SHA256 | 41bb1256e455add26a48a5618b841474eaaa906567dd758e8ef58a8f274e5c75 | 61083c49c0916c3b57a95e7bab476e5831766058e03b0b09d5f70d20f5132d8a |
| v3_select, dimensione del simbolo | 1.464 B | 1.728 B |
| Guardia memoria, offset nella sezione .text | 608–64c hex | 5ac–5f0 hex |

Entrambi i kernel sono monoprocessore, con pagine da 4 KiB, HZ100, VM_EVENT_COUNTERS attivo, PSI e HIGHMEM disattivi. La guardia 03 usa sette istruzioni ARM nel ramo che trova abbastanza pagine libere e 18 posizioni nel ramo che esamina anche le pagine file, di cui quattro condizionate. Due letture logiche di stato nel primo caso, cinque nel secondo, oltre ai caricamenti da pool letterale. Il conteggio esclude il contesto di chiamata, i test di contesa e il rientro. Non indica cicli né latenza sul silicio.

Con RAM libera inferiore a totalreserve_pages più 256 pagine la 03 confronta NR_INACTIVE_FILE con 2048 pagine più NR_FILE_DIRTY e NR_WRITEBACK. Si tratta di un limite prudente e globale. Le pagine sporche e in scrittura possono appartenere anche ad altri insiemi, e una pagina inattiva può essere ancora utile. Il numero libero e la variazione cumulativa di pgscan_kswapd da soli non separano la pressione grave dal normale ricambio di cache. Nel guest col client NFS locale sono reclamabili anche pagine del client. Con un client remoto quella seconda copia non occupa la RAM del NAS.

In include/linux/vmstat.h le letture global_zone_page_state e global_node_page_state sono accessi atomici separati. Il gruppo non costituisce un’istantanea coerente. I contatori di eventi possono perdere aggiornamenti concorrenti e tornano a zero per riporto a 32 bit. Usare differenze unsigned tra bordi dello stesso boot, distinguendo pgscan_direct e pgscan_kswapd (pagine ispezionate) da pgsteal (pagine recuperate). Non sommare le suddivisioni per tipo di pagina ai totali per origine. Non fondare garanzie di correttezza su eventi approssimati.

La funzione all_vm_events in mm/vmstat.c aggrega 65 contatori su entrambe le configurazioni. Il blocco cpus_read_lock viene eliminato dal compilatore su queste build UP. Restano un azzeramento di 260 byte e un ciclo con sei istruzioni ARM per voce. La lettura di soli contatori puntuali evita questa scansione. Se usati, i contatori per CPU vanno limitati al profilo UP verificato. Non leggere /proc/vmstat a ogni marcatore.

## 03B, prima compilazione dei modi 5 e 6

| Voce | H3 Kirkwood | Guest ARM926 |
| --- | --- | --- |
| mm/readahead.o SHA256 | 16c47ecfc52c7ad237d21edc7f92dfe0c9b348ec73c3b717658b4fe905571eb8 | 48daf0f820a2c9ad79cc2728f6345039bbc744c0d22a7269b83d432e3b6a2a33 |
| rr_decide, dimensione del simbolo | 504 B | 496 B |
| Guardia memoria nella sezione .text | 1c4–204 hex | 168–1a8 hex |

Nei due disassemblati di vm03b la guardia usa sette istruzioni se basta la memoria libera e dieci ulteriori se deve valutare anche le pagine file. Il caso sotto soglia comporta una sola lettura logica ulteriore rispetto alla stessa condizione in 03. Il termine costante di 2048 pagine viene sostituito da totalram_pages diviso 32, con lo shift incorporato nell’addizione ARM. Il conteggio esclude il ritorno condizionale e la contabilità esterna. Il ramo raro legge sei valori di stato, i corrispondenti indirizzi e nessun elenco di zone.

Il cuscinetto corrisponde al 3,125% delle pagine gestite, arrotondato per difetto a pagine intere. La prima soglia resta totalreserve_pages più 256 pagine. Non usare la RAM nominale come misura esatta di totalram_pages. Il cuscinetto proporzionale raggiunge gli 8 MiB del vecchio riferimento quando ci sono 65.536 pagine gestite.

## 03B con il modo 7

La variante con recupero del credito mantiene identica la guardia memoria del pilota 5/6 su ciascun target. Restano sette istruzioni con RAM sufficiente, altre dieci sotto soglia e rispettivamente due o sei letture logiche di stato. I 68 byte di istruzioni della guardia coincidono fra le due edizioni di ogni target. Il nuovo costo riguarda anche la gestione delle discontinuità. Non si può dedurre il costo dell’intera politica dalla sola guardia.

| Voce | H3 Kirkwood | Guest ARM926 |
| --- | --- | --- |
| SHA256 di `mm/readahead.o` | `022c6121586f67ee7bdd6fbb3d570d45195c03a406628b2d356d82d522adaf66` | `ce0c161e744553063249755e0929a1365874eb5edda13900119accc3d3e4980f` |
| `rr_decide`, byte del simbolo | 504 | 496 |
| `rr_miss`, byte del simbolo | 108 | 188 |
| `rr_left` | 148 B | incorporata nei chiamanti |
| Offset della guardia in `.text`, estremi inclusi | `0x2c4–0x304` | `0x168–0x1a8` |
| SHA256 delle 17 istruzioni in ordine little-endian | `1e04b6fa477db496448303e8d084659bce5c7f165e4980e70a32ecec08d34d08` | `85d1093bb6d7e3520ae56c0896d5bfa4512011f81ade61c5abcd83b798543c7f` |
| `size` dell’oggetto, text/data/bss in byte | 7813/69/120 | 8832/69/120 |
| Delta text sul pilota 5/6 | +464 B | +520 B |

Il sorgente generato di `mm/readahead.c` ha SHA256 `a22bbc3c1c97218b9366db6889b5a8b7b2e6239846348295d3d8ffd050075f98` in entrambi i casi. Le due compilazioni Kirkwood corrispondono alle note kernel con SHA256 `07eb67fc67e0ccbaeec20543944c01c308aeecea7ab50d2977447b7ed209bd00`. Il nuovo campo occupa i quattro byte di allineamento precedenti a `prev_pos`. Gli assert in compilazione verificano gli offset 20 e 24 e la dimensione complessiva di 32 byte. L'oggetto diagnostico include i contatori, i modi precedenti e il controllo. Il suo delta non stima il costo della sola patch di produzione.

Per ripetere sul rispettivo oggetto, impostare `CROSS_COMPILE` al prefisso della toolchain ARM e `OBJ` alla directory degli oggetti. Confrontare le istruzioni agli offset indicati, separando i riferimenti letterali dai caricamenti dei contatori.

```sh
"${CROSS_COMPILE}objdump" -dr --disassemble=rr_decide "$OBJ/mm/readahead.o"
"${CROSS_COMPILE}nm" -S "$OBJ/mm/readahead.o" | grep -E 'rr_decide|rr_miss|rr_left'
"${CROSS_COMPILE}size" "$OBJ/mm/readahead.o"
```
