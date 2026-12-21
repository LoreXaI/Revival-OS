# F0 · Lettore locale della salute H3/S1

Il lettore C persistente ha superato le prove host su input sintetici. Il profilo è H3, p1 r5 con S1 gestito, servizio isolato attivo e due membri in rotazione. Il ramo normale è stato compilato e collegato, senza eseguirlo. Restano da verificare su hardware la disponibilità e la forma effettiva dei dati, il trasporto, il costo, la copertura temporale e il comportamento durante transizioni. Nessun impiego sul banco autorizzato da questa prova.

## Interfaccia

* Collegare con i parser salute, listener e descrittori e con Nettle. L'ingresso effettivo è health_main(argc,argv), con argv[0] uguale a health. La funzione guard_health del prototipo parziale precedente rimane chiusa. Definire HEALTH_EMBED per collegare il lettore a un dispatcher. Il processo deve restare dedicato al canale salute.
* Ordine degli argomenti dopo health, ROOT PROFILE KERNEL_SHA VECTOR ADDRESS SCOPE PROD LISTENER FD_LIMIT. In produzione la sola radice ammessa è /. Il profilo è stable. Il digest atteso delle note del kernel è in esadecimale minuscolo. Il vettore è in decimale. Indirizzo, ambito, firme dei due master e limite di ricerca sono quelli del contratto listener. Il limite sintetico di 64 descrittori non stabilisce il limite operativo.
* Una riga per richiesta, da 1 in ordine consecutivo in decimale canonico e LF. Solo la prima risposta ha il prefisso a=PID,START seguito da uno spazio. I campi seguono il formato SEQ DIGEST passed,good,AGE0 passed,good,AGE1 obs=UPTIME,-,COUNT,UNHANDLED,LAST_MS. Per errore locale SEQ fail=STADIO,1 e uscita 1. Errore prima della prima osservazione o perdita del canale possono non produrre una risposta. EOF ordinario restituisce 0, errore di sintassi o sequenza 2. Il PC deve rifiutare silenzio, errori di trasporto, dati incompleti e variazioni degli indicatori.
* Il decoder e le scadenze originali restano vincolanti. Il periodo salute è 4 s, silenzio massimo 9 s e avvio 10 s. Il canale IRQ indipendente conserva 1/3/8 s e limite 5500 IRQ/s. Il lettore risponde ai comandi e non decide la cadenza. La presenza di una risposta ordinaria non basta, in particolare per identità e stato spurious.

## Letture per richiesta

1. Si riaprono i file e si controllano modalità, proprietario, digest SHA-256 e permanenza di dispositivo e inode dei tre script della p1, senza eseguirli. Le impronte normali sono in health_reader.c, righe 38–40. Attesi root e gruppo root, 0644 per storage-protection.sh, 0755 per revival-thermal e thermal-checkpoint.sh. Ogni controllo precede il relativo stadio. Il lettore usa la politica di storage, il mount, MD, i contatori ext4 e il parser termico stable.
2. La termica controlla i comandi nello spazio dei percorsi di sistema, due lock su file regolari senza seguire link finali, assenza del segnale stop, ttyS1 a caratteri, seriale, soglia, stato e uptime. Si esige contesa sulla prova esclusiva non bloccante. La prova non identifica il titolare del lock. Manutenzione, journal e stato dei volumi sono obbligatori. Non si apre la porta seriale.
3. Listener e clienti sono demandati al lettore dedicato nella stessa richiesta. Seguono digest delle note del kernel, carrier, dati SMART e condizioni di arresto. La pubblicazione deve avere età fino a 330 s inclusi e gli attributi non devono essere successivi alla pubblicazione. Età dei due membri sotto 1800 s. Non è previsto il profilo standby.
4. Si ricostruisce l'identità dal boot, diskseq MD, UUID MD e i due membri ordinati lessicograficamente. Si risolvono i link sysfs prima di leggere il diskseq del genitore. Si confrontano dispositivo e inode dei percorsi risolti e si esige la corrispondenza con i due diskseq SMART distinti. Il digest include i percorsi canonici e omette il LF finale come la sostituzione di comando. Si rileggono idle, uptime e i tre campi spurious. L'identità viene confrontata sul PC.
5. Le letture non sono atomiche. Un mutamento seguito da ripristino tra punti di controllo può sfuggire. Limiti di 96 KiB per l'arena di lettura riutilizzata, fino a 64 KiB per mount, pubblicazione e stato manutenzione, fino a 1 MiB per digest di ciascun file. Formati anomali possono fermarsi prima della shell. Il codice assume un albero fidato e immutabile nelle sue directory di base. La radice di prova parametrica non è un isolamento di sicurezza per input ostili.

## Riproduzione

Usare una cartella scrivibile contenente questi file, con listener e listener_fixture.py nella cartella sorella listener. Definire OBS come percorso assoluto di eth06/observer, H come cartella dei parser, F come cartella di listener_fd e L come cartella del listener. Con gli header Nettle in un percorso non standard passare NETTLE_INCLUDE. La compilazione di prova vincola una radice sintetica marcata, PID 407, file ttyS1 sintetico, impronte fittizie dei tre script e proprietario corrente. I lock sono reali su due file di prova. Il valore della variabile ELF qui è una destinazione nuova temporanea.

~~~sh
set -eu
sha256sum -c SHA256SUMS
H="$OBS/health"
F="$OBS/fd"
L=../listener
TMPDIR="$PWD"
export TMPDIR
ELF=$(mktemp)
trap 'rm -f "$ELF"' EXIT
cc -std=c11 -O2 -Wall -Wextra -Werror -pedantic -D_FORTIFY_SOURCE=2 \
   -DHEALTH_FIXTURE -I"$H" -I"$L" -I"$F" -I"$NETTLE_INCLUDE" \
   health_reader.c "$H/health.c" "$L/listener.c" "$F/listener_fd.c" \
   -l:libnettle.so.8 -o "$ELF"
python3 -B test_reader.py "$ELF"
python3 -B check_channel.py "$ELF"
python3 -B check_oracle.py "$ELF" "$(command -v busybox)" "$OBS/oracle"
~~~

Per il secondo comando la replica completa del decoder PC richiede i due sorgenti privati originali nelle versioni elencate in inputs.txt. Passare nell'ordine ethernet_guard.py e quiet_adapter.py dopo il percorso dell'eseguibile. Il test richiede strace. Il primo comando accetta anche il prefisso di esecuzione ARM in modalità utente prima del percorso assoluto dell'eseguibile di prova.

## Esito e limiti

65 casi sul PC, inclusi i cambi tra due richieste dei tre script, del link, del segnale termico e delle note del kernel. Il secondo test verifica tre flussi da due risposte, senza creazione di processi dopo exec iniziale, e conferma l'arresto demandato al decoder originale per identità diversa o crescita di unhandled. Il terzo test confronta unicamente la risposta nominale con l'oracolo BusyBox health-read. Modifica i tre testi attesi di eseguibili e mappe nella copia effimera dell'oracolo per leggere le stesse etichette della fixture C. Nella shell rimangono termica simulata e PID forniti dalla fixture. Non si deduce equivalenza generale dagli esiti nominali. Nessun tempo ricavato sotto tracciamento. Gli hash delle dipendenze identificate dal nome sono in inputs.txt.
