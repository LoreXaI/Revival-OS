# RAID1-OPT-02 · Controlli riproducibili

[Metodo e criteri](PLAN.md) · [Dossier](../../wiki/docs/testing/raid1-opt-02.md) · [Composizione USB](root/README.md) · [QEMU](guest/README.md) · [Guasti della scorta](reuse/README.md)

Dalla radice del ramo, usare Python 3 e un deposito nuovo. I comandi di lettura non contattano il banco. Gli ingressi di costruzione devono provenire dall'archivio fidato di H3 perché contengono comandi Kbuild eseguibili.

```sh
tool=tools/raid1-opt-02
data=wiki/docs/testing/evidence/raid1-opt-02
python3 -B "$tool/pcie.py" "$data/v1/pcie.json" --check
python3 -B "$tool/guest/report.py" "$data/v2"
(cd "$tool" && python3 -B -m unittest test_plateau test_observer test_retrospective)
(cd "$tool/guest" && python3 -B -m unittest test_opt02)
```

Per ricompilare servono `OBJ` (oggetti Kbuild 96), `SRC` (sorgenti 6.12.119 già preparati per H3) e `WORK` esterno al checkout. Conservare i percorsi della toolchain Bootlin registrati nei file .cmd.

```sh
for i in 1 2; do
    python3 -B "$tool/build.py" "$OBJ" "$SRC" "$WORK/build$i"
    cmp "$WORK/build$i/modules.json" "$data/v1/modules.json"
done
```

La ricetta ripete le compilazioni e i link dei due moduli nel deposito nuovo. Ricalcola modpost escludendo dal catalogo i due moduli esaminati. I file .mod.c devono coincidere prima di riusare i rispettivi oggetti. Verifica oggetti e link completi di REF, ELF ridotti, importazioni consentite, simboli esportati, metadati, chiamate e note di build. Il primo modulo R aggiunge yield. U aggiunge mempool_resize e mempool_alloc_preallocated. Non distribuire .ko, immagini e materiale firmato con gli allegati.

Le riduzioni dai grezzi privati richiedono l'archivio sigillato di ciascuna sessione e il digest del manifesto corrispondente. Il riduttore retrospettivo accetta soltanto la coppia di manifesti esclusa della prima prova REF. La copia del contenuto e la ricevuta della sua provenienza rimangono nel deposito riservato. Omettendo il contenuto manca la verifica dei byte.

```sh
python3 -B "$tool/plateau.py" "$SOLO" "$PIN" REF
python3 -B "$tool/retrospective.py" "$MIXED01" --payload "$PAYLOAD"
python3 -B "$tool/pair.py" "$MIXED_ADMITTED" "$MIXED_PIN"
```

Conservare distinti tempo del client, intervallo misurato da due snapshot e lavoro fra bordi di quiete. La durata del comando SSH include l'avvio e il ritorno locale. Una perdita di osservabilità non trasforma in zero un dato mancante.

## Durata del censimento amministrativo

Da LDMIA mixed-02 il padre conserva i tempi locali del trasporto SSH del censimento e le coppie avanzamento e uptime del controllo MD. Il riduttore richiede i due manifesti privati e non assegna ammissioni.

```sh
python3 -B "$tool/rpc.py" "$MIXED" "$PARENT_PIN" "$CHILD_PIN"
(cd "$tool" && python3 -B -m unittest test_rpc)
```

Le durate sono in ns. Lo zero è il BEGIN del GET o, in assenza di righe client, l’inizio del primo censimento. Le fasi interne a ciascun RPC usano lo zero del rispettivo scambio. Le righe ricevute insieme hanno lo stesso tempo. EOF e uscita locale restano separati. La chiusura di stdin indica soltanto la consegna al processo SSH del PC. Fra letture del NAS e orologio locale si assume uno scarto costante nel turno. Per ogni campione con invio A, risposta B e uptime u troncato al centesimo, lo scarto PC meno NAS è compreso fra A − u − 10 ms e B − u. Si intersecano gli intervalli degli osservatori IRQ e salute, senza allineare i clock se manca un’intersezione. Le letture in /proc/mdstat precedono il rispettivo timbro nell’awk. Le velocità medie tra timbri non localizzano i singoli completamenti. I comandi e i valori di identità rimangono nel deposito riservato.

## Regioni di avanzamento

```sh
python3 -B "$tool/contrast.py" "$data/v2/ref-solo-01.json" "$data/v3/ldmia-solo-01.json"
(cd "$tool" && python3 -B -m unittest test_rpc test_contrast)
```

Per ogni coppia confrontare i profili, il limite, il boot e lo stato termico dai rispettivi ingressi. Il calcolo usa i contatori di tutti gli intervalli interi nella regione comune di avanzamento. Somma tempo e dose prima di calcolare le medie. Due bordi di progresso identici consentono anche un confronto sullo stesso tratto. Un valore nullo indica che la granularità dei dati non basta. I percorsi di allocazione e la topologia fisica non si deducono dalle sole coordinate logiche.

## Riavvii e lettore locale

```sh
python3 -B "$tool/boots.py" "$data/v1/modules.json" "$BOOT1" "$BOOT2"
python3 -B "$tool/reader.py" "$READ_WINDOW" "$PARENT_PIN"
(cd "$tool" && python3 -B -m unittest test_reader)
```

Per i riavvii fornire tutte le directory delle transizioni in ordine dalla 96. Il riduttore incrocia le ricevute di partenza, accettazione e avvio successivo, la continuità del boot fra passaggi, GPT, FDT, kernel, p1, le note dei due moduli, le applicazioni e la protezione. Non esporta identificativi fisici del NAS. La catena delle ricevute è complementare al controllo delle firme da parte del writer.

