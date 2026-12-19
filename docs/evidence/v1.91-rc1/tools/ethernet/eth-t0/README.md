# ETH-T0 · fixture per SIM-05

Otto callback C2 indipendenti, durate e valori sintetici in ns per l'adattatore K5. Nessun dato del dispositivo. Per riprodurre da questa directory

```sh
python3 -B fixture.py
python3 -B decode.py synthetic.txt | cmp - synthetic.jsonl
```

| Poll | Evento atteso |
| --- | --- |
| 1 | MAIN + EXT, seconda raccolta vuota, completamento riuscito, scrittura 1.050 ns dopo l'ingresso e 180 ns dopo l'ultima lettura MAIN |
| 2 | MAIN grezzo non nullo, mascherato nullo, completamento rifiutato, scrittura comunque eseguita dopo 1.050 ns |
| 3 | Budget zero |
| 4–5 | Ripoll per credito TX o refill |
| 6 | Budget completo e un tentativo di refill fallito |
| 7 | Entrambi i crediti bloccano lavoro |
| 8 | Refill fallito, completamento e scrittura |

`reads` conserva le due ultime raccolte nel poll. `omitted_reads` conta le raccolte precedenti. `rearm_ns` segue l'esecuzione di `writel`. La consegna al MAC e l'effetto sul livello elettrico restano ignoti. `tail_ns` è interno al poll. `exit_ns` esterno e sovrapposizioni IRQ sono ignoti. `clock_pair_delta_ns` è lo scarto fra due letture adiacenti. La granularità e il costo sul dispositivo richiedono un banco dedicato. Il file è un ingresso per l'adattatore, privo dei riferimenti di finestra necessari a un batch K5.

## Patch indipendente sulla C2 del banco

La [patch ETH-T0](../../../../../../kernel/patches/6.12/ethernet/experiments/t0-mv643xx-c2-poll-time.patch) si applica al sorgente C2 con il [generatore C0](../c0/overlay.py) già passato, come per l'immagine in servizio. I due simboli di compilazione restano indipendenti. Nessuna aggiunta alle serie o ai default. La prova qui documentata è offline e riguarda gli oggetti ARM e i percorsi estratti. Nessuna installazione o qualifica di avvio.

| Sorgente | SHA-256 |
| --- | --- |
| C2 dopo C1 e C2 | `7473c97b7e578c6c7984bc3245a78ee8523ba1e3ef6a15e0a601081cf55be08d` |
| Dopo generatore C0, identico al sorgente C2 del banco archiviato | `53f8dc298bc90f03d8c0438df4fcbed4a4ee242ee7c215b40ec565a09914c189` |
| Dopo patch ETH-T0 | `1ea0a2e6038205049f20f0c94a60b6ce6f51312d8aba36b4d6f517139fa17544` |

### Punti di misura nel poll

- Ingresso interno immediatamente dopo selezione e prenotazione, prima del trattamento OOM. I costi di selezione e prologo sono esclusi. La funzione IRQ passa un osservatore nullo. Si campiona solo la raccolta eseguita dal poll.
- `mv643xx_eth_collect_events` conserva le ultime due letture MAIN grezze e mascherate, con l'eventuale EXT grezzo della stessa raccolta. I tempi seguono le letture già esistenti. MAIN vuoto conclude la ricerca di lavoro, anche quando il valore grezzo contiene bit estranei alla maschera. In un poll completato l'ultima lettura è proprio questo controllo, distinto dall'ultima causa utile. Il simulatore deve distinguere queste due letture. Nessun nuovo accesso ai registri del MAC. Nessuna lettura di conferma della scrittura.
- `txq_reclaim(..., 0)` consuma credito ordinario e `rxq_process` aumenta il lavoro restituito. TX = 64 meno credito residuo. RX = lavoro effettivo meno eventi link, anche prima del ritorno anticipato per crediti. `mv643xx_eth_refill_turn` addebita successi e primo fallimento, compresa la coda finale dopo un budget RX pieno. Refill riusciti = 64 meno credito residuo meno OOM. Il recupero forzato TX di `handle_link_event` è esterno al credito. Le finestre con variazioni di link vanno fermate e conservate separatamente. La sonda evita letture dell'orologio per ogni descrittore o giro di coda.
- `request_ns` precede la chiamata a `napi_complete_done`, `result_ns` la segue. Un esito falso conserva il comportamento di r4 e C2, incluso il successivo riarmo. `rearm_ns` è il primo timestamp successivo a `writel(mask, base + INT_MASK)`, identica operazione di `wrlp`. Eventuali IRQ in mezzo concorrono al tempo trascorso. Senza scrittura si registra la ragione osservabile, fra budget zero, budget esaurito e lavoro bloccato dai crediti TX, refill o entrambi. Il ritorno a budget indica richiesta di ripoll. La sua successiva esecuzione richiede una misura distinta.
- `tail_ns` precede la calibrazione e la pubblicazione. L'uscita completa richiederebbe una misura nel chiamante, per esempio dopo `n->poll` in [net/core/dev.c](https://github.com/gregkh/linux/blob/v6.12.119/net/core/dev.c#L6954-L6973), coprendo separatamente busy poll. I tracepoint sono assenti nella configurazione LCD. Questo esperimento resta nel driver.

