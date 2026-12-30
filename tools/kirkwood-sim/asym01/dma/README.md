# DMA · Quanta cache attraversa un descrittore RX?

**H3/96, Linux 6.12.119, MTU 1500.** Il driver tratta 1.536 byte a ogni map e unmap RX nel percorso ordinario, anche per i piccoli riscontri TCP. Il Feroceon usa istruzioni di intervallo. Le 48 linee coperte non equivalgono a 48 istruzioni o ad altrettante transazioni DRAM. Nessuna modifica al driver.

## Percorso verificato

- MIDR storico 56251311 in ETH-06 cache-91-v1. In `arch/arm/mm/proc-feroceon.S` 605–606 identifica 88FR131, maschera fffffff0. `cache.c` 650–661 seleziona `feroceon_range_dma_map_area` e `feroceon_dma_unmap_area`. Anche se H3 abilita CPU_FEROCEON_OLD_ID, il percorso più antico a ciclo per linea non corrisponde a questo MIDR.
- Kconfig ARM_L1_CACHE_SHIFT 5, VIVT, OUTER_CACHE, CACHE_FEROCEON_L2, ARCH_HAS_SYNC_DMA_FOR_DEVICE/CPU e DMA_NEED_SYNC. HIGHMEM e override L2 write-through disabilitati. `arch/arm/mach-mvebu/kirkwood.c` 171 inizializza L2. FDT H3-01B con kirkwood-cache e senza proprietà dma-coherent. Modello DMA diretto non coerente, senza bounce o override del bus. Nessun campionamento live delle funzioni o dei registri.
- `mv643xx_eth.c` H3 615–646 e 2462–2477, `net/core/skbuff.c` 729–792. MTU + 36 arrotondato a 8 dà 1.536, riallineamento extra 0. Fragment da 1.824 B comprensivo di NET_SKB_PAD 32 e shared info allineata 256. In `net/core/skbuff.o` H3, __netdev_alloc_skb a 0x4c88–98 aggiunge 63, azzera i 5 bit bassi e aggiunge 256. Con la riserva iniziale di 32 B resta una finestra di 1.536. Il prefisso hardware di 2 B viene riservato dopo il map. RX 532–568 smappa tutta buf_size prima dei controlli, sottrae prefisso e FCS per il payload SKB.
- `kernel/dma/direct.h` 56–122, `arch/arm/mm/dma-mapping.c` 627–711 e 1800–1813. RX FROM_DEVICE sulla finestra allineata, map con una coppia MCR L1 di invalidazione, poi L2. Unmap ancora L2, L1 rientra immediatamente (ASM 418–420). In `cache-feroceon-l2.c` 102–195 ogni coppia L2 copre al massimo 1.024 B e resta nella pagina da 4 KiB. Le coppie delimitano tratti con IRQ locali mascherati, con dsb finale per passata L2. Per un RX completo risultano 1 coppia L1 e 4–6 L2. TX TO_DEVICE pulisce L1 e L2 al map, nessuna invalidazione al ritorno. Dimensioni variabili, header TSO coerenti separati dalle mappature streaming.

## Riscontro e limiti

ETH-06 85, finestre diagnostiche GE0 2 e 6, 32 MiB ciascuna a 4 MiB/s nominali. Per MiB nella finestra TX risultano 70 map RX e 764,344 TX. Nella finestra RX risultano 742,406 RX e 41,406 TX. Le coppie map/unmap tornano sui totali. Le direzioni inverse includono i riscontri, senza classificazione certa dei singoli ACK. Ritrasmissioni 99 e 7. Sono controlli storici strumentati, non una misura dei cicli H3. A 742,406 eventi/MiB servirebbero 1.347 ns eliminabili per evento per recuperare 1 ms CPU/MiB.

Sensibilità di `mm/page_alloc.c` 5044–5085 su frammenti omogenei discendenti. Su 32 KiB quattro delle 17 posizioni richiedono tre coppie L2 per passata, incluse le code brevi oltre confine. Altre 13 ne richiedono due. Riservare in anticipo 96 B aggiuntivi mantenendo identica la finestra DMA ridurrebbe 4,471 a 4,235 coppie medie complessive e conserverebbe 17 posizioni. Con 224 B extra ne restano 16. Su 4 KiB il vantaggio svanisce. Intercalare allocazioni diverse cambia gli offset. Il padding aumenta truesize e può peggiorare pressione e coda. Archiviare salvo prova di costo e distribuzione effettiva. Mai accorciare l'unmap a byte_cnt o saltare sincronizzazioni. Per una verifica futura distinguere costo di refill e accesso ai dati, mantenendo proprietà DMA e gestione degli errori.

## Riproduzione

Dalla radice del simulatore, senza rete. Seconda forma opzionale con sorgenti, oggetti Kbuild originali, sorgente H3 dopo le patch e DTB di archivio. Pin in `pins.json`.

```sh
T=tools/kirkwood-sim/asym01/dma
E=wiki/docs/testing/evidence/eth06
sh "$T/check.sh" "$E"
sh "$T/check.sh" "$E" "$SRC" "$OBJ" "$DRIVER" "$DTB"
```
