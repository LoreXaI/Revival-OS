# Ethernet Kirkwood, una porta e una coda

## Riproduzione

Dalla directory `tools/kirkwood-sim`, con Python 3.10+ e la sola libreria standard, si possono verificare il modello e le firme dei risultati C già acquisiti.

```bash
python3 -B -m unittest -v tests.test_mac
python3 -B -m adapters.eth_reference
```

Per ricompilare servono Git con l'oggetto storico indicato sotto, `cc` GNU11 con ASan e UBSan, `patch` e un albero sorgente Linux 6.12.119 r4 preparato. Impostare `LINUX` sulla radice dell'albero. In un clone che non include il ramo Ethernet occorre rendere disponibile l'oggetto storico per questa verifica opzionale. L'argomento `--repo` può indicare un deposito Git locale contenente l'oggetto.

```bash
git cat-file -e '3d40776c54bf49a00fc706f52dc1fc9c4d3e793c^{commit}'
ASAN_OPTIONS=detect_leaks=0 python3 -B -m adapters.eth_reference --tree "$LINUX" --suites
```

Con `--suites` il comando esegue C1, C2, C3, C0, guard e compare-poll-work originali prima del nuovo comparatore. Omettendolo si ricompilano solo le sonde della fase 4. Tutti gli estratti, i binari e le patch applicate restano in una directory temporanea. `--record` riscrive [eth_expected.json](../adapters/eth_expected.json) solo dopo la corrispondenza completa con il modello. Nessun accesso al NAS e nessuna build ARM necessaria. Non sono state eseguite le prove opzionali di compilazione C0 LCD e NETPOLL.

## Provenienza e copertura

[eth_inputs.json](../adapters/eth_inputs.json) contiene i percorsi e SHA-256 dei sorgenti Linux e dei file di Revival OS impiegati dal commit `3d40776c54bf49a00fc706f52dc1fc9c4d3e793c`. Prima di usare i sorgenti, l'adattatore ne controlla i digest. Il codice Python originale di fase 4 e gli strumenti di spazio utente Revival OS seguono GPL-3.0-or-later salvo indicazioni specifiche. La sonda [eth_probe.c](../adapters/eth_probe.c) è GPL-2.0-only. Linux e le relative patch mantengono le licenze di origine, come da [avvisi di terze parti](../../../THIRD_PARTY_NOTICES.md). Nessun estratto del kernel viene distribuito qui.

Prima delle modifiche le sei suite sono state eseguite in un archivio del commit. Risultati confermati anche con il comando precedente.

| Suite | Controllo superato |
|---|---|
| C1 | 1.660 casi per r4 e C1, rilevato il ciclo EXT persistente |
| C2 | 8.575 carichi e 65.318 callback positive, inclusi timer, OOM e controllo negativo di mapping |
| C3 | 65 deficit iniziali con RX sostenuto e 17 posizioni di guasto per C2 e C3 |
| Orion storico | 1.750 righe uguali in ciascun confronto r4/C1, r4/C2 e C2/C3 |
| C0 | 2.688 casi per stadio con e senza osservatore, tracce identiche |
| guard | 13 test |
| compare-poll-work | per 63 TX e 40 RX servono 3 poll r4 e 2 C1, per 128 RX servono 5 poll in entrambi |

Il [comparatore](../adapters/eth_reference.py) misura separatamente 293 carichi per ciascuna delle 13 configurazioni, per un totale di 22.267 callback. Esegue r4 e le tre patch cumulative con TX 16, 32, 48, 64. La sola costante TX varia nelle build temporanee. `prepare_headers` riusa l'infrastruttura C2. Per r4 e C1 l'adattatore ripristina nel banco l'asserzione che addebita il refill al budget. Il confronto verifica direttamente i byte delle tracce, poi le firme SHA-256. I 17 valori di ogni riga sono progressivo, ritorno NAPI, TX, RX, refill riusciti, tentativi, completamenti richiesti, accettati, riarmi, buchi, tre bit di lavoro TX/RX/refill, timer, OOM, primo ACK RX e causa RX residua. Il controllo della causa tardiva usa un singolo ACK per carico.

