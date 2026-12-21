# MEM-03 · quanto lavoro rimane agli altri servizi?

[Replay consolidato del servizio](closure/README.md#consolidamento-dei-modelli-di-servizio) · Selezione del percorso CPU, attese DMA, avanzamento applicativo e costi delle sonde.

Studio iniziale e qualifiche separate per la r5 a `8caabe228351774008f58f93c66f67821f08e9f4`. Il [piano](DESIGN.md) usa i [costi QD1](../mem02/dma/README.md) per generare controfattuali. Nessuna modifica alla candidata o ai coefficienti. La [wiki QK-01](../../../../wiki/docs/testing/qk01.md) raccoglie le prove fisiche successive e le relative limitazioni.

## Esito delle qualifiche per la r5

* **S1**. Le quattro varianti sono funzionali nel GET diagnostico. Il confronto di prestazioni resta sospeso già al riferimento. Ripartire da un controllo ripetibile e misurare le regressioni TCP per patch. La diagnosi del trasporto prosegue su GE0/GE1. Misurare separatamente i due fattori e poi l'interazione.
* **[X0D](probe/count/README.md)**. QD2 accorcia le ondate rispetto a QD1 in tutte le terne. La copia resta sulla CPU. Nelle [18 finestre con lettore](closure/README.md) il progresso aggiuntivo rispetto a QD1 è +0,26% e +4,83% a 16 e 256 KiB. La profondità due resta sperimentale. Il [confronto nativo](closure/native_plan.py) separa il controllo kernel dalla CPU scalare.
* **[0011](check-cpu/README.md)**. Il controllo CPU nativo rimuove i soli invii del check previsto. Il tempo utile recuperato rimane indeterminato. Archiviata su H3. La decisione sull'opzione Async TX è separata. Il [controllo del parametro nel guest](check-cpu/guest/README.md) riproduce il motivo dell'arresto iniziale.
* **0010**. Resta esclusa per la lettura diretta. Serve evidenza di biofill eseguito per riaprirla.

## Come leggere la matrice

In [model.py](model.py) il core SIM-05 è condiviso fra chi produce lavoro, chi lo completa e una sentinella applicativa. Un solo motore seriale può avanzare mentre la CPU esegue altro. Per ogni giro fisico si usa il tempo medio di una singola operazione. La CPU del writer a tick da 10 ms rimane fuori dalla somma. Il tempo DMA viene suddiviso in mappatura e preparazione, intervallo invio→callback e resto (compreso il rilascio). Solo il secondo intervallo è divisibile fra host e motore. La quota host è ripartita fra invio e callback, rappresentata con priorità IRQ. Il resto è autonomo. La quota al 100% rappresenta assenza di autonomia, senza riprodurre le istruzioni di polling.

* Stessi 32 lavori di manutenzione e, quando presente, stessa sentinella periodica per tutte le varianti appaiate. Periodo uguale alla durata CPU originale per operazione. Carico 0, 25 o 100% di quel periodo, fase iniziale 0 o 50%. Sei combinazioni in [sweep.py](sweep.py), inclusa priorità al manutentore. La coda equa è FIFO con cessione fra lavori. Non emula CFS.
* Profondità 1, 2, 4 e 8. La politica `wave` attende tutte le callback prima dei rilasci e la fine del gruppo prima di ripartire. La variante ipotetica `rolling` rimpiazza ogni operazione appena rilasciata. Oltre QD1 si stressano anche mapping, unmapping e attività autonoma con un sovraccosto del 25%. Nessuna banda DDR dedotta.
* Si osserva lo stato dopo 32 periodi, poi si svuotano tutte le code. Si verificano completamenti, bilanci CPU, attività del motore e sovrapposizioni. Nel CSV i tempi sono ns, compresi `app_p95` (risposta), `dispatch_p95` (attesa iniziale), `app_max`. `engine_wait_ns` somma le attese per richiesta, anche sovrapposte.

## Risultati riproducibili

In [reduce.py](reduce.py) il throughput aggregato è lavoro fisso diviso tempo fino all'ultima fine fra i due flussi. `speed_pct` confronta il tempo finale CPU con quello della variante come rapporto meno uno, in percentuale. Si evita di sommare byte eterogenei. `cpu_saved_pct` misura la CPU di manutenzione risparmiata sul lotto completo, normalizzata per la finestra originale. `service_gain_pct` misura il servizio applicativo aggiuntivo entro quella finestra, `active_app_pct` la quota effettivamente sovrapposta al motore. `maintenance_delay_pct` confronta il termine della manutenzione, `completed_delta` il numero di richieste ritirate entro il limite. `peak_KiB` include tutti gli operandi prenotati, senza metadati o riserva della sonda.

I 648 controlli CPU e 67.392 varianti DMA coprono entrambi i kernel, i canali, i giri e nove taglie. Le 126 righe aggregate di waves.tsv hanno campi `all`. Le altre 416 isolano sottoinsiemi già contati a 4 e 16 KiB, carico presente e coda equa. Minimo, mediana e massimo sono per metrica sui confronti appaiati. I conteggi non sono probabilità.

* **Copia**. In tutte le 108 coppie fisiche sommare solo map e unmap costa già 1,38–5,23 volte il tempo di copia CPU. Nessun vantaggio aggregato nelle 33.696 varianti simulate di copia. Evitare la copia o usare la CPU, conservando le sincronizzazioni DMA dovute.
* **XOR3**. Con la CPU scalare della sonda, QD1 passa tutti i 288 confronti per taglia a 16, 64, 128 e 256 KiB. QD2 li passa tutti a 128 e 256 KiB. A 256 KiB QD2 impegna 2 MiB di operandi, QD4 e QD8 superano il budget. Il controllo fast.tsv dimezza il tempo del controllo CPU mantenendo gli arrivi, il costo delle applicazioni e la finestra. Nessuna configurazione DMA supera sempre i criteri. A 16 KiB QD1 passa da 288 a zero, a 256 KiB da 288 a 258. Il controllo CPU reale di MD va misurato.
* **Servizio anticipato**. In [depth.py](depth.py) ogni maggiore profondità si confronta con il proprio QD1, per le sole prove con sentinella. A 4 KiB QD2 a ondate senza sovraccosto termina prima in 180/240 casi, ma in 144 dei 180 peggiora il p95 e in 117 dei 180 consegna meno lavoro applicativo entro la scadenza. I gruppi possono sovrapporsi.

Esempio XOR3, mediana su 24 coppie per riga. Carico 100%, coda equa, quota host 10% dell'intervallo invio→callback, pressione aggiuntiva nulla. Tutti i delta sono rispetto al controllo CPU.

| Taglia e ondata | Throughput | CPU risparmiata | Servizio anticipato | Δ p95 | Fine manutenzione | Operandi |
|---|---:|---:|---:|---:|---:|---:|
| 4 KiB QD1 | +0,35% | 40,06% | +8,95 punti | −111 µs | −0,34% | 16 KiB |
| 4 KiB QD2 | +9,87% | 40,06% | +4,23 punti | −59 µs | −8,99% | 32 KiB |
| 16 KiB QD1 | +29,91% | 71,11% | +12,20 punti | −697 µs | −23,02% | 64 KiB |
| 16 KiB QD2 | +39,74% | 71,11% | +8,71 punti | −529 µs | −28,44% | 128 KiB |

A 4 KiB QD2 con pressione +25% il guadagno mediano scende a +1,25%, minimo −0,49%. Nell'intera griglia a ondate a 4 KiB QD2 passa 350/576, con minimo −15,95%. Il passaggio a QD2 ha interesse come test discriminante.

## Check P in Linux MD

La [proposta di verifica differita](kernel/CHECK.md) descrive perché il controllo della parità può tenere occupato il core. Sul kernel X1D PREEMPT_NONE, il richiedente può attendere in `dma_sync_wait` sotto `local_lock` di MD. La sonda attende una completion e usa buffer distinti. MD usa anche la parità come ingresso e destinazione e deve poi verificare gli zeri. Le 1.024 operazioni XOR del check documentano il percorso fisico. La loro durata di polling è ignota. Una richiesta MD da 4 KiB non diventa una richiesta da 16 KiB aumentando la coda.

[check_p.py](check_p.py) studia a parte il prezzo della consegna al worker. 2.880 scenari differiti appaiati a tre riferimenti, con ipotesi e dimensioni in DESIGN.md. Il controllo `busy` occupa la CPU per l'intera durata della sonda DMA più scansione. `scalar` e `fast` usano la CPU della sonda e metà del suo costo, più la stessa scansione. Nessun tempo kernel nuovo misurato. L'extra si aggiunge al rilascio sul core. Il periodo fisso è 40 µs. A carico 100% e quota host 10%, il conteggio su 36 confronti per riga è il seguente.

| Extra per operazione | QD1 vs busy | QD2 vs busy | QD2 vs scalar | QD2 vs fast |
|---|---:|---:|---:|---:|
| 0 µs | 36 | 36 | 36 | 0 |
| 2 µs | 36 | 36 | 36 | 0 |
| 5 µs | 0 | 36 | 18 | 0 |
| 10 µs | 0 | 0 | 0 | 0 |
| 15 µs | 0 | 0 | 0 | 0 |

Il costo ammesso dipende dal controllo. Per scegliere misurare prima polling, costo CPU nativo e riconsegna. Una callback che riaccoda un lavoro può perdere il margine. Senza lavoro applicativo pronto non si recupera servizio per semplice delega.

## Piano iniziale delle prove ridotte

1. **H3 r5, [S1 direct](../mem02/samba/direct/README.md)**. Prima scelta. Due librerie costruite dalla stessa base, un solo listener privato in RAM, nessun cambio al servizio ordinario. Verificare separatamente il provider e i casi di annullamento. Quattro coppie S1 originale/diretto in ordine AB, BA, BA, AB per GET sintetico da 49 MiB con READ da 8 MiB. Ripetere le quattro coppie con offerta NFS di 8 MiB/s solo se il primo confronto è valido. Fissare prima margini da controllo S1 ripetuto e copertura CPU a pari byte. Registrare SHA, ritardi per READ e pause, memoria di picco e trattenuta, CPU sistema e worker, progressione NFS effettiva, fault, discovery e pulizia. Tenere separati i dati con sonde. Richiedere risparmio CPU ripetuto nei due ordini senza regressioni oltre i margini. Con deriva o copertura insufficiente sospendere il giudizio.
2. **X0D in RAM, [sonda v3](probe/README.md)**. 12 piloti e 36 finestre, stesso insieme di otto slot. Misurare se almeno due richieste sono realmente pendenti. Solo se la profondità cambia e il costo lo giustifica, ripetere le tre rotazioni XOR3 a 16 e 256 KiB con sentinella CPU identica (18 finestre). Separare l'eventuale prova CESA. Tenere QD1 se il vantaggio di QD2 scompare col p95 o col progresso applicativo. Nessuna estensione automatica a QD4/8.
3. **X1D, RAID5 su loop in RAM**. Confrontare il check stock e il [controllo CPU nativo](check-cpu/README.md) a parità di settori e lavoro sentinella. La [patch biofill](kernel/README.md) rimane un esperimento distinto per copie di lettura. Prima verificare che esistano copie eleggibili. L'opzione non modifica la parità. Nessuna decisione per il RAID1 in produzione.

## Riproduzione

Dalla directory qk01 con Python 3.11 o successivo, in una directory nuova. I comandi non accedono alla rete.

```bash
E=../../../wiki/docs/testing/evidence/qk01
D=$(mktemp -d)
python3 -B -m unittest test_mem03
python3 -B -m mem03.sweep "$E" "$D/waves.csv"
python3 -B -m mem03.reduce "$D/waves.csv" "$D/waves.tsv"
python3 -B -m mem03.reduce "$D/waves.csv" "$D/fast.tsv" --fast
python3 -B -m mem03.depth "$D/waves.csv" "$D/depth.tsv"
python3 -B -m mem03.check_p "$E" "$D/check-p.tsv"
python3 -B mem03/probe/plan.py --reduced > "$D/plan.json"
for f in waves.tsv fast.tsv depth.tsv check-p.tsv plan.json; do
    cmp "$D/$f" "$E/mem03-v1/$f" || exit 1
done
```

## Completamenti del check P

**Nessuna aggregazione proposta per r5.** Vedi il [confronto e la riproduzione](RESULTS.md), il [protocollo](NOTIFY.md), le [fonti 6282 e 6281](kernel/HISTORY.md), il [percorso Linux X1D](kernel/COMPLETIONS.md), gli [ordini multi-stripe](LIFETIME.md) e la [sonda v3-count facoltativa](probe/count/README.md). Il confronto aggiunge una domanda distinta dalla profondità, ossia quanti risultati può verificare il worker prima di cedere il core. I dati precedenti e le ipotesi S1 direct restano separati.

## Quali operazioni evita già Linux?

[Registro delle decisioni MD](avoidance.py) e [verifica su estratti del kernel](kernel/route/README.md). Prima di assegnare un costo alla copia, conservare ID, settore, lunghezza, geometria attuale e precedente, condizioni per intervallo, operazione, motivo e digest del sorgente. Il primo caso coperto è un READ ordinario RAID5 già arrivato a MD, su Linux 6.12.119. La segmentazione segue il chunk corrente. Quando il percorso diretto è escluso, i segmenti servono solo per la contabilità.

| Stato della singola operazione | Evidenza necessaria | Costo nel modello |
|---|---|---|
| `avoided` | Array sano, nessun reshape, confini compatibili, assenza di stripe in cache writeback, membro utilizzabile, nessun bad block e completamento diretto riuscito | Zero per biofill. Rimangono il trasferimento dal membro e la gestione del bio |
| `executed` | Testimone positivo di biofill nel segmento, per esempio in una fixture esplicita | `copy_cost` usa il modello MEM-03 solo per una singola copia eleggibile di 4 KiB |
| `unknown` | Decisione non ricostruibile, errore con possibile retry o assenza di testimonianza sul percorso indiretto | Costo nullo in JSON (`null`), escluso dalle stime |

`member_usable` incorpora la scelta del sostituto o membro, il suo stato e l'offset di recupero. `stripe_cached` riguarda la cache del journal RAID5. `read_ok` è il completamento sul membro. Un GET integro, un contatore di deviazioni fermo a zero o l'assenza di eventi NBD da soli non autorizzano a dedurre il percorso. La regola deriva da `raid5_make_request`, `chunk_aligned_read`, `raid5_read_one_chunk` e `raid5_align_endio`. Gli intervalli in byte descrivono la domanda logica. I risparmi fisici e il tempo dell'intera lettura restano da misurare.

Dalla directory qk01, [ingresso sintetico](read-example.json) e regressioni

```bash
python3 -B -m mem03.avoidance mem03/read-example.json
python3 -B -m unittest mem03.test_avoidance
```

[Varianti S1 a due fattori](socket/README.md) per qualificare indipendentemente la riduzione delle copie e il riuso dei socket per singola risposta. Nessuna modifica alle riserve, ai costi storici o alla politica di manutenzione.
