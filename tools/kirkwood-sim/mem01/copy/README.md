# MEM-01 · quando conviene copiare un ACK

Estensione sintetica prima di MEM-T0, esterna a M1. [Esperimento](study.py) · [Test](test_copy.py) · [Riepilogo](summary.json) · [Layout e prototipi](../driver/README.md).

## Disegno appaiato

Ogni coda riceve 16 frame ogni millisecondo per 32 callback, 512 frame a 16.000 frame/s. Ring da 128. Si impongono gli stessi istanti a tutti i bracci. Il modello imposta zero lavoro TX e IRQ addizionale e 250 µs di attesa comune per RX. La simulazione non produce stime del throughput TCP o del costo di un GET. In particolare i millisecondi per MiB sono riferiti ai byte dei frame RX senza FCS. Per gli ACK conviene usare i nanosecondi per frame.

| Profilo | Frame senza FCS, B |
|---|---|
| `ack` | 16 × 60, ACK IPv4 con padding |
| `options` | 4 × (66, 74, 86, 98), taglie compatibili con timestamp, IPv6 o SACK |
| `ack-data` | 4 × (60, 1514, 66, 1514) |
| `stair` | 60, 64, 66, 74, 86, 98, 120, 128, 144, 192, 256, 320, 384, 512, 768, 1514 |

Gli stessi frame vengono rilasciati dopo 0, 100, 1.000, 5.000 o 20.000 µs, una durata uniforme per prova. Altre due sequenze per profilo assegnano riferimenti lunghi di 20 ms e brevi di 100 µs. A parità di arrivi, ordine delle taglie e istogramma delle durate, `small-long` trattiene la metà dei frame più piccoli, `large-long` quella dei più grandi. Su `ack`, quattro riferimenti lunghi occupano i primi quattro posti (`packed`) oppure un posto ogni quattro (`spread`). Questa prova separa l'effetto della disposizione dei riferimenti da quello del loro numero. Le durate lunghe sono stress intenzionali. Nessuna osservazione fisica stabilisce che gli ACK reali rimangano in memoria per 20 ms.

Per sequenza si usano R0 e R1, quindi R2 e sette soglie R3 per ognuna delle capacità del ptr_ring 8, 32, 64 e 128. La copia avviene per lunghezza minore o uguale a 64, 96, 128, 192, 256, 384 o 512 B. Solo 128 B corrisponde al prototipo C di partenza. Soglie che selezionano gli stessi frame nello stesso episodio hanno un unico replay R3 nel modello, con la prima soglia della classe in `canonical`. R2 rimane un controllo anche quando nessun frame viene copiato. Le tre quotazioni dei costi condividono ogni replay. Le frequenze di successo sui casi distinti descrivono questa griglia, senza significato probabilistico.

## Contabilità e limite di pareggio

Si usa il normale contesto softirq del modello ARM. R1 usa `napi_alloc_skb` prima dell'arrivo, riserva spazio per la MTU e mantiene map e unmap per buffer. Ogni frammento di 1.824 B occupa parte di un blocco da 32 KiB di ordine 3. R3 usa la stessa API per la destinazione della copia **dopo** aver osservato la lunghezza, restituisce direttamente la pagina DMA al pool quando possibile e alloca un frammento da 1 KiB. Anche a 512 B il frame, i 34 B di riserva e i 256 B di shared info arrotondato rientrano nel frammento. Quattro frammenti condividono una pagina da 4 KiB. Un solo superstite può trattenerla tutta. La struttura SKB aggiunge 192 B nella contabilità, la pagina sorgente rimane proprietà del pool. In caso di fallimento della copia si consegna la pagina originale, come verificato nel test d'iniezione. Fuori dalla softirq ordinaria i costi e il layout possono cambiare.

Il picco è campionato ai confini degli eventi. Una pagina di copia allocata nello stesso evento in cui si dismette una pagina DMA può coesistere brevemente con questa prima del campione. Queste prove non iniettano rifiuti di riciclo.