Per C2 e C3 i 65 casi di deficit riproducono gli otto arrivi da 64 RX di `c3/recover.c`. Per r4 e C1 la prova del deficit usa un solo arrivo, perché i poll successivi possono essere dedicati interamente al refill. Il carico TX sostenuto nella sonda segue il credito. Queste prove differenziali servono a verificare la semantica di ciascuna variante. La graduatoria richiede la stessa traccia esterna per tutte le varianti.

## Interpretazione

* Il modello tratta descrittori TX già reclamabili, RX su un solo descrittore e una coda con taglie di default 512/128. `arrive` ammette lotti alla scadenza della coalescenza gestita dal chiamante. L'eccesso è conteggiato separatamente per TX e RX. Una mancata ammissione TX registra domanda respinta nel modello. Non dimostra perdita di frame fisici. Link, TX_END, TSO, GRO, costi del controller DMA e percorsi multi-coda restano fuori dal modello Python.
* La causa nel MAC, il bit di lavoro già acquisito e la linea mascherabile sono distinti. `irq()` può restituire falso a fronte di una consegna tardiva. Con il solo riepilogo EXT ancora presente il gestore r4 restituisce HANDLED e pianifica NAPI. Se il riepilogo sparisce segue un poll vuoto. Se persiste, il modello segnala `stalled` senza completamento o riarmo. Il controllo C rileva 1.024 letture MAIN e 1.023 EXT senza scritture nello stesso poll. In questo caso il valore numerico `returned` è inutilizzabile.
* Il budget RX ordinario è 64. Ogni turno elabora al massimo 16 unità. r4 addebita TX, RX e refill riusciti allo stesso budget. C1 separa TX, C2 separa anche 64 tentativi di refill, C3 consente fino a 16 tentativi supplementari per deficit preesistente dopo un poll RX pieno. Con 64 buchi e 64 RX continui C2 conserva i 64 buchi. C3 scende a 48, 32, 16, 0 nei primi quattro poll.
* Raggiungere esattamente il credito può lasciare il bit di lavoro impostato. Una causa RX ancora nel registro può attendere anche quando il credito TX è separato. Nel caso originale con 65 TX, una RX tardiva e 32 aggiunte da 64 TX, tutti gli stadi con credito 64 danno il primo ACK RX al poll 34. Con intervallo esplorativo fisso di 10.000 ns, inizio del primo poll a zero, `raw_wait` registra attesa censurata dopo 32 poll (320.000 ns), poi risolta dopo 33 poll di attesa (330.000 ns). È tempo virtuale di attesa del prelievo della causa. L'intervallo scelto non stima il costo fisico.
* In caso di OOM il fallimento consuma un tentativo. Il bit di refill resta attivo, con timer al completamento. Il poll successivo cancella il timer anche con budget zero come in r4. Il timer è consegnato dall'esterno tramite `retry()`. Un rifiuto NAPI MISSED lascia pianificata la callback e riarma comunque MAIN. Le altre modalità NAPI di Linux restano nel banco C.
* **Divergenza intenzionale sul mapping DMA fallito.** Il controllo negativo C2 mostra che il driver storico pubblica uno slot con mapping fallito. La simulazione mantiene il buco, registra `map_errors` e richiede un nuovo tentativo come per OOM. Solo mapping validi aumentano la capacità disponibile al DMA. Questo caso è verificato a parte ed escluso dal dominio di uguaglianza C/Python. Nessuna correzione è stata applicata al driver.
* `state()` espone i bit di lavoro e OOM, lo stato della pianificazione e i buchi calcolabili dai contatori del ring. Accesso previsto a campi RAM, costo sul TS-419P+ ignoto. `pending()`, registri grezzi, cronologia futura e istanti di arrivo restano riservati alla verifica. I crediti TX sono costanti sperimentali di compilazione. Nessuna decisione in esecuzione modifica gli ACK, il DMA o le protezioni.
