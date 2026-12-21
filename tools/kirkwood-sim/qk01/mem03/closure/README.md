# MEM-03 · Prove di servizio per la 1.91

Il [dossier del turno](../../../../../wiki/docs/testing/mem03-close.md) espone le decisioni. Gli [allegati v1](../../../../../wiki/docs/testing/evidence/mem03-close/v1) mantengono separati il controllo Samba, la parità e le previsioni antecedenti. Nessuna taratura. I grezzi privati servono a ricontrollare l'identità di processi, connessioni e firmware.

## Replay senza NAS

Con Python 3.11 o successivo, dalla radice del simulatore e con WORK impostato su una cartella temporanea vuota esistente.

~~~sh
SIM=$PWD
D="$SIM/wiki/docs/testing/evidence/mem03-close/v1"
(cd "$D" && sha256sum -c SHA256SUMS.txt)
cd tools/kirkwood-sim/qk01
python3 -B -m unittest mem03.closure.test_closure mem03.closure.test_native
python3 -B -m mem03.closure.replay
python3 -B mem03/closure/forecast.py "$SIM" > "$WORK/prior.json"
cmp "$D/prior.json" "$WORK/prior.json"
~~~

Per il controllo indipendente C2+C0 usare un repository che contenga il commit del ramo Samba. Il programma respinge connessioni discontinue, differenze negative e chiavi duplicate.

~~~sh
git show 138d4fc84636ec1a53ae347e3f36a475d4835ae0:tools/smb-datapath/qualification-8m/sim06/p0-reference-01/tcp.jsonl | python3 -B -m mem03.closure.transport
~~~

Per la patch 0011 servono anche il commit della candidata, i sorgenti Linux 6.12.119 in LINUX, patch, Git e un compilatore C host. La fixture usa copie temporanee, controlla il selettore e confronta il codice che legge il risultato di parità prima e dopo l'applicazione.

~~~sh
python3 -B mem03/closure/verify_mismatch.py "$SIM" "$SIM" "$LINUX" "$WORK" > "$WORK/result.log"
python3 -B -c 'import json,sys,hashlib;assert hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest()==json.load(open(sys.argv[2]))["expected_sha256"]' "$WORK/result.log" "$D/mismatch.json"
~~~

## Lettura dei campi

- `aa.json` usa nanosecondi relativi all'inizio del GET, tick da 10 ms, RSS in KiB e le unità di TCP_INFO. I tempi busy e RTT TCP sono in microsecondi. Gli estremi del client e del NAS non condividono il clock. `stock.py` ricalcola il controllo su coppie in ordine, senza eliminare le finestre con ritrasmissioni.
- `exposure.json` usa il clock del client. Un intervallo può iniziare prima del GET o terminare dopo. `accounting.py` ritaglia le richieste all'intervallo utile e calcola l'unione senza sommare le sovrapposizioni. I controlli includono le attese. La differenza fra tick globali e worker approssima la parte esterna.
- `reader.json.gz` contiene intervalli relativi in ns. Lo zero è l'avvio del lettore. `parity.py` somma i tempi intercorsi fra completamenti. L'intervallo (a,b] conta l'unità in corso ad a se finisce entro b e conserva tutto il suo tempo nel p95. `inside` conta le sole unità interamente contenute. Gli intervalli pre e post sono esterni al comando. L'orizzonte a 500 ms comincia all'avvio interno della parità e può contenere la verifica finale. La CPU del lettore riguarda il flusso intero. I tick globali riguardano il comando esterno. Le somme di tempo submit→callback possono sovrapporsi.
- `score.py` confronta per ID, replica, braccio e dimensione i risultati con la previsione centrale bloccata. Gli errori sono osservato meno previsto. I risvegli simulati restano ipotesi.
- `reader.c` e `commands.h` sono le sorgenti della prova X0D con [v3-count](../probe/count/README.md). Il lettore copia e verifica parole su 64 blocchi residenti. Compilazione ARMv5TE con GCC, opzioni `-O2 -Wall -Wextra -Werror -fno-builtin-memcpy -march=armv5te -mfloat-abi=soft`. Solo il percorso `--selftest` è previsto senza la sonda. Il replay Python non esegue il modulo o il lettore.

## Confronto indipendente della prima richiesta

Il replay ricalcola anche `native.json` e `native-plan.json` usando gli allegati storici immutati. Per ispezionarli dalla directory qk01 eseguire i moduli `mem03.closure.native` e `mem03.closure.native_plan` con `python3 -B -m`. Nessun comando opera sul banco.

Per ciascuna rotazione da 2.048 operazioni a 4 KiB, `split` separa il tempo host da quello potenzialmente autonomo. La quota di polling moltiplica solo il secondo. Il costo CPU per richiesta è host + polling + scansione + ripristino. Sul braccio nativo si divide il tempo scalare per il fattore di accelerazione ipotizzato e si aggiungono gli stessi costi comuni. `equal_cost_speedup` annulla la differenza di tempo CPU continuo prima dell'arrotondamento a unità intere del lettore. Il modello non riproduce le interruzioni dello scheduler, la temperatura della cache, i dettagli del mapping in place o il cambio di percorso MD. Le velocità di calibrazione del modulo restano fuori dai coefficienti.

Il controllo MD in `check_0011` usa le differenze degli ultimi due campioni di ciascun lotto. Le sonde assenti sono nulle. Il confronto CPU/DMA diretto rimane distinto dai quattro check su X1D e dalle due coppie X0D/X1D storiche. Il piano descrive una prova futura senza autorizzare il banco.

La [sonda nativa e il lettore](native-probe/README.md) hanno un protocollo separato a 4 KiB. I dati della sonda scalare non possono essere passati come risultati di quella nativa.
