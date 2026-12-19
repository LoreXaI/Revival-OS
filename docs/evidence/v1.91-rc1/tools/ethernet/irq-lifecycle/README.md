# Verifica offline del ciclo degli interrupt

ETH-05A ed ETH-05B sono [patch alternative](../../../../../../kernel/patches/6.12/ethernet/alternatives). Ciascuna si applica al sorgente ETH-04 con SHA-256 `d391ccb420f7e27b53874ed91e4951d312216155b773d06bf31e844034a88b9c`. Preparare due alberi distinti con lo [script Ethernet](../../../../../../kernel/scripts/prepare-mv643xx-lab.sh) in modalità `eth04` e applicare una patch per albero con `patch -p1 --fuzz=0`.

Eseguire con Python 3 e un compilatore C host con ASan e UBSan. Passare la cartella `artifacts` del banco Ethernet e i due sorgenti risultanti.

```sh
python3 -B check.py "$LAB_ARTIFACTS" \
  --a "$TREE_A/drivers/net/ethernet/marvell/mv643xx_eth.c" \
  --b "$TREE_B/drivers/net/ethernet/marvell/mv643xx_eth.c" --controls
```

Il banco compila il codice effettivo di apertura, IRQ, poll, completamento NAPI, timer e arresto usando simulazioni deterministiche di ring, stack e registri. Varia sia il livello della linea sia il modo in cui si forma il sommario delle cause estese. Verifica TX, RX, link, cause concorrenti, riarmo, budget zero e riapertura. I controlli negativi nascondono una causa mascherata o perdono una causa arrivata dopo la lettura. Il runner deve rilevare entrambi.

I risultati riguardano il software in questi modelli. La propagazione fisica delle cause, la latenza effettiva delle scritture, DMA e costo CPU richiedono misure sul dispositivo. [Rapporto e decisioni](../../../kernel-mv643xx-physical.md)

## Propagazione MAC e controller

`check-propagation.py` compila gli estratti effettivi dei percorsi IRQ e poll di r4, A e B. Il banco inizializza una porta aperta con una coda RX e una TX, poi inietta cause RX, TX e link. Include cause che arrivano durante il completamento NAPI o la riabilitazione delle maschere, una sorgente condivisa e un bit esteso estraneo. Usa gli stessi prerequisiti ASan e UBSan del banco precedente.

Usare tre destinazioni di sorgente ancora assenti.

```sh
prepare="$REVIVAL_REPO/kernel/scripts/prepare-mv643xx-lab.sh"
alternatives="$REVIVAL_REPO/kernel/patches/6.12/ethernet/alternatives"
driver=drivers/net/ethernet/marvell/mv643xx_eth.c
"$prepare" "$LINUX_6_12_119_TAR_XZ" "$TREE_R4" stock
"$prepare" "$LINUX_6_12_119_TAR_XZ" "$TREE_A" eth04
"$prepare" "$LINUX_6_12_119_TAR_XZ" "$TREE_B" eth04
patch --directory="$TREE_A" --batch --forward --fuzz=0 -p1 \
  < "$alternatives/0005a-mv643xx-ack-causes-in-irq.patch"
patch --directory="$TREE_B" --batch --forward --fuzz=0 -p1 \
  < "$alternatives/0005b-mv643xx-mask-both-interrupt-banks.patch"
python3 -B "$REVIVAL_REPO/docs/evidence/v1.91-rc1/tools/ethernet/irq-lifecycle/check-propagation.py" --core-tree "$TREE_R4" \
  --r4 "$TREE_R4/$driver" --a "$TREE_A/$driver" --b "$TREE_B/$driver" > propagation.csv
```

Per ogni scrittura alle maschere distingue il valore leggibile dal momento in cui diventa efficace sul MAC. MAIN ed EXT hanno code ordinate e ritardi indipendenti. La rilettura può rendere efficaci tutte le scritture MAC in sospeso della porta (`readback=0`), quelle della sola banca indirizzata (`1`) oppure lasciare avanzare il tempo simulato (`2`). La matrice separa anche la formazione del sommario EXT, l'eventuale linea autonoma EXT, il ritardo con cui il MAC disasserisce la linea e il tempo durante il quale il controller padre continua a presentare il pendente dopo la disasserzione. L'ACK MAC modifica immediatamente le cause grezze con semantica write-zero-to-clear.

