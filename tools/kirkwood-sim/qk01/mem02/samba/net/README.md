# MEM-02 · costo netto del TX S1 isolato

La [prova di disposizione dei dati](../README.md) conta quante copie si possono eliminare. Questa sonda esegue un intero TX sintetico per processo e comprende i costi introdotti. Non avvia Samba e non si collega ad alcuna condivisione. La misura resta circoscritta a `tx_read`.

| Variante | Allocazione e sorgente AF_ALG |
|---|---|
| `stock` | `malloc` e raccolta di ciascun lotto nello spazio privato |
| `align32` | Solo sostituzione di `malloc` con `posix_memalign(32)` |
| `direct` | `malloc` e singolo vettore dati per i soli lotti CBC interamente contigui, senza prefisso o padding |

Il confronto usa un binario comune strumentato, con la stessa verifica di forma e dimensioni, la stessa scelta dei driver, gli stessi due passaggi, il medesimo ordine di invio, ricezione e pubblicazione. La sorgente diretta è di proprietà esclusiva della fixture per tutta la chiamata sincrona. Resta invariata fino al termine della prima passata. La ricezione avviene sempre nel buffer privato. Il percorso diretto conserva la copia nel kernel. Errori di trasporto, dichiarazioni di indisponibilità e risultati parziali terminano la prova. Non c'è ripetizione del messaggio tramite un altro provider. La qualificazione di guasti, concorrenza e cancellazioni nel servizio resta fuori perimetro.

## Provenienza e riproduzione

`prepare.py` legge soltanto oggetti Git locali. A `d6d3286878136ba77f5cbbb78daa9b6342ef4c23` estrae il modulo `buildroot/full-system/samba-s1/{tx.c,tx.h,format.h}`, il generatore di fixture e il confronto Nettle da `tools/smb-s1/test.c`. Da `138d4fc84636ec1a53ae347e3f36a475d4835ae0` riusa i controlli nominali dei socket, dei buffer e degli orologi di `tools/smb-datapath/backend-close/native/probe.c`. Il confronto fra il sorgente originale e quello strumentato resta disponibile nel laboratorio.

Da questa directory impostare `CC` ARMv5, `HEADERS` del target, `QEMU` user-mode, `REPLAY` con root compatibile e `NEW` come percorso assoluto nuovo, esterno a Git. Occorrono Bash, Python 3, GCC, glibc con mallinfo2, Nettle e driver AF_ALG locali AES-NI già disponibili sull'host.

~~~bash
bash build.sh "$NEW"
diff -u "$NEW/original.c" "$NEW/tx.c"
~~~

Il diff mostra le modifiche della sonda e perciò termina con codice 1. Due compilazioni ARM negli stessi ambienti hanno dato SHA-256 `51393633457b08bbeb713eb92fd0e22434d8301542863caa89589438715dabef`. La prova QEMU ARM926 carica le librerie. Le 12 combinazioni host eseguono AF_ALG AES-NI e confrontano byte per byte i tre vettori e il tag con Nettle. Il validatore fisico rifiuta i 12 risultati host e le 12 varianti con attribuzione simulata e raccolta errata.

## Finestra fisica

Solo durante la finestra autorizzata del banco, con il supervisore e le guardie ordinarie, binario temporaneo verificato e driver `mv-cbc-aes` e `mv-ecb-aes` disponibili. Niente caricamento di moduli. La versione ARM richiede Nettle 3.10 e libc compatibile r5. Riservare memoria anche per il riferimento e la verifica, circa tre volte il payload più le librerie. Usare un limite esterno di durata per ogni invocazione e confermare la fine del processo prima del caso successivo.

~~~bash
./net.arm direct full 8
~~~

Gli argomenti sono variante, geometria e offset sintetico del payload modulo 64 nell'intervallo 0–63. Ogni invocazione restituisce una sola riga JSON su successo. Il supervisore richiede exit 0 e `check.validate(row, j)` con `row["argv"]` contenente i tre argomenti come stringhe e `j` il record acquisito. Il validatore rigetta anche fault maggiori e tempo CPU nullo nel caso pieno. Per confrontare i profili mantenere offset e geometria uguali nella terna, alternare l'ordine e conservare anche arresti ed esclusioni.

| Geometria | File, B | Scopo |
|---|---:|---|
| `edge` | 130.993 | Primo messaggio grande, padding, nessun invio diretto |
| `padded` | 245.617 | Lotto centrale diretto e coda con padding |
| `residue` | 1.048.576 | Ultima risposta del GET da 49 MiB |
| `full` | 8.388.608 | Risposta piena con 69 + 69 invii |

## Interpretazione

