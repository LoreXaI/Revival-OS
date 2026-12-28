# MEM-04C · Perché il confronto cambia costo spostando un buffer?

**Nel sistema ARM926 emulato la distanza fra i buffer può dominare il tempo di verifica, anche in assenza di letture dal disco.** Il TLB software di QEMU offre una spiegazione verificabile della dipendenza dalla distanza, dalla frequenza degli accessi e dalla storia del carico. Nei sei log conservati mancano però i contatori interni necessari per attribuirgli il fenomeno.

Questa analisi accompagna il [confronto fra i lotti](mem04c-confronto.md) e il [dossier MEM-04C](mem04c.md). Riguarda QEMU 10.2.1, VersatilePB con un ARM926, Linux 6.12.119 e le specifiche compilazioni del laboratorio. I valori assoluti restano esclusi dalla calibrazione del Kirkwood.

## Quali indirizzi si contendono lo stesso posto?

Nel primo lettore ARM (`fs/init` con SHA-256 che inizia per `447f840d`), il disassemblato mostra le basi `0x0018a328` e `0x0008a328`. Le costanti sono a `0x1186c` e `0x11868`, il confronto parte a `0x11764`. I byte corrispondenti distano esattamente 1 MiB. La verifica di integrità ricade nel tempo misurato.