Da `--core-tree` il runner compila anche `orion_handle_irq()` di `drivers/irqchip/irq-orion.c`, il mask/unmask generic-chip, `handle_level_irq()` con le funzioni di mascheramento e riarmo e `handle_irq_event()` della 6.12.119. La banca Orion principale presenta `CAUSE & mask_cache` con una sola lettura per ingresso, seleziona ogni bit dalla stessa fotografia e dispatcha il descrittore a livello. Le scritture di mask/unmask del generic-chip modificano la cache e la maschera del padre. Per l'istanza principale Orion non registra callback di ACK. Il core maschera il vettore prima dell'azione e lo riabilita se il descrittore è ancora abilitato, mascherato e senza thread oneshot attivi. Il risultato `IRQ_NONE` da solo non impedisce il riarmo. Un pendente ancora esposto può provocare una nuova eccezione dopo il riarmo, senza generare un secondo dispatch dalla stessa fotografia. Il flag software `IRQS_PENDING` del descrittore è distinto dal valore esposto nel registro Orion.

Il modello applica subito la scrittura al registro MASK del padre, separatamente dalle due maschere MAC. Il ritardo di disasserzione del MAC e la permanenza del pendente Orion sono ipotesi distinte. Il modello riproduce un solo core e le condizioni del descrittore pertinenti: abilitato, disabilitato, senza azione e oneshot ancora attivo dopo l'azione. Non simula il percorso PM, softirq reali, il coordinamento del polling IRQ tra CPU o il rilevatore di tempeste. La seconda sorgente della stessa banca è sintetica. Il peer condiviso è invece una seconda azione sullo stesso vettore, con il proprio esito combinato con quello di Ethernet.

Il CSV distingue eccezioni Orion, selezioni Ethernet nello snapshot, azioni effettivamente chiamate, esiti dell'handler, esito complessivo, riarmi, poll e lavoro RX/TX/link. `rearms_pending_after_none` conta i riarmi con il bit Orion ancora pendente e senza alcuna azione che abbia rivendicato l'IRQ. Un `IRQ_NONE` dell'azione Ethernet è riportato separatamente se il peer condiviso risponde (`shared_none_*`). Ogni `IRQ_NONE` è associato allo stato della causa grezza all'ingresso e alle letture già eseguite dal driver. `owned_seen` indica una causa di pertinenza vista durante l'azione, anche se la maschera impedisce di rivendicarla. `handled_no_owned_read` distingue una rivendicazione senza una lettura che mostri una causa di pertinenza. `acked_in_irq` conta azioni che hanno effettivamente cancellato almeno un bit grezzo durante l'IRQ. La cattura non aggiunge letture MMIO all'handler simulato.

`expected` e `served` sono bitmap di eventi, con RX al valore 1, TX al valore 2 e link al valore 4. `late_injections` registra se è stato raggiunto il punto di iniezione. `stale_mac` conta gli ingressi in cui la linea MAC è ancora alta a cause compatibili già cessate. `stale_orion` conta il pendente presentato dal padre a linea MAC già bassa. I contatori `*_pending` a fine osservazione aiutano a distinguere il lavoro ancora pendente da una raffica senza lavoro.

| Controllo sintetico | r4 | ETH-05A | ETH-05B |
| --- | --- | --- | --- |
| TX con effetto EXT ritardato e rilettura della sola banca indirizzata | 1 ingresso, 0 NONE, 1 HANDLED, 1 TX | 1 ingresso, 0 NONE, 1 HANDLED, 1 TX | 2 ingressi, 1 NONE, 1 HANDLED, 1 TX |
| Causa EXT nascosta dalle maschere al poll | 1 ingresso e 1 TX | 1 ingresso e 1 TX | 8 HANDLED, 0 NONE, 0 TX, causa ancora pendente |
| Ritardo di disasserzione della linea MAC con un RX | 2 NONE, 1 RX | 2 NONE, 1 RX | 1 NONE, 1 RX |
| Pendente trattenuto dal padre con un RX | 2 NONE, 1 RX | 2 NONE, 1 RX | 1 NONE, 1 RX |

Nel primo controllo l'ACK immediato in r4 e A libera la sorgente già al primo ingresso. In B la linea EXT resta inizialmente asserita e il secondo ingresso trova entrambe le maschere logicamente disabilitate. Il lavoro arriva comunque al poll. Questo distingue il caso da quello in cui una lettura EXT filtrata perde il completamento. Le due ipotesi di disasserzione tardiva, al MAC o al padre, possono produrre `IRQ_NONE` anche sulle altre varianti.

