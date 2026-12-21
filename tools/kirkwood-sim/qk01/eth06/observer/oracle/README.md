# ETH-06 F0 · Oracolo sintetico della salute

L'oracolo serve a verificare la copertura della misura. Non contiene accessi al banco. È una ricostruzione statica del corpo salute fornito da `adapt.fixture()` con il prefisso del controllore di quiete. Le due varianti conservano tutti gli stadi. Nella variante read, l'adattatore sostituisce undici letture con controllo di valore e fine file. Il supervisore dei tempi, il canale IRQ e la verifica delle risposte sul PC sono esterni.

## Esecuzione isolata

Copiare solo `setup.sh`, `gate.sh`, `health-cat.sh` e `health-read.sh` in una cartella vuota riservata nel guest di laboratorio. Entrare nella cartella. Occorrono la shell BusyBox e gli applet mkdir, ln, cat, grep, tr, awk, readlink con supporto -f, sha256sum e cut. La preparazione si ferma se la cartella mock esiste già.

```sh
sh setup.sh
printf '1\n' | sh health-cat.sh
printf '1\n' | sh health-read.sh
```

Per ogni script la risposta prevista è `a=407,1000 1 DIGEST passed,good,10 passed,good,20 obs=3210.50,-,0,0,0`. L'identità usa i percorsi canonici risolti dei due link sintetici, quindi il digest dipende dalla cartella. Gli orologi sono fissi. Le repliche non dimostrano freschezza, frequenza, costo CPU, memoria o servizio attivo. I quattro file non dipendono da Python.

## Sostituzioni riproducibili

* `build.py` accetta in ordine i sorgenti locali fissati `adapt.py`, `quiet_adapter.py` e `storage-protection.sh`. L'adattatore richiede i sorgenti originali nelle rispettive posizioni del laboratorio privato per la ricostruzione AST. Rigenerare solo in una nuova cartella con `python3 -B build.py "$ADAPT" "$QUIET" "$GATE"`. Per ripetere le prove sui quattro script allegati non servono quegli archivi.
* Il prefisso usa PID e campo 22 sintetici. Tutti gli ingressi proc, sys, run, var e usr sono relativi a mock. Le stringhe di mount e gli identificatori di processo, indirizzo e socket sono etichette di prova. Rimane il solo sink di scarto standard. La protezione storage è la funzione originale con percorsi trasposti. La temperatura nativa è rappresentata da un confronto con il valore ready. La ricerca di processi è rappresentata da due elenchi di PID letti con cat. Nessun programma nativo di stato viene invocato.
* MD in quiete, mount ext4, indicatori manutenzione assenti, due master con un figlio ciascuno, 16 descrittori per master (10–25 con riscontro sull'ultimo), tabella TCP IPv4, assenza di clienti IPv6, firma del kernel fittizio, carrier, due record salute e identità del volume, contatori spurious. Nessun processo, dispositivo, listener o sensore effettivo è interrogato. Gli eseguibili sono rappresentati dai soli testi dei link.
* I nomi e le firme dei due master sono quelli sintetici già presenti nella fixture. Manca una valutazione dello stato nativo termico, dell'enumerazione dei processi, dei cambi simultanei di stato e dei costi della rete.

## Esito host e limiti

`python3 -B verify.py "$BUSYBOX" | cmp - counts.json` ripete il controllo locale con BusyBox host 1.37.0. Il programma usa cartelle temporanee private, un PATH contenente solo gli applet previsti e nessun dato esterno. Per variante verifica il nominale, otto casi di arresto e due risposte da scartare sul PC (identità e anzianità del dato). Il decoder PC non viene eseguito.

Per il solo censimento, una seconda copia temporanea dei comandi registra su un canale dedicato le invocazioni di sette applet. Si contano 75 invocazioni con cat e 64 con read. In entrambi i casi si trovano 36 readlink (32 descrittori, due eseguibili e due membri). Le chiamate cat includono i due elenchi sostitutivi. La copia strumentata produce la stessa risposta. Il numero di processi creati resta ignoto. La traccia testuale della shell non è stata usata per il conteggio perché gli stadi della pipeline possono sovrapporsi.

**Copertura del riscontro FD.** La prova rende discordante il solo link del socket di un master sintetico per volta. In entrambe le versioni originali della shell host la risposta resta ordinaria in 4 casi su 4. In una copia temporanea la propagazione esplicita con `test "$found" = yes || return 1` ferma correttamente lo stadio listener nei quattro casi e conserva le due risposte nominali. Gli script dell'oracolo restano invariati. Sono esiti su dati artificiali, circoscritti alla shell host e alla singola osservazione. L'esito sul guest ARM va registrato separatamente.

Verifica delle copie con `sha256sum -c SHA256SUMS`.