### Durata degli oggetti

Si applicano i limiti dell'[audit NAPI](../irq-lifecycle/napi-audit.md). La [guida 6.12.119](https://github.com/gregkh/linux/blob/v6.12.119/Documentation/networking/napi.rst#L126-L143) distingue rilascio della proprietà e ritorno effettivo. Il driver acquisisce indirizzo MMIO e maschera prima del completamento. Con T0 compilato, dopo il passaggio di proprietà usa soltanto quei valori, dati locali e uno slot statico indipendente dalla porta. Nessuna rilettura di napi, mp o code. Il profilo compilato OFF mantiene il percorso storico.

Il puntatore salvato non prolunga la vita del mapping. Il [mapping condiviso](https://github.com/gregkh/linux/blob/v6.12.119/drivers/net/ethernet/marvell/mv643xx_eth.c#L2862-L2912) appartiene alla piattaforma, distinta dagli anelli liberati in stop. L'esperimento copre esclusivamente Kirkwood UP, driver incorporato, PREEMPT_NONE, un namespace, interfacce stabili, senza stop, unbind, cambi di configurazione o prove di rimozione durante la misura. Il difetto storico di riarmo dopo rifiuto e le eventuali gare con lo stop restano aperti. Il simbolo T0 esclude NETPOLL e le letture MMIO opzionali di C0. I test sequenziali non provano proprietà concorrenti.

### Memoria e acquisizione futura

I parametri di laboratorio sono in `/sys/module/mv643xx_eth/parameters/`, permessi 0600. Selezionare esplicitamente `t0_ifindex` per l'interfaccia verificata. Entrambi i nodi [GE0 e GE1](https://github.com/gregkh/linux/blob/v6.12.119/arch/arm/boot/dts/marvell/kirkwood.dtsi#L314-L363) hanno numero di porta locale zero. L'indice viene congelato all'avvio. Un solo raccoglitore gestisce i parametri. L'indice resta locale.

All'avvio `t0_capture` è spento. Un intero positivo N avvia una nuova cattura dei poll 1, 1+N, 1+2N e così via. Una riserva protetta da spinlock con bottom half disabilitata assegna ogni slot una sola volta. Il poll rilascia il lock prima dei timestamp e lo riprende dopo l'ultimo. Con buffer pieno i successivi campioni selezionati vengono contati come persi. Nessuna sovrascrittura, allocazione o stampa nel percorso di servizio. Scegliere prima della prova un passo che copra l'intervallo in 256 campioni, controllare perdite e possibili allineamenti con fenomeni periodici. Replicare con partenze sfalsate. Una cattura saturata copre soltanto il prefisso.

Lo zero congela. Se ci sono slot ancora in lavorazione si ottiene EBUSY in lettura e al riavvio. Registrare un blocco del poll col guardiano indipendente. Ogni lettura di `t0_capture` restituisce una riga di intestazione e al massimo quattro campioni da `t0_offset`, impostato a 0, 4, 8, … fino a coprire i record salvati. Concatenare tutte le pagine dello stesso intervallo. L'intestazione contiene formato, passo, poll visti, campioni salvati, persi per saturazione e pendenti. Le nuove catture azzerano l'offset e invalidano il contenuto precedente. Il mutex dei [parametri sysfs](https://github.com/gregkh/linux/blob/v6.12.119/kernel/params.c#L562-L600) serializza i singoli accessi. Le pagine non hanno un identificativo di generazione. Evitare ogni scrittore concorrente e completare tutte le letture prima del nuovo avvio.

```sh
python3 -B test_decode.py
python3 -B decode.py --distribution synthetic.txt
```

La testata `t0-v1` da sola non distingue l'host dal dispositivo. Selezionare `--physical` solo con provenienza fisica confermata. Il decoder predefinito tratta la fixture come modeled e le uscite dell'estrazione C come ring_source con tick artificiali. Per ogni gruppo di TX, RX e refill riusciti (0, 1–16, 17–63, almeno 64), separa OOM, link, esito e motivo di mancato riarmo. Conserva numerosità e valori ordinati dei due intervalli, senza percentili estrapolati. L'adattatore K5 deve mantenere la provenienza e indicare le letture omesse. Una cattura parziale non rappresenta una finestra intera.

### Orologio e costo da misurare sul banco

`ktime_get_ns()` legge il monotono kernel adatto al contesto del poll, con [sequenza di lettura coerente](https://github.com/gregkh/linux/blob/v6.12.119/kernel/time/timekeeping.c#L740-L757). Il profilo ha HZ=100. Il coordinatore del banco ha letto `orion_clocksource` sulla C2 in servizio. Frequenza, risoluzione e costo sulla futura immagine temporizzata restano da verificare. Registrare `/sys/devices/system/clocksource/clocksource0/current_clocksource` prima e dopo, eventi di cambio e frequenza attestata dal kernel. Se è `orion_clocksource`, il [timer 0](https://github.com/gregkh/linux/blob/v6.12.119/drivers/clocksource/timer-orion.c#L147-L164) è un contatore decrescente a 32 bit. Periodo nominale = 1/f, wrap fisico = 2³²/f secondi, con f ottenuta da `clk_get_rate`. La conversione e l'estensione sono del kernel. Nessun accesso diretto o riprogrammazione. Il costo di T0 può includere MMIO del timer tramite l'API di sistema.

Per campione, un poll completato legge il clock per ingresso, ciascuna MAIN ed EXT, richiesta, risultato, scrittura, coda interna e due letture contigue di calibrazione. Lo scarto fra queste ultime stima la spaziatura effettiva sotto carico. Non equivale al costo totale della coppia. Conservare scarti nulli, minimo positivo, mediana, massimo e regressioni dei tempi. Ripetere a riposo e sotto carico. Se gli intervalli sono dello stesso ordine degli scarti, aggregare per fase e lasciare indeterminati i tempi brevi. Non sottrarre meccanicamente il minimo. Gli IRQ sovrapposti restano ignoti.

In una finestra successiva autorizzata, con operatore e recupero verificato, confrontare baseline ricostruita, C0 base, C0 + T0 compilato inattivo e attivo. Alternare OFF/ON e ON/OFF ripetuti a carico, cache, link, coalescenza 250/0, crediti e [guardiano](../guard/README.md) invariati. Separare costo del binario con sonda, costo marginale del campionamento e costo C0. Misurare CPU e softirq per MiB, IRQ, integrità, pause e reattività. Raccogliere i dati dopo il congelamento. Arrestare per qualsiasi violazione della guardia e conservare l'esito negativo.

## Riproduzione

Dalla directory della sonda, usando il sorgente r4 verificato Linux 6.12.119 e una directory di build LCD fidata con la relativa invocazione Kbuild registrata

```sh
python3 -B check.py "$R4_SOURCE" --lcd-build "$LCD_BUILD"
```

[check.py](check.py) applica C1, C2, overlay C0 ed ETH-T0 a una copia temporanea del solo driver. Riutilizza dai test C1 e C2 le funzioni estratte di ring, NAPI e core IRQ. La verifica host usa ASan e UBSan. [arm.py](arm.py) confronta gli oggetti GCC ARM con `-Werror`, controllando simboli e sezioni con nm e size. `CONFIG_MV643XX_ETH_IRQ_DIAG` abilita C0 base e `CONFIG_MV643XX_ETH_T0` abilita la sonda. Il secondo simbolo si passa solo al file oggetto, come il primo. La configurazione predefinita li lascia entrambi spenti. I percorsi di uguale lunghezza limitano le differenze di `__FILE__`. Il confronto binario con OFF normalizza le righe originali tramite `#line`.

### Risultati offline sul profilo LCD

| C0 | ETH-T0 | text B | data B | bss B |
| --- | --- | ---: | ---: | ---: |
| Spento | Originale e OFF | 21.244 | 270 | 16 |
| Spento | ON | 23.431 | 270 | 41.032 |
| Base | Originale e OFF | 23.024 | 270 | 16 |
| Base | ON | 25.171 | 270 | 41.032 |

Sei oggetti verificati. Entrambe le coppie originale/OFF coincidono byte per byte dopo normalizzazione. `t0_slots` e la dipendenza da `ktime_get` compaiono solo con T0. `mv643xx_c0_names` segue il simbolo C0. I 41.016 byte aggiuntivi di bss sono riservati anche con cattura inattiva. Le dimensioni di text includono stringhe e dipendono anche dai percorsi di build.

- 1.750 righe identiche nella fixture di propagazione Orion fra C2 e C2 con T0 compilato. La fixture conserva anche il caso di completamento rifiutato.
- 2.688 casi ring e 30.762 callback per modalità. Tracce coincidenti fra C2 e T0 con C0 spento o base, inclusi ordine e valori delle operazioni MMIO simulate. I test confrontano i crediti e il lavoro di ogni campione con gli esiti delle funzioni estratte. ASan e UBSan senza segnalazioni.
- Controlli mirati con cattura inattiva, secondo ifindex, modifica del selettore durante la cattura, EBUSY, stride 3, saturazione, offset e decoder. Su 769 ingressi selezionabili al passo 3 si ottengono 256 salvati, 512 saltati e un campione perso. La prova MISSED registra risposta falsa, EXT già letto e riarmo presente. I test Python respingono pagine miste, casi troncati e tempi incoerenti.

I controlli non coprono un boot, il vero sysfs concorrente o latenza e granularità fisiche. Nessun dato di prestazione si ricava dai tick della fixture.
