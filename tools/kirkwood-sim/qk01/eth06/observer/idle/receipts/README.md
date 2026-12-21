# SYS-01 · Quanto pesa trattenere le ricevute?

Sulla fixture sintetica senza contesa, il valutatore e08 aggiunge CPU host in emulazione rispetto alla base in tutte le 24 coppie. A parità di valutatore e lock, la sola lunghezza dello storico sposta la mediana delle differenze di 4,773 ms. È un costo di questo esperimento ARM926 user-mode. Non è una misura del NAS, della durata di un flock o del carico complessivo dei servizi.

## Perimetro

* A usa evaluate di cf205050549800bd6593fad9b82eab1fc34fc8c7. B usa evaluate di e08fad155df79cfed2047ac12942c120c614b9e2. L'input di 208 B è già pubblicato per entrambi all'inizio del cronometro.
* C usa submit dello stesso e08 con pipe e descrittore 8 di sample.lock già acquisito. Include la pubblicazione di protection-input che prima competeva al chiamante. Il confronto C−B include il cambio di trasporto, il lock e la pubblicazione. Esclude il costo della precedente preparazione shell.
* Un processo qemu-arm 10.2.1 per chiamata su un singolo core host Linux, affinità ereditata dal processo padre, nice 15, radici temporanee su ext4, nessuna sincronizzazione su disco aggiunta. CPU utente più sistema dei figli tramite RUSAGE_CHILDREN in µs. Tempo monotono host in ns attorno al lancio e ritorno. Entrambi includono l'avvio e la traduzione. Gli invii non sono scadenzati. Le prove con -strace sono distinte e senza tempi. I byte sono quelli restituiti da read e write, senza inferenza sul supporto fisico.
* Lab di test-generation.py e Fixture di test-storage-protection.py forniscono due misure SMART a 31 °C, policy di shutdown disabilitata, due volumi e due array fittizi RAID1 e RAID6 con degraded posto a zero. Il secondo resta una topologia sintetica parziale. Verificati modo normal, gate, pubblicazione, assenza di pending, uguaglianza dello stato al netto dell'identificativo aggiunto e ricevuta corrente dove prevista. Nessun dispositivo o comando di potenza.
* Triplette nei sei ordini, due ripetizioni, 12 campioni per braccio. Prima da radice nuova, poi con 32 ingressi preliminari per ciascun braccio. I numeri sotto sono mediane dei delta appaiati con estremi osservati. Tutte le righe e i due orologi sono negli allegati.

| CPU host per chiamata, ms | storico vuoto | dopo 32 ingressi |
|---|---:|---:|
| B−A | +4,159 [3,528 … 5,843] | +8,581 [8,369 … 9,371] |
| C−A | +4,323 [4,101 … 5,447] | +8,781 [8,522 … 10,687] |
| C−B | +0,103 [−1,633 … 1,919] | +0,211 [−0,726 … 1,782] |

Le tracce A/B/C mostrano 1/4/5 chiamate flock, inclusa la liberazione esplicita, 4/5/6 rename e 1/3/3 letture della policy. Dopo il riempimento A legge e scrive 491 B di history. B e C leggono 11.622 B e scrivono 5.811 B ciascuno. L'ammissione a coda vuota e la valutazione rileggono lo storico. Il file pending vale altri 628/314 B letti/scritti in B e 626/313 in C.

## Variazione della sola coda di ricevute

Dodici coppie SL e LS alternate. Per ciascuna chiamata a B si ricopia la stessa radice generata dopo 32 valutazioni. L conserva lo storico. S conserva solo l'ultima ricevuta, lasciando invariati gli altri byte e l'ultimo identificativo. Il nuovo identificativo cresce secondo il clock del programma. Si esige il passaggio a 2 o 32 ricevute. Una prima assert sperimentale di ID sequenziale è stata scartata prima del lotto, poiché generation.h usa il tempo in nanosecondi con un minimo crescente.

L−S dà +4,773 ms di CPU host [3,895 … 6,178] e +4,756 ms monotoni, 12/12 positivi. In entrambi i casi 4 flock e 5 rename. In S e L rispettivamente 1.454 e 11.622 B letti, 891 e 5.811 B scritti per history. Il contrasto comprende parsing, controlli, rimozione dell'elemento più vecchio a saturazione, riscrittura ed emulazione. Non separa il primo inserimento né identifica per sottrazione la durata della sola sincronizzazione.

## Lock occupato

Altre dodici coppie AC e CA alternate, evaluate.lock occupato prima della chiamata. A esce con 0 senza pubblicare e senza accodare, CPU mediana 8,925 ms. C restituisce 75 e conserva una richiesta, 14,722 ms. Dopo rilascio, D è un drain indipendente, 23,196 ms, una ricevuta valida e stato pubblicato. La mediana delle somme C+D è 37,954 ms per due lanci. L'attesa fra i due è esclusa. Questo lavoro recuperato non equivale al lavoro saltato da A. Non è inclusa la frequenza reale di contesa.

## Riproduzione

Usare un utente ordinario, FD 8 libero, una directory temporanea dedicata e le directory srcA e srcB dei due checkout sotto buildroot/full-system/storage-protection. CC è ARM GCC 13.3.0, JA fornisce Jansson statico (libjansson.a e17bbcd60b3b22a94aa1b6df1a1e319a215fbac415a6aa707818011ef1335c10). QEMU indica qemu-arm. P è un sysroot ARM contenente il loader e libc registrati per provenienza, non necessari al caricamento dei binari statici. Usare un core disponibile al posto di 6 se necessario.

~~~sh
cp "$srcA/storage-protection.c" "$tmp/original.c"
for name in A BC; do
    src="$tmp/original.c"
    if test "$name" = BC; then src="$srcB/storage-protection.c"; fi
    "$CC" -static -O2 -Wall -Wextra -Werror -std=c11 -D_FILE_OFFSET_BITS=64 \
        -I"$JA/include" "$src" "$JA/lib/libjansson.a" -o "$tmp/$name"
done
set -- "$srcB/test-generation.py" "$QEMU" "$P" "$tmp/A" "$tmp/BC" "$tmp"
taskset -c 6 nice -n 15 python3 -B price.py "$@" > "$tmp/static.json"
taskset -c 6 nice -n 15 python3 -B price.py "$@" --extra > "$tmp/extra.json"
python3 -B price_report.py "$tmp/static.json" "$tmp/extra.json"
python3 -B price_report.py static.json extra.json | cmp - result.json
~~~

La prima serie usa price-v1.py, SHA256 aaa31c8879f9ee37cb9ea4739c7966f6d7906f3c6b3ff2a53a5415305e514662. price.py aggiunge --extra per i lotti successivi senza cambiare il primo scenario. Gli identificativi temporali possono cambiare lunghezza. Il confronto byte per byte riguarda solo la riduzione delle osservazioni archiviate.

Il pilota dinamico su questo host ha trovato zero array con il vecchio binario e due con il nuovo. Escluso per diversa copertura. La selezione degli stessi flag statici con offset a 64 bit ripristina la parità. La causa del pilota non è dimostrata. Nessuna conclusione per i binari installati, il clock del Kirkwood o la taratura di modelli.
