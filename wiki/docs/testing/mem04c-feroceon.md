# La distanza fra buffer può produrre conflitti sul Feroceon?

**[MEM-04C](mem04c.md) · TS-419P+, riferimento 96, Linux 6.12.119.** Due letture allo stesso offset di pagine diverse possono contendersi lo stesso insieme di cache. Sul Marvell **due linee occupano al massimo due delle quattro vie**. Per attribuire un rallentamento ai conflitti occorrono altre linee concorrenti, riuso e una geometria degli indirizzi verificata. Il [confronto in ARM926](mem04c-confronto.md) ha un'altra possibile causa, la tabella delle traduzioni software dell'emulatore. La verifica separata RAM1 misura tempi di confronto.

[Riscontro fisico separato in RAM sulla 96](mem04c-ram1.md)

## Quali dimensioni sono documentate?

La [scheda Marvell 88F6282, ARMADA 300, pagina 1](https://datasheet.octopart.com/88F6282-A1-BKI2C160-Marvell-datasheet-180622312.pdf#page=1) specifica capacità e associatività del modello esatto. La figura usa il nome Sheeva. Il [log storico](evidence/eth06/cache-91-v1/checks.json) identifica la CPU come Feroceon 88FR131, revisione 1. Le dimensioni di linea usate da Linux provengono dai percorsi [L1](https://github.com/gregkh/linux/blob/v6.12.119/arch/arm/mm/proc-feroceon.S#L21-L60) e [L2](https://github.com/gregkh/linux/blob/v6.12.119/arch/arm/mm/cache-feroceon-l2.c#L129-L166). In tabella gli insiemi e la capacità per via sono calcoli.

| Livello | Capacità | Vie | Linea | Insiemi | Per via |
| --- | ---: | ---: | ---: | ---: | ---: |
| L1 istruzioni | 16 KiB | 4 | 32 B | 128 | 4 KiB |
| L1 dati | 16 KiB | 4 | 32 B | 128 | 4 KiB |
| L2 unificata | 256 KiB | 4 | 32 B | 2.048 | 64 KiB |

**Riscontro offline sulle build.** Nelle configurazioni con SHA-256 iniziale `e6f1dd08` (96) e `da0aea5b` (guest) compaiono `CPU_CACHE_VIVT=y`, `ARM_L1_CACHE_SHIFT=5` e pagine da 4 KiB. VIVT riguarda la cache virtuale interna. Solo la prima seleziona il percorso L2 Feroceon, senza forzare il write-through. Nel suo vmlinux compaiono `feroceon_l2_init` a 0xc0448a60 e `feroceon_l2_inv_range` a 0xc001326c. Ripetere con `arm-linux-nm vmlinux` sul relativo [artefatto](mem04c-raid-compare.md). Gli oggetti della build 96 `proc-feroceon.o` e `cache-feroceon-l2.o` hanno prefissi SHA-256 `fc98d03748b6` e `182fdc72cf75`.

[Kirkwood](https://github.com/gregkh/linux/blob/v6.12.119/arch/arm/mach-mvebu/kirkwood.c#L162-L176) richiama [l'inizializzazione L2](https://github.com/gregkh/linux/blob/v6.12.119/arch/arm/mm/cache-feroceon-l2.c#L303-L391), che disabilita il prefetch L2 e abilita la cache. Il readahead dei file è una decisione indipendente del kernel. La [patch di arresto](https://github.com/LoreXaI/Revival-OS/blob/48a762b/buildroot/full-system/kernel/feroceon-l2-disable.patch) riguarda il passaggio al riavvio. La configurazione e gli ELF descrivono il percorso previsto. I registri durante la misura fisica restano da verificare.

## Cosa cambierebbe spostando una pagina?

**Modello condizionale.** Con indicizzazione lineare, l'insieme è il numero di linea modulo il numero degli insiemi. Il colore di una pagina identifica il gruppo di insiemi che può occupare. Ogni pagina da 4 KiB copre 128 linee.

| Ipotesi | Indice | Colori | Spostamento di una pagina |
| --- | --- | ---: | --- |
| L1 dati, indice lineare | bit 5–11 | 1 | stesso insieme a pari offset |
| L2, indice fisico lineare | bit 5–15 | 16 | traslazione di 128 insiemi se anche il frame fisico avanza di uno |

Nel secondo caso il colore è il numero del frame fisico modulo 16. Distanze **fisiche** di 64 KiB, 128 KiB o 1 MiB ripetono lo stesso colore. Aggiungere 4 KiB cambia il colore. Un distacco virtuale fra vettori utente non assicura quella distanza fra i frame. L'uso di indirizzi virtuali per [operazioni di manutenzione L2](https://github.com/gregkh/linux/blob/v6.12.119/arch/arm/mm/cache-feroceon-l2.c#L24-L57) da solo non rivela la funzione d'indice. Le fonti consultate non fissano eventuali trasformazioni dei bit, politica di rimpiazzo o distribuzione dei frame della prova.

Con due regioni contigue da 128 KiB, lette interamente, ogni regione occuperebbe due vie per insieme L2 se fosse trattenuta. Insieme saturerebbero le quattro vie anche traslando una regione di una pagina. Codice, stack o un terzo produttore possono espellere dati, ma una scansione che non li riusa può non pagarne il costo. Due pagine da 4 KiB confrontate più volte, a pari colore, richiedono invece due vie per insieme interessato. Il caso RAID1 richiede di conoscere le due pagine allocate per ciascun confronto.

Un costo diverso viene dalla sincronizzazione DMA. Linux [limita gli intervalli L2](https://github.com/gregkh/linux/blob/v6.12.119/arch/arm/mm/cache-feroceon-l2.c#L134-L227) a 1.024 B e al confine di pagina perché l'operazione trattiene la pipeline. Un'invalidazione di pagina intera allineata sul ramo per intervalli comporta quattro intervalli. Aggregare comandi da 128 a 512 KiB a parità di byte può lasciare intatto questo contributo. Non addebitarlo a un confronto su RAM senza DMA.

## Perché il guest può mostrare una periodicità differente?

Il [banco](https://github.com/LoreXaI/Revival-OS/blob/48a762b/tools/kirkwood-sim/qk01/inputs.json) usa QEMU sistema 10.2.1, VersatilePB e [ARM926](https://github.com/qemu/qemu/blob/v10.2.1/target/arm/tcg/cpu32.c#L121-L147). La CPU virtuale espone registri di identificazione. [TCG non riproduce il tempo di ciclo del silicio](https://www.qemu.org/docs/master/devel/tcg-icount.html). Un riscontro importante è la differenza fra le pagine Linux da 4 KiB e il [passo software preferito di 1 KiB](https://github.com/qemu/qemu/blob/v10.2.1/target/arm/cpu.c#L1902-L1920) per ARMv5 in emulazione di sistema.

Per [la tabella veloce di TCG](mem04c-tcg.md), due traduzioni alla stessa posizione possono già alternarsi sul percorso lento, anche se entrambe le linee dati starebbero nello stesso insieme a quattro vie del Kirkwood. Per usare 1 MiB e 1 MiB più una pagina come controllo della L2 occorre verificare sul ferro le distanze fisiche modulo 64 KiB, pari rispettivamente a zero e 4 KiB nel caso contiguo.

**Discriminanti.** Confrontare 32, 64, 128, 256 e 512 pagine e ciascuna distanza più una pagina a offset invariato. Nel modello L2 lineare tutte le prime distanze fisiche condividono il colore. Una soglia che si sposta solo nel guest di sistema merita prima un controllo della maschera TCG e dei passaggi sul percorso lento. Per isolare un eventuale conflitto sul silicio servirebbero serie di uno, due, quattro e cinque flussi di linee riusate, a colori uguali e alternati, dose e codice invariati. Separare un cambiamento di offset entro pagina da uno di colore. Conservare solo classi di distanza e colori aggregati. Nessuna politica di allocazione per colore è giustificata dai tempi del guest.
