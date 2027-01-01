# OPT-04 · Inizializzazione della sonda energetica

Sulla p1 `bfbc1f3f`, il comando di sola osservazione con smartctl 7.4 carica il database esterno prima di aprire il file di destinazione. La voce `DEFAULT` estratta dallo stesso database riduce il tempo di preparazione in emulazione. Questo risultato giustifica una verifica di compatibilità più approfondita, senza modifiche al campionatore della candidata.

## Riproduzione

Dalla radice del worktree, con `R` impostata alla radice del laboratorio. Servono Python 3.11+, debugfs, strace, bubblewrap con namespace utente e il binario statico qemu-arm 10.2.1 già presente nel laboratorio. Usare una directory temporanea locale eseguibile.

```bash
export TMPDIR=/tmp
D=$(mktemp -d "$TMPDIR/opt04-power.XXXXXXXX")
nice -n 19 python3 -B tools/opt-04/startup/check.py \
    "$R/out/lab-results/raid1-bbl-02/a/v2/candidate.ext4" \
    "$R/out/legacy-compat/out/full-system-test-tools/extract/usr/bin/qemu-arm" \
    --records "$D/raw" > "$D/result.json"
nice -n 19 python3 -B tools/opt-04/startup/test_check.py
```

La p1 è un file locale verificato per digest. Lo script estrae con debugfs in lettura l'eseguibile, il loader, le librerie e il database. La radice privata di bubblewrap è in sola lettura e contiene un file ordinario da 1 MiB come bersaglio. Mancano /dev, /proc, /sys e qualunque configurazione host. La directory /etc privata contiene solo i due controlli sintetici. Il processo non eredita terminale, rete esterna o privilegi. Se manca l'isolamento il test si ferma.

Una prima esecuzione per profilo con `qemu-arm -cpu arm926 -strace` verifica l'ordine delle aperture, i byte letti dal database e l'esito delle ioctl. Il controllo `--version` non apre il bersaglio. Seguono sei giri in ordini alternati, tracciati separatamente con strace host su openat e close. La misura inizia all'ingresso di openat sul binario ARM e termina all'ingresso di openat sul bersaglio, prima di ogni tentativo SG_IO. Il tempo di apertura del database è incluso e non si somma. Il campo `elapsed_us` comprende anche wrapper, tracciamento e chiusura. I tempi sono trascorsi sul PC, soggetti a scheduling e traduzione, non tempi CPU del NAS. Il replay ricostruisce le condizioni, le mediane possono variare.

## Esito registrato in observed.json

| Variante su file ordinario | Byte database | Mediana prima del bersaglio, ms | Di cui database aperto, ms |
|---|---:|---:|---:|
| Originale | 242321 | 147,340 | 115,806 |
| `-B +/etc/empty` | 242321 | 147,241 | 116,518 |
| `-B /etc/empty` | 0 | 33,325 | 0,925 |
| `-B /etc/default.h` | 2970 | 35,672 | 6,444 |
| Database esterno oscurato nella sola sandbox | 0 | 31,194 | 0 |

Il prefisso `+` mantiene la lettura del database. Il file vuoto senza `+` introduce un avviso per l'assenza della voce DEFAULT. Nel controllo denominato `builtin` l'assenza del file esterno è compatibile con il ripiego interno. Oscurarlo in generale influenzerebbe gli altri usi SMART e rimane un controllo di laboratorio. La voce DEFAULT, copiata integralmente dal file della p1, non aggiunge avvisi. L'output coincide con quello della variante originale in questo solo caso.

Tutte le sonde usano `-d sat,16 -n standby,90,91` con il solo file sintetico. Tre tentativi SG_IO restituiscono ENOTTY e smartctl stampa `Device is in SLEEP mode, exit(90)`. Il ramo nativo di health.c richiede una stringa STANDBY o STANDBY_Y oltre al codice 90. Qui l'esito rimane sconosciuto. Il solo codice di uscita non dimostra lo standby.

I 169–170 ms osservati altrove nei tracciati fisici S7 fino al cambio di contesto in stato 2 non identificano la syscall. I dati QEMU dimostrano un costo consistente prima dell'apertura, senza attribuirgli una frazione precisa di S7. Rimane da verificare su risposte controllate equivalenti la parità dei comandi e degli esiti energetici, incluse condizioni attive, standby, errori, timeout e riuso. L'eventuale specializzazione dovrebbe restare confinata alla sonda energetica con tipo SAT esplicito, conservando il database ordinario per le acquisizioni SMART.

## Controlli incrociati di Health e manutenzione

Le controprove successive usano parity.py per i 256 valori energetici e
smart.py per le due richieste SMART con e senza un'opzione di presentazione.
Per ciascuna combinazione di stato attivo, standby, standby_y e sconosciuto
con 29, 33 e 40 °C sintetici si confrontano richieste e codici di uscita.
Il percorso del manutentore conserva la lettura dello stato durante il test
quando si aggiunge -A. Quello di Health conserva l'output dell'attuale
decodificatore BusyBox quando si aggiunge -c. Il mock esercita i registri
standard di errore e autotest vuoti. Non simula tutti i firmware, errori
hardware e contenuti dei log. Vedere la ricetta nella cartella superiore.