R1 e R3 sono bracci separati sulla C2. Condividono un'API in due punti diversi. Accumulare i due risparmi o applicare le patch in serie conterebbe due volte parte del lavoro. Un eventuale nuovo braccio con copia su descrittori R1 richiederebbe misurare anche chi mantiene il mapping e risincronizza il buffer originale.

Per `B` byte copiati, tempo totale simulato `T3`, prezzo `p` in ns/B e riferimento `Tref`, il pareggio lineare vale `(Tref - T3 + p × B) / B`. Un prezzo inferiore favorisce R3. Un pareggio negativo esclude il recupero del divario anche con copia gratuita, mantenendo le altre voci costanti. Celle vuote se B è zero o il confronto non è definito. Ogni confronto R2 usa lo stesso ptr_ring. Si contabilizza il lavoro dei rilasci tardivi, esclusi avvio e chiusura. Le differenze hanno sempre segno variante meno riferimento. Il limite di pareggio descrive la sola CPU. `gate_R0` e `gate_R1` applicano separatamente i filtri di servizio, picco, riposo e latenza di `campaign.qualify` al prezzo di partenza. L'ammissione principale usa R0. Per promuovere una soglia bisognerebbe ripetere anche questi controlli al prezzo misurato.

## Riproduzione

Dalla directory `copy` eseguire `sh verify.sh /tmp/mem01-copy`. Richiede Python 3.10+ e la libreria standard. Due processi sequenziali con semi hash 11 e 71 devono dare gli stessi `results.csv` e `summary.json` in `a/` e `b/`. Il riepilogo conserva l'impronta SHA-256 del CSV, del programma, del modello pagine e delle funzioni di costo, aggregazione e filtro usate. I file grezzi ricostruibili restano esterni al repository.

## Esito e controesempi

Cinque test superati e CSV identico nelle due esecuzioni. 28 sequenze, 952 confronti espansi, 532 replay dopo il raggruppamento e 2.856 righe di costo. Dei 364 replay R3 distinti, la tabella indica quelli ammessi rispetto a R0 e i vantaggi stretti fra gli ammessi. Il confronto CPU include anche riferimenti R2 che potrebbero essere esclusi dalla graduatoria.

| Costi | Ammessi | CPU < R1 | CPU < R2 | CPU < entrambi | Picco < R1 | Picco < R2 |
|---|---:|---:|---:|---:|---:|---:|
| cheap | 88 | 0 | 10 | 0 | 24 | 55 |
| middle | 96 | 20 | 27 | 2 | 24 | 57 |
| expensive | 96 | 96 | 35 | 35 | 24 | 57 |

Con soglia 128 B e ptr_ring 32, nel profilo intermedio i 512 ACK da 60 B costano a R3 **67.836 ns aggiuntivi** rispetto a R1. La copia pareggia a **0,792 ns/B** contro i 3 ipotizzati. Rilasciando tutti i frame a 100 µs, il picco di R3 supera R1 di 190.848 B. A 20 ms scende di 87.680 B sotto R1. Anche il confronto CPU con R2 cambia segno, da +127.483 a −109.721 ns. Tutti questi R3 superano i filtri contro R0.

Il caso più informativo mantiene identico anche l'istogramma delle durate. Su ACK da 60 B, disperdere i quattro riferimenti lunghi su quattro pagine invece di una trattiene **228 KiB aggiuntivi** al picco R3, a parità di costo CPU. Nel caso misto, assegnare le durate lunghe agli ACK porta il delta di picco rispetto a R1 a −120.128 B, assegnarle ai dati lo porta a +380.224 B. Entrambe le prove miste violano il filtro di latenza. Sono controesempi utili a progettare la misura successiva.

La decisione dipende quindi dal prezzo di copia e da quali frame restano vivi insieme. La prossima sonda utile dovrebbe collegare taglia RX, posizione del frammento nella pagina, istante del rilascio finale e carico concorrente con un campione limitato. Aggregare solo per numero di ACK o per durata media nasconderebbe i due effetti.
