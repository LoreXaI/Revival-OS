# MEM-03 · conviene raccogliere più risultati del check P?

**Fermare la proposta di aggregazione per la r5.** La priorità è delimitare il costo della XOR nativa e il polling effettivo. Il vantaggio di evitare un risveglio esiste soltanto se MD avrebbe dormito. È possibile che due verifiche nello stesso turno trattengano il core abbastanza a lungo da peggiorare la risposta applicativa. Il beneficio della semplice restituzione anticipata di un credito va misurato separatamente.

## Come leggere le prove

Riferimenti [protocollo](NOTIFY.md), [Linux preparato](kernel/COMPLETIONS.md), [storia hardware](kernel/HISTORY.md), [lifetime](LIFETIME.md). Nel RAID5 temporaneo a tre loop si osservano 2.097 operazioni multisorgente sull'intero passaggio X1D strumentato, 1.024 nel solo intervallo di check. Nello stesso intervallo IRQ26 cresce di 1.024 e IRQ25 di zero, anche con contatori disabilitati. Questa concordanza aggregata non associa un IRQ a ciascuna stripe. Il TSV fisico conserva quattro passaggi, 7.808 settori per membro, tempi in ns, tick HZ=100, contatori assenti lasciati vuoti con flag N. La durata del polling, i risvegli e la CPU di 0011 restano sconosciuti.

[notify.py](notify.py) estende il calendario MEM-03 a un core, un canale seriale, un consumatore e una coda di pronti. Lo stesso motore può lavorare mentre il core serve altro. Q limita le prenotazioni. Il picco Q effettivo conta l'inviato non finito dal canale, distinto dalle callback ancora da eseguire. Il credito è trattenuto fino alla verifica (held) oppure restituito dopo completamento, callback, ultimo rilascio e visibilità (early). La stripe occupa sempre memoria fino alla verifica. I tre operandi da 4 KiB della stripe reale includono P riutilizzata come destinazione. La sonda XOR3 usa una quarta pagina distinta. I suoi costi sono proxy, senza trasferire a MD allineamento, cache o precisione dei clock. Il picco di memoria esclude metadati, richieste ancora a monte e buffer preallocati della sonda.

Un turno acquisisce una fotografia di massimo B risultati pronti, rispetta 32 µs di CPU compreso il risveglio e pubblica il gruppo a fine turno. Il modello di ordinamento separato controlla ogni esito e gli ordini di rilascio. Il worker già accodato o attivo evita un secondo risveglio. Se arriva lavoro durante un turno può cedere il core e riprendere senza riaddormentarsi. Il confronto B=1 usa lo stesso meccanismo. B è un limite per turno, non un divisore del costo e neppure un numero garantito di risultati per risveglio. Le notifiche di altra attività MD non sono simulate.

Il primo stadio usa un IRQ per descrittore della variante asincrona. Nel secondo la causa può rimanere pendente fino al servizio IRQ e il tasklet raccoglie i completati al proprio ingresso. Le callback restano individuali. Per sensibilità metà del costo callback di split è IRQ, metà resta per richiesta. Il calendario mantiene il costo residuo sull'host, senza sommarvi i tick writer. Non è misurata una quota fissa per lock o passaggio di cleanup. Non si può stimarne il risparmio separato. In nessuno dei due stadi si maschera EOD per attendere solo EOC. La catena può già partire al primo invio, essere estesa da altri utenti e terminare anche per errore. Async XOR con callback chiede EOD.

## Scenari e costi

Da [experiment.py](experiment.py), 3.456 disegni per serie, di cui 2.304 con sentinella. Due canali alternativi X1D, tre rotazioni, quattro arrivi di stripe, tre carichi, con o senza CESA sintetico, otto insiemi di costi e tre frazioni condivisibili. Sono prove di sensibilità con controlli ripetuti. I conteggi non stimano probabilità. Sviluppo con 32 stripe disponibili subito oppure 31 a raffiche da sei, una ogni 40 µs o pressione crescente. Riserva con 29/28 stripe, raffiche da tre, scarti casuali deterministici e nuove fasi applicative. Gli arrivi precedono la fine della finestra comune, lunga N × 40 µs. CESA è un'ipotesi di disturbo periodico ogni quattro arrivi, con 8 µs host e 3,5 µs IRQ differiti di un periodo, senza modellare il trasferimento CESA o la contesa DDR. Il firmware e il prototipo S1 direct non sono simulati in questi costi.

