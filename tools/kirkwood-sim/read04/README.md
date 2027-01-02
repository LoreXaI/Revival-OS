# RAID1-READ-04 · Quando serve un secondo HDD?

H3 6.12.119, MD128, GROW512, gennaio 2027. Analisi di archivio e controprove offline. [Decisione e scheda unica](../../../wiki/docs/testing/raid1-read-04.md) · [Piano](PLAN.md) · [Primo MiB e dataset](FIRST.md) · [Percorso e recupero](PATH.md) · [ATA](ATA.md) · [Mirror in altri sistemi](PRECEDENTS.md).

[READ-04B · precedenti e replay](REVIEW04B.md) · [Due lettori](STREAMS04B.md) · [Riduzione ARM](small04b/README.md) · [Guasti ARM926](virt04b/README.md)

## Riprodurre

Dalla radice del simulatore, con Python standard e i commit indicati in path.py disponibili nel clone completo. Usare una directory nuova esterna al checkout per OUT.

```sh
E=../../wiki/docs/testing/evidence/raid1-read-04/v1
(cd "$E" && sha256sum -c SHA256SUMS.txt)
python3 -B -m read04.front | cmp - "$E/front.json"
python3 -B -m read04.path "$E/path.json"
python3 -B -m read04.dataset03 "$OUT"
python3 -B -m unittest read04.test_front read04.test_path read04.test_first read04.test_dataset03
```

Per l'estrazione dai grezzi privati di 03, CAND punta alla directory wiki/docs/testing/evidence della candidata e LAB al deposito privato. La verifica del primo comando usa solo i file pubblici della candidata.

```sh
python3 -B -m read04.first "$CAND" --verify "$E/first.json"
python3 -B -m read04.first "$CAND" --lab "$LAB" | cmp - "$E/first.json"
python3 -B -m read04.measured "$CAND" "$LAB" | cmp - "$E/traces.json"
```

## Due modi di usare le misure

1. `read04.measured.load()` rilegge le 14 sequenze nell'ordine dei quattro lotti. Ogni riga lega impronta del lettore, 264 durate in ns, contatori di dose originali (CPU lettore e globale, membri, IRQ, softirq, TCP, marcatori disponibili). La durata globale di CPU fra frame include lavoro esterno al lettore. Non ricavarne una percentuale sulla durata interna. `budgets` usa le differenze del clock ai confini logici 24, 28, …, 260 MiB. Il primo confine valutato lascia 4 MiB interi dopo la salita. Nessuna interpolazione. Le 60 posizioni nella stessa lettura non sono repliche indipendenti.
2. Nelle sole due righe GROW512, `Clock` interpola linearmente entro ciascun MiB e assegna a rd0 una durata equivalente alla differenza degli estremi logici del lavoro. Sostituisce anche l'overhead di comando, con accesso iniziale incluso. L'ultimo comando che serve il lettore esaurisce il tempo fino al bordo misurato. Per la sola coda extra si prolunga l'ultimo passo. Si riproducono per costruzione primo e totale sul singolo. Il p99 può cambiare per quantizzazione a BIO intere. La cronologia originale resta sempre disponibile. rd1 indipendente a 100 MiB/s con costo di comando 50 µs, accesso iniziale nullo e salti da 10 ms. Esercizio di sensibilità favorevole al secondo disco. Nessuna identificazione di velocità del piatto o di tempi CPU sovrapponibili. Le altre dodici righe restano comparatori distinti.

## Cosa calcola front.py

