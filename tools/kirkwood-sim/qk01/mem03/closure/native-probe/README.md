# Parità P a 4 KiB · preparazione offline

Il [piano](../../../../../../wiki/docs/testing/evidence/mem03-close/v1/native-plan.json) e il [generatore](../native_plan.py) separano la sonda X0D dal confronto successivo in Linux MD. Nessuna autorizzazione al banco, modifica della r5 o stima del beneficio fisico è inclusa.

## Percorso misurato

- Otto finestre, quattro coppie AB, BA, BA, AB. La sonda usa 2.048 operazioni da 4 KiB per finestra, 8 MiB logici, otto slot e profondità uno. Entrambi i bracci aggiornano le estremità dei dati e ricopiano P nella destinazione prima di ogni richiesta. Su CPU la destinazione entra nel calcolo. Sul DMA il valore iniziale aiuta a rilevare dati obsoleti. Sono quattro aree separate per slot, ciascuna con 4.288 B inclusi gli spazi di guardia. L'allocatore a pagine può trattenere 256 KiB per i 32 buffer. Il lettore mantiene separatamente 8 MiB di dati e un buffer da 128 KiB.
- A usa il simbolo del kernel `xor_blocks`, con due sorgenti esplicite e destinazione inizializzata a P. Verificare che il modulo XOR selezioni `arm4regs` al boot e conservare l'impronta di kernel e moduli. B usa `dma0chan0`, motore Marvell, tre sorgenti P, D0 e D1 con destinazione separata. Il mapping copre le guardie. L'alias di P nel percorso MD e il costo di `async_tx_quiesce` richiedono una prova diversa.
- La scansione di ogni risultato legge l'intera pagina dopo la restituzione dei buffer alla CPU. Il controllo finale esterno verifica dati, parità, destinazioni e guardie per tutti gli slot. Con le iniezioni `badp` le posizioni iniziale, interna e finale devono dare 768 richieste discordanti su 2.048. I controlli di validità sono separati dalle misure pulite `checkp`. La taglia da 16 KiB è un controllo offline. Errori o fallback nella prova fisica invalidano il confronto. Timeout o stato di completamento incerto trattengono le risorse. Fermare il lotto e seguire il recupero del banco, senza riutilizzare i buffer.
- L'intervallo principale dalla prima marcatura alla fine dell'ultima scansione comprende le attese, il ripristino e le eventuali sospensioni. `drain_ns` comprende anche emissione, risveglio e interrogazione di stato. `submit_to_cb_ns` si sovrappone a invio e drenaggio. `cb_after_return` conta callback successive al ritorno di submit. Nessuno di questi campi da solo misura il tempo CPU recuperato. Contare separatamente preparazione, verifica esterna e coda. La CPU del produttore ha risoluzione limitata. La CPU del lettore riguarda l'intera prova, i tick di sistema e gli IRQ racchiudono la richiesta esterna.

## Riproduzione solo offline

Dalla directory qk01, con Linux 6.12.119 in LINUX, una directory di lavoro vuota in WORK, compilatore ARM soft float in CC_ARM e QEMU user in QEMU_ARM. Gli estratti del kernel e tutti i binari rimangono nella directory di lavoro.

~~~sh
P=mem03/closure/native-probe
python3 -B "$P/extract.py" "$LINUX" > "$WORK/extract.h"
gcc -Wall -Wextra -Werror -fno-strict-aliasing -O2 -fsanitize=undefined -fno-sanitize-recover=all -I"$WORK" "$P/unit.c" -o "$WORK/unit"
"$WORK/unit"
"$CC_ARM" -Wall -Wextra -Werror -fno-strict-aliasing -O2 -marm -march=armv5te -mfloat-abi=soft -static -I"$WORK" "$P/unit.c" -o "$WORK/unit.arm"
"$QEMU_ARM" -cpu arm926 "$WORK/unit.arm"
python3 -B -m mem03.closure.native_reader --source > "$WORK/reader.c"
"$CC_ARM" -O2 -Wall -Wextra -Werror -fno-builtin-memcpy -march=armv5te -mfloat-abi=soft -static "$WORK/reader.c" -o "$WORK/reader.arm"
"$QEMU_ARM" -cpu arm926 "$WORK/reader.arm" --selftest > "$WORK/selftest.json"
python3 -B -m unittest mem03.closure.test_native
~~~

