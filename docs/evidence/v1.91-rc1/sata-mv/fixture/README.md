# Lettura e scrittura locale su file di prova

[Programma](io.c) e [prova automatica](test_io.py). I nomi ammessi sono `sata-a.bin` e `sata-b.bin` nella directory corrente. Usare una directory nuova, privata, su un filesystem di prova con spazio verificato. Il programma non rileva da solo se i dischi sono dedicati. Crea con O_EXCL e O_NOFOLLOW, senza cancellazione, rifiuta nomi arbitrari e dimensioni oltre 1.024 MiB. In lettura richiede un file regolare con un solo link e la lunghezza esatta. O_DIRECT deve essere supportato. Ogni trasferimento è sincrono da 128 KiB, con una richiesta utente pendente per processo. L’eventuale frazionamento nel kernel resta da misurare.

## Riproduzione offline

Dalla directory di questa nota. CROSS_COMPILE è il prefisso Bootlin r4. Il test esegue esclusivamente il binario indicato in una directory temporanea. Usa 32 MiB e richiede un filesystem compatibile con O_DIRECT anche sul PC.

```sh
set -eu
o=$(mktemp -d)
cc -std=c11 -O2 -Wall -Wextra -Werror io.c -o "$o/io"
"${CROSS_COMPILE}gcc" -std=c11 -O2 -Wall -Wextra -Werror -static io.c -o "$o/io-arm"
python3 -B test_io.py "$o/io"
python3 -B test_io.py qemu-arm -cpu arm926 "$o/io-arm"
```

Stesso risultato su host e ARM in QEMU user 10.2.1. Due file da 16 MiB, creazione, lettura singola, avvio di due lettori, controllo dei percentili, rifiuto di file esistenti, link simbolici, nomi e dimensioni errati. Il test altera un byte alla fine nella propria directory e verifica che SHA-256 rilevi la differenza. Per ogni blocco i primi due byte contengono l’indice little endian, gli altri il carattere ASCII a o b. Il generatore Python calcola gli hash di riferimento indipendentemente da C.

| File da 16 MiB | SHA-256 |
| --- | --- |
| sata-a.bin | `fd5fe82c46773e47eb5c348250ffd9e91072fc18333ddfafe8023d6442e25c5d` |
| sata-b.bin | `f51e0bdce8507f3abd514251a1c0c4340785f42964093d2bbec5bd7326ed518a` |

## Qualifica successiva sul banco

1. Prima della prova generare sul PC il manifesto per la dimensione scelta. Per esempio, da questa directory per due file da 512 MiB, usare `python3 -B -c 'from test_io import expected; [print(expected(x, 512), " sata-"+x+".bin") for x in "ab"]'`. Conservare il manifesto sul PC.
2. Solo sul volume dedicato, eseguire il binario ARM con argomenti `create a 512` e poi `create b 512`. Controllare l’esito di ogni processo. Il programma termina con fsync sul file e conserva eventuali file incompleti. Verificare fuori finestra con `sha256sum -c` e il manifesto indipendente. Un errore invalida il campione. Nessun riuso di nomi già presenti.
3. Per la lettura singola usare `read a 512`. Per la prova concorrente lanciare anche `read b 512` sullo stesso avvio. Verificare dalle marche monotone quanto gli intervalli si sovrappongono, confrontare lavoro al secondo e code per flusso. Ripetere gli hash dopo le prove, compreso il riavvio controllato. Conservare file e risultati in caso di anomalie.
4. Registrare `elapsed_ns` per il ciclo I/O e `fsync_ns` separato per la scrittura. Il throughput comprensivo di sincronizzazione usa la loro somma. p50, p95 e p99 misurano le chiamate read/write con CLOCK_MONOTONIC, al rango superiore. Controlli SHA-256, creazione del file e ordinamento dei campioni sono esterni. I tempi includono filesystem e scheduler. Il test emulato verifica la logica, senza stimare le prestazioni del NAS.