Base con 10% del tratto invio→callback assegnato alla CPU, scansione 4 µs, coda 0,5 µs, armamento e scadenza del timer 1 µs ciascuno, annullamento senza costo aggiuntivo. Per ogni risultato si paga sempre il lavoro individuale. Dei 5 µs aggiuntivi di consegna, 0, 50 o 100% vanno addebitati una volta per transizione del worker da inattivo a pronto, il resto per stripe. La scansione resta individuale. Free azzera quota host del tratto, scansione, coda e timer. Scan porta la scansione a 12 µs, irq porta la quota host al 40%, sync al 100%, mask usa il 40% con IRQ concorrente da 40 µs. Heavy usa il 40%, scansione 12, coda 1,5, cache 2,5, timer 2 e IRQ concorrente 20 µs, con pressione +25% su mapping, unmap e tempo autonomo. Solo in heavy la variante ramp cambia la pressione a metà. Floor sottrae ottimisticamente tutto il residuo non attribuito della sonda, mantenendo unmap. Le scadenze di gruppo da 40 µs sono ideali. Il caso da 10 ms stressa un tick X1D e non predice la durata di un timer kernel.

## Risultati appaiati

245.376 esecuzioni in sviluppo, 76.032 dopo il congelamento dei confronti diagnostici. Nessuna politica supera il criterio generale. Tutti i risultati seguenti sono sintetici. La latenza è della sentinella CPU, non dei servizi sul NAS.

| Q2, B2 rispetto a B1, senza attesa | CPU minore | Anche p95 invariato o migliore | Anche tutti i criteri rispetto a B1 | p95 peggiore nell'intera serie |
|---|---:|---:|---:|---:|
| Credito trattenuto, sviluppo | 709 | 188 | 123 | 1.234 |
| Credito trattenuto, riserva | 641 | 177 | 132 | 1.235 |
| Rilascio anticipato, sviluppo | 3 | 1 | 1 | 1.877 |
| Rilascio anticipato, riserva | 3 | 0 | 0 | 1.859 |

* Il confronto più interessante resta Q2 con credito trattenuto. In sviluppo la mediana del risparmio CPU è zero e il p95 cresce di 2,50 µs. 105 casi con risparmio superano insieme B1, busy e scalar. Nessuno di questi supera anche fast. In riserva i conteggi sono 118 e zero. Con early il worker a B2 è già quasi sempre attivo, con tre risvegli mediani e 17 turni nello sviluppo. Aumentare B può allungare la sezione CPU senza risparmiare nulla.
* Rispetto a B1, d122 risparmia 75 µs e finisce 61,410 µs prima ma il p95 sale di 3,607 µs. In d2441 si consumano 75 µs in più e il p95 cresce di 44,475 µs. Con early in d247 la CPU è identica e il p95 sale di 87 µs. In d635, Q1 early con attesa ideale da 40 µs, si risparmiano 94 µs, il p95 scende di 14,576 µs e si finisce 90,050 µs prima. Quel risultato dipende da una scadenza non dimostrata sul sistema.
* A Q2 held B2 immediato per quota condivisibile 0/50/100%, rispettivamente 0/369/340 risparmi su 768 casi attivi ciascuno. Con attesa di 40 µs la soglia mediana di pareggio nei casi che riducono i risvegli è circa 1,417 µs per risveglio evitato. È il delta di CPU esclusi i risvegli diviso il loro numero evitato. Vale a calendario fissato. Cambiare il costo può cambiare anche i gruppi.
* Pareggio CPU per 0011, escluse scansioni comuni. A Q2 held B2 immediato si divide la CPU di manutenzione meno la scansione per le stripe completate. Mediane di sviluppo 23,26 µs in base e 17,42 µs in floor. In riserva 23,24 e 17,40 µs. Sotto questi valori il controllo CPU è più economico del corrispondente caso mediano. Il controllo fast è una sensibilità a costo dimezzato, non una misura nativa.
* Con credito trattenuto, B4 e B8 immediati coincidono con B2 a Q2. A 10 ms la mediana del progresso alla scadenza diventa zero per B4/B8. La frontiera CPU/p95 senza vincoli premia proprio un lavoro spostato fuori finestra. Per questo si riportano anche le frontiere a progresso vincolato.
* Nello sviluppo latch non evita IRQ. Per testare il meccanismo, 1.230 coppie supplementari spostano una sezione IRQ estranea di 0–40 µs rispetto a due operazioni. Con durata 20 o 40 µs, in 36 delle 246 fasi per durata si ottiene un IRQ con due callback, risparmio massimo di 412 ns interamente ipotetico. Fino a 10 µs nessun caso. Nessuna stima della frequenza fisica.

## Come riprodurre

Da tools/kirkwood-sim/qk01 con Python 3.14.4, OUT nuova cartella privata vuota. Eseguire ogni comando una sola volta nella destinazione. Il file di riserva deve usare il freeze pubblicato.

