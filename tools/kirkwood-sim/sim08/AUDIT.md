# SIM-08 · Quando MD può produrre una raffica di lavoro?

**Il kernel di B04 e B05 può liberare 32 MiB di lavoro aggiuntivo al passaggio di un solo tick.** In quel guest c'è anche un secondo meccanismo alla stessa scala. Con la geometria dei due array virtuali il thread verifica il drenaggio ogni 32 MiB di avanzamento. Questa coincidenza rende insufficiente osservare intervalli di un secondo per attribuire le pause di Samba. Per separarli occorrono i motivi delle attese, l'occupazione effettiva e un controllo a dimensione dell'array o velocità diversa.

Ispezione del 28 dicembre 2026 per il normale `check` RAID1, ramo simulatore `6c2b431`, [Metodo 1.1 di main](https://github.com/LoreXaI/Revival-OS/blob/6e617046795c67d2855106d51abc57a8c45a60d4/wiki/docs/testing/metodo-laboratorio.md). Analisi del codice e degli archivi, indipendente dalle nuove misure. Nessuna modifica al firmware.

## Quale regolatore è stato eseguito?

[B04](../../../wiki/docs/testing/evidence/sim07/v1/sim07-arm926-b04.json) e [B05](../../../wiki/docs/testing/evidence/sim07/v2/sim07b-arm926-b05.json) hanno la stessa impronta `source.images.kernel`. La verifica su `out/r4-root-md/kernel` trova MD e RAID1 incorporati, ARM32, pagine da 4 KiB, tick periodico a 100 Hz, `PREEMPT_NONE`, timer ad alta risoluzione disabilitati. Gli oggetti `drivers/md/md.o` e `kernel/time/timer.o` coincidono byte per byte con quelli della build privata MEM-04. Le due zImage differiscono.

| Ingresso o prodotto verificato | SHA-256 |
| --- | --- |
| B04/B05 · `arch/arm/boot/zImage` | `2c0e1ba396acbaff5b01d05bbde7bfcb185c194026034667d1f4860631116819` |
| B04/B05 · `.config` | `da0aea5b6e0b6d62968af93788c2bab469319255c1dbda427b79514bf7f0c019` |
| B04/B05 · `drivers/md/md.o` | `0c21a9d0bae163efbb48b05e8cc1fa5e1a8016759c3e34813d1d56655b26d961` |
| B04/B05 · `kernel/time/timer.o` | `fb0aee77fb1d27363deb346b010983513ec07c1c0b13de0dd18c78914be07f67` |
| `drivers/md/md.c` · [6.12.119](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/md.c#L9098-L9384) | `5d456b1dc4827b7e106693be60c23b96daeb771f6d548ca46cd6fa0f35a45044` |
| B04/B05 e MEM-04 · `drivers/md/md.c` con 0008 e 0009 | `a35c725362a78ab10d8df88ec8b8823107c49895931f9a8905f97bde1112ced1` |
| `drivers/md/md.c` · [6.18.68](https://github.com/gregkh/linux/blob/v6.18.68/drivers/md/md.c#L9539-L9841) | `685d001f561fde86ea372ae7eb82e3dd221a9b10bca0825062573d035975b677` |
| `drivers/md/md.c` · [mainline ec4bfec84a86](https://github.com/torvalds/linux/blob/ec4bfec84a86f7dc056c3d44d7bf27e394e2c2d7/drivers/md/md.c#L9922-L10215) | `f57c50132cbf408fa8df82178dcb550a8f54d23c9bd7a3c56ec1a3528a1d954b` |

Per ripetere l'ispezione privata, dalla radice di laboratorio con il prefisso della toolchain ARM della build in `CROSS_COMPILE` si usano i seguenti comandi di sola lettura.

```sh
k=out/r4-root-md/kernel
m=$LAB_RESULTS/mem-04/kernel/build
sha256sum "$k"/.config "$k"/arch/arm/boot/zImage "$k"/source/drivers/md/md.c
sha256sum out/md-191-upstream/source/v6.12.119/drivers/md/md.c out/md-191-lab/linux-6.18.68/drivers/md/md.c
for object in drivers/md/md.o kernel/time/timer.o
do
    cmp "$k/$object" "$m/$object" && sha256sum "$k/$object"
done
"${CROSS_COMPILE}objdump" --disassemble=md_do_sync "$k/vmlinux"
"${CROSS_COMPILE}objdump" --disassemble=md_sync_may_continue "$k/vmlinux"
```

Nel `vmlinux` storico, `c039e59c` somma 256 settori, `c039e608` confronta 300 tick, `c039e720` chiama `__aeabi_uidiv`, `c039e758` carica 500 per `msleep`, `c039e790` chiama il rilevatore Revival. In `c0588bbc` la soglia è moltiplicata per quattro tramite uno shift. La divisione per HZ costante è già ridotta a moltiplicazione e shift. Qualsiasi proposta di divisione a 64 bit per controllo va valutata rispetto a questo codice compilato.

## H1 e H2 · Quale soglia fa dormire il thread?

`sync_request` restituisce settori da 512 B. Solo le richieste effettive incrementano `io_sectors` e `recovery_active`. I completamenti sottraggono da quest'ultimo. Con pagine da 4 KiB MD rivaluta la velocità dopo **almeno** 256 nuovi settori emessi, pari a 128 KiB. Alla fine dell'array salta il confronto e drena in uscita. In RAID1 il lavoro logico è distinto dalla somma delle letture dei membri.

Dopo `cond_resched()` il thread calcola, con divisioni intere e aritmetica ARM32,

```text
done = io_sectors - recovery_active
delta = u32(done - resync_mark_cnt)
d = u32(jiffies - resync_mark) // HZ + 1
currspeed = (delta // 2) // d + 1
```

Con limiti effettivi positivi in KiB/s, l'attesa per eccesso scatta se `delta >= 2 × max(speed_min, speed_max) × d`. La disuguaglianza è inclusiva grazie al +1 finale. Con massimo 32.768, minimo 1.000, il passaggio dal tick relativo 99 al 100 sposta la soglia da 65.536 a 131.072 settori. Se il backend è lento, il controllo può restare sempre sotto soglia. Se il minimo è impostato a 32 MiB/s, un massimo di 8 MiB/s perde efficacia, come nel [controllo storico](../../../docs/evidence/v1.91-rc1/md-check-limits.md).

Superate entrambe le soglie, `msleep(500)` conduce a `repeat`. I settori pendenti possono completarsi nel frattempo. Il thread rivaluta mark, interruzione, disponibilità del core e velocità senza richiedere nuovi settori né spostare `last_check`. Anche due attese consecutive sono possibili. L'intervallo osservabile comprende lavoro, attese e ritorno sul core. Un secondo esatto fra i picchi non è imposto dal codice.

La [ruota dei timer](https://github.com/gregkh/linux/blob/v6.12.119/kernel/time/timer.c#L568-L618) arrotonda al gruppo strettamente successivo. Nel caso ordinario a HZ 100, senza risvegli anticipati, base allineata al tick J, [msleep](https://github.com/gregkh/linux/blob/v6.12.119/kernel/time/timer.c#L2770-L2778) da 100, 250 e 500 ms porta rispettivamente a J+11, J+26 e J+51. Da un punto qualunque del tick si attendono circa 500–510 ms nel terzo caso prima dei ritardi di servizio. A 750 ms si passa al livello successivo della ruota, al multiplo di otto strettamente dopo J+75, quindi J+76…83. Registrare separatamente richiesta, scadenza, risveglio e rientro. Ridurre solo il sonno può aumentare le rivalutazioni senza eliminare il salto di un secondo.

## H4 e H9 · Quali altri orologi intervengono?

Le dieci mark partono con conteggio zero e tick di inizializzazione. In `repeat`, dopo almeno 300 tick dall'ultima, MD avanza al massimo di uno slot. Copia il **vecchio** riferimento dello slot successivo e solo dopo vi memorizza il campione corrente. La prima base con lavoro successivo all'avvio può entrare alla rotazione **11**, dopo almeno 33 s. Eventuali slittamenti si accumulano. In una GET iniziata a 5 s e terminata prima dei 33 s la rotazione può costare istruzioni, ma il conteggio di riferimento resta zero. Per verificare l'effetto sul regime registrare l'undicesima rotazione effettiva e le successive.

Il checkpoint è separato dalle mark. All'inizio del giro MD verifica se il progresso dall'ultimo checkpoint supera strettamente `max_sectors >> 4`, se sono trascorsi cinque minuti o se interviene il limite di intervallo `resync_max`. In tal caso aspetta `recovery_active == 0`, aggiorna `curr_resync_completed`, marca lo stato e notifica sysfs. L'attesa può essere immediata.

Nei due estratti pubblici il denominatore di `sync_completed` è 1.048.448 settori. Nel [guest B05](../sim07b/guest/README.md) con richieste complete da 128 settori, partenza da zero e intervallo illimitato, la soglia è 65.528 e il primo progresso strettamente superiore è **65.536 settori**. Simulare un array pieno di 512 MiB darebbe 65.664 settori al primo checkpoint, uno scarto di 64 KiB che può cambiare l'ordine del drenaggio rispetto al controllo. Nella finestra B05 a 32 MiB/s i campioni prima e dopo sono 327.680 e 786.432 settori. Sono sette intervalli da 32 MiB.

- [`sync_completed`](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/md.c#L5308-L5330) legge il checkpoint. I sette intervalli da soli non datano le raffiche. Per la velocità breve usare le differenze dei contatori dei membri, verificando l'I/O estraneo, oppure i completamenti interni.
- [`sync_speed`](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/md.c#L5293-L5304) divide per i secondi interi con minimo uno e omette il +1 finale. Registrare gli operandi della decisione effettiva per ricostruire `currspeed`.
- A parità di limite, raddoppiare l'array porta il passo del checkpoint vicino a 64 MiB senza raddoppiare il secondo del denominatore. A geometria invariata un limite di 24 MiB/s porta il passo atteso del checkpoint verso 1,33 s se il limite è raggiunto. Contare i drenaggi con lavoro residuo positivo e il tempo trascorso. La sola frequenza degli ingressi in `wait_event` sovrastima le sospensioni.

## H3 e H5 · Quando viene rilevata la contesa?

[Linux 2.6.20](https://github.com/torvalds/linux/blob/v2.6.20/drivers/md/md.c#L5255-L5300) usava già dieci riferimenti, intervalli da tre secondi e attese da 500 ms. Il numeratore impiegava `io_sectors`. In 6.12.119, 6.18.68 e mainline ispezionata il calcolo usa i completamenti. Queste tre versioni mantengono lo stesso salto temporale e il sonno da 500 ms.

Nel 2025 la [serie di Yu Kuai](https://lkml.iu.edu/2504.1/08311.html), la [revisione della v2](https://lists.openwall.net/linux-kernel/2025/04/22/292) e la [v3](https://lists.openwall.net/linux-kernel/2025/05/06/2622) affrontano l'interferenza dell'I/O ordinario. La motivazione comprende il costo di drenare troppo spesso una volta migliorata la rilevazione della contesa. La [nuova soglia di profondità](https://github.com/torvalds/linux/commit/03720d82d730d49f517b7ae04a4a4b6a90f5082a) e il [nuovo rilevatore](https://github.com/torvalds/linux/commit/e5797ae7033f39ae5fea49223337762c84ea08a0) agiscono quando `speed_min < currspeed <= speed_max`. Non ho trovato in queste fonti una dimostrazione per le pause SMB periodiche del guest.

| Percorso | Decisione sotto contesa |
| --- | --- |
| 6.12.119 base | Dal totale completato sul disco sottrae i settori di sincronizzazione emessi. Cerca una crescita oltre 64 settori. Il lavoro ancora pendente può mascherare richieste ordinarie. |
| 6.18.68 e mainline verificata | Verifica la contesa dalla soglia di profondità, normalmente 32 × 128 settori RAID1/10 oppure 32 × 8 RAID456. Considera settori ordinari e I/O pendenti sul volume, più attività sulle altre partizioni del disco. |
| [Revival 0009](../../../buildroot/board/ts419/patches/linux/0009-md-check-depth-4.patch) | Su MD nativo ARM32 per `ACTION_CHECK` usa profondità 4, quindi 512 settori RAID1/10 o 32 RAID456. Sotto soglia conserva le basi. A soglia raggiunta e volume occupato drena fino a zero. Fuori ambito resta il rilevatore 6.12. |

La soglia è una condizione di valutazione. Le barriere RAID1 e le code SATA restano indipendenti. Il [confronto storico con lettore diretto](../../../docs/evidence/v1.91-rc1/storage-md-depth4.md) misura su sei blocchi appaiati +174,0% di banda del lettore, −26,0% al p95 e +5,4% di durata del check con **entrambe** le patch rispetto a 6.12 base. Il 6.18 a profondità 4 dà +165,6%, −24,3%, +5,5%. Il lettore `O_DIRECT` a profondità uno genera accessi all'array. Samba cifrato da tmpfs può saturare il core senza I/O ordinario rilevabile. Separare le attività del sistema che accedono allo storage e verificare `queue/iostats` prima di attribuire una decisione alla CPU.

[Revival 0008](../../../buildroot/board/ts419/patches/linux/0008-md-fix-zero-tick-accounting.patch) registra se il clone MD ha iniziato la contabilità. Il tick zero è valido e su ARM32 può presentarsi circa cinque minuti dopo l'avvio. Se usato come booleano può lasciare I/O apparentemente pendente. La [verifica storica](../../../docs/evidence/v1.91-rc1/storage-md-accounting.md) passa da 16 saldi errati su 96 a zero per ciascuna delle tre revisioni provate. La [mainline ricontrollata](https://github.com/torvalds/linux/blob/ec4bfec84a86f7dc056c3d44d7bf27e394e2c2d7/drivers/md/md.c#L9661-L9682) conserva il test sul timestamp. Tenere separata questa correzione dal costo della regolazione.

## Quali strumenti nativi conviene confrontare?

- [TBF](https://github.com/gregkh/linux/blob/v6.12.119/net/sched/sch_tbf.c#L282-L330) accumula credito col tempo trascorso, lo limita e calcola quando il prossimo lavoro sarà ammissibile. Per MD valutare un credito in settori per tick, limite al riporto e prenotazione prima dell'emissione. Dopo una lunga inattività il credito deve restare limitato. Confrontare emissioni e completamenti perché le code possono ricreare una raffica.
- [blk-throttle](https://github.com/gregkh/linux/blob/v6.12.119/block/blk-throttle.c#L586-L645) mantiene finestre e residui. Riusare il principio richiede di separare l'I/O del check da quello dei client sullo stesso dispositivo. Applicare un tetto indistinto al membro confonderebbe il confronto.
- [dm-kcopyd](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/dm-kcopyd.c#L115-L174) misura la quota di tempo con lavori attivi e limita le attese consecutive. È utile come controllo di avanzamento. Tempo di I/O pendente e tempo CPU occupato divergono quando i dispositivi lavorano autonomamente.

Prima di proporre un cambiamento upstream servono il confronto a dose completa, il costo delle divisioni e dei risvegli per MiB, la risposta a un cambio di limite o a un annullamento e un controllo con backend lento. La prima discriminante per S5 è etichettare separatamente eccesso di velocità, contesa, checkpoint, limite d'intervallo e drenaggio finale. Il ramo del normale check deve restare isolato dagli altri percorsi MD.
