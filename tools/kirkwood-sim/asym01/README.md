# ASYM-01 · Dove si può togliere lavoro?

Riferimento H3/96 della candidata 1.91, Linux 6.12.119. Laboratorio offline. [Criteri preventivi](PLAN.md), [secondo flusso](flows/README.md), [R1 e SDMA](rx/README.md), [cache](dma/README.md), [Page Pool](pool.md), [TSO](txdma/README.md) e [MAP2](map2/README.md). Nessuna attivazione. Da questa cartella eseguire dopo l'integrazione degli allegati:

```sh
./check.sh
./check.sh "$H3_DRIVER"
```

La seconda forma, facoltativa, usa il percorso assoluto del driver ricostruito. Per ogni oggetto, con sorgenti, oggetti Kbuild e toolchain originali della candidata indicati in MAP2, usare una destinazione nuova per variante. Confrontare stdout con arm.txt. Nessuna modifica all'albero kernel originale. Conservare disasm.txt esternamente. Le patch sono alternative da applicare individualmente sulla stessa impronta. Ripristino mediante inversione esatta. Nessuna immagine avviabile.

```sh
for v in rxsync copybreak map2; do
  python3 -B "$v/build.py" "$H3_DRIVER" "$LINUX_SRC" "$LINUX_OBJ" "$OUT/$v" > "$OUT/$v.txt" || exit 1
  cmp "$OUT/$v.txt" "$v/arm.txt" || exit 1
done
```

## Due controlli per i pacchetti brevi

RX-SYNC esegue sync CPU sulla lunghezza descrittore arrotondata a 32 B, prefisso di 2 e FCS inclusi, poi unmap originale da 1.536 con SKIP_CPU_SYNC. Solo singolo descrittore valido, allineato e lungo 20–1.024 B. La soglia discrimina il primo intervallo L2, salvo frontiere di pagina. Altrimenti H3. Oggetto ARM +180 B, a 0x2d88 e 0x2dac chiamate di sync CPU e unmap. Verificare che ogni scrittura DMA rientri nelle linee sincronizzate, inclusi arrotondamenti SDMA, e che la coda dello SKB possa tornare alla CPU senza incoerenze. SKIP non trasferisce da solo la parte omessa. Il caso con dispositivo che scrive oltre la regione prevista è un veto. Non combinare con burst maggiorati. L'esempio mvpp2 non dimostra questi contratti per il MAC Kirkwood.

CB128 mantiene invece il mapping per byte_cnt 20–128 B con gli stessi controlli. Copia in uno SKB indipendente dopo sync CPU. Su fallimento o pfmemalloc torna a H3. Il riarmo conserva la sync completa per device, il credito di refill, l'ordine degli slot e le barriere. La copia non diventa mai buffer DMA. La lunghezza originale resta al descrittore. Dopo arresto DMA il teardown deve smappare una volta anche gli slot parcheggiati. ARM +460 B, a 0x3820, 0x3838 e 0x3860 sync CPU, copia e sync device. Il costo del nuovo SKB e la pressione sulle riserve possono annullare il vantaggio. Verificare anche MTU, RX mista, link down, errori, riapertura, OOM e budget nullo. I test finiti modellano il contratto. Nessuna esecuzione del MAC reale.

## Come leggere study.py

Controllo differenziale su 30 casi di G13, poi confronti in ordine diretto e inverso. Tempi interi in ns. Il modello non esegue TCP Linux. MSS 1448, 90 B extra sul filo, 1 Gbit/s. Credito fisso in segmenti. Il primo gruppo del produttore è pronto. group in KiB e mib in decimi di MiB/s. La velocità esclude il primo riempimento e termina all'ultimo servizio del ricevitore. ack_drain_ns separato. Intervalli p50, p95, p99 e massimo al rango superiore. peak_period conta partenze in 191.971 ns, peak_train_B richiede continuità perfetta, peak_used riguarda il ring del destinatario. Con credito 32 e refill 16 il ring 64 non può esaurirsi. Al primo scarto il modello si ferma.

Primo ACK immediato poi distanza minima coal fra i turni di elaborazione sul NAS, con accorpamento degli arrivi intermedi. delayed attende anche sul primo ACK. Con pair il peer invia un ACK ogni due trame e al drenaggio del lotto. PORT16/32 sono gate pieni da 900 Mbit/s, NEAR da 993,75 Mbit/s e 2 KiB. overhead 66 scala solo 1514 B. PACE è un distanziatore ideale, EJP2 ipotizza distanza fra inizi arrotondata a 5 ns. LOT e TICK limitano a quote di trame intere senza riporto, circa 64 KiB o 10 ms a 900 Mbit/s. Nessun costo software assegnato. pause interrompe la trasmissione una volta per 4,2 ms, senza simulare la negoziazione. train_B è una prova separata di ricarica da saldo espresso in byte. L'eccesso iniziale da token_rate appartiene alla coda, non al registro di porta.

## Come verificare crediti e riserva RX

Da questa directory usare `./check-credits.sh`. Verifica anche il replay originale del budget, lasciando invariati i prezzi. Con un unico argomento, il percorso locale alla radice degli archivi ETH-06, il controllo rigenera l'estratto con il decodificatore F2.5. Le otto banche ammesse utilizzano il passo 97 senza perdita di campioni selezionati. I binari privati non sono necessari al confronto pubblico.

`python3 -B credits.py --rows` restituisce le 216 sequenze confrontabili. `python3 -B reserve.py` verifica il controllo statico a costo costante e i controesempi con completamenti fuori ordine. Tutte le durate sono in ns. Le chiavi della sensibilità sono intervallo ACK in segmenti, periodo, fase e indisponibilità iniziale. Il primo arrivo senza posto termina la prova. [Esiti, limiti e scaletta di B](../../../wiki/docs/testing/asym01-crediti.md).