- `start_ns` e `end_ns` delimitano la misura con CLOCK_MONOTONIC. `cpu_ns` usa CLOCK_THREAD_CPUTIME_ID. L'intervallo comprende lock, allocatore, configurazione dei socket, verifiche dei budget, operazioni sincrone, pulizia e rilascio, più il costo delle sonde comuni. Dalla differenza fra wall e CPU non si ricava la durata del DMA.
- `verify_wall_ns` e `verify_cpu_ns` misurano il controllo indipendente successivo. Il riferimento, il messaggio pubblico di prova e il tag rimangono nel processo. Nessuna chiave di produzione. Non sovrapporre un'altra prova alla verifica.
- `workspace_B` è il numero di byte richiesti e cancellati. `usable_B` è la capacità restituita da malloc_usable_size. `held_ns` misura il tempo fra fine allocazione e inizio free. Allocazione e rilascio hanno durate separate, tutte comprese nel tempo TX.
- `heap_pre_B/post_B` sommano arena e memoria mappata dell'allocatore prima e dopo TX. `used_pre_B/post_B` sommano uordblks e memoria mappata. I delta indicano quanta capacità il processo conserva dopo free, comprese altre allocazioni e cache di glibc. I picchi RSS sono cumulativi per processo. Questi contatori non identificano pagine fisiche o perdite di memoria.
- `blocks_mod64` descrive la destinazione effettiva nella sonda. L'offset del payload è imposto. Non dedurre la frequenza degli allineamenti di Samba da questo eseguibile. Il costo netto riguarda solo le geometrie osservate. Nessun aggiornamento del firmware o dei coefficienti del simulatore.

### Confronto fisico H3

La sequenza [NET](../../netplan.py) ricava i sette offset del payload dal singolo GET sul listener isolato. Avvia nove controlli funzionali (tre taglie per variante) e sei terne da 8 MiB, una per permutazione. Una risposta per processo, stesso offset del payload in ciascuna terna. Tutte le sorgenti dei lotti pieni a fase 40 modulo 64. Nella sonda autonoma lo spazio di lavoro nasce a fase 48 in stock e direct, a fase 0 in align32. La fase 48 equivale a 16 modulo 32. Questa è la fase di due dei sette messaggi del listener.

Il controllo **NET24** successivo verifica la fase dominante della destinazione. Un'allocazione viva di 32 B prima dei campioni di memoria e tempo riproduce la fase 24 senza toccare il puntatore restituito da malloc. Rimane in vita fino a dopo la verifica indipendente. La condizione è obbligatoria nell'eseguibile e nel riduttore. L'allocazione di contesto è presente in entrambi i bracci. Non fa parte dell'intervento direct. Quattro coppie stock/direct AB, BA, BA, AB, senza riutilizzare i controlli di NET. I due lotti distinguono le fasi 16 e 24 modulo 32. Non replicano ogni combinazione a modulo 64, il processo Samba di lunga durata o la coda TCP.

Da qk01, dopo avere impostato l'ambiente di build descritto sopra, generare il controllo in una nuova directory. Prima della compilazione finale, lo script verifica i due casi di allocazione con ARM926 e librerie r5. Il controllo fisico verifica i provider separatamente.

```sh
bash mem02/samba/net/dst24.sh "$OUT/phase"
D=../../../wiki/docs/testing/evidence/qk01/mem-v1
python3 -B -m mem02.netreport "$D/net.json"
python3 -B -m mem02.netreport "$D/net24.json"
```

Per ogni misura di risparmio si sottrae la variante dal controllo della stessa terna o coppia. La percentuale usa come denominatore il controllo corrispondente. Riportare la mediana delle differenze, tutte le differenze e il numero di coppie positive. Le mediane dei bracci prese separatamente descrivono le distribuzioni. Sottrarle darebbe una statistica diversa.

| Lotto e braccio | Allocazione µs | Vita buffer ms | Rilascio µs | CPU thread ms | Durata TX ms |
|---|---:|---:|---:|---:|---:|
| NET stock | 16,14 | 496,76 | 8,77 | 224,58 | 496,81 |
| NET align32 | 19,02 | 511,68 | 9,19 | 225,77 | 513,06 |
| NET direct | 15,80 | 480,83 | 9,09 | 207,82 | 480,88 |
| NET24 stock | 16,27 | 542,97 | 9,03 | 229,22 | 546,68 |
| NET24 direct | 14,64 | 478,50 | 9,85 | 206,89 | 478,56 |

Su 8 MiB direct riduce la raccolta da 8.388.688 a 122.816 B. Include nel tempo TX i nuovi controlli, il percorso kernel sincrono, l'attesa, le allocazioni, la cancellazione dello spazio di lavoro e la chiusura. Allineare soltanto la destinazione porta a −0,42 ms di risparmio CPU mediano con tre coppie positive su sei. Per direct, i risparmi CPU sono fra 15,76 e 17,90 ms in NET e fra 20,47 e 23,42 ms in NET24. I tempi totali sono più dispersi, con risparmio fra 11,32 e 125,78 ms e fra 18,68 e 285,90 ms. Sono rimasti inclusi anche i controlli lenti.

In tutte le 26 prove piene la richiesta di workspace rimane 122.912 B, di cui la capacità utilizzabile restituita dall'allocatore è 122.916 B. Si azzerano 122.912 B al rilascio. Il delta di memoria occupata e di capacità totale dell'heap fra prima e dopo TX è zero. L'incremento del picco RSS varia da 184 a 312 KiB. Non si dimostra un risparmio di RAM né l'assenza di ritenzione dopo molte chiamate. Un eventuale passo successivo dovrà verificare riuso nel worker, durata delle pagine sorgenti, abort e guasti del provider, integrità e ripristino, prima di qualsiasi proposta d'integrazione.
