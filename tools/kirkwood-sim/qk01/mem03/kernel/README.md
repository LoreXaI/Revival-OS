# MEM-03 · copie di lettura RAID5 da 4 KiB

Esperimento disattivato per impostazione iniziale. [Patch esterna](mem03-biofill.patch) per Revival OS `8caabe228351774008f58f93c66f67821f08e9f4`. Aggiunge solo `buildroot/board/ts419/patches/linux/0010-mem03-raid5-biofill.patch`. La raccoglie `kit/build-kernel.sh` (37–42) su Linux 6.12.119. Nessuna modifica alle configurazioni. H3 r5 non abilita `CONFIG_ASYNC_TX_DMA`. I moduli aggiuntivi del kit conservano la configurazione del kernel (`buildroot/full-system/kernel/build-raid-modules.sh`, 28–44). Serve un profilo dedicato come X1D con kernel e moduli abbinati.

## Perimetro e osservabilità

* In X1D passare `mem03_cpu_biofill=1` al **primo caricamento di async_memcpy.ko**. Sia il parametro sia `/sys/module/async_memcpy/parameters/mem03_biofill_bypasses` sono di sola lettura. Il contatore atomico a 32 bit conta deviazioni dopo aver trovato un canale, prima di allocare o mappare. Non garantisce che l'invio DMA originario sarebbe riuscito. L'incremento costa CPU solo sul ramo selezionato. Su X1D restano i controlli del chiamante e del parametro anche a opzione spenta.
* Linux 6.12.119, righe precedenti alla patch. `drivers/md/raid5.c` (1370–1425, 1472–1503) contrassegna la lettura RAID5 fuori reshape, senza predecessore all'ingresso. Il bit interno 5 è libero in `include/linux/async_tx.h` (53–75). Nessun cambiamento di layout, prototipo o simbolo esportato. Ricontrollare il bit a ogni porting.
* `crypto/async_tx/async_memcpy.c` (32–92) ricontrolla ogni segmento, inclusa un'eventuale dipendenza nata dopo l'ingresso. Serve solo quel bit, pagine distinte da 4096 B, lunghezza esatta, offset entrambi nulli, nessuna dipendenza, callback, parametro o scratch. Si percorre il ramo sincrono esistente. Ritorno NULL dopo la copia. La callback finale di stripe resta affidata ad `async_trigger_callback` (async_tx.c 221–257) e può eseguire in linea se non resta un predecessore. Verificare latenza e pressione CPU. FENCE, ACK, scrittura, XOR, parità, espansione (raid5.c 4602–4606, anch'essa con flag zero in origine) e RAID6 non vengono selezionati.
* Un normale READ su array sano può passare direttamente al membro (`raid5.c` 5455–5551, 6177–6182). Il check della parità usa un altro percorso (2230–2249). Zero incrementi significa **effetto non esercitato**. Il benchmark diretto di copie non passa da biofill.

## Verifica riproducibile

Da questa directory, con un deposito locale contenente la candidata, i sorgenti Linux e una cartella di lavoro privata esistente, eseguire

```sh
python3 -B verify.py "$REPO" "$LINUX" "$SCRATCH"
python3 -B verify.py "$REPO" "$LINUX" "$SCRATCH" --arm
```

[Verifica](verify.py) in copie temporanee dei nove file della serie r5 e dei tre sorgenti Linux con impronte fissate. Applicazione e annullamento dei due livelli senza fuzz, confronto finale per digest. [Test host](selector.c.in) del codice C estratto di assegnazione e selezione, comprese 128 maschere, chiamate escluse, configurazione spenta e pagine da 4 e 64 KiB. Esito positivo, una sola deviazione fra le maschere a 4 KiB. Il test non esegue DMA.

L'opzione ARM usa esclusivamente alberi Kbuild **locali fidati** X0D e X1D accanto a `$LINUX`, con header generati, file `.cmd` originali e compilatore disponibile. Compilati quattro oggetti ARMv5TE. In X0D `async_memcpy.o` identico, `raid5.o` della stessa taglia ma differente (fra l'altro numero riga di un avviso da 3676 a 3680). In X1D i due ELF passano da 2776 e 97036 B a 4288 e 97136 B. Sono dimensioni degli oggetti. Restano da verificare link, moduli, boot e hardware.

Solo su banco dedicato futuro, confrontare avvii con parametro omesso e attivo su RAID5 temporaneo a loop, lettura diretta sana come controllo e array sintetico creato già degradato con un membro mancante per sollecitare biofill su un membro presente. Mai degradare un array esistente. Misurare delta del contatore e DMA, SHA dei dati, completamento delle richieste, CPU sistema, latenza e anomalie. Confrontare anche il kernel originale. Per rientrare usare kernel e moduli iniziali, senza scaricamento a caldo.
