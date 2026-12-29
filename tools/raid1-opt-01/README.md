# RAID1-OPT-01 · Confronto delle copie

Esperimento isolato da [c2d0cab](https://github.com/LoreXaI/Revival-OS/tree/c2d0cab). [Criteri precedenti ai dati](PLAN.md) · [Dossier e risultati](../../wiki/docs/testing/raid1-opt-01.md). Non cambia la serie del kernel né i sistemi di compilazione ordinari. Lavorare su file di laboratorio senza montare il volume reale.

## Come ottenere i quattro moduli?

Linux 6.12.119, configurazione risolta H3/96, toolchain Bootlin ARM GCC 13.3.0 con binutils 2.41 e prerequisiti della [ricetta 96](../../kernel/candidate-191/README.md). Occorrono la storia Git usata dalla ricetta e le impronte di ingresso previste. Usare percorsi assoluti. Il prefisso CROSS_COMPILE termina in arm-linux-. L'archivio privato e gli oggetti Kbuild devono essere fidati perché i file .cmd contengono i comandi eseguiti.

```bash
set -eu
umask 077
D=$PWD/tools/raid1-opt-01
bash "$D/kbuild.sh" "$LINUX_TAR_XZ" "$CONFIG_96" "$NEW"
python3 -B "$D/build.py" "$OBJ_96" "$SRC_96" "$SECOND"
cmp "$NEW/replay/modules.json" "$SECOND/modules.json"
python3 -B "$D/diag/build_diag.py" "$NEW/h3/obj" "$NEW/h3/src" "$DIAG_BUILD"
python3 -B "$D/sensitivity.py" > "$WORK/sensitivity.json"
```

NEW, SECOND e DIAG_BUILD indicano destinazioni nuove. WORK è una directory privata separata. In mancanza di un secondo albero verificato ripetere la prima riga di costruzione in una destinazione diversa e usare il relativo replay. In laboratorio la compilazione pulita è stata confrontata anche con gli oggetti archiviati della 96. La sorgente equivalente per il solo replay rapido è ammessa solo se produce oggetto, modulo completo e installabile REF identici. Il controllo finale comprende il secondo manifesto e le immagini.

Il [costruttore](build.py) applica una sola patch al sorgente originale per volta e recupera le opzioni effettive. I comandi Kbuild iniziali per tutti i moduli mantengono anche le personalità storiche. Una prova con il solo obiettivo drivers/md/raid1.ko non risolve gli export di md-mod, che è a sua volta modulare. [kbuild.sh](kbuild.sh) usa il gruppo completo, verifica i file prima e dopo strip e ricostruisce infine REF. Le dipendenze devono superare modpost. Non forzare simboli mancanti. Lo zImage ricostruito verifica l'identità della build e resta sul PC.

- [C4](C4.patch) confronta quattro parole. Con GCC del kernel e -fno-strict-aliasing, i puntatori a parola vengono inizializzati soltanto dopo la prova di allineamento. Il passo divide esattamente PAGE_SIZE.
- [LDMIA](LDMIA.patch) richiede CONFIG_ARM, CONFIG_CPU_32v5 e stato ARM. Due indirizzi e il contatore sono operandi letti e scritti con vincolo anticipato. Il compilatore tutela i registri preservati. La lista include ip, memoria e flag. L'uscita su differenza precede il decremento anche nell'ultimo gruppo. Nessuna prelettura. Fuori profilo resta il confronto originale.
- [BITMAP](BITMAP.patch) chiama direttamente __bitmap_equal con 32.768 bit e inverte la risposta. Il wrapper può tornare a memcmp. Nessuna immagine fisica dedicata a questo controllo.
- [RC01](diag/README.md) osserva solo il riferimento. Le varianti competitive restano senza sonde.

## Come controllare le immagini?

Seguire le [prove di equivalenza](semantic/README.md), il [percorso USB](root/README.md) e il [protocollo del guest](guest/FORECAST.md). Per la procedura USB usare BUILD=$SECOND e DIAG=$DIAG_BUILD/raid1.ko. Per le prove sulla p1 servono le immagini private, il deposito delle prove storiche e la ricetta PHY-01-DIAG. Dopo la derivazione, usando le destinazioni della procedura USB, eseguire dalla radice del ramo

```bash
python3 -B "$D/verify.py" "$OBJ_96" "$SECOND" "$NEW/replay" "$WORK/kit" "$WORK/diag" "$REF" > "$WORK/abi.json"
(cd "$D/root" && python3 -B -m unittest -v test_identity)
(cd "$D/diag" && python3 -B -m unittest -v test_diag)
```

L'[identificazione offline](root/identity.py) confronta i campi di una ricevuta privata con i pin delle immagini. Per ogni passaggio a freddo occorrono le due impronte SHA-256 di boot distinte (previous_boot, current_boot), release, initstate, registered, root_ro e SHA-256 integrali di kernel_notes, modules_dep, md_mod_note, p1, raid1_file, raid1_note. Le due note di modulo sono i 36 byte GNU letti attraverso sysfs. I valori devono provenire dalle acquisizioni di B. Una ricevuta sintetica verifica solo il controllo. Stato firmato degli aggiornamenti, verifica di avvio, FDT, supporto, dati, servizi e custodia restano separati. Nessun programma qui autorizza il banco.

## Come si misura la finestra comune?

Da questa directory usare `python3 -B -m unittest test_mixed` e, su un lotto concluso e verificato da B, `python3 -B mixed.py "$CHILD" > "$WORK/mixed.json"`. CHILD è la sottodirectory SMB del lotto misto. Ripetere con `python3 -B mixed.py "$WORK/mixed.json" | cmp - "$WORK/mixed.json"`. I test sintetici includono una serie con i massimi di B05. La riduzione non autorizza carichi e non sostituisce la convalida dei manifesti e del rientro. Con prove interrotte conservare separatamente il motivo e la ricevuta di rientro.

La durata di ciascun intervallo deriva dalle due coppie di istanti NAS, allargate di un centesimo per la risoluzione di uptime. Il tempo del GET usa il clock del client. Con progresso monotono, anche attribuendo al solo GET tutto l'avanzamento racchiuso dai bordi interni, si ottiene soltanto un limite superiore alla velocità MD durante i dati. La frequenza di campionamento non identifica eventuali sospensioni. Gli IRQ sono contatori di classe. I delta TCP riguardano il socket fra i due rilievi. Per i picchi si usa il tempo cumulativo di consegna al sink, escludendo dai massimi locali i due estremi privi di entrambi i vicini.

Per il controllo congiunto, prima usare `python3 -B custody.py "$BATCH" "$PIN" > "$WORK/batch.json"` sul lotto privato e sull’impronta del manifesto padre comunicata separatamente. La procedura controlla anche il manifesto del figlio, il registro remoto contro la copia locale, gli intervalli di quiete e la continuità del boot e dei membri. Il JSON prodotto include i dati per il ricalcolo con mixed.py. Il confronto integrale di questo file richiede il deposito privato. I test possono essere eseguiti senza accesso al NAS.

## Come verificare l’esclusione prima di READY?

Il ramo di analisi per `mixed96-01` si esegue con `python3 -B settling.py "$BATCH" > "$WORK/veto.json"`. Dal deposito pubblico è sufficiente eseguire il comando seguente dalla radice del ramo.

```bash
E=wiki/docs/testing/evidence/raid1-opt-01/v2
python3 -B tools/raid1-opt-01/settling.py "$E/veto.json" | cmp - "$E/veto.json"
```

La raccolta dal deposito privato verifica tutti i file sigillati, la specularità del registro remoto e locale, le condizioni di uscita e i riscontri idle. Il replay pubblico ricalcola solo le durate del custode e le differenze fra i contatori. Senza READY né trasferimento SMB non esiste un intervallo comune sul quale valutare le previsioni.

## Come separare le interruzioni dalle misure di servizio?

Il controllo di proprietà raggiunge READY in mixed96-02. Il controllo preliminare di mixed96-03 si ferma prima di ARMED. Per il secondo caso il primo manifesto conserva volutamente lo stato interrotto. Il ritiro delle risorse è attestato da due ricevute successive. Dal deposito privato passare a ogni programma la directory del rispettivo turno di B. Dal ramo pubblicato si può ripetere la riduzione sulla selezione anonima.

```bash
E=wiki/docs/testing/evidence/raid1-opt-01
D=tools/raid1-opt-01
python3 -B "$D/owned.py" "$E/v3/owned.json" | cmp - "$E/v3/owned.json"
python3 -B "$D/admission.py" "$E/v5/prearm.json" | cmp - "$E/v5/prearm.json"
python3 -B "$D/paired.py" "$E/v4/paired.json" | cmp - "$E/v4/paired.json"
(cd "$D" && python3 -B -m unittest test_mixed test_owned test_admission test_paired)
```

Il valore v3 `guard_to_edge_ms` è uno scarto fra CLOCK_MONOTONIC e uptime, senza prova simultanea del loro allineamento. La prova v5 distingue aggiornamento della pubblicazione termica e campionamento effettivo dei membri. Il controllo v4 è separato e riguarda solo il guest. Per ricalcolarlo dalle dieci console, passare a `paired.py` la directory privata con `main.json`, `grid.json` e i relativi avvii. Il p95 allineato alla disponibilità del lettore è un controllo a posteriori.