Per le letture dirette distinguere la durata di pread dal tempo trascorso fra slot e completamento. Le scadenze mancate contano nel denominatore e non come richieste completate a latenza nulla. Nel profilo continuo il riferimento è la fine della lettura precedente. La progressione logica MD include anche l’intervallo amministrativo fra le due osservazioni. Il riduttore espone solo diagnostica, la validazione resta al custode.

### Aggregazione e intervalli esclusi

Da un archivio privato completo usare `python3 -B balance.py --extract DIR PIN LDMIA-R-U > run.json`. Solo per un prefisso interrotto e chiuso correttamente aggiungere `--excluded`. La verifica usa rispettivamente `plateau.summary` e `interrupted.prefix`. Per quest'ultimo il comando `python3 -B interrupted.py DIR PIN` conserva separatamente i tempi diagnostici. Il solo replay pubblico dei contatori si esegue dalla cartella estratta di `disk.zip` con `python3 -B "$T/balance.py" --csv *.json > check.csv` e `cmp check.csv disks.csv`, dove T è la radice assoluta di questi strumenti. La provenienza e la chiusura richiedono gli originali sigillati.

La stessa `aggregation.py` di OPT-01 calcola ogni intervallo. Il ramo interrotto usa `interval`, senza cambiare il vincolo di nove campioni di `replay`. I membri seguono l'ordine fisso dei due dispositivi padre nel campione. Il tempo è la differenza degli uptime iniziali in secondi. Il denominatore è l'avanzamento logico MD in MiB. Le letture sono completamenti. `inputs_MiB` è (letture + fusioni) / MiB del membro, `both_inputs_MiB` è il totale dei due, ripetuto sulle due righe. `residue_sectors` vale settori di 512 byte meno 128 × (letture + fusioni). `inflight_start/end` riportano stat[8] del padre. La riga total usa gli estremi osservati. Non sommare intervalli e totali e non unire le serie escluse a quelle ammesse. Il calcolo conserva il segno dei residui.

### Stati di validità

`python3 -B ledger.py "$E/b" runs.json > ledger.json` rilegge gli archivi privati dell’elenco e verifica le impronte del manifesto e dei file. Il risultato formale resta quello registrato a caldo. Le quattro dimensioni indipendenti sono integrità osservata del volume e del contenuto, misure utilizzabili, copertura temporale e rientro. Il campo `native_final` conserva anche un eventuale insuccesso iniziale con rientro verificato separatamente. La verifica del rientro dopo un carico riguarda MD e l'eventuale listener sperimentale. Il ritorno alla composizione REF è verificato separatamente da `boots.py`.

`python3 -B reader.py DIR PIN` conserva i tempi locali del lettore anche quando manca il marcatore finale. L'intervallo completo allora rimane nullo. `python3 -B overlap.py PRIMA.json DOPO.json` riporta tutte le coppie di intervalli integri che hanno intersezione positiva del progresso e rapporto fra velocità massima e minima entro 1,03. Si tratta di una selezione descrittiva retrospettiva. Ogni campione può concorrere a più coppie e i contatori non sono riproporzionati.

### Osservazione passiva della protezione

`opening.py` contiene la trasformazione della replica U, utilizzabile sul testo del campionatore isolato dopo le trasformazioni diagnostiche di OPT-01. Richiede gli ancoraggi esatti e verifica il digest del lettore nativo della 96. Il solo adattatore privato convalida anche i generatori a monte, la composizione e il profilo. Le due trasformazioni producono gli stessi byte sui due ingressi di laboratorio. Nessun programma qui installa o avvia una prova sul NAS.

Dalla radice degli strumenti, fornire il binario qemu-arm, il prefisso delle librerie ARM e l'eseguibile BusyBox compatibile. Le impronte del replay sono in `v6/opening.json`.

```sh
python3 -B replay_opening.py "$QEMU_ARM" "$ARM_LIB" "$ARM_BUSYBOX" > check-opening.json
cmp check-opening.json "$DATA/v6/opening.json"
python3 -B -m unittest discover
```

La prova usa file locali temporanei, normalizza proprietario e gruppo dell'utente di prova e sostituisce uptime, controllo dell'ambito e directory del produttore. La sostituzione deterministica dei nomi avviene fra verifica dei descrittori e confronto dei percorsi. Conserva dimensioni, link, mode e inode. Le interruzioni su avvio e annullamento restano fuori dalla trasformazione. Il riduttore ammette uno scarto 52 solo dopo il primo campione attivo, con l'impronta e il piano previsti. Un'uscita 52 dell'acquisitore invalida la finestra.

### Confronto finale a velocità libera

Da questa directory, `DATA` indica la directory assoluta `wiki/docs/testing/evidence/raid1-opt-02`. Il confronto usa i soli cinque profili ammessi dalla verifica del registro e controlla dose, somma dei tick, codice caricato, durata e limiti. Le intersezioni usano solo intervalli completi. I passaggi non sono repliche indipendenti in ordine inverso.

```sh
python3 -B factorial.py "$DATA" > check-final.json
cmp check-final.json "$DATA/v6/factorial.json"
python3 -B overlap.py "$DATA/v3/ldmia-solo-01.json" "$DATA/v6/u-solo.json" > check-u.json
cmp check-u.json "$DATA/v6/overlap-u.json"
```

Per ricostruire il solo confronto dei dischi estrarre `v6/disk-u.zip` in una cartella vuota e ripetere il comando di `balance.py` usato per v5. La serie incompleta U-01 ha `timing_eligible=false` e rimane diagnostica.
