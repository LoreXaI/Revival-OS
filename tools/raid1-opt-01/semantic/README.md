# RAID1-OPT-01 · Il predicato cambia le decisioni di RAID1?

**Linux 6.12.119 · H3/96 · laboratorio in RAM.** Nessuna divergenza nei casi sintetici delle tre patch. Le 11 esecuzioni coprono quattro varianti su host e su ARM926, più una verifica ARM926 dei tre predicati estratti dai moduli della composizione H3. Il riferimento usa direttamente `memcmp`. Solo l'esecuzione di MD nel kernel permette di provare assemblaggio, completamenti, barriere, concorrenza, annullamento e persistenza.

## Come riprodurre

Usare la directory prodotta da [build.py](../build.py) con sottocartelle REF, C4, LDMIA e BITMAP. Occorrono l'albero Linux originale, git con l'oggetto [MEM-04C 295f13f](https://github.com/LoreXaI/Revival-OS/tree/295f13f/tools/kirkwood-sim/mem04c), GNU patch, Python 3, GCC con ASan/UBSan, GCC Bootlin ARM con binutils accanto al compilatore e `qemu-arm`. La destinazione deve essere nuova e su filesystem eseguibile.

```sh
python3 -B tools/raid1-opt-01/semantic/replay.py \
    --linux "$LINUX" --modules "$BUILD" --cc "$CC" --qemu "$QEMU" \
    --out "$OUT"
sha256sum "$OUT/report.json"
```

[replay.py](replay.py) legge `page.c` e `decision.h` dal commit indicato, controlla le impronte dei sorgenti e applica le patch in copie nuove. Confronta ciascun sorgente risultante con quello della build e ciascun modulo con un'impronta fissata. Estrae `process_checks` dopo la modifica e la funzione `__bitmap_equal` di Linux. [verify.c](verify.c) esercita il percorso senza aprire dispositivi. Le sole scritture avvengono sotto `$OUT`. È sufficiente terminare i processi per il rientro.

## Quali controlli superano le patch?

Per **ogni esecuzione** valgono i seguenti conteggi. Le ripetizioni verificano implementazioni diverse sugli stessi dati.

- **159.746 casi MEM-04C e 7 aggiuntivi**. Ogni posizione della pagina da 4 KiB in entrambi i versi, troncamenti, 16 coppie di residui modulo quattro, differenze multiple e sentinelle oltre il limite. Una pagina inaccessibile segue entrambe le regioni per ogni lunghezza da 0 a 4.096 B. I sette casi aggiungono pagine in sola lettura protette sui due lati, confronto con se stessi e scarti a cavallo di due pagine.
- **8.203 casi diretti specializzati** su C4 e BITMAP, anche su LDMIA in stato ARM. REF e LDMIA su host seguono sempre il confronto originale. Il contatore di ripieghi controlla ogni caso separatamente.
- **1.790 decisioni**, 895 check e 895 repair. L'oracolo di MEM-04C è esteso dai dieci formati di partenza a tutte le lunghezze da 1 a 128 settori di 512 B. Due membri e due slot inutilizzati. Identità, scarto iniziale, finale, multiplo, esterno se rappresentabile, errore di lettura sul primo o secondo membro. Controlli su sorgente scelta, intero conteggio dei settori, decisione di copia, riferimenti pendenti e destinazione del completamento. Il campo `compared` indica le 7.008 comparazioni di pagina **attese** dall'oracolo. È misurato e verificato il numero di ripieghi effettivi per ciascuna decisione.
- **Quattro prove ABI per eseguibile ARM**. Sentinelle nei registri r4–r11 durante confronto uguale, diversa ultima posizione, pagina parziale e repair. Le varianti host usano ASan/UBSan. La simulazione conserva i bit SYNC e REQUESTED, con CHECK al bit 9 solo per la verifica.

Il check sano usa l'alternativa solo a pagina intera allineata a parola. La C4 converte i puntatori dopo la guardia e aggrega con OR gli XOR delle quattro coppie, evitando che scarti uguali si cancellino. Si conserva `-fno-strict-aliasing`. In LDMIA i tre operandi aggiornati usano `+&r`, separati dai registri dichiarati modificati r3–r9 e ip, con `cc` e `memory`. Il salto per differenza precede il decremento del contatore anche all'ultimo gruppo. Il ripiego protegge il repair e le code. L'errore di lettura mantiene la decisione di recupero dalla copia valida anche nel check. Il caso senza copie leggibili è gestito a monte.

## Quale codice macchina è stato eseguito?

[module.py](module.py) accetta soltanto i moduli esaminati. Il banco riposiziona in un ELF utente i corpi autonomi di `raid1_different`, verifica ogni istruzione dopo il collegamento e risolve soltanto le chiamate `R_ARM_CALL` elencate. Verifica sia la destinazione effettiva di ogni salto BL sia le impronte dei corpi di `reference` e `__bitmap_equal` già confrontati con vmlinux 96 in MEM-04C. Per osservare i ripieghi un involucro conta le chiamate a `reference`, equivalente macchina di `memcmp`. Il campo `recovery` è posizionato all'offset 384 B della compilazione ARM. Due controlli negativi per variante alterano un'istruzione attesa o una destinazione attesa e richiedono il rifiuto prima dell'esecuzione.

| Modulo H3 | Corpo | Offset BL in byte nel corpo |
| --- | ---: | --- |
| BITMAP `b4f0c79f` | 96 B | 60 per memcmp, 80 per __bitmap_equal |
| C4 `ec36bd65` | 184 B | 76 per memcmp |
| LDMIA `f0c88ebc` | 120 B | 60 per memcmp |

Il campo `module` nel rapporto identifica questa prova isolata del predicato. Il chiamante e i BIO sono quelli del banco sintetico. La prova non attesta il caricamento di un modulo nel kernel né stima tempi o risparmi fisici. Cambiando compilatore, opzioni o sorgente occorre riesaminare le istruzioni, i riferimenti esterni, l'offset del campo e le impronte prima di ammettere altri moduli.