In emulazione di sistema [QEMU sceglie 10 bit per ARMv5](https://github.com/qemu/qemu/blob/v10.2.1/target/arm/cpu.c#L1902-L1918) per supportare le pagine piccole. Una pagina Linux da 4 KiB copre dunque **quattro unità di traduzione da 1 KiB**. Questo cambia il calcolo delle collisioni. A parità di contesto MMU e con `N` voci nella tabella principale, [l'indice](https://github.com/qemu/qemu/blob/v10.2.1/accel/tcg/cputlb.c#L127-L134) è

```text
indice = (indirizzo_virtuale >> 10) & (N - 1)
```

Per distanze multiple di 1 KiB due accessi corrispondenti usano la stessa posizione quando la distanza in KiB è multipla di `N`. La [dimensione iniziale](https://github.com/qemu/qemu/blob/v10.2.1/accel/tcg/tlb-bounds.h#L9-L11) è 256 voci, il minimo è 64. La dimensione effettiva nella singola iterazione rimane sconosciuta.

| Distanza in pagine Linux | Distanza in KiB | Massima tabella con collisione diretta |
|---:|---:|---:|
| 32 | 128 | 128 voci |
| 64 | 256 | 256 voci |
| 128 | 512 | 512 voci |
| 256 | 1.024 | 1.024 voci |
| 512 | 2.048 | 2.048 voci |

Aggiungendo una pagina Linux a ciascuna distanza si aggiungono quattro indici. Nessuna delle dimensioni ammesse, potenze di due da 64 in su, divide più la distanza. Resta possibile la competizione con altre pagine. Spostare **entrambe** le basi di 64 byte conserva invece la distanza e quindi l'uguaglianza degli indici. L'allineamento sul disco e la frammentazione delle pagine fisiche sono variabili diverse.

## Perché due sole pagine possono essere costose?

La tabella principale è a mappatura diretta. Al cambio di pagina nello stesso posto, QEMU può [conservare la traduzione espulsa](https://github.com/qemu/qemu/blob/v10.2.1/accel/tcg/cputlb.c#L1107-L1138) in una seconda tabella circolare da [otto voci](https://github.com/qemu/qemu/blob/v10.2.1/include/hw/core/cpu.h#L205-L210). Se il prossimo accesso torna alla prima pagina, [`victim_tlb_hit()`](https://github.com/qemu/qemu/blob/v10.2.1/accel/tcg/cputlb.c#L1303-L1335) cerca la traduzione e, se presente, scambia le voci veloci sotto lock e quelle estese. Solo se questa ricerca fallisce il [percorso lento](https://github.com/qemu/qemu/blob/v10.2.1/accel/tcg/cputlb.c#L1643-L1664) deve richiedere il riempimento.

Una sequenza alternata A, B, A, B può quindi pagare molti scambi anche conservando entrambe le traduzioni. Il costo può crescere con il numero di caricamenti alternati, a parità di pagine distinte. Questo modello non richiede un page fault Linux a ogni accesso. Il lock interno da solo non dimostra contesa tra thread dell'host.

## Quanto pesa la frequenza dei caricamenti?

Nel [microbanco](evidence/mem04c/v1/micro.json) `yielding`, selezionando `kib=128`, `stride=1`, `offset=0`, `span=1048576`, ogni prova confronta due regioni identiche per 1 MiB e richiede otto sospensioni. Differenze fra le mediane CPU a distanza 1 MiB e a distanza maggiore di 4 KiB, ricontrollate sulla [riduzione](evidence/mem04c/v1/comparison.json).

| Metodo | Costo aggiuntivo per MiB | Caricamenti alternati nominali | Differenza per caricamento |
|---|---:|---:|---:|
| 0, `memcmp` | 10,134 ms | dipendono da libc | — |
| 1, parole | 9,914 ms | 524.288 | 18,9 ns |
| 2, byte | 34,067 ms | 2.097.152 | 16,2 ns |

Il secondo binario ARM esegue due `LDR` per parola agli indirizzi `0x10914` e `0x10918` e due `LDRB` per byte a `0x10788` e `0x1078c`. Quattro volte i caricamenti producono circa 3,44 volte la differenza di CPU. Il rapporto è compatibile con un costo per alternanza. Il denominatore conta le istruzioni attese sui dati uguali, non gli scambi effettivi nel TLB. La prima versione continua del ciclo a parole usa invece due chiamate a `memcpy` per quattro byte. Il confronto fra le due versioni di quel ciclo cambia anche il codice.

Nel sistema con sospensioni, ripetere una sola coppia di pagine da 4 KiB conserva rapporti CPU di 4,07, 4,61 e 5,60 per i tre metodi. Un grande insieme di pagine distinte non è necessario. Con un unico tratto da 1 MiB e una sola sospensione, i rapporti diventano 1,03, 0,96 e 6,09. Anche la frequenza di sospensione da sola lascia inspiegata la differenza fra gli algoritmi.

## Quale stato potrebbe sopravvivere al cambio di prova?

QEMU [ridimensiona la tabella durante un flush del contesto](https://github.com/qemu/qemu/blob/v10.2.1/accel/tcg/cputlb.c#L204-L241) prima di [svuotarne le voci](https://github.com/qemu/qemu/blob/v10.2.1/accel/tcg/cputlb.c#L280-L307). Usa il massimo delle voci occupate osservato nella finestra. Oltre il 70% raddoppia entro il limite. Sotto il 30% può ridurre dopo 100 ms. La finestra temporale riguarda il criterio di riduzione. Non impone un risveglio periodico. Due pagine che si alternano in una sola posizione possono generare molto lavoro pur occupando poco spazio.

Questo suggerisce una verifica sull'ordine. In `continuous` con `memcmp` da 128 KiB, regione da 128 KiB e distanza 2 MiB la mediana CPU è circa 9,60 ms in andata e 0,97 ms al ritorno. A distanza maggiorata di una pagina è circa 1,13 e 0,97 ms. La mediana aggregata dei dieci campioni utili può dunque cadere fra due regimi. Con regione da 1 MiB e distanza 1 MiB, lo stesso confronto continuo restituisce un rapporto di circa 0,99. La previsione di rallentamento sistematico fallisce.

Con `usleep(1)` cambiano il tempo di parete e le opportunità di cessione del core. Linux può [mantenere attivo lo spazio di indirizzamento](https://github.com/gregkh/linux/blob/v6.12.119/kernel/sched/core.c#L5321-L5354) passando a un thread kernel. La sospensione non certifica un flush, un cambio di capacità o una determinata sequenza di miss. L'assenza dello stesso rallentamento in QEMU user sul medesimo binario ARM e nel controllo host indebolisce una causa esclusivamente nella libc. Rimangono differenze nel percorso MMU, nel kernel e nella temporizzazione.

## Quale osservazione distinguerebbe le spiegazioni?

I log esistenti conservano tempi e geometrie, senza eventi di ridimensionamento, indice MMU, hit nella tabella secondaria o riempimenti. Per un eventuale controllo successivo nel solo emulatore, la discriminante minima è il conteggio per intervallo di queste quattro grandezze sulle regioni del confronto, separando gli accessi estranei. Una tabella sempre oltre 1.024 voci durante il rallentamento a distanza 1 MiB escluderebbe la collisione diretta fra byte corrispondenti. Molti scambi e pochi riempimenti solo alla distanza esatta rafforzerebbero invece il meccanismo proposto. Servirebbe un controllo a strumentazione disattivata per quantificare il costo della misura.

Per i prossimi replay mantenere la verifica integrale, registrare la distanza fra le basi, tenere separati i tempi di confronto e lettura e conservare entrambi gli ordini. Non occorre modificare il firmware o imporre un allineamento alle applicazioni del NAS.

