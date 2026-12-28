# Quanta parte del confronto RAID1 si può eliminare?

**MEM-04C · 96 · Linux 6.12.119 · laboratorio in RAM.** Su due pagine identiche l'uso diretto di `__bitmap_equal` riduce del **78,05% le posizioni di istruzione ARM attraversate**. È stato il primo riferimento nativo per semplicità e disponibilità. Un ciclo C su quattro parole ne attraversa ancora meno. La quota di CPU realmente recuperabile sul Kirkwood rimane ignota. Nessuna modifica a MD, al firmware o alle priorità del worker.

[Indice MEM-04C](mem04c.md) · [Percorso nelle immagini](mem04c-raid-compare.md) · [Distanza fra buffer](mem04c-confronto.md) · [Feroceon](mem04c-feroceon.md) · [Tracce e impronte](evidence/mem04c/v1/page.json)

[Riscontro fisico separato in RAM sulla 96](mem04c-ram1.md)

## Come riutilizzare un confronto già nativo?

Il chiamante chiede soltanto se esiste una differenza. Per due puntatori allineati a parola e una pagina completa da 4.096 B la prova usa `!__bitmap_equal(a, b, 32768)`. La negazione trasforma “uguale” in “diverso” e la lunghezza è in **bit**. Ogni altro caso della prima variante conserva `memcmp(a,b,n) != 0`. Il predicato non è un sostituto lessicografico di `memcmp`.

