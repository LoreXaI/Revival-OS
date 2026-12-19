# Dal controller SATA alla CPU del TS-419P+

**Nell'avvio r4 osservato le quattro porte del 7042 raggiungono il core ARM attraverso un solo figlio INTx.** L'[inventario](../inventory.tsv) e la [lettura del vettore](../hardware.md) identificano `0000:01:00.0`, sotto `0000:00:01.0`, e la riga Linux `35 mvebu-INTx 0 Level`. Il numero Linux 35 vale per quella registrazione. Il figlio 0 e l'ingresso Orion 9 sono numeri hardware di due domini diversi. Il SATA integrato risulta senza driver per il conflitto su MPP21. Il percorso SoC simulato presuppone che il probe abbia successo.

## Riscontro offline sul DTB e sul codice

Decompilati il kit ricostruito e il [DTB LCD r4 con indirizzi sintetici](../../../../../kernel/experiments/sata-mv/README.md) con `dtc -q -I dtb -O dts`. La seconda copia ha SHA-256 `5149f1f9ebe725505d1b3e8a78b57f7bee2bdf67e4c91aff77fbc414ea5a9b79`. I riferimenti sono proprietà DT e indirizzi fisici ricavati da `ranges`. Nessun accesso ai registri. La radice eredita come padre delle interruzioni il controller principale `marvell,orion-intc` con phandle 1. [Kirkwood](https://github.com/gregkh/linux/blob/v6.12.119/arch/arm/boot/dts/marvell/kirkwood.dtsi#L210-L244) · [PCIe e SATA 6282](https://github.com/gregkh/linux/blob/v6.12.119/arch/arm/boot/dts/marvell/kirkwood-6282.dtsi#L24-L145)

| Livello | 7042 PCIe | SATA del 6282 |
|---|---|---|
| Registri del dispositivo | MAIN causa e abilitazione in BAR0 + `0x1d60/0x1d64`. Gli errori PCIe del 7042 hanno registri separati in BAR0 + `0x1900/0x1910` | `sata@80000`, due porte. MAIN fisico `0xf1080020/0xf1080024`. Il driver sottrae `0x20000` dalla base mappata prima di aggiungere `0x20020/0x20024` |
| Ponte del SoC | `pcie@1,0`, porta 0, base `0xf1040000`. CAUSE e UNMASK fisici `0xf1041900/0xf1041910`, spazio distinto dal BAR0. Pin 1 nella mappa → phandle 6, figlio 0 → INTA, bit 24 | Nessun ponte PCIe |
| Orion | `intx` 9, bit `0x200` nella prima banca. `error` 44 appartiene alla seconda banca. Il driver del ponte aggancia il gestore concatenato a `intx` | `interrupts = <21>`, bit `0x200000` nella prima banca. Nessun numero IRQ Linux misurato |
| Registrazione | `pdev->irq` su INTx. Parametro `msi=0` nell'inventario | `irq_of_parse_and_map(node, 0)` sul percorso DT |

[Registri del driver](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L201-L238) · [Base e IRQ SoC](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L4050-L4093) · [Scelta INTx del ponte](https://github.com/gregkh/linux/blob/v6.12.119/drivers/pci/controller/pci-mvebu.c#L1313-L1326) · [Installazione della catena](https://github.com/gregkh/linux/blob/v6.12.119/drivers/pci/controller/pci-mvebu.c#L1546-L1560)

## Percorso di servizio

1. L'[ingresso IRQ ARM](https://github.com/gregkh/linux/blob/v6.12.119/arch/arm/kernel/entry-armv.S#L42-L66) passa da [generic_handle_arch_irq](https://github.com/gregkh/linux/blob/v6.12.119/kernel/irq/handle.c#L228-L240) a [orion_handle_irq](https://github.com/gregkh/linux/blob/v6.12.119/drivers/irqchip/irq-orion.c#L23-L100). Quest'ultimo legge una volta CAUSE per banca e lo filtra con `mask_cache`. La prima banca ha CAUSE/MASK a `0xf1020200/0xf1020204`, la seconda a `+0x10`. Si estrae il bit più alto della fotografia finché si esaurisce. Una nuova causa della stessa banca attende una nuova scansione. Il [generic chip](https://github.com/gregkh/linux/blob/v6.12.119/kernel/irq/generic-chip.c#L57-L88) aggiorna cache e maschera. Nessun ACK di CAUSE nel dominio principale. Il controller separato `orion-bridge-intc` del timer è fuori da entrambi i percorsi.
2. **PCIe.** [chained_irq_enter](https://github.com/gregkh/linux/blob/v6.12.119/include/linux/irqchip/chained_irq.h#L16-L39) maschera il 9 sul padre. [mvebu_pcie_irq_handler](https://github.com/gregkh/linux/blob/v6.12.119/drivers/pci/controller/pci-mvebu.c#L1017-L1117) legge in ordine CAUSE e UNMASK del ponte, poi scorre i bit 24…27 del risultato AND in ordine crescente. Ogni figlio selezionato ha `handle_level_irq`. Le callback del figlio modificano UNMASK sotto lock. Il gestore concatenato non cancella CAUSE del ponte. All'uscita riabilita il 9 anche se nessun figlio era selezionabile.
3. **SoC.** Il 21 entra direttamente in [handle_level_irq](https://github.com/gregkh/linux/blob/v6.12.119/kernel/irq/chip.c#L605-L655). Su entrambe le foglie il core maschera, invoca le azioni se il descrittore è attivo e riabilita se ancora abilitato, mascherato e senza thread oneshot attivi. `IRQ_NONE` da solo non blocca il riarmo. `IRQS_PENDING` del descrittore è uno stato software separato dalla causa del controller.
4. [PCIe](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L4427-L4437) e [platform](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L4154-L4159) usano [ata_host_activate](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/libata-core.c#L6157-L6193) con `IRQF_SHARED`. [mv_interrupt](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L2968-L3002) prende il lock dell'host e filtra MAIN con la maschera software. La conferma HC avviene nel driver. Il [core aggrega i ritorni](https://github.com/gregkh/linux/blob/v6.12.119/kernel/irq/handle.c#L139-L186) di tutte le azioni. Occorre distinguere eccezioni CPU, selezioni INTx, azioni SATA, ritorni HANDLED e comandi completati.

## Modello riusato dal banco Ethernet

[irq.py](irq.py) adatta in Python `propagate`, `settle`, la selezione del padre e il riarmo di `docs/evidence/v1.91-rc1/tools/ethernet/irq-lifecycle/propagation.c` del ramo `experimental/mv643xx-eth`, commit `3d40776c54bf49a00fc706f52dc1fc9c4d3e793c`, blob Git `9523f60c3762977f3b2710464daeeba245fa4ffb`, SHA-256 `59a943bae6f1debe08cce9858d7a26b18c0d0671e217f4d273c792bf465facbc`. La verifica facoltativa riprende il metodo di estrazione di `check-propagation.py`, SHA-256 `d27bb641dc2bce4b78325c86e7d9cbc17af277fb14a3b74879b535f7848161bb`. Entrambi sono riferimenti di provenienza. Il ramo SATA è autonomo.

- `Route("pcie")` o `Route("soc")` rappresenta un host già abilitato. Tempi interi non negativi e non decrescenti in µs sintetici. `assert_irq(t)` e `release(t)` pilotano il livello già filtrato dal dispositivo. Ripetere l'operazione conserva la scadenza. La discesa ha due ritardi indipendenti, `line_lag_us` e `orion_lag_us`, entrambi zero di default. Una nuova asserzione durante una coda attiva annulla la discesa. La fine della coda a t precede un nuovo ingresso a t.
- `mask(t)` e `unmask(t)` agiscono solo su Orion. `set_intx(t, enabled)` modifica separatamente il bit INTA sul ponte. Una causa ancora visibile al riarmo può riattivare la consegna. Per un ingresso si assume `cpu_us=2` più `bridge_us=1` solo per PCIe. `delay_us()` è la somma sintetica. Questi numeri servono a variare l'ordine degli eventi. Nessuna calibrazione fisica o stima del vantaggio di un controller.
- `next_us()` restituisce il primo istante assoluto di possibile consegna, oppure `None` anche se una coda residua si estinguerà prima di un altro ingresso. `consume(t)` registra al massimo un ingresso (`exceptions`) e restituisce vero solo alla selezione dell'azione (`actions`). Il chiamante esegue quindi il gestore SATA allo stesso istante. Il modello accorpa mascheramento e riarmo, assunti immediati e riusciti. Il chiamante deve ricalcolare la prossima scadenza dopo ogni cambio. Il tempo del gestore, eventuali peer, CPU occupata da altri dispositivi, thread, PM, DMA e scritture ritardate alle maschere restano fuori dal modello.
- A parità di code si possono avere esiti diversi. Con ritardo CPU 3, ponte 0, linea 4 e padre 5, asserzione a 0 e rilascio dopo il primo ingresso a 3, seguono ingressi a 6 e 9. A 6 la linea è ancora alta. A 9 rimane solo Orion. Il percorso PCIe conta 3 eccezioni e 2 azioni, il SoC 3 e 3. L'ultima azione SoC può trovare MAIN vuoto. La divergenza è una previsione condizionata alla persistenza imposta al padre.

### Un banco comune con Ethernet

GE0 e GE1 arrivano direttamente agli ingressi 11 e 15. Con i quattro bit contemporaneamente visibili, `orion_snapshot` restituisce 21, 15, 11, 9. Questo è l'ordine entro la fotografia di una banca. Un banco combinato deve formare **una** fotografia per eccezione e avanzare un solo orologio CPU. Sommare eccezioni di più istanze indipendenti di `Route` sovraconta gli ingressi simultanei. Riutilizzabili la propagazione a livello, le fotografie, il filtro e la contabilità. Restano distinti il sommario MAIN/EXT, NAPI e il refill Ethernet, la selezione del ponte e le risposte EDMA.

Come nelle note Ethernet `c0/README.md`, `guard/README.md` e `compare-poll-work.md`, separare il lavoro utile dalle chiamate, contare le letture di diagnosi aggiunte, verificare sia progresso sia quiete e distinguere i contatori del core dagli esiti del singolo driver. I limiti sintetici del ciclo servono a rilevare mancato progresso. Nessuna soglia fisica Ethernet è trasferita a SATA.

## Prove

Dalla directory di questa nota, Python 3.10+ e libreria standard. [test_irq.py](test_irq.py) esegue nove test, inclusa una matrice di 500 confronti fra avanzamento a salti e scansione di due intervalli per ogni istante. Varia i due ritardi di discesa da 0 a 4 e la distanza fra intervalli da 1 a 10 su entrambi i percorsi. Copre anche maschere indipendenti, ritardi residui, riarmo, nuovo arrivo e selezione senza figlio.

```sh
python3 -B test_irq.py
```

Con `TREE_R4` impostato al sorgente Linux 6.12.119 r4 il decimo test verifica gli SHA-256 e compila con `cc`, ASan e UBSan gli estratti di `orion_handle_irq`, `chained_irq_enter/exit` e `mvebu_pcie_irq_handler`. Nell'ambiente tracciato LeakSanitizer non può operare, perciò la riproduzione esclude il solo controllo delle perdite.

```sh
ASAN_OPTIONS=detect_leaks=0 TREE_R4="$SRC" python3 -B test_irq.py
```

Superati **65.536 confronti** di ordine e selezione. Si incrociano 16 combinazioni di cause Orion, 16 maschere, 16 combinazioni INTx e 16 abilitazioni. Si controllano anche il numero di letture, il mascheramento del padre durante il demultiplexing e il suo ripristino. MMIO, callback del chip e dispatch di dominio sono sostituti host. La prova termina alla selezione delle foglie. Il [banco EDMA](oracle.py) esamina separatamente il driver. Queste prove non determinano né i tempi di propagazione del silicio né la causa di un eventuale IRQ spurio reale.
