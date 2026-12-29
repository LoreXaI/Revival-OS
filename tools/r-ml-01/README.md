# R-ML-01 · Quando cedere dopo la contesa MD?

Linux 6.12.119 ARM926 UP, 256 MiB RAM, 100 Hz, PREEMPT_NONE. Laboratorio locale sintetico, senza rete. Nessun componente del kit è destinato a un array in esercizio. [Risultati](../../wiki/docs/testing/r-ml-01.md) · [Piano](PLAN.md) · [Provenienza e riferimenti](CONTEXT.md) · [Selezione](LEARN.md).

## Replay dei campioni nel ramo

Da questa directory con Python 3.11+ e pexpect (importato dal runner). Nessun nuovo avvio. Il file di selezione si può rigenerare senza aprire il test.

```sh
set -eu
e=../../wiki/docs/testing/evidence/r-ml-01/v1
(cd "$e" && sha256sum --quiet -c SHA256SUMS.txt)
python3 -B learn.py "$e/train.csv" | cmp - "$e/choice.json"
python3 -B score.py replay "$e"
python3 -B timing.py "$e/samples.json" | cmp - "$e/timing.json"
python3 -B witness.py "$e" | cmp - "$e/events.json"
python3 -B -m unittest discover
```

Per l'audit dei precedenti serve la storia Git indicata in CONTEXT.md. Per replicare l'audit binario usare `python3 -B arm.py "$CC" | cmp - "$e/arm.json"` con il compilatore ARM Linux GCC 13.3 del banco e relativo objdump. Le prove con assert statici e interpretazione dei corpi compilati si fermano se compare una nuova istruzione. Il costo di caricamento e calcolo di x, il passaggio RCU e la ripianificazione restano fuori. I segnali sono acquisiti per tutti, anche per la maschera nulla. Non attribuire a una sola istruzione le variazioni di tick globali.

## Preparare la copia privata

Ripartire dalla base [pacing](../raid1-opt-01/guest/pacing/PLAN.md) con OUT assoluta, sorgenti e oggetti verificati del guest REF, root e strumenti QK-01 abbinati. Seguire local/BUILD.md. Servono le sorgenti SIM-08 a 295f13f nel relativo worktree. Le trasformazioni sono quelle di v6, v8 e v10. Si evita la compilazione delle immagini intermedie e si verifica il contenuto prima dell'ultima trasformazione. Usare solo una copia indipendente. Nessun hard link ai sorgenti o alle immagini originali. Nel laboratorio esistente si è ripartiti dallo stesso albero filter già verificato. L'ingresso della prima compilazione aveva una sostituzione di stringa troppo estesa in poll08. Corretto il generatore, verificata la corrispondenza delle cinque impronte dei sorgenti e configurazione da copia REF indipendente.

```sh
set -eu
umask 077
Z=$OUT/lab-results/raid1-opt-01/c
tmp=$(mktemp -d)
X=$(mktemp -d)
cp -a "$Z/build/linux-6.12.119" "$tmp/linux"
(cd "$tmp/linux" && sha256sum --quiet -c "$Z/build/SHA256SUMS")
bash prepare.sh "$OUT" "$tmp/linux"
nice -n 19 bash build.sh "$OUT" "$tmp"
cmp ml.sha256 "$tmp/ml.sha256"
```

## Registrare nuovi avvii

Solo su PC libero, coordinati con il responsabile del laboratorio. I controlli STOP precedono ogni avvio. Ogni sessione ha una directory nuova e privata. Lo spegnimento del guest e la rimozione dei soli dischi sintetici temporanei a fine sessione completano il rientro. Il runner ereditato controlla anche SHA, ABI, identità, assemblaggio, rilettura ed e2fsck. I nomi seguenti sono convenzionali. Le console originali restano nel deposito privato. Verificare sempre l'esito prima di procedere, incluse le barriere nella prima coppia. Non riaddestrare sui dati del test.

```sh
run_panel() {
    nice -n 19 python3 -B boot.py "$OUT" "$tmp" "$X" "$@"
}
run_panel geom2 geometry C4 256 start
run_panel geom3 geometry C4 256 return
python3 -B score.py audit "$X" "$X/geom2" "$X/geom3"
for order in start return; do
    run_panel "train$order" train C4 64 "$order"
    run_panel "select$order" select C4 128 "$order"
done
python3 -B score.py freeze "$X" "$X"/train{start,return} "$X"/select{start,return}
sha256sum "$X/choice.json"
for order in start return; do
    run_panel "test$order" test C4 512 "$order"
    run_panel "trace$order" trace C4 64 "$order"
done
run_panel ref ref REF 64 start
python3 -B score.py collect "$X" "$X"/geom{2,3} "$X"/train{start,return} "$X"/select{start,return} "$X"/test{start,return} "$X"/ref
python3 -B timing.py "$X/samples.json" > "$X/timing.json"
python3 -B witness.py "$X" "$X"/trace{start,return} > "$X/events.json"
```

## Dati e limiti