Il controllo del `mask_cache` presenta una causa Ethernet già pendente con il suo bit escluso mentre un altro vettore forza la scansione. Solo dopo l'unmask Ethernet è selezionato. Se invece l'altra sorgente genera una causa nuova dopo la lettura, lo snapshot corrente non la seleziona e il core rientra in una seconda eccezione. I controlli delle eccezioni verificano anche la selezione con descrittore già disabilitato o privo di azione, che non invoca il driver e lascia `IRQS_PENDING`, e il mancato riarmo dopo un'azione che lascia il descrittore disabilitato o con oneshot attivo.

Eseguiti 1.750 scenari r4, 1.750 A e 1.943 B. Distribuzione sulle 1.728 combinazioni confrontabili, espressa come scenari con almeno un evento, totale, mediana e massimo per scenario.

| Variante | `IRQ_NONE` Ethernet | IRQ complessivamente non gestiti | Riarmi con pendente dopo `IRQ_NONE` complessivo |
| --- | --- | --- | --- |
| r4 | 1.248 / 3.504 / 2 / 7 | 960 / 3.120 / 1,5 / 7 | 960 / 2.520 / 1 / 7 |
| ETH-05A | 1.344 / 3.840 / 1,5 / 12 | 1.056 / 3.456 / 1 / 12 | 960 / 2.880 / 1 / 11 |
| ETH-05B | 1.418 / 2.304 / 1 / 7 | 1.042 / 1.920 / 1 / 7 | 784 / 1.452 / 0 / 7 |

| Variante | Non gestiti senza causa raw | Solo raw estranea | Raw posseduta e vista | Raw posseduta non vista | `IRQ_NONE` rivendicati dal peer |
| --- | ---: | ---: | ---: | ---: | ---: |
| r4 | 3.120 | 0 | 0 | 0 | 384 |
| ETH-05A | 2.880 | 576 | 0 | 0 | 384 |
| ETH-05B | 202 | 480 | 1.238 | 0 | 384 |

Il controllo con pendente Orion tardivo produce il riarmo dopo `IRQ_NONE` in tutte le varianti. r4 e A hanno già consumato la causa nel gestore precedente. B può ancora leggere la causa grezza con le maschere disabilitate e rimanda l'ACK al poll. Il risultato del silicio disponibile consta di contatori aggregati e non contiene fotografie dei registri al primo `IRQ_NONE`. Rimangono quindi distinte la semantica verificata nel sorgente, le due ipotesi simulate di latenza e la causa fisica degli incidenti osservati. Ogni tick rappresenta un passo d'ordine senza unità o calibrazione fisica. Le frequenze della matrice non rappresentano probabilità sul TS-419P+. DMA, costo CPU, apertura e arresto della porta restano fuori da questa fixture. Il banco precedente conserva la copertura di apertura e arresto.

Due controlli isolano la differenza di rivendicazione nelle azioni reali. Con il sommario EXT mantenuto per un intervallo da un bit estraneo e senza RX/TX/link, r4 ha rivendicato 1 ingresso senza ACK o lavoro. A ha restituito 6 `IRQ_NONE` e B 5, tutti senza lavoro. Nel secondo controllo emerge un RX mentre MAIN è mascherata e un peer innesca l'IRQ condiviso. Tutte le varianti hanno 2 ingressi e consegnano 1 RX e 1 TX. r4 rivendica entrambi gli ingressi. A e B ne rivendicano uno e restituiscono `IRQ_NONE` nell'altro, che è rivendicato dal peer. Il risultato fisico `unhandled=0` sulla r4 non esclude ingressi rivendicati senza lavoro. Usare anche il totale IRQ/MiB e rendere esplicita, in un eventuale C0 diagnostico, la contabilità tra esito dell'azione, ACK e lavoro osservato dal poll.

## Differenze rispetto a r4 e scomposizione futura

