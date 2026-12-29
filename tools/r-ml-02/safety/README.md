# Il riuso preserva il comportamento del check RAID1?

**R-ML-02, §5.** Sì nei casi ARM926 ammessi. Nove avvii diagnostici e due di conferma con gli esatti moduli delle misure. Gli errori di lettura, i fallimenti parziali e la pressione sono stati provocati nel guest. Le misure di memoria riguardano il carico sintetico. Restano aperti i sistemi con più volumi, il comportamento sotto pressione prolungata, i guasti non iniettati e la verifica sul Feroceon.

Il metodo è quello di main `9b23c442bbd9886ce3a7eca41c83107bad93c1a0`. La base è [R-ML-01](../../r-ml-01/README.md), commit `877b5ef9f40f741ed0ed07fb0ba9ff4078f9bb2d`. Linux 6.12.119, ARM926 UP senza preemption, HZ 100, pagine da 4 KiB, 256 MiB di RAM, RAID1 1.0 su due membri virtuali, volume da 130.944 settori di 512 byte, senza bitmap. Nessuna interfaccia di rete. Il guest usa la politica nulla, con i riscontri della 0009 attivi. Prova il completamento senza cessione. Non misura cosa succede quando lo scheduler sceglie di nuovo il produttore dopo una chiamata a yield.

## Come verificare i risultati senza banco

Dalla directory `tools/r-ml-02`, con Python 3.11 o successivo e la sola libreria standard. E indica la cartella degli estratti. Controllare le impronte del dossier prima della riduzione.

```sh
python3 -B safety/report.py "$E" | cmp - "$E/safety.json"
python3 -B safety/negative.py "$E"
```

Il primo comando parte da `safety-samples.json` e ricalcola bilanci, confronti e dose. Il secondo verifica 12 rifiuti, compresi identità del modulo, prestiti irregolari, riserva, restituzioni e mancata diagnosi. `safety-exclusions.json` conserva separatamente le tre sessioni non ammesse. I campioni comprendono le impronte dei file privati e le righe pertinenti delle console. Occorre l'archivio privato per verificare la trascrizione e ripetere l'estrazione dai grezzi. Nessuna sessione diagnostica entra nella graduatoria prestazionale.

## Che cosa controllano i moduli?

[build.sh](build.sh) verifica l'immagine ML iniziale, inverte C4 e applica senza tolleranza C4 o LDMIA allo stesso sorgente strumentato. Per REF mantiene la decisione di memcmp. REF è un confronto funzionale diagnostico nel guest. Non è il binario distribuito della 96. La verifica di C4 prima e dopo [pool.py](../../r-ml-01/pool.py) precede le ulteriori sonde. LDMIA produce i due caricamenti ARM della variante originale. [pins.sha256](pins.sha256) distingue i tre moduli diagnostici. [transfer.sha256](../transfer.sha256) identifica C4 e LDMIA usati senza ulteriori modifiche nei due avvii finali.

La trasformazione interessa solo l'unità di traduzione di raid1. La copia locale `pool-pages.inc` deriva da raid1-10.c, che resta invariato per RAID10. Servono solo le ricompilazioni di raid1.ko sulla zImage guest già predisposta. Nessuna variazione al percorso comune MD, nessun intervento sulle altre personalità. L'assenza di modifiche non costituisce un nuovo collaudo di RAID10. Il modulo contiene contatori globali per un solo array e un solo controllo alla volta. I parametri sono impostati ad array fermo rispetto alla manutenzione e riletti prima della prova.

[track.h](track.h) conta ogni istanza dal completamento del costruttore fino al distruttore e verifica la sequenza creazione, prestito, restituzione, distruzione. Una nuova costruzione allo stesso indirizzo azzera la storia. `first_uses` è il primo prestito della specifica istanza. `actual_reuses` conta gli altri. I puntatori restano nel guest. Si controllano anche lo stato del BIO dopo bio_reset, i puntatori privati, tutti i confronti con memcmp e la chiusura senza prestiti residui. In recovery un solo set di pagine è condiviso con riferimento aggiuntivo per ciascuna delle altre tre posizioni. Le put_page sono quindi quattro volte le allocazioni. Il controllo riguarda il ciclo di vita e il risultato visibile, senza garanzia di cancellazione fisica dei byte.

Le righe LEDGER contengono caso, operazione, mismatch in settori, modalità di pool, indice di guasto, i 14 contatori di pool.py e i 20 di track.h. Le ultime sei parole sono tre quantità a 64 bit, parte bassa prima. Dall'ingresso in mempool_init fino all'uscita da mempool_exit si integrano con il monotono del guest le istanze vive e quelle in prestito. `live_element_ns` diviso per `window_ns` dà le istanze medie. La differenza fra i due integrali misura la memoria inattiva. Per il check ogni istanza completa contiene quattro set da 64 KiB, due per le posizioni di possibile sostituzione. Sono escluse strutture, pagine temporanee di costruttori incompleti e costi dell'allocatore. Il rilevatore è invasivo.

## Quali rischi sono stati esercitati?

