# GROW-THRESHOLD-01 · Quanto costa anticipare la prima concessione?

**Le cinque soglie E256 conservano lo stesso numero di posizioni A32 al rinnovo.** Con ogni incremento si consumano 148 posizioni. Prima concessione e rinnovo ne consumano 193 ciascuno. L'ingresso anticipato riduce il lavoro cumulato quando la lettura prosegue, poiché si rinnova ogni 128 pagine, contro un incremento ogni 32. Se la lettura termina presto, resta invece il costo dei dati anticipati.

[Metodo del disassemblato](NATIVE_COST.md) · [Confronto ARM](threshold_arm.py) · [Prove pubbliche](test_threshold_arm.py) · [Applicazione e rientro](README.md).

## Risultati

Linux 6.12.119 H3 sulla 1.91 del commit 48dbb568. Oggetto di produzione `mm/readahead.o` senza sonde, ARMv5TE. Dati 44 B e BSS nullo per tutti i casi. Nessun cambiamento a `file_ra_state`, `mm/fadvise.c`, configurazione o altri oggetti. G512 è il riscontro già compilato, verificato nuovamente byte per byte con ogni build.

| Variante | Incrementi | Credito alla prima concessione → rinnovo, pagine | Testo B | Salti condizionali statici | Posizioni A32 a 264 MiB ordinati |
|---|---:|---|---:|---:|---:|
| G512 | 128 | 4096 → 4096 | 3420 | 84 | 109014 |
| M16 | 128 | 4096 → 4128 | 3520 | 88 | 114860 |
| M8 | 64 | 2048 → 2080 | 3508 | 88 | 108475 |
| M4 | 32 | 1024 → 1056 | 3508 | 88 | 105283 |
| M2 | 16 | 512 → 544 | 3508 | 88 | 103687 |
| M1 | 8 | 256 → 288 | 3508 | 88 | 102889 |

L'incremento è sempre di 32 pagine. Rispetto a M16 cambiano quattro usi di costanti e un commento. I confronti riguardano il credito minimo, l'uguaglianza al primo ingresso e lo stato di rinnovo al ritiro. La scrittura dello stato di rinnovo segue la stessa soglia. Per M1–M8 il compilatore sfrutta il valore immediato per quest'ultimo, risparmiando due caricamenti statici e una parola di dati. M1 confronta il credito con 255 usando la condizione minore o uguale senza segno. È equivalente al confronto stretto con 256.

L'ultima colonna è una somma condizionata alla stessa geometria di [GROW-NATIVE-01](NATIVE_COST.md). File freddo più grande della dose, prima pagina idonea 32, richieste residue da 16 pagine, nessuna perdita o revoca. S0 e A una volta, poi gli incrementi, una prima concessione e rispettivamente 495, 511, 519, 523, 525 rinnovi per M16, M8, M4, M2, M1. I conteggi seguono i salti nel disassemblato, compreso il passaggio da `page_cache_ra_order` quando presente. La tabella usa le posizioni attraversate anche a predicato falso. Le chiamate esterne diverse da quelle considerate dal verificatore restano fuori. Non sono cicli CPU, I/O, tempo di servizio o stime di latenza del Feroceon.

## Controlli ripetibili

Da tools/kirkwood-sim nel laboratorio. Per i soli test pubblici basta il primo comando. Per ricompilare servono ricetta Kbuild, sorgenti e toolchain della build storica. L'uscita deve essere nuova e separata. Il comando ammette in coda ulteriori soglie espresse come numero di incrementi da 128 KiB.

~~~sh
python3 -B -m unittest growfinal.test_threshold_arm
R=$(realpath "$(git rev-parse --path-format=absolute --git-common-dir)/..")
L="$R/out/lab-results"
OUT=$(mktemp -d "$L/threshold-arm.XXXXXXXX")
nice -n 19 python3 -B -m growfinal.threshold_arm "$L/grow512-191/build/target2" "$OUT/build" >"$OUT/arm.json"
~~~

Per ciascuna variante, `patch` parte da G512 e `vs_E256` parte da M16. Sono alternative. Il replay applica e inverte entrambe le differenze su copie private, controlla il contenuto dopo ciascun passaggio e confronta le build M1 e M16 con gli oggetti archiviati. M16 ha differenza vuota rispetto a E256. I test su tutte le 121 soglie riguardano le sostituzioni di costanti in un estratto, non 121 compilazioni ARM.

La prova scalare [boundaries.py](boundaries.py) compila sull'host la funzione di produzione. Verifica gli incrementi, la prima concessione con residuo di 32 pagine, il rinnovo con 64, 20 casi di diniego e 36 combinazioni di pressione inclusa la posizione di rientro. Le prove host simulano gli ingressi. I guasti reali dal punto di vista di MD appartengono al guest.

La verifica A32 conserva gli indirizzi di [cost.py](cost.py) per M16. Rispetto a M16 nelle quattro build brevi i predicati veri della coda di grow512 si spostano di una parola da 0x288, gli ingressi sincrono e asincrono di tre parole. Dopo aver verificato gli immediati e uniformato il confronto equivalente di M1, il resto del disassemblato deve coincidere con M1. Con una toolchain o un layout diverso occorre rileggere quei percorsi prima di trasferire i conteggi.