| Area | Differenza condivisa da A e B rispetto a r4 | Differenza fra A e B |
| --- | --- | --- |
| Stato e sincronizzazione | `irq_lock`, `port_up` e generazione `poll_seq` delimitano avvio, stop, acquisizione e riarmo. Lo stop attende `napi_disable()` e `synchronize_net()`. I bit `work_*` di r4 continuano a rappresentare code software, con credito e progressione differenti. | A riconosce le cause nell'IRQ e unisce `irq_*` a `work_*` all'inizio del poll sotto lock. B lascia al poll l'ACK e usa la stessa struttura `work_*` senza l'intermedio `irq_*`. |
| Crediti e completamento | TX è limitato a 64 descrittori per callback con turni da 16. Il lavoro RX determina il consumo del budget NAPI. Un budget zero consente il recupero TX senza completare NAPI. La coda di completamento è protetta da RCU e il riarmo richiede `napi_complete_done()` riuscito, porta attiva, generazione corrente e NAPI senza un nuovo poll già programmato. | A cattura la generazione all'acquisizione delle cause e riabilita MAIN. B incrementa la generazione entrando nel completamento e riabilita EXT e MAIN. |
| Refill e retry | Il refill ha un credito separato di 64, esteso di un turno per debito preesistente idoneo. I fallimenti consumano credito e rinviano le code fallite con il timer esistente, mantenendo idonee le altre code. L'allocazione e la mappatura precedono la pubblicazione, con rilascio delle mappature al teardown. | Le due alternative ereditano lo stesso schema ETH-04. Il percorso che programma il poll dal timer passa attraverso il rispettivo mascheramento di A o B. |
| Gestione IRQ condiviso | Entrambe richiedono `IRQF_SHARED` e rifiutano un solo sommario senza bit posseduti. R4 può rivendicare il sommario perché il suo raccoglitore restituisce successo dopo una causa principale osservata anche se il banco esteso non fornisce lavoro. | A può riconoscere EXT durante il poll se la causa posseduta è esposta dal sommario. B verifica le maschere dei due banchi al fine di rivendicare l'ingresso, rinviando il riconoscimento delle cause. |

I passaggi seguenti costituiscono una scomposizione da verificare separatamente. Le patch ETH-01–04 contengono modifiche trasversali e vanno lette per singoli cambiamenti, senza importare in blocco la loro sequenza IRQ.

| Passo | Singola area da valutare a partire da r4 |
| --- | --- |
| C0 | Riferimento r4 e contabilità diagnostica facoltativa. Conservare una build con diagnostica disabilitata e verificare raccolta immediata, scritture alle maschere, `napi_schedule()`, riarmo, avvio e stop rispetto al riferimento. |
| C1 | Credito TX nel solo lavoro del poll, preservando il contratto di ACK e la sequenza di mascheramento e riarmo r4. Verificare che il limite lasci lavoro pendente recuperabile e conservi il contratto del budget zero. |
| C2 | Credito refill e disciplina DMA circoscritti al ring, qualificati con i test map/unmap e allocazione fallita. Conservare il timer OOM e il percorso IRQ r4. Tenere eventuali correzioni di durata delle mappature in un intervento separato dal credito. |
| C3 | Equità fra code e recupero dei slot arretrati nel poll. Conservare il punto di programmazione del retry e la sequenza IRQ r4, anche durante riapertura, timer e arresto. |
| C4 | Valutare una sola modifica di acquisizione o riarmo, dopo un differenziale che la richieda. Partire dall'ACK immediato già presente in r4. Separare possesso delle cause, stato pendente software e protocollo di completamento, senza assumere che il fallimento fisico di A o B abbia la stessa origine. |

Per C0–C3 il controllo deve confrontare estratti e tracce della sequenza IRQ con r4. Cambiamenti nel lavoro effettivo del poll possono cambiare la cadenza dei riarmi, che va misurata separatamente dall'ordine delle operazioni.

Il caso `missed-completion-refused` esercita i poll effettivi r4/A/B contro il ritorno condizionale del modello NAPI. Tutti consegnano un RX in due poll. r4 riabilita MAIN una volta dopo `false`, A e B zero volte. Il caso è separato dagli esperimenti sulla propagazione del controller. [Audit del completamento NAPI, misura IRQ, BQL e page pool](napi-audit.md)

## Progresso intorno al completamento e al riarmo

[check-progress.py](check-progress.py) e [progress.c](progress.c) riusano le estrazioni del driver, il controller Orion, il core IRQ e il modello di propagazione della prova precedente. Il runner crea nella directory temporanea una variante del simulatore che consente una seconda generazione degli eventi. Il comando usa gli stessi alberi sorgente della prova di propagazione e compila solo programmi host con ASan e UBSan.