- La riproduzione storica riusa il motore a barriera e controlla esattamente 36 vettori contro l'estrazione C pubblicata. `Pair` riproduce la sola scelta su due membri rotazionali sani. Nessuna emulazione di flag o recupero in questo motore. Vedi path.py per le controprove separate.
- La nuova geometria usa offset iniziale 1 GiB, richiesta 128 KiB, grana di contabilità 64 KiB, regioni da 4096 KiB, 100 MiB/s ciascuno, 50 µs per comando, accesso iniziale e riposizionamento di 10 ms ciascuno, variati nei casi nominati. LBA contiguo sintetico, fase o discontinuità di 3 MiB ogni 8 MiB dalla prima finestra larga. Assunzioni di default nella firma di service. I confronti iniziano con rd0 fino a 16,375 MiB. next attiva la soglia conservando la storia del prefisso, rr usa la regione del primo settore. In split si dividono solo le BIO larghe, con completamento del padre dopo entrambe le metà. perfect_seek è descritto in ATA.md.
- Il lettore matura credito al marcatore. La prima coda da 16 pagine è rappresentata alla sua posizione logica, il batch della read potrebbe anticiparne l'osservazione. Lo scorrimento slide anticipa il marcatore di 512 KiB per MiB dopo la prima concessione fino al credito aggiuntivo. edge lo anticipa solo per il tratto iniziale della nuova regione. Ordine per soglia poi offset. Sul singolo edge può distruggere la contiguità, quindi confrontare anche slide della stessa ampiezza. Ogni membro serve in ordine di emissione. Nessuna riordinazione NCQ o previsione di cache interna. Il drenaggio include tutta la coda emessa, il lettore termina al primo prefisso sufficiente. Nessuna conoscenza anticipata dello stop. Il massimo di byte concessi oltre il consumo include il tratto condiviso. Non misura memoria fisica o reclaim.
- shared salta una finestra residente ogni otto e concede ottimisticamente la prosecuzione dei marcatori. pressure ritira a 96 MiB solo il credito ulteriore e l'assegnazione sperimentale, conserva i lavori già emessi e forza poi rd0. zone riduce entrambe le velocità del 20% dalla prima richiesta a partire da 128 MiB. stagger ritarda di 200 ms il primo accesso a rd1. busy aggiunge sette richieste indipendenti su rd1 da 128 KiB ogni 300 ms, salto incluso, in ordine di arrivo. occupied usa anche rd1 lento.
- cap aggiunge il tempo di consumo dopo che ogni 64 KiB sono pronti. È un consumatore sincrono artificiale. N256_cap, one_link_cap e two_link_cap rappresentano ipotesi da 90, 110 e 220 MiB/s. Nessun replay di RPC, socket o NIC e nessuna aggregazione di due porte per una singola connessione. Confrontare lo stesso cap e la stessa politica di emissione. Le pause sono intervalli fra MiB dopo il primo, p99 per rango superiore. Il prefisso attende solo ciò che manca alla consegna. L'intersezione dei pendenti include coda e posizionamento. L'intersezione dei trasferimenti esclude i byte inutili e i salti. Le durate di posizionamento nascoste includono il primo accesso e sono confrontate col solo trasferimento utile del pari.
- Budget e settori si conservano fra uno e due membri a pari calendario. Un comando simulato non equivale necessariamente a una richiesta nel driver o a un IRQ. Nessuna deduzione su CPU o IRQ futuri. Stop, servizio concorrente, pressione e fasi forniscono controesempi alla promozione generale.

## Come verificare la ripartizione asimmetrica?

[Ipotesi e criteri iniziali](RESIDUAL.md). Nel replay v2 ogni settore viene servito da un solo membro. Dopo il prefisso di 131 richieste da 128 KiB si contano comandi da 512 KiB, inclusa la coda inutilizzata. Tutte le velocità sono in MiB/s. Le chiavi delle serie indicano prima il credito aggiuntivo in KiB.

- `cases` confronta il singolo, 8/16, quota proporzionale arrotondata, scelta del membro libero e inseguimento del tempo di consumo. Ciclo di 16 comandi allineato alla prima richiesta larga. La quota proporzionale usa le velocità a priori. `idle` campiona solo due bit a ogni gruppo di dimensione pari al credito aggiuntivo. Se lo stato è identico mantiene il membro. `guard` evita nuove assegnazioni al secondo dopo la prima domanda concorrente osservata. `feedback` conserva la ripartizione di ogni ciclo già aperto, varia di un solo comando la quota futura in base al tempo impiegato a consumare le due parti del ciclo completato. Il marcatore include anche l'attesa del lettore.
- `sweep` elenca banda e p99 del MiB dopo il primo in ms per ciascuna quota da 0 a 16. `phases` ruota a posteriori il caso 3/16 su 100/40 a +4 MiB per tutte le 16 fasi, chiavi consumo-salto in ms. Nessuna selezione del massimo per la produzione.
- `caps` mantiene la fase LBA assoluta v1, distinta da 8/16. Zero indica consumatore senza limite. `heads` sposta solo i primi n comandi della regione seguente, confrontati allo stesso ordine sul singolo e al singolo contiguo di caps. `floor512` aggiunge un passo di anticipo ordinario prima dello spostamento. `unused_by_phase_KiB` include 128 stop a passi di 64 KiB per configurazione senza floor.
- `two_files` ipotizza la separazione ideale di due letture sincrone da 264 MiB su dischi distinti. Chiavi velocità rd1, consumo per lettore, credito per lettore. Termine dopo il più lento. Nessuna contesa di CPU o bus. `eth06` conserva la finestra TCP in RAM separatamente.
- `object_arm.py` accetta solo un albero Kbuild privato fidato con `src` e `obj`, compilatore originale e checkout di GROW512. Genera le patch `lazy`, `direct` e `both`, disassemblati e confronto del solo oggetto. `limits.c` verifica sul PC la funzione estratta con backing stabile, senza simulare la concorrenza del kernel. Nessun link di firmware.