```sh
E=../../../wiki/docs/testing/evidence/qk01
python3 -B -m unittest mem03.test_multi_lifetime mem03.test_notify test_mem03
python3 -B -m mem03.multi_lifetime
python3 -B -m mem03.experiment "$E" "$OUT/development.gz" --jobs 4
python3 -B -m mem03.compare_notify "$OUT/development.gz" "$OUT/development"
cmp "$OUT/development/freeze.json" "$E/mem03-notify-v1/freeze.json"
python3 -B -m mem03.experiment "$E" "$OUT/reserve.gz" --jobs 4 --freeze "$OUT/development/freeze.json"
python3 -B -m mem03.compare_notify "$OUT/reserve.gz" "$OUT/reserve" --freeze "$OUT/development/freeze.json"
python3 -B -m mem03.front "$E" "$OUT"
python3 -B -m mem03.verify_notify "$OUT" "$E/mem03-notify-v1"
```

Le righe private dei calendari sono rigenerabili. Ogni riga gzip contiene lo scenario e tutti i risultati appaiati per ID. Le uscite pairs.tsv sono ristrette alle undici configurazioni diagnostiche. I riepiloghi policies.tsv riguardano il carico attivo, idle.tsv il controllo a vuoto (estratto nella wiki). Le colonne con suffisso min/med/max sono statistiche per singola grandezza. Tempi in ns salvo indicazione esplicita, gruppi espressi come dimensione × frequenza. CPU s/GiB include tutto il core fino alla fine, normalizzato per GiB di P verificato. Il tempo aggregato è la fine dell'ultimo lavoro e speed_pct confronta il controllo più rapido con la variante a offerta identica. Pause misura il massimo ritardo di primo dispatch, p95 e p99 misurano il tempo di risposta a rango superiore. Missed conta i superamenti di 40 µs, app_left e stripe_left le richieste incompiute al confine, drained il residuo dopo svuotamento, verificato nullo. Per soglia B si riportano turni reali, risultati per turno e per risveglio. Per i controlli seriali senza attribuzione, notifiche e attività autonoma sono ignote, le colonne temporali di motore a zero indicano assenza di modellazione.

Single indica B1 immediato con Q, restituzione e politica IRQ corrispondenti. Best sceglie il controllo dal minor tempo complessivo. I delta sono variante meno riferimento, save e saved hanno verso opposto. Stage confronta latch con desc a parità di B e scadenza, oppure attesa con drenaggio immediato. In limits la soglia extra massima è il budget CPU residuo diviso la somma di lavoro individuale e numero di risvegli pesati dalle frazioni, a eventi fissati. Un valore negativo indica che non basta azzerare il costo extra. La frontiera mediana front è descrittiva. In front.py le frontiere per scenario escludono una fine del check più tarda di busy e vincolano i conteggi al confine a parità esatta (matched) o almeno pari (at_least). Si conserva chi non è dominato insieme su CPU e p95. I file split separano i fattori uno per volta, quindi le righe non si sommano.

## Quale prova può cambiare la decisione?

1. Conservare il [lotto X0D 12+36](probe/README.md). La [sonda v3-count](probe/count/README.md) distingue quanti descrittori non hanno ancora notificato al ritorno dell'ultimo invio. Anche due pendenti non dimostrano esecuzione simultanea. Controllare prima l'effetto della strumentazione.
2. Quando autorizzato, confrontare separatamente X1D originale e 0011 OFF/ON a pari lavoro, 0010 invariata, mismatch noto e contatore dei bypass. Delimitare polling, costo CPU, IRQ, softirq, tempo del worker, stato di sonno, risvegli veri e scansione. Acquisire separatamente la ripetibilità a sonde spente e verificare incertezze prima di decidere. Il tick da 10 ms da solo non discrimina le singole fasi.
3. Riaprire soltanto se il polling osservato lascia margine rispetto al controllo nativo e se l'ammissione, il rilascio DMA e la gestione degli errori descritti in [CHECK](kernel/CHECK.md) sono risolti. La scelta minima da discriminare è B1 seguito da B2 immediato, solo check P esplicito, spento per impostazione iniziale. Nessuna patch di batching da integrare ora.

Gli allegati della wiki riportano le tabelle calcolate, rinominate con il prefisso development o reserve per distinguere i due insiemi. Il manifesto include l'impronta del contenuto decompresso, così si può verificare un risultato anche cambiando versione di gzip. Per la parte fisica, cost-raid.tsv richiede le ricevute private della sessione XOR fisica 01. Nessuna deduzione di CPU o risvegli a partire dai soli IRQ.
