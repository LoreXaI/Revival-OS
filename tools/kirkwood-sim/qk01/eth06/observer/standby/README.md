# Profilo di laboratorio e08-standby

Il lettore salute è una variante distinta di [SYS-01 funzionale](../functional/README.md). Il listener, il canale IRQ e la sonda TCP conservano le verifiche di origine. Il programma viene preparato in una nuova directory. L'unico ingresso dal firmware è lo script storage-protection.sh con la stessa impronta della versione installata. La patch senza righe di contesto agisce sui tre file della copia di lavoro. Il generatore verifica il risultato contro [le impronte dei sorgenti](profile.sha256).

## Prova locale

Da questa directory, impostare POLICY sullo script di produzione e specificare in CC, CPPFLAGS, LDFLAGS e NETTLE_LIB gli ingressi della toolchain. Il percorso di destinazione non deve esistere.

```sh
set -eu
scratch=$(mktemp -d)
sh prepare.sh "$POLICY" "$scratch/reader"
cd "$scratch/reader"
sh protocol/build.sh fixture "$PWD/reader-test"
python3 -B health/check_health.py "$PWD/reader-test"
python3 -B health/check_irq.py "$PWD/reader-test"
```

Per il bersaglio ARM926 anteporre `qemu-arm -cpu arm926 -L "$P1"` all'argomento che contiene il percorso dell'eseguibile. Eseguire i test solo sull'eseguibile per fixture. Prima di un uso sul banco occorre verificare separatamente il binario device, le impronte del profilo host, il protocollo e le ricevute di rientro.

## Interpretazione

I dischi in standby pubblicano due stati espliciti e nessuna temperatura o data SMART corrente. La cache diagnostica può essere vecchia, deve essere completa, con ultimo esito valido per entrambe le identità. Il programma legge la prima riga della diagnostica, senza analizzare il corpo JSON. Pubblicazione entro 330 secondi, politica di 30 minuti verificata ai bordi e impronte del firmware rimangono obbligatorie. Una risposta sconosciuta, una transizione pubblicata o un'identità cambiata arrestano il controllo. Il profilo in rotazione resta separato.

Il controllo periodico da solo non attesta la continuità del sonno fisico. Il supervisore confronta ai bordi le identità, la situazione della protezione, gli stati energetici, i risvegli e i contatori di md0, membri e dischi interi. Nessun comando di interrogazione ATA viene aggiunto dal banco. Ogni attività rilevata o incoerenza impedisce di qualificare la finestra. Rimane possibile un transitorio senza I/O fra due letture.