```sh
python3 -B "$REVIVAL_REPO/docs/evidence/v1.91-rc1/tools/ethernet/irq-lifecycle/check-progress.py" \
  --core-tree "$TREE_R4" --r4 "$TREE_R4/$driver" \
  --a "$TREE_A/$driver" --b "$TREE_B/$driver" > progress.csv
```

Per ciascuna delle 192 configurazioni di propagazione si incrociano le sette combinazioni non vuote di RX, TX e link iniziali con le sette combinazioni successive. La coda sintetica riutilizza un tipo di evento solo dopo aver verificato il servizio della prima generazione. Si verifica il conteggio consegnato per tipo, anche se le due bitmap sono identiche. Questa prova non rappresenta due descrittori dello stesso tipo contemporaneamente pendenti.

Il secondo gruppo arriva durante il completamento NAPI simulato (`complete`), al momento della scrittura di riarmo MAIN (`main`), durante la scrittura EXT di B (`ext`) oppure al ritorno del poll dopo il completamento accettato (`after-poll`). La visibilità effettiva delle maschere segue ancora i ritardi della configurazione. Il primo completamento può ricevere un `MISSED` forzato. Eventuali richieste di schedulazione mentre NAPI è occupata possono produrre altri rifiuti. `late_on_refusal` distingue le iniezioni sul ramo rifiutato da quelle rinviate al prossimo riarmo. In particolare, r4 può scrivere MAIN subito dopo un rifiuto. A e B attendono un completamento accettato.

Il ciclo osserva fino a 768 tick simulati e completa l'azione o il poll già iniziato. Un limite interno di 4.096 tick e un timeout esterno intercettano callback che non terminano. La quiete richiede NAPI libera, nessun lavoro software pendente, banche svuotate, maschere MAC effettive ripristinate, nessuna scrittura in coda, linea disasserita e vettore Orion libero e riabilitato. La prova richiede altri 64 tick consecutivi in questo stato. La quiete da sola non certifica la consegna. L'assenza di un evento atteso fa fallire la matrice ordinaria anche se tutto tace.

| Variante | Casi ordinari | Eventi serviti su attesi | Tick massimo di inizio quiete | Massimo ingressi senza servizio intermedio | Massimo IRQ_NONE consecutivi senza servizio | Massimo poll vuoti consecutivi |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| r4 | 56.448 | 193.536 / 193.536 | 44 | 5 | 3 | 1 |
| A | 56.448 | 193.536 / 193.536 | 51 | 5 | 3 | 1 |
| B | 75.264 | 258.048 / 258.048 | 65 | 3 | 2 | 1 |

La serie di ingressi può includere quello che ha avviato il poll utile. Il servizio di almeno un evento RX, TX o link azzera la serie. Più ingressi prima del servizio sono compatibili con il lavoro differito. Le cifre di B comprendono la fase EXT aggiuntiva. Per confronti omogenei si possono selezionare le tre fasi comuni.

### Controlli avversi separati dalla matrice

- `lost-token` cancella deliberatamente la causa TX appena iniettata al riarmo MAIN dopo un RX. Su tutte le varianti il simulatore rileva quiete con un solo evento servito su due, classificata come `quiet-but-missing`.
- `hidden-ext` nasconde la causa grezza EXT quando la banca è mascherata. r4 e A servono il TX. B raggiunge l'orizzonte con 43 ingressi rivendicati, 42 poll senza lavoro, zero TX e la causa ancora pendente (`pending-no-service`). In assenza di quiete `max_settle_tick` vale zero.
- `held-foreign` mantiene un sommario causato da un bit estraneo fino al tick 512. r4 trascorre 504 tick in un solo poll. A e B restituiscono rispettivamente 128 e 103 IRQ_NONE senza avviare poll. La rimozione esterna del bit consente il ritorno alla quiete. Il controllo non dimostra che il bit si liberi autonomamente.

Il runner si arresta se un controllo non produce il verdetto previsto. L'orizzonte vale per questi ordinamenti discreti, con una coda per direzione, letture grezze visibili nella matrice ordinaria, ACK immediato, budget 64, esecuzione sequenziale e nessun nuovo arrivo dopo il secondo gruppo. Il completamento NAPI usa il modello di `propagation.c`. DMA, origine del bit estraneo, persistenza elettrica sul silicio e cause degli incidenti fisici restano fuori dalla prova.
