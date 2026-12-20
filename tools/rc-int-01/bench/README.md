# RC-INT-01 v2 · metodo G2 per TS-419P+

Proposta sperimentale per 1.91 da `71e1978`. A0 e B0 devono ancora concordare e firmare G2. La matrice descrive alternative. Non autorizza avvii, modifiche del NAS o distribuzione. Solo B0 avvia i carichi dopo recuperabilità, confronto delle immagini, omologazione ARM926 e QK-01 e assenso dell’operatore. Interrompere i job sul PC condiviso prima di ogni blocco.

## Riproduzione senza rete

Da questa directory in un clone con gli oggetti dei rami sperimentali. Gli originali [plan.py](plan.py) e [decision.json](decision.json) sono copie identiche di `8862a08:tools/ethernet-consolidation/bench`. [matrix.py](matrix.py) usa la loro matrice e conserva le colonne TSV, estendendole per candidato e sessione. Ogni esecuzione richiede una destinazione nuova.

```sh
python3 -B dry_run.py
python3 -B matrix.py freeze common "$D/common"
python3 -B matrix.py freeze R0 "$D/r0"
python3 -B matrix.py freeze ETH-H "$D/eth-h"
python3 -B matrix.py freeze R1 "$D/r1"
```

Revisione 2 del metodo. Congelare il prefisso comune e i tre manifest alternativi prima delle prove. Le prime 284 finestre coincidono byte per byte. I lotti comuni usano sempre il digest del solo `common/plan.json` in `source_sha256.plan`, senza `selected`. Il suffisso contiene l’immagine nell’ID di sessione. Richiede `selected` e digest del piano completo corrispondente. Non ripubblicare il prefisso nei lotti successivi. Archiviarne i digest con codice, [policy.json](policy.json), configurazione effettiva, firme A/B e identità del client. Confrontare `plan.json` per macchina e `plan.tsv` per revisione. Nel TSV il campo NFS vuoto indica assenza, 0 offerta libera, 8388608 B/s offerta limitata. Gli ID comuni identificano una sola misura. La sezione storica di `decision.json` descrive unicamente il vecchio confronto. Su r4+C2+C0 il [listener H120](https://github.com/LoreXaI/Revival-OS/blob/138d4fc/docs/evidence/v1.91-rc1/smb-closure-results.md) ha raggiunto 6,133 contro 2,133 MiB/s con NFS8. Rimane da verificare il pacchetto integrato con Ethernet OFF. Nessuna finestra storica sostituisce un controllo.

## Impegno minimo previsto

G0 disponibilità e G1 distinta precedono G2. A G2 le verifiche di metodo si svolgono offline, zero traffico. F0 precede ciascun cambio, con rientro e stato accertati, RAM, link e 4 MiB a digest in ciascun verso per il nuovo kernel. Durante G3 si misurano prima le A/A. Si congela il loro secondo manifest prima della prima variante.

| Blocco per operatore | Finestre | Durata fissa più 3 s di stabilizzazione a finestra | Tempo da aggiungere |
|---|---:|---:|---|
| A/A R0/S0, sei carichi driver | 72 | 42 min, 7 min per carico | preparazione e controlli |
| A/A R0/S0, sei carichi Samba | 72 | 63 min 36 s, 12 min 36 s per classe GET e 36 s per PUT | 12 PUT |
| F1 per avvio | 18 | 10 min 30 s, 1 min 45 s per carico | controlli di integrità |
| F2 per kernel inclusi due GET diagnostici | 50 | 42 min 30 s, 8 min 24 s per classe GET, 24 s per PUT e 6 s per diagnosi | 8 PUT e 2 diagnosi |
| F3 su scelta compatibile | 5 | 15 s | interruzione, software, 2 manutenzioni e pacchetto |

Le durate escludono installazioni, soccorso, avvii, preflight dei guardiani, hash, raccolta, pulizia, pause e attesa del turno MD. Il primo avvio R0 richiede almeno **2 h 38 min 36 s** più 20 PUT e 2 diagnosi. F1 completo occupa cinque permanenze per 52 min 30 s. Se resta R0 il piano con F3 conta 289 posizioni e almeno **3 h 20 min 51 s**. Se serve un altro kernel, 339 posizioni e almeno **4 h 03 min 21 s**. Questi tempi sono preventivi operativi senza stime delle transizioni.

1. R0/S0 A/A e F1, poi R0 S0/S1 F2, ripristinando S0 prima del cambio. F1 prosegue ETH-H → R1 → ETH-H → R0. Tre repliche per carico, carichi in ordine alternato. Se ETH-H regredisce o mancano condizioni di sicurezza, fermare il ramo. Una sequenza abbreviata richiede accordo esplicito, non consente l’adozione di R1.
2. F2 sul prescelto solo se diverso da R0. Per ciascuna classe ordine 01, 10, 10, 01. Riutilizzare il primo R0/S1 valido se equivalenti kernel, moduli, root, stack, firma e cifratura, provider e sonde, client e dipendenze, cache, stato MD, domanda, guardie e metodo. Se cambia il ritmo TX oltre A/A confrontare i delta con quelli del R0 già valido. Deriva, condizioni diverse o esito ambiguo richiedono decisione e nuovo ID prima di eventuale conferma.
3. F3 sul pacchetto selezionato. Le righe S1 restano pendenti se S1 escluso. G4 registra separatamente esiti driver, Samba e combinazione, verifica pulizia e rientro da nuova sessione. Nessuna promozione automatica.

## F1 e raccolta OFF

Versi dal NAS. Confermare MTU 1500, una coda RX e ring 128, coalescenza RX/TX 250/0 µs, budget 64/64/64, GE1 nello stato concordato, offload GSO/GRO invariati alle due estremità, temperatura, RAM, RAID1 7042 integro idle, ext4 e servizi. Firmware corrente, r4 storica e candidata sono profili distinti. Identità e parametri inattesi fermano la preparazione.

- Nel percorso storico K5 RX usare 32 s a 2 MiB/s per 64 MiB RX, poi TX con ACK. In bidirezionale 1+1 MiB/s e 32 MiB per verso. Per quiete e ripresa otto coppie di 64 KiB ogni 4 s a partire da +0, conservando fino a +32 s anche la quiete terminale. Trasferimenti sostenuti attivi per almeno 30 s. Controllare i byte offerti e ricevuti per intervallo, tempo e scadenza, con orari monotoni e senza recuperare ritardi mediante raffiche. Scadenza supervisore 120 s.
- Due flussi RX TCP distinti col [ricevitore di B0](../f1/README.md) di `e5ec8e0`, su peer e indirizzo specifici e tmpfs privato di prova. 128 MiB a 4 MiB/s oppure 32.768 invii da 64 B a 1.024/s con TCP_NODELAY. Attendere READY dopo la riserva verificata, raccogliere gli estremi prima e dopo trasferimento ed EOF, richiedere COMPLETE e lunghezza esatta. Verificare SHA-256 **dopo** gli estremi anche nel percorso SSH, spostando l’hash che il runner storico includeva nel tempo RX. In caso di stop conservare prefissi ed esito, chiudere il figlio proprio, eliminare solo file e listener del lotto. Mancanza di RAM o di endpoint ammesso lascia la prova pendente.
- In `compare-mac.py:make_endpoint` usare `c0_enabled=False`, richiedere nel filtro ethtool i nomi di `offline.MIB_NAMES` e tutti i nomi con prefisso `c0_`. Passare le righe filtrate a `offline.parse_off` al posto della lettura limitata a `good_frames_sent`. Un contatore C0 anche a zero invalida OFF. Conservare errori e drop sysfs. `offline.endpoint` lega la fase, il marker e gli IRQ effettivi per nome e vettore rilevati al preflight. In `offline.counters` CPU occupata da tick user, nice, system, irq e softirq a 100 Hz, iowait escluso. Riportare CPU su frame RX buoni, su MiB utile RX e separatamente TX. In misto il numeratore include entrambi. Riportare ogni IRQ per MiB per verso con gli stessi denominatori, lasciando null il rapporto a denominatore zero.
- I sei intervalli MAC aggregano traffico e risposte. Verificare la distribuzione osservata contro domanda e contatori lato client. Per piccoli e grandi richiedere prevalenza rispettivamente delle prime due classi insieme e della classe da 1.024 B, altrimenti taglia inconcludente. Vietato dedurre taglia da write, attribuzione per flusso dall’istogramma o tempi NAPI dagli IRQ. Poll, refill e descrittori rimangono null con motivo. Non eseguire il validatore K5 C0 su OFF.

## F2 e F3

Prima di ogni blocco verificare SHA di binario, sei pacchetti e librerie effettivamente caricate, profilo 3.1.1 firmato e cifrato AES-128-CCM, READ negoziato massimo 8 MiB e nessun cambio dei timeout ordinari. Per S1 il limite interno è 120 KiB. Due GET da 49 MiB in diagnosi separata, uno per stack, verificano READ pieni e residuo dai messaggi osservati. Registrare provider dei dati e dei controlli, byte accelerati e fallback direttamente dal percorso e verifica sul filo. La sola lunghezza negoziata o gli IRQ CESA sono insufficienti. In OFF tenere il provider ignoto per finestra con rinvio alla prova diagnostica.

Usare fixture sintetiche distinte di 768 MiB per GET a 60 s, PUT di regressione da 16 MiB con digest completo. Preparazione identica per classe, cache iniziale attestata dalla residenza delle sole fixture, controlli freddi e caldi separati. Dashboard ogni 3 s, percentile a rango più vicino, numerosità, massimo, serie e errori. Due client ordinari in processi con socket, file e destinazioni esclusivi, stesso taglio monotono, avvio entro 100 ms. Entrambi devono avanzare. Il doppio con NFS8 segue doppio e NFS8 sani, altrimenti resta pendente. Memoria disponibile, pressione, RSS, PSS se disponibile, fault e CPU per worker a identità stabile con durata propria e costo della sonda dichiarato. Eventuali sonde aggiuntive in blocco diagnostico separato.

Riutilizzare `docs/evidence/v1.91-rc1/tools/monitor_smb.py` a 100 ms. Per ogni client conservare istanti assoluti dal clock monotono a fianco delle osservazioni. A processo terminato `offline.prefix` controlla prefisso utile e coda separata contro la fixture locale. Il solo SHA del file intero non verifica un prefisso. Il primo incremento, gli intervalli interni e la coda alla deadline restano distinti dal primo READ e dall’intervallo fra READ, disponibili solo con prova dedicata. Per TCP passare a `offline.tcp` identità private stabili e alias per client. Per un socket sostituito o mancante la variazione resta ignota anche se il secondo socket ha dati.

In F3 seguire [la procedura P4](https://github.com/LoreXaI/Revival-OS/blob/138d4fc/tools/smb-datapath/closure/P4.md) su fixture isolate. Confermare READ pendente, chiudere il solo processo di prova interessato, dimostrare progresso e digest del superstite, rilascio del figlio, descrittori e memoria, riconnessione e GET integro. Provare il profilo software supportato in isolamento. Check RAID1 solo durante turno autorizzato comparabile, con connessione già aperta e nuova, SMB e NFS, dashboard, digest e progresso MD. Mai intervenire sul turno. Senza occasione registrare pendente. Verificare infine il pacchetto effettivo senza override del listener, altrimenti limitare il verdetto al prototipo.

## Regola decisionale proposta

`policy.json` riporta risoluzioni minime e massime dispersioni ammissibili prima delle varianti. Le soglie operative nuove richiedono accordo G2. Per ogni carico passare a `python3 -B matrix.py calibrate CARICO AA.json` l’elenco delle 12 righe in ordine con gli ID di piano, `stack_order`, `eligible=true`, `metrics` e `resolution` nelle stesse unità intere di `matrix.metrics`. Risoluzione da campionamento e tick riportata al denominatore effettivo con arrotondamento per eccesso. Si applica il massimo tra risoluzione, minimo preregistrato e massima distanza interna alle sei coppie. I limiti relativi in ppm usano la mediana inferiore. Dato mancante, dispersione superiore al limite, domanda diversa, residenza oltre 5 punti, frame F1 diversi oltre 5% rispetto al controllo o quote per classe oltre 5 punti sospendono il confronto interessato. Conservare digest delle A/A e dei margini senza rettifiche successive.

Per F1 confrontare per replica sia andata sia ritorno fra controlli R0, ETH-H e R1. Richiedere direzione concorde in entrambi gli ordini e riduzione mediana oltre soglia di CPU/frame RX su upload a domanda uguale. Per l’allocatore conta R1 meno ETH-H. Evitare regressioni oltre soglia su altre classi, memoria, servizi e code. Se la deriva dei controlli supera la soglia, verdetto inconcludente. Per F2 usare mediana dei delta S1 meno S0 nei due ordini, superamento stretto del margine SMB e nessuna perdita ripetuta oltre margine su NFS, pause, memoria o servizio. Riportare anche somma, contributi per client e upload separati. Misurare cadenza TX su frame MAC inviati per secondo del rispettivo intervallo Ethernet. Conflitto tra servizi, scarti e arresti rimangono visibili.

Il guardiano `389ded37` impone due risposte IRQ valide a intervallo positivo e una di salute prima del carico. Periodo, silenzio massimo e avvio in secondi sono 1/3/8 e 4/9/10. Oltre 5.500 IRQ/s, variazione di unhandled o del suo timestamp fermano il carico. Interruzione del canale, EOF, risposta malformata, vettore mancante o tempo regressivo sono arresti di telemetria. `offline.guard_causes` conserva le cause simultanee. Mantenere anche tutte le guardie preesistenti di salute. Stop immediato per integrità, DMA, errori, overrun, perdita di link, OOM, storage, termica, servizi o perdita di sorveglianza. Nessun riavvio automatico.

## Scambio

[exchange.py](exchange.py) impacchetta soltanto ingressi già ridotti e anonimizzati da B0 a lotto chiuso. L’esempio sintetico eseguibile è `test_bench.closed`. Eseguire `python3 -B exchange.py CLOSED.json DEST` su una destinazione nuova. Conservare sorgenti e digest dei grezzi privati fuori da Git. Verificare manualmente gli oggetti annidati prima della condivisione. Manifest SIM-06, finestre e socket hanno hash distinti, clock monotono client, uptime NAS e clock worker espliciti, null motivati e stop conservati. Le posizioni non partite restano nel manifest. Il record QK-01 stampato è un singolo indice di esclusione senza previsione appaiata. Usarlo solo dopo review del custode e verifica delle fonti. Nessun fit, selezione sulla riserva o nuova copia delle 102 finestre storiche. K5 e K6 restano congelati.

### Ammissibilità e contrasti della seconda revisione

Un successo A/A, F1 o F2 esige entrambi gli estremi OFF, tutti i contatori, nessuna perdita e clock congruenti. L’esportatore ricalcola CPU, IRQ, errori, overrun e denominatori da tali estremi. I valori già dichiarati devono coincidere. Richiede almeno una risposta dashboard per ogni periodo intero di 3 s, minimo una, senza distanze fra osservazioni superiori a due periodi. Errori o lacune si registrano come interruzioni con motivo esplicito, conservando gli estremi disponibili. Una calibrazione priva di coppie complete, valori validi o risoluzioni resta sospesa. Per proof e F3 l’export è solo un **indice**. Serve il digest separato `phase_receipt_sha256` della prova specifica, verificata a parte da B0 e A0. Il campo `success` indica la chiusura del tentativo. Non attesta qualifica del provider, resilienza, check o pacchetto.

`python3 -B pairs.py R1 AA_LIMITS.json DIR1 DIR2 DIR3 DIR4 DIR5` confronta per un carico F1 i cinque lotti in ordine di avvio, con differenze per replica, deriva e istogrammi. Per F2 passare una sola directory per kernel e classe. Le direzioni sono ETH-H meno R0, R1 meno ETH-H o S1 meno S0 anche in ordine inverso. L’output registra differenze oltre margine e deriva. Leggerlo solo dopo verifica degli ingressi, controlli di residenza, pressione e condizioni. Un istogramma incompatibile o una deriva eccessiva invalida il confronto. Non usare il rapporto per deliberare in automatico. Gli arresti restano nel registro SIM-06 e fanno fallire l’analisi per coppie complete.

## Acquisizione OFF con il runner RX

L’adattatore [f1_off.py](f1_off.py) si usa **dentro** il supervisore di B0. Non apre alcuna destinazione in autonomia. Conservare da K5 `rx.py` il lock esclusivo, i controlli dell’identità e dello scope, l’istanza del modulo `rx` con `base.poll`, `guard`, `d.CANCEL`, `lab.save` e `digest`. Conservare dal modulo `compare-mac.py` il canale IRQ e la raccolta dashboard. B0 mantiene attivo il canale salute separato. Non lanciare direttamente `run_rx` storico, che seleziona il kernel C2+C0 e usa la vecchia geometria. Ripetere il preflight su kernel, configurazione, interfacce e connessioni, salute, termica e servizi, prima delle guardie. Controllare il primo campione e la disponibilità di entrambi gli osservatori. I percorsi di ritorno e il contratto cron della root richiedono verifica indipendente.

```python
# scope privato verificato, S0, G2, lock e due osservatori attivi a cura di B0
point = f1_off.acquire(rx, kernel_notes_sha256, vectors, sampler, folder, baseline)
observed = f1_off.run_tcp(rx, spec, folder, api, process, connect, payload, point, remote_sha)
```

- `vectors` viene dall’inventario attuale di eth, storage e cesa. `sampler()` usa lo script protetto `endpoints.sh` che esige MD idle e raccoglie la CPU. Le somme IRQ per famiglia del vecchio script restano nella ricevuta privata. L’acquisizione adiacente seleziona esplicitamente i tre vettori, i relativi nomi, i contatori di errore e i MIB OFF. Conservare separatamente invio e ricezione delle due richieste. Ogni durata NAS deve rientrare fra le distanze minima e massima fra le due letture sul PC, entro 10 ms di quantizzazione più 1.000 ppm complessivi di disciplina dei due clock. La somma dei primi otto campi CPU a 100 Hz deve coprire lo stesso intervallo entro la larghezza dei due campioni e un tick per campo. Un errore significa copertura incerta. Evitare confronti fra valori assoluti su clock diversi.
- `spec` è la riga A/A o F1 estratta dal prefisso congelato. `folder` è una directory nuova privata per tentativo. `process` è il figlio del supervisore che esegue il ricevitore dedicato con stdout in pipe binaria senza buffering. `connect()` restituisce entro scadenza il socket connesso solo al ricevitore previsto. `payload` è la fixture sintetica locale predisposta prima delle misure. `remote_sha()` restituisce dopo i due estremi il solo hash del file ricevuto nello scope con identità verificata. La serie `offered` conserva tempo dal primo invio e byte cumulativi ogni quarto di secondo di carico previsto. Controllare ritardi e distribuzione dei frame prima di ammettere i dati.
- Alla chiusura del contesto, anche su eccezione, B0 arresta e attende il figlio proprio, verifica i ricevitori, registra la causa con `offline.guard_causes`, conserva il prefisso e verifica la pulizia. In caso di successo `observed` precede la verifica degli esiti di entrambi i guardiani e della qualità del carico. Il file `f1.private.json` è un ingresso privato. Per SIM-06 includere gli estremi restituiti, la memoria minima realmente osservata e le verifiche di cache, domanda e integrità del blocco. Eventuali lacune richiedono esito incompleto. L’adattatore comune di acquisizione è disponibile anche per le prove SSH. Il generatore TCP riguarda esclusivamente i due carichi dedicati.

Verifica isolata su host Linux, con compilatore C, tmpfs disponibile per 128 MiB e ricevitore di `e5ec8e0`. Ogni comando usa solo l’interfaccia di loopback del PC per circa 32 s. Il sink, i dati, la lunghezza, il pacing, le due letture e il digest sono esercitati. Valori delle letture e dashboard sono sintetici. Nessuna conclusione temporale sul TS-419P+.

```sh
python3 -B smoke_f1.py rx-tcp-small
python3 -B smoke_f1.py rx-tcp-large
```

### Scarti MAC e ripetizione dopo arresto

Il delta misto `rx_discard` è un’osservazione separata in `eth_delta` e nel riepilogo. Da solo non identifica una perdita del flusso di prova. Il limite operativo `max_error_drop_overrun_delta` resta zero per `rx_errors`, `tx_errors`, `rx_dropped`, `tx_dropped` e `rx_overrun`. Un contatore assente o regressivo invalida la copertura. Restano invariati i controlli di integrità, domanda e prevalenza delle taglie. Un invio applicativo da 64 B può comparire nella classe 128–255 B sul filo. Se non prevalgono le due classi minori, il contrasto di taglia resta inconcludente.

Conservare il primo tentativo interrotto e le posizioni non raggiunte. Una ripetizione esplicitamente autorizzata usa un nuovo `batch_id` e `acquisition_id` uguale al nuovo lotto, con `source_sha256.previous_manifest` riferito al lotto chiuso. L’ID di piano rimane invariato. Usare l’identità di acquisizione insieme a sessione, run e finestra nelle unioni, inclusi i socket. Ripartire dalla prima posizione dell’intero blocco. Mai accorpare le righe parziali con la ripetizione.