Da tools/kirkwood-sim, clone completo con le revisioni di startup e simplify, OUT nuova directory privata esterna al checkout.

```sh
E=../../wiki/docs/testing/evidence/raid1-read-04/v2
python3 -B -m read04.share | cmp - "$E/share.json"
python3 -B -m read04.startup --verify "$E/startup.json"
python3 -B -m read04.simplify > "$OUT/cost.json"
python3 -B -m unittest read04.test_share read04.test_startup
# Archivio e oggetti privati richiesti solo per queste due righe
python3 -B -m read04.startup --lab "$LAB" | cmp - "$E/startup.json"
python3 -B read04/object_arm.py "$LAB/grow512-191/build/target2" "$OUT/arm" | cmp - "$E/arm.json"
```

## N256, domanda e cambio di membro

Da `tools/kirkwood-sim`, clone completo con oggetti della candidata 6b9db256 e 57ddd1e9 disponibili. Il replay pubblico usa solo estratti e Git locale. Il confronto con le acquisizioni successive di B è separato, senza modifica dei parametri. Nella verifica privata LAB indica il deposito locale out/lab-results e OUT una directory privata nuova esterna al repository già creata.

```sh
E=../../wiki/docs/testing/evidence/raid1-read-04/nfs-v1
python3 -B -m read04.rpc "$E" | cmp - "$E/analysis.json"
python3 -B -m unittest read04.test_rpc
# Solo con gli originali privati
python3 -B -m read04.rpc "$OUT/inputs" --extract "$LAB" | cmp - "$E/analysis.json"
for f in physical guest series; do cmp "$OUT/inputs/$f.json" "$E/$f.json"; done
```

Per ripetere i soli guest, ROOT è la radice locale Revival con trial02, runner e toolchain attestati. Python è quello dell'ambiente smb-191-server. Usare un OUT diverso dal deposito originale. Ogni avvio usa due membri sintetici e rete locale al guest. Nessuna modifica alle impostazioni dell'host.

```sh
for k in cross depth long volume; do
    nice -n 19 "$ROOT/out/smb-191-server/env/bin/python" -B read04/rpc/guest.py "$ROOT" "$OUT/$k" "$k" || exit 1
done
python3 -B -c 'from read04.rpc.capture import guest,Path; import sys,json; print(json.dumps(guest(Path(sys.argv[1])),indent=2))' "$OUT"
```

Le impronte delle console, i tempi e il lavoro di cache dipendono dall'esecuzione. La riproduzione funzionale richiede contenuti identici, ripristino, stessa geometria su entrambe le sorgenti a fine file e ritorno al controllo. `cross` alterna letture con e senza consiglio SEQUENTIAL, a zero e a 1 GiB. Nel secondo caso resta 1 MiB dopo la dose. `depth` cambia solo il BDI NFS del guest a file aperto nuovamente per ogni dose. `volume` isola il carico pendente senza coda oltre EOF. `long` usa 264 MiB in nove gruppi verificati separatamente. La somma dei tempi delle letture esclude quei confronti intermedi, quindi non è una stima continua della profondità. Nessuna delle durate QEMU stima il Feroceon.