La fixture usa il codice `do_3` di Linux con 8regs sull'host e arm4regs su ARM. Entrambe le prove usano DMA simulato. Il modulo da laboratorio è separato dal firmware. Per ripetere la compilazione occorre un albero configurato X0D con simboli e configurazione del kernel esatto. Copiare Kbuild e xor_p_native.c nella cartella di build esterna indicata da M e compilare con `ARCH=arm`, il prefisso CROSS_COMPILE appropriato e `W=1 modules`. Il profilo ARM926 per test con `REVIVAL_XOR_CPU_FIXTURE` rifiuta il DMA. La compilazione di laboratorio esclude Async TX DMA. Non caricare su H3 o X1D.

## Riduzione del turno futuro

`python3 -B -m mem03.closure.native_reader` legge da stdin un oggetto JSON con `first_seq` (prima sequenza attesa dopo i controlli) e `records` in ordine di piano. Per ogni ID usare `id`, oggetto originale del modulo in `xor`, ultima riga JSON del lettore in `reader`, delta dei primi otto campi aggregati di /proc/stat in `ticks` e delta IRQ 25 e 26 in `irq`. Dati grezzi, log di boot e tempi assoluti restano privati. Il riduttore conserva differenze, intervalli e margini per coppia. Gli esiti non sostituiscono il controllo esterno di identità, integrità, isolamento, teardown e rientro. Un esito positivo autorizza a proporre il seguito MD, senza promozione automatica.

### Esiti e riferimenti per la revisione

- Il lettore adattato mantiene il codice del lettore originale, con tabella e nodo della nuova prova. Il p95 a 500 ms richiede almeno 20 completamenti. Confermare separatamente il template arm4regs e la sequenza iniziale dopo le prove di integrità. Le finestre usano sempre il canale DMA0 quando previsto, senza sostituzioni.
- Due compilazioni X0D coincidono. Due compilazioni della variante di prova ARM926 coincidono e il guest ha selezionato 8regs e 32regs su due avvii. Entrambi hanno superato le geometrie da 4 e 16 KiB, pulite e con errori, e il sigillo. Lo stesso estratto arm4regs ha superato la prova in user mode ARM. Il successivo [turno fisico X0D](../../../../../../wiki/docs/testing/mem03-close.md#esito-fisico-del-confronto-nativo-a-4-kib) è concluso. Il test PhysicalReplay ricalcola le otto finestre con il riduttore congelato e verifica i quattro controlli. La conferma MD non è stata avviata.

| Elemento | SHA-256 |
|---|---|
| Kernel X0D, note | `f659ea9067a57b03a869ab7f1c98c7e341936a2c6c59e3cc15b2629dd38d1324` |
| Modulo XOR kernel | `259ea30c2b699a253dc82343bcffb786605d28363c479f95b874caf60053fdf3` |
| Sorgente sonda | `e025f090743207677bef43f0339d952536dbdf5d9feca491ae3018e731f16eb5` |
| Modulo di laboratorio X0D | `5c6ea6c23dd1b7ba300579f180712d2c448d343102a9b42948a5e24543adfb0f` |
| Modulo CPU per ARM926 | `c54219b851270ade9e748020004974a4e8680c54db589a6f837b9e7c372efb48` |
| Estrattore originale | `5c3ac8c1bc49797bf1bfa21c1d9d55eca567896b612f8500a87e19b79b1dbd78` |
| Estrattore portabile | `ab4a9050ca62b4394e58228d50b64b7748ee7f0f8fe16e5a9195b3b1efc2ba30` |
| Sorgente test unitario | `7780a56413594c14e47f3661ff702578efca240323022a2cdee7b88af9bccbe9` |
| Sorgente lettore generato | `dfe9a57f7c41bae99d41eec78d85804b5d61c2a0fcdaf3ea0815933adf1f08f9` |