- La base nativa usa 65.472 chiamate alloc_page a regime in 63,9375 MiB, cioè 1.024 per MiB. Con +32 sono zero, sia nel caso sano sia con pressione. Nei tre helper si osservano 31 primi prestiti e 992 riusi, massimo 31 attivi. Il picco di pagine passa da 15,75 a 16 MiB. Il costo iniziale passa da 8 a 16 MiB e la memoria inattiva fra drenaggi resta riservata fino alla chiusura.
- [pressure.c](pressure.c) tocca 160 MiB anonimi, restituisce una pagina ogni due e ricontrolla le 20.480 pagine conservate dopo il check. Si acquisiscono MemAvailable in KiB e i blocchi liberi per ordine nella zona Normal. I blocchi di ordine 10 scendono da 50 a 10, quelli di ordine zero passano da 2–3 a 17.409–17.412. Non si verifica un esaurimento generale della memoria.
- Il produttore unico preleva dalla scorta solo sopra 32. Con +8 la scorta aggiuntiva si esaurisce e il percorso ordinario costruisce nuovi oggetti. In *emergency* il 41° costruttore viene interrotto dopo cinque pagine. Solo la funzione nativa di ripiego preleva dalla riserva, che scende a 31 e torna a 40. In *partial* il 37° costruttore si interrompe durante la crescita. Il ritorno di mempool_resize è zero, min_nr è 64, curr_nr è 36. A fine check ci sono 63 oggetti, tutti distrutti e 4.037 riferimenti liberati. La crescita parziale non garantisce il riempimento immediato. In entrambi i casi si simula un fallimento prima della sesta pagina. Non si tratta di un errore spontaneo dell'allocatore. Nessun prelievo anticipato erode la riserva. La verifica READ_ONCE e il prelievo sono operazioni distinte, sufficienti qui perché nessun secondo consumatore rimuove elementi fra i due passi.
- La fixture [funzionale](../../raid1-opt-01/guest/functional.sh) altera quattro blocchi da 64 KiB e verifica 512 settori sia in check sia in repair. [safety.sh](safety.sh) altera l'ultimo byte della regione finale da 4 KiB e controlla 8 settori e le due copie separate. [tails.h](tails.h) aggiunge 32 decisioni sintetiche su lunghezze da 1 a 4.096 byte con puntatori allineati e traslati. Le code sotto pagina sono controlli dell'helper. Gli I/O effettivi restano allineati alla granularità MD.
- L'annullamento è successivo all'avvio, con 32, 32 e 48 unità emesse per REF, C4 e LDMIA. La ripartenza conclude tutte le 1.023 unità. Le prove includono rimozione di un membro, lettura degradata, recovery, verifica separata del membro ricostruito, riassemblaggio, SHA del payload ed e2fsck. I moduli delle misure ripetono questi casi con i loro contatori ridotti, senza la tabella delle identità.
- La fixture [blkdebug](../../raid1-opt-01/guest/fault.sh) inietta un solo errore di lettura per avvio. Il membro B al settore 34.816 riporta 96 segmenti e 768 settori di mismatch. Il membro C al settore 132.864 riporta 16 segmenti e 128 settori di mismatch. Si distinguono dal conteggio delle pagine diverse. Gli esiti concordano su REF, C4 e LDMIA e il check seguente torna pulito. Le due iniezioni usano posizioni e finestre differenti.

## Ricostruzione riservata

Da questa directory, in una finestra con PC autorizzato, partire da una copia indipendente del guest ML verificato. OUT è la radice assoluta di out, BASE il percorso con il kernel ML già preparato e LIGHT l'output della build comune di R-ML-02. Le directory dei nuovi avvii devono essere nuove in `$OUT/lab-results/r-ml-02/safety`. I dischi virtuali sono temporanei. Il runner arresta il guest e chiude le immagini al termine. Non usare il NAS. Per preservare i risultati non rigenerare negli stessi percorsi.

```bash
set -euo pipefail
umask 077
T=$(mktemp -d /tmp/rml02-safe.XXXXXXXX)
cp -a "$BASE/linux" "$T/linux"
nice -n 19 bash build.sh "$OUT" "$T"
cmp pins.sha256 "$T/pins"
V="$OUT/lab-results/r-ml-02/safety"
R=$(mktemp -d "$V/new.XXXXXXXX")
mkdir "$R/diag" "$R/light"
taskset -c 6,7 nice -n 19 python3 -B launch.py "$OUT" "$T" "$R/diag" {REF,C4,LDMIA}-{functional,fault0,fault1}
taskset -c 6,7 nice -n 19 python3 -B light.py "$OUT" "$LIGHT" "$R/light" {C4,LDMIA}-functional
python3 -B report.py collect "$R"/{diag,light}/* > "$R/safety-samples.json"
python3 -B report.py "$R" > "$R/safety.json"
```

Il runner originario poteva chiudere la seriale appena ricevuto il prefisso di arresto. In tre casi mancava la fine del messaggio, pur con rc=0. Sono esclusi e ripetuti in sessioni distinte. L'adattamento CompleteHalt attende l'intero marcatore già richiesto dalla verifica finale. È attivo nell'ultima ripetizione diagnostica C4-fault1 e nei due avvii dei moduli delle misure. Le verifiche di chiusura restano invariate.

Per rigenerare l'estratto dagli originali privati senza nuovi avvii, V indica la stessa radice della campagna.

```bash
python3 -B report.py collect "$V"/b/{REF,C4,LDMIA}-functional "$V"/a/{LDMIA-fault0,LDMIA-fault1,REF-fault0} "$V"/b/{REF-fault1,C4-fault0} "$V"/c/C4-fault1 "$V"/light/{C4,LDMIA}-functional | cmp - "$V/public/safety-samples.json"
```
