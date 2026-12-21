# SYS-01 · Durata inclusiva delle chiamate flock

**Nel valutatore ARM926 emulato, la somma mediana cresce di circa 5 µs per valutazione a parità di ingresso, misurando la differenza entro ciascuna tripletta.** Il tempo della prima coppia di letture vuota supera quello della prima chiamata. Il costo netto di flock sul NAS resta indeterminato. Questa misura esclude il lavoro svolto mentre i lock sono detenuti.

## Disegno

Stessa fixture sintetica e stessi sorgenti del confronto delle ricevute. A è evaluate di cf205050549800bd6593fad9b82eab1fc34fc8c7. B è evaluate di e08fad155df79cfed2047ac12942c120c614b9e2. C è submit della stessa versione, riceve il campione su pipe e verifica il descrittore 8 di sample.lock già acquisito. L'acquisizione preparatoria del padre è esterna. Il padre conserva il descrittore aperto fino al termine del figlio, nella prova isolata senza altri campionatori. A e B usano l'input già scritto. Il profilo sintetico presenta due temperature di 31 °C, shutdown disabilitato, due volumi e due array fittizi con degraded a zero. La topologia RAID6 è parziale. Le verifiche coprono stato, gate, pubblicazione, ricevuta corrente quando prevista e svuotamento. Equivalenza del documento di stato al netto dell'identificativo aggiunto.

Il linker intercetta flock solo nelle build di test. watch.c conserva errno in ingresso e in uscita, chiama una volta __real_flock con descrittore e opzione originali e restituisce il risultato. Il campione comprende codice del wrapper tra le letture CLOCK_MONOTONIC, accessi a errno, percorso libc, traduzione TCG, syscall host ed eventuale prelazione. Servono sei letture per campione. Una coppia immediatamente prima e una dopo delimitano due intervalli vuoti, la coppia centrale delimita la chiamata. Le righe vengono emesse a fine processo. La sonda è limitata a 16 chiamate, per questi soli percorsi a un thread senza figli. Acquisizione interrotta per errore di clock, perdita, chiamata mancante o inattesa, opzione, errno o rc difforme. Un close può rilasciare il lock senza una chiamata flock e resta escluso.

qemu-arm 10.2.1, CPU arm926, un processo nuovo per invocazione, affinità host a un core ereditata dal padre, nice 15, radici temporanee su ext4. Due cicli sui sei ordini ABC, BCA, CAB, CBA, ACB, BAC. Un lotto a radici nuove e uno con 32 ingressi preliminari per ciascun braccio. I 96 avvii di riempimento sono verificati ed esclusi dagli aggregati. Le prove di contesa precedono i due lotti e hanno radici dedicate.

## Esiti

Mediane in µs della somma degli intervalli per processo e del delta per tripletta. Tra parentesi i delta positivi su 12. Le righe pubblicate conservano i ns e i due intervalli vuoti per ogni chiamata. Le mediane possono avere mezzo ns per aggregazione di 12 valori.

| Storico | A | B | C | B−A | C−A | C−B |
|---|---:|---:|---:|---:|---:|---:|
| Vuoto | 26,850 | 31,621 | 33,910 | +4,826 (11) | +6,716 (12) | +1,850 (12) |
| Dopo 32 ingressi | 26,236 | 31,330 | 32,707 | +5,090 (12) | +6,537 (12) | +1,336 (12) |

Le modalità numeriche 2, 6 e 8 significano rispettivamente esclusiva, esclusiva non bloccante e rilascio. A tenta evaluate.lock. B prende handoff.lock, tenta evaluate.lock, rilascia e riprende handoff.lock. C premette la verifica del lock sul descrittore 8. Nei due lotti senza contesa le mediane per posizione della prima chiamata vanno da 26,00 a 26,85 µs, quelle successive da 1,32 a 1,84 µs. Le mediane delle coppie vuote sono 34,05–36,55 µs prima della prima chiamata e 10,80–10,93 µs dopo. Dalla seconda chiamata le coppie vuote scendono a 0,19–0,51 µs. L'ordine e il primo passaggio nei percorsi tradotti condizionano le scale. La quota di traduzione non è separabile dal resto. Nessuna sottrazione o interpolazione fra le letture.

Nelle 12 repliche con evaluate.lock tenuto dal padre, A incontra EWOULDBLOCK alla prima chiamata (mediana 37,701 µs) ed esce con 0 senza aggiornare lo stato. C lo incontra alla terza (13,200 µs), restituisce 75 e conserva una richiesta. Le tre chiamate di C totalizzano una mediana di 41,245 µs. Dopo il rilascio, drain avviato separatamente completa quattro chiamate riuscite, mediana della somma 31,476 µs, e produce la ricevuta. La posizione di A e C differisce anche nel ramo di errore. Il tempo passato in coda resta fuori.

Totale osservato di 336 chiamate, 312 riuscite e 24 rifiutate come previsto. Il confronto con i millisecondi di CPU host misurati separatamente per l'intera esecuzione indica solo ordini di grandezza di due sonde e clock diversi. Non attribuire la differenza residua ad altre operazioni per sottrazione. Nessuna previsione fisica o modifica di firmware.

## Riproduzione

Preparare srcA e srcB dalle rispettive directory buildroot/full-system/storage-protection. Usare ARM GCC 13.3.0 con CC e prefisso JA per Jansson statico (libjansson.a e17bbcd60b3b22a94aa1b6df1a1e319a215fbac415a6aa707818011ef1335c10). QEMU indica qemu-arm. P è un sysroot ARM contenente loader e libc registrati per provenienza, inutilizzati dai binari statici. Usare utente senza privilegi, FD 8 disponibile, tmp directory temporanea dedicata e un core disponibile. L'esecuzione scrive solo nella radice di prova. Per riesaminare i dati pubblicati bastano le ultime due righe.

~~~sh
export CC JA TMPDIR="$tmp"
cp "$srcA/storage-protection.c" "$tmp/original.c"
sh build.sh "$tmp/original.c" "$srcB/storage-protection.c" "$tmp"
taskset -c 6 nice -n 15 python3 -B flock_price.py "$srcB/test-generation.py" \
    "$QEMU" "$P" "$tmp/old" "$tmp/new" "$tmp" > "$tmp/observations.json"
python3 -B report.py "$tmp/observations.json" > "$tmp/result.json"
cc -std=c11 -O2 -Wall -Wextra -Werror watch.c mock.c -o "$tmp/mock"
"$tmp/mock"
"$CC" -std=c11 -O2 -Wall -Wextra -Werror -static -D_FILE_OFFSET_BITS=64 mock.c watch.c -o "$tmp/mock-arm"
"$QEMU" -cpu arm926 "$tmp/mock-arm"
python3 -B report.py "$D/observations.json" | cmp - "$D/flock.json"
python3 -B test_report.py
~~~

Le due prove del wrapper usano un sostituto inerte per verificare numero di chiamate, FD, opzioni, esito ed errno preservato sul successo e aggiornato sul rifiuto. Il controllo offline della riduzione respinge otto alterazioni di conteggio, tempo, modalità, esito, ricevute o impiego per la taratura.