In `physical.json` i vettori server sono differenze delle righe block stat e CPU, uptime in centesimi di secondo. `client.pages` sono pagine NFS da 4 KiB, `readpages` gli ingressi VFS, `req_u` la somma del numero di RPC in volo campionato agli invii di qualunque classe. `series.json` conserva la consegna cumulativa del riscontro indipendente NFS-READ-01. In `analysis.json` i bordi sono in MiB da 1, con finestre fino a quattro consegne per lato. `replace_max` e `replace_all_long` sostituiscono rispettivamente il massimo e gli intervalli da almeno 350 ms con la mediana dell'intera dose. Nessun intervallo viene sottratto dalla banda reale. `guest` segue lo stesso ordine delle righe di `guest.json`. Le profondità stimano medie di finestra. Per le righe con payload variabile il prodotto di medie ignora la covarianza dimensione/durata. La pressione dei due lettori corti è compresa nei contatori tandem.

`schedules` riusa Pair e realizza quattro ordini sintetici su due copie leggibili. La prima posizione sequenziale, la discontinuità di 3 MiB e il predecessore ancora in volo al salto sono ipotesi. La quantità in ciascun intervallo rispetta settori e conteggi scegliendo BIO da 64, 128 e 512 KiB e consentendo le fusioni su coppie da 128. Nessuna simulazione del plug, delle latenze di quel dispositivo o della corrispondenza fra LBA e file reali. Il limite sul numero di BIO oltre 128 assume massimo 512 e assenza di split ulteriori.

## Il selettore nativo può replicare la politica per completamenti?

Usare gli stessi percorsi del replay N256 e i [dettagli della fixture](mdcheck/README.md). TREE è la directory privata grow512-191/build/target2. Le prime due righe usano solo il repository. Il confronto con Linux richiede i sorgenti locali verificati. L'ultima riga richiede anche il comando Kbuild di quella build e compila oggetti isolati senza generare un modulo.

```sh
E=../../wiki/docs/testing/evidence/raid1-read-04/selector-v1
python3 -B -m read04.native_matrix | cmp - "$E/matrix.json"
python3 -B -m unittest read04.test_native_matrix
MD="$TREE/src/drivers/md"
python3 -B -m read04.mdcheck.replay "$MD" | cmp - "$E/check.json"
python3 -B -m read04.check_decisions "$MD" "$E/matrix.json" | cmp - "$E/decisions.json"
python3 -B -m read04.arm_objects "$TREE" "$OUT/objects" | cmp - "$E/arm.json"
```

- La chiave dello scenario termina con l'anticipo supplementare in KiB. Stesso calendario di v2, condizioni predefinite in front.py. Pressione simulata da 96 MiB consumati. Il secondo lettore genera sette richieste da 128 KiB sul secondo membro, esterne al selettore. L'esperimento conserva l'effetto sul carico e sulla posizione del disco. Due file aperti intercalati sul medesimo md0 potrebbero cambiare anche la storia di sequenzialità.
- `native`, `next`, `keep`, `rr` usano la soglia storica di 4 MiB dove applicabile. RR-LBA usa la parità della regione assoluta come riferimento di distribuzione ideale. Si impone il prefisso comune fino al primo invio da 512 KiB. Le versioni `_g` allineano la soglia al supplemento, minimo 512 KiB anche a credito zero. `edge` controlla il bordo assoluto, `relative` il bordo da seq_start. `_open` permette la decisione dall'apertura. `wide_open` la limita alle BIO da 512 KiB. Le rotazioni cambiano la fase assoluta a passi di 128 KiB. Nessuna modellazione di standby o bilancio CPU.
- `failfast` e `extra_failfast` in matrix sono visite con bit grezzo nella ricostruzione Python senza correzione. Il replay C separato verifica i bit protetti. `decisions` alimenta il C con le distanze logiche e le occupazioni di v2. Per il tratto contiguo si può traslare l'LBA perché conta la distanza dall'inizio della sequenza. Sono confrontate tutte le scelte larghe con l'impronta di Idle e le metriche complete. Il prefisso resta su rd0. Il modello non alloca uno stato di flusso nel kernel.
- Sotto pressione v2 fissa rd0 dopo il taglio. `withdraw` isola la differenza con il vero ritorno al selettore nativo. Chiavi supplemento-velocità_rd1-disarmo. Il calendario riduce il credito nello stesso punto, lasciando la rivalutazione disponibile (0) o azzerandola (1). Il membro in corso non viene forzato. Il confronto riguarda la domanda ridotta, senza modellare il costo del reclaim.
