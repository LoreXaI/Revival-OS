# PIPELINE-01 · È sufficiente contare le concessioni GROW?

**No.** Nel guest di riferimento 413fb8c2 con GROW512 e selettore MD invariati, la geometria delle pagine già residenti cambia la progressione dei marcatori. Finestre con la stessa quantità di dati mancanti e lo stesso istogramma delle BIO possono avere due oppure sei concessioni. Un GROW non implica una BIO da 512 KiB.

La [fixture ARM926](README.md) legge 20 MiB dall'offset zero dello stesso file ext4 da 40 MiB, via sendfile con ricevitore AF_UNIX drenato. Prima di ogni dose espelle le cache, apre il file separatamente con POSIX_FADV_RANDOM e rende residenti intervalli alternati mediante letture da 4096 byte. Il primo intervallo è residente e il secondo è freddo, a partire dalla posizione indicata. mincore verifica puntualmente tutte le 5120 pagine della dose. L'apertura di preparazione viene chiusa e il log drenato prima della nuova apertura ordinaria. Il contenuto ricevuto è confrontato per intero. I moduli NFS del kit sono disponibili, senza avviare il servizio.

| Primo intervallo residente | Ampiezza | Pagine residenti sui 20 MiB | Marker | GROW | BIO ext4 per taglia in KiB |
| --- | ---: | ---: | ---: | ---: | --- |
| Nessuno | — | 0 | 11 | 6 | 6×128, 6×512 |
| 16 MiB | 128 KiB | 512 | 16 | 0 | 16×128 |
| 16 MiB | 512 KiB | 512 | 16 | 0 | 16×128 |
| 17 MiB | 128 KiB | 384 | 11 | 6 | 14×128, 1×256, 1×512 |
| 17 MiB | 512 KiB | 384 | 15 | 2 | 14×128, 1×256, 1×512 |

Gli esiti coincidono per chiamate da 128 e 256 KiB. Al marcatore le richieste residue sono sempre di 16 pagine, compatibili con il pipe. Le sonde osservano solo [15,5 MiB, 19 MiB). L'istogramma conta le BIO intere il cui inizio cade nel tratto, anche se terminano oltre il limite. Il riduttore interseca le coperture con il tratto e verifica che coincidano senza duplicazioni con le pagine inizialmente fredde. Sono BIO ext4 prima di submit_bio. Le richieste ai membri e il traffico fisico non sono misurati.

A 17 MiB la prima pagina precaricata è la 4352. Il GROW sul marker 4256 mira alle pagine 4288–4415 con prossimo marker 4384. Con intervalli da 128 KiB la 4384 è fredda e il marcatore ricompare. Con 512 KiB è già residente. Il successivo marker osservato in quel caso è 4496, con ripresa nativa senza GROW nel resto del tratto. L'evidenza riguarda questa fase di caricamento e non individua la causa di un eventuale arresto su NFS reale.

## Verifica

Da tools/kirkwood-sim, senza ricompilare il kernel, usando il deposito privato della prova ARM di riferimento.

~~~sh
R=/home/lore/revival-os
LAB="$R/out/lab-results/pipeline-01"
nice -n 19 python3 -B -m pipeline01.arm.cache_reduce "$LAB/arm-cache" "$LAB/arm" | cmp - "$LAB/arm-cache/evidence.json"
OUT="$(mktemp -d "$LAB/check.XXXXXXXX")/arm-cache"
nice -n 19 "$R/out/smb-191-server/env/bin/python" -B -m pipeline01.arm.cache "$R" "$LAB/arm" "$OUT"
nice -n 19 python3 -B -m pipeline01.arm.cache_reduce "$OUT" "$LAB/arm" > "$OUT/evidence.json"
~~~

Per repliche funzionali confrontare le righe della matrice. La console e le sue impronte dipendono anche dai tempi del guest.