- Ogni sessione conserva le impronte degli ingressi in start.json e quelle della console e della partenza in end.json. Gli avvii nuovi producono tempi diversi.
- CELL contiene tipo, r, w e maschera decimale. Le posizioni sono bersagli sul volume MD in MiB. MAP prima e dopo preparazione indica attore, offset nel file, destinazione MD e limiti fisici dell'extent in byte, poi flag FIEMAP. Il primo extent può essere UNWRITTEN, il secondo è inizializzato. Stesso inode per entrambi i job, aree disgiunte. Il tipo 1 legge con pause da 2 ms ogni otto consegne, 2 aggiunge un secondo lettore, 3/5 scrittore diretto/buffered con fsync ogni otto, 6/7 solo alla fine. Secondo attore a ritroso. Riscontro O_DIRECT del contenuto fuori finestra.
- EDGE include istante in ns e tick CPU del guest. B e C sono i 17 campi stat dei membri. MIX comprende tipo e ns fino all'ultimo riscontro di check terminato e job conclusi. JOB contiene identificativo, consegne sovrapposte, termine in ns dall'avvio comune e 64 intervalli in ns. Il rango 61 è il p95. L'avvio precede il primo intervallo. La coda finale comprende attese del controllore, campionamento idle fino a 10 ms e lavoro residuo. Non misura persistenza dopo perdita di alimentazione.
- GATES ha 30 campi descritti in barrier.py. Le cause di attesa possono sovrapporsi. Le scritture comprendono anche metadati. I tempi comprendono riacquisizione di lock e CPU. Non sommarli ai tempi dei job. La sonda legge condizioni già verificate nel percorso nativo. Il salvataggio dei contatori è protetto localmente su UP. Una sola istanza, una sessione per volta.
- STATES codifica il numero di blocchi logici MD da 64 KiB emessi dal punto di partenza nei bit superiori e lo stato x nei cinque inferiori. YIELDS è il conteggio effettivo delle chiamate. Una lista piena, un passo incoerente o una discordanza escludono l'acquisizione. In timing.json si confrontano anche posizioni a conteggio uguale e si ricalcolano scelte a cronologia fissa. Il credito di lavoro misura una posizione, senza unità di tempo.
- Le sessioni trace separano tempo e posizione. ORIGIN è l'inizio comune, EVENTS il numero totale registrato prima del filtro, OBS i contatori del produttore. E5, E6 ed E7 indicano ingresso nel drenaggio, ritorno e fine decisione. E2 indica una deselezione del produttore. Il riferimento temporale nel kernel è il monotono veloce, in userspace CLOCK_MONOTONIC. Le consegne allo stesso timestamp sono contate come già avvenute. Le sonde alterano il carico. Le tracce non entrano nella selezione.


## Come interpretare lo studio della distanza?

Dopo il congelamento primario, gli [esperimenti creativi](CREATIVE.md) e la distanza formano due pannelli retrospettivi separati. Aggiungere i due avvii creativi solo al termine del confronto principale, senza aprire il file di selezione per modificarlo. Per la distanza usare una seconda copia privata con la stessa base C4 verificata. L'estensione risponde a una domanda diversa dal test a 512 MiB. La cessione ritardata può avvenire con il plug del produttore ancora carico e la barriera impegnata. Si osserva lo stato senza forzare alcun flush.

```sh
for order in start return; do
    run_panel "creative$order" creative C4 192 "$order"
done
python3 -B creative.py "$X" "$X"/creative{start,return} > "$X/pilot.json"
python3 -B distill.py "$X/samples.json" > "$X/distill.json"
python3 -B distance_v6.py > "$X/prior.json"
extra=$(mktemp -d)
nice -n 19 bash extend.sh "$OUT" "$tmp" "$extra"
cmp distance.sha256 "$extra/distance.sha256"
for order in start return; do
    nice -n 19 python3 -B boot.py "$OUT" "$extra" "$X" "distance$order" distance C4 64 "$order"
done
python3 -B distance.py "$X" "$X"/distance{start,return} > "$X/links.json"
```

- Soglia D4 invariata. Il selettore 30 usa R ed esclude la cessione se dall'ultima chiamata si sono ammessi al massimo 512 settori. Memoria azzerata a ogni check. Unità iniziale sempre eleggibile se R lo consente. La sottrazione è fra conteggi logici cumulativi monotoni dello stesso check. Il selettore 31 rinvia l'azione a dopo il primo blocco di 128 settori realmente ammesso. La richiesta è consumata e scartata su skip, lunghezza diversa, fine, interruzione o perdita dei requisiti. Nessuna attesa condizionata al lettore. Alla prima decisione già chiusa, la nuova ammissione non dipende dal risultato della cessione. Nessuna modifica al credito, allo svegliare il produttore, ai completamenti o al protocollo delle barriere.
- A differenza del primo pannello, i marcatori E81 ed E82 circondano la chiamata effettiva. E80 riporta recovery_active in settori all'ingresso del drenaggio. Nella variante 31, E85 ed E83 sono rq_count prima e dopo l'ammissione, E84 rileva callback nel plug, E86 il pendente logico. E14 ed E15 sono presentazioni e completamenti software delle letture. GATES esteso con conteggio e tempo di parete in ns del sonno preesistente su nr_waiting prima di raise_barrier. Le richieste del plug non contano comandi inviati a SATA.
- Ogni link richiede due ritorni consecutivi E6. Le consegne completate nell'intervallo e fino a 2 o 10 ms dal primo ritorno sono distinte dai submit prima del drenaggio seguente. Le finestre possono sovrapporsi. Un link può avere zero progressi applicativi perché un lavoro è terminato. Usare unfinished per separare i casi. In RAID1 precedenti misure retrospettive nel file prior.json, ogni gruppo richiede due ritorni E6 entro il lettore. Non equiparare le 54 cessioni selezionate sui passaggi a zero al campione censurato sui ritorni. L'istante di fine logica del BIO precede la possibile riconsegna del core.
- Il rapporto fra opportunità ravvicinate è condizionato all'esistenza di un drenaggio successivo. Non si presume indipendenza degli eventi nella stessa fase. Il pannello temporale usa PROBE attivo. Confrontare solo modalità dello stesso binario. Il costo dei controlli di sync_action dopo ogni consegna concorre a tutti gli intervalli seguenti. La variante intermittente comprende anche sette pause nominali da due millisecondi.
