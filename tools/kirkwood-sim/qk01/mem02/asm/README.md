# MEM-02 · Perché sorgente e destinazione disallineate differiscono?

**Il solo numero di istruzioni ARM non spiega il costo sul TS-419P+.** Nella libc della sonda statica r5 i casi 0/1 e 1/0 hanno entrambi 22 posizioni ARM per 32 B a regime. Con 1/1 si torna a 5 come per 0/0, ma gli store multipli iniziano a fase 4 anziché 0 modulo 32. Sul NAS un costo aggiuntivo della destinazione persiste anche a parità di percorso e con riuso. Il risultato orienta il modello di memoria. Nessuna misura dei cicli fisici con QEMU, nessuna taratura.

## Cosa viene eseguito

[trace.py](trace.py) riusa [l'estrattore ELF](../libc.py) sulla sonda compilata con simboli e verifica che dopo strip coincida con l'eseguibile di alignment-01 (`dacd8d05…`). Il corpo di 784 B ha SHA-256 `a94c0dd46965a22ea1270da31008176f5163ca6f4f9a91c17eca09a46a215fed`. Anche le ricostruzioni di layout-01 (`d699d857…`) e lines-01 (`7dcbe9d9…`) danno gli stessi byte di funzione. Il confronto con la libc dinamica della root è separato in [libc.py](../libc.py). Non si inferiscono né il numero di chiamate di Samba né il comportamento del kernel.

[one.S](one.S) colloca la funzione immutata a 0x257b0 e la chiama una volta per processo con due basi distinte, allineate a 64 B. Controlla puntatore di ritorno e lunghezza. Python confronta ogni byte di uscita compresi i margini prima e dopo la destinazione. GNU objdump verifica le istruzioni agli estremi dei cicli. La traccia QEMU ARM926 `exec,nochain` è limitata a 0x257b0–0x25abf.

* 90 chiamate a una istruzione per blocco. Le quattro combinazioni principali coprono 31/32/33, 63/64/65, 128, 160, 1.500 e 4.096 B. Altre venticinque combinazioni coprono 160 e 4.096 B. A 160 e 4.096 B si controllano anche i registri effettivi r0/r1 a ogni STM e primo LDM del giro.
* 58 chiamate a blocchi ordinari. Per ognuna delle 29 combinazioni, a 120 KiB si verifica che la sequenza dei blocchi sia quella a 160 B con esattamente 3.835 ulteriori ritorni al ciclo da 32 B. Il totale delle posizioni a 120 KiB è **dedotto** da questo controllo e dalla pendenza verificata a 4.096 B. Nessuna traccia lunga a istruzione singola.
* [Risultati compatti](results.json) con campi `single_step` nell'ordine visite al PC, giri completi e byte di coda. La coda comprende parole scalari e byte. Le visite includono le posizioni condizionali ARM anche quando il predicato annulla l'effetto. Si contano posizioni di programma e salti, senza pesare LDM, STM, PLD, cache, attese o predizione dei salti.

## Prologo e corpi da 32 B

Per le taglie coperte, la destinazione viene portata al multiplo di quattro successivo con 0–3 byte iniziali (0x25884). Se dopo il prologo la sorgente è disallineata, il codice arretra alla parola precedente, anticipa una lettura e ricompone le parole con shift e ORR. Il ramo dipende da `(src + prefisso) mod 4`. Nel giro a regime si osservano un LDM di otto parole e uno STM di otto parole nel ramo allineato, due LDM di quattro parole e uno STM di otto negli altri rami. I ritorni vanno rispettivamente a 0x257f4 e a 0x258ec/0x25994/0x25a3c per shift 8/16/24.

| Sorgente/destinazione | Prefisso B | Shift bit | Primo LDM / STM mod 32 | Posizioni/giro | Visite a 64 B | Visite a 4 KiB | Stima a 120 KiB |
|---|---:|---:|---|---:|---:|---:|---:|
| 0/0 | 0 | 0 | 0/0 | 5 | 37 | 670 | 19.230 |
| 0/1 | 3 | 24 | 4/4 | 22 | 106 | 2.881 | 84.545 |
| 1/0 | 0 | 8 | 4/0 | 22 | 76 | 2.851 | 84.515 |
| 1/1 | 3 | 0 | 4/4 | 5 | 56 | 689 | 19.249 |
| 24/{0,16,24} | 0 | 0 | 24/{0,16,24} | 5 | — | 670 | 19.230 |
| 25/{0,16,24} | 0 | 8 | 28/{0,16,24} | 22 | — | 2.851 | 84.515 |

La soglia del giro iniziale dipende dal prefisso. A 32 B con destinazione +1 restano 29 B e nessun giro completo. A 64 B si ha un solo giro e 29 B di coda. A 1.500 B tutti e quattro i casi fanno 46 giri, con 28 o 25 B di coda. A 4 KiB gli store iniziano a +4 nei casi 0/1 e 1/1 per tutti i 127 giri. La sola lunghezza della coda non spiega differenze persistenti sulle copie lunghe.

## Confronti fisici e limite causale

Per layout-01, con sorgente +25 e destinazioni 0/16/24, si osservano rispettivamente 1,940–1,953, 2,074–2,108 e 2,444–2,452 ns CPU/B. Due repliche per cella, 120 KiB. Gli stessi conteggi ARM accompagnano costi diversi. I dati sono del lotto fisico, SHA-256 grezzi `bd2ed3797f7704bfa339bfe44d9704afc795fff9ce01aac2ac649b5377892c33`.

Controllo più restrittivo in lines-01, sorgente 0 e lunghezza 4 KiB. Si leggono i registri effettivi prima degli accessi multipli. I valori fisici sono in ns CPU/B, media delle due repliche di `cpu_ns / logical_B`. Grezzi SHA-256 `103a1f6c47880c12d8a32959ee0c8dcd978980e9d80f581e80d268da52a2827a`.

| Destinazione | Prefisso B | Primo LDM / STM mod 32 | Visite ARM | Coda B | Rotazione 4 MiB/buffer | Riuso stesso slot |
|---|---:|---|---:|---:|---:|---:|
| +0  | 0 | 0/0  | 670   | 0  | 1,964 | 0,487 |
| +1  | 3 | 4/4  | 2.881 | 29 | 2,590 | 1,175 |
| +4  | 0 | 0/4  | 670   | 0  | 2,634 | 1,132 |
| +16 | 0 | 0/16 | 670   | 0  | 2,100 | 0,687 |
| +24 | 0 | 0/24 | 670   | 0  | 2,422 | 1,039 |
| +31 | 1 | 4/0  | 2.881 | 31 | 1,965 | 0,825 |
| +32 | 0 | 0/0  | 670   | 0  | 1,952 | 0,493 |
| +33 | 3 | 4/4  | 2.881 | 29 | 2,622 | 1,175 |

Il caso +31 distingue due effetti. Un byte di prologo porta la destinazione a +32, mentre la sorgente passa a +1 e richiede il giro con shift 8. In rotazione il costo è vicino a +0 malgrado le 2.881 visite. Con [riuso](../../ram/cache.c) la differenza rispetto a +0 torna evidente. A +33 tre byte di prologo portano gli STM a +36, stessa fase e stesso ramo con shift 24 di +1. A +4 non serve prologo e il giro è corto come a +0, ma resta la fase di store di +1 e il costo in rotazione rimane alto. A +32 tornano sia la fase sia il ramo di +0.

Con STM a fase diversa da zero gli indirizzi di un gruppo da 32 B attraversano una frontiera di 32 B. Le fasi +4, +16 e +24 la attraversano tutte, ma hanno costi distinti. Su blocchi contigui il gruppo successivo condivide la linea di confine. Non raddoppiare le linee uniche o i byte DRAM. LDM e STM multipli non provano il numero o la forma delle transazioni interne. Il riuso cambia l'impronta e la località, senza provare la residenza completa in L1 o L2. Un effetto di fase è compatibile con store, buffer di scrittura e gerarchia di memoria. Per identificarne la causa occorrerebbe separare le istruzioni di copia, l'ordine degli accessi e gli eventi di cache sul silicio. Al simulatore conviene esporre separatamente prefisso, ramo, fase di destinazione e regime di riuso, evitando un moltiplicatore unico per il disallineamento.

## Riproduzione

Dalla directory `tools/kirkwood-sim/qk01`, con OUT privato nuovo e CC percorso assoluto di arm-linux-gcc. Verificato con Buildroot GCC 13.3.0, GNU binutils 2.41 e qemu-arm 10.2.1. Richiede `readelf` nell'ambiente host. Il controllo delle impronte è intenzionale, build differenti devono essere censite separatamente. La traccia usa il formato testuale di QEMU indicato e si arresta in caso di incompatibilità.

```sh
flags="-std=c11 -O2 -Wall -Wextra -Werror -march=armv5te -marm -mfloat-abi=soft -static -fno-builtin-memcpy -ffunction-sections -Wl,--gc-sections"
"$CC" $flags -DQK_CACHE_FACTORIAL ram/cache.c -o "$OUT/cache.sym"
"${CC%gcc}strip" -o "$OUT/cache" "$OUT/cache.sym"
python3 -B -m mem02.asm.trace --probe "$OUT/cache" --symbols "$OUT/cache.sym" \
    --prefix "${CC%gcc}" --qemu "$QEMU" --work "$OUT" > "$OUT/results.json"
cmp "$OUT/results.json" mem02/asm/results.json
```

Per le varianti usare al posto di `-DQK_CACHE_FACTORIAL` le opzioni `-DQK_CACHE_WORDS -DQK_CACHE_LAYOUT` oppure `-DQK_CACHE_LINES`, con nomi distinti. Verificare l'eseguibile ridotto contro la rispettiva ricevuta e il digest di `mem02.libc.elf_memcpy` sul file con simboli. Nessun binario, indirizzo host o log di registri va pubblicato.

### Controllo a suffisso identico

Altre 12 chiamate a passo singolo verificano il [piano sul prologo](../prologue.py). Per suffissi di 61 e 509 B si confrontano 0/1 con 3/4, 1/1 con 4/4 e 0/31 con 1/32. Nel primo braccio della coppia la lunghezza include rispettivamente 3, 3 o 1 byte in più. Dopo il test di allineamento della sorgente, [il verificatore](suffix.py) richiede la stessa sequenza di PC e gli stessi valori di r0, r1 e r2 a ogni passo fino al ritorno. Tutte le sei coppie differiscono di dieci posizioni di programma iniziali. Il delta fisico include anche il lavoro sui byte del prefisso, la fase iniziale del prefetch, i salti e il rumore. È una differenza per chiamata, senza conversione diretta delle visite in cicli.

Fra le 29 combinazioni, le 12 del piano [observed](../observed.py) includono gli offset della sonda del servizio e del TX isolato. Con sorgente 40 e destinazione 0, 16, 24, 32, 48 o 56 modulo 64 si percorre sempre il ramo corto da cinque posizioni per giro. Il primo LDM ha fase 8 e lo STM ha fase pari alla destinazione modulo 32. Le 19.230 posizioni dedotte per 120 KiB coincidono, mentre i tempi fisici cambiano. Nel replay ARM la sorgente a 25 segue un altro ramo.