* La [funzione esportata](https://github.com/gregkh/linux/blob/v6.12.119/lib/bitmap.c#L37-L51) scorre 1.024 parole su ARM32. Il [wrapper](https://github.com/gregkh/linux/blob/v6.12.119/include/linux/bitmap.h#L367-L384) può tornare a `memcmp` se il compilatore conosce l'allineamento della dimensione. Sulla 96 il simbolo diretto è a `c0174478`. La chiamata nel modulo attuale resta a `memcmp`.
* In [ZRAM](https://github.com/gregkh/linux/blob/v6.12.119/drivers/block/zram/zram_drv.c#L194-L213) il confronto a parole identifica una pagina uniforme. Qui occorrono due sorgenti e la verifica completa fino alla prima differenza. [KSM](https://github.com/gregkh/linux/blob/v6.12.119/mm/ksm.c#L1842), [deduplicazione VFS](https://github.com/gregkh/linux/blob/v6.12.119/fs/remap_range.c#L243) e [RAID10](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid10.c#L2421) non giustificano un cambio globale.
* Dai [cicli XOR ARM](https://github.com/gregkh/linux/blob/v6.12.119/arch/arm/include/asm/xor.h#L47-L70) e dalla [copia Feroceon](https://github.com/gregkh/linux/blob/v6.12.119/arch/arm/mm/copypage-feroceon.c#L18-L34) si può riprendere il caricamento multiplo. Il prototipo legge **16 B per sorgente** per giro con LDMIA e confronti condizionali. Nessuna scrittura, manutenzione della cache o prelettura PLD. Il passo di 32 B e il prefetch della copia restano alternative da valutare solo con evidenza sul silicio.

## Qual è il risultato riproducibile?

Previsione `a266a3c` prima delle tracce, almeno metà delle posizioni risparmiate a pagina uguale, zero divergenze. Con GCC Bootlin 13.3.0, ARMv5TE, stato ARM e opzioni in allegato, disassemblaggio e confronto integrale con `vmlinux` 96 `e6413c73`. Identici tutti i 64 B del riferimento e i 112 B di `__bitmap_equal`, impronte `63127aed` e `7e4a9441`. La verifica indipendente di A sul ramo diagnostico locale `01728f3` concorda sul riferimento e sul modulo `017fd7f2` nelle due p1 e nelle RootFS1. L'identità dei due corpi non implica quella dell'intero chiamante compilato.

| Lunghezza e prima differenza, offset da zero | Riferimento | C una parola | C quattro parole | Bitmap diretto con controllo | ARM LDMIA |
|---|---:|---:|---:|---:|---:|
| 4.096 B uguali | 32.778 | 7.183 | 5.393 | 7.194 | 2.314 |
| 4.096 B, byte 0 | 12 | 17 | 29 | 29 | 16 |
| 4.096 B, byte 31 | 260 | 66 | 50 | 78 | 25 |
| 4.096 B, byte 4.095 | 32.772 | 7.178 | 5.384 | 7.190 | 2.311 |
| 3.584 B uguali | 28.682 | 6.287 | 4.721 | 28.695 | 28.684 |
| 511 B, byte 510 | 4.092 | 938 | 723 | 4.105 | 4.094 |

Due esecuzioni complete delle stesse 30 tracce QEMU user ARM926, una istruzione per blocco tradotto. Incluse le funzioni richiamate, esclusi cinque passi esterni comuni. Sulla pagina intera allineata le alternative attraversano **zero** istruzioni del confronto generico. Il riferimento conta anche 4.096 LDMNE con predicato falso nel caso uguale. Un LDMIA che legge quattro registri conta una volta. Questi costi fisici sono diversi. Il primo byte discordante e il ripiego su coda parziale sono controesempi a un guadagno universale. Le due varianti C gestiscono autonomamente le parole intere delle code e tornano al riferimento per byte residui o disallineamento.

## Quali regressioni sono escluse dal banco in RAM?

**159.746 casi per metodo.** Discordanza in ciascuna delle 4.096 posizioni in entrambi i versi, taglio subito prima e dopo, due differenze con lo stesso bit su parole distinte, 16 combinazioni di allineamento e lunghezze 0–4.096 a ridosso di pagine inaccessibili. La variante C aggrega con OR gli XOR delle coppie, evitando che due differenze si annullino. Controllo host ASan e UBSan a parola da 64 bit, ARM a 32 bit. Nessuna divergenza.

**690 decisioni ARM e 552 host.** Il banco estrae `process_checks` dal sorgente con impronta fissata, sostituisce la sola funzione di confronto e rappresenta in RAM BIO, copie e contatori. Due membri e due slot inutilizzati. Per ogni metodo 138 casi su 1, 7, 8, 9, 15, 16, 63, 64, 127 e 128 settori, check e repair, contenuti identici, errori ai bordi e multipli, byte fuori intervallo quando rappresentabile e fallimento di ciascuna lettura separatamente.

Verificati scelta della sorgente, contabilità dei settori dell'unità discordante, intenzione di copia, riferimenti pendenti e destinazione del completamento. Con letture sane il check segnala lo scarto senza copiare, repair prepara la copia. Una lettura fallita conserva il recupero da quella sana anche nel check. Nessuna sorgente valida è un caso gestito a monte. Mancano scritture vere, concorrenza, barriere, annullamento, errori dei dispositivi e verifica dei dati persistenti. Una futura patch dovrà conservare ordine, lunghezza effettiva di ogni pagina, riferimenti, rilascio delle barriere e percorsi di recovery. Non è qualificata da questa prova.

## Quanto varrebbe sul NAS?

A 35,976342 MiB/s logici e 1,6 GHz si hanno circa **42,41 cicli per byte per tutto il check**. Un peso del 50% come nel precedente x86 richiederebbe 21,21 cicli/byte per il solo confronto. Il prodotto fra quota CPU iniziale del confronto e sua riduzione relativa misurata deve superare il 5% più i costi introdotti per superare la soglia globale. Il numero di istruzioni non fornisce nessuno dei due fattori.

Il confronto autonomo in RAM con ordini invertiti e distanze variate è stato poi eseguito in [RAM1](mem04c-ram1.md). Resta da misurare la quota nel check solo se il risultato cambia la decisione. S5.2–3 delimitano `sync_request`, S5.4 arriva dopo il lavoro e S7 include altri costi del worker e IRQ. Due letture del clock intorno al ciclo su massimo 16 pagine per unità campionata e un riepilogo ogni 64 unità da 64 KiB costerebbero circa 576 B/s di esportazione a 64 B per record, contro 1,18 MB/s per due record a pagina. Misurare separatamente il costo dei clock con OFF/ON/OFF. Scartare se il guadagno scompare nelle diverse disposizioni o se il costo della misura lo copre.

Per riprodurre usare [codice e procedura](https://github.com/LoreXaI/Revival-OS/tree/experimental/kirkwood-sim/tools/kirkwood-sim/mem04c) e [manifesto](evidence/mem04c/v1/manifest.json). Il ripristino consiste nel terminare l'eseguibile isolato. Nessun dispositivo MD viene aperto.
