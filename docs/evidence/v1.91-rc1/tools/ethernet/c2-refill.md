# C2, credito indipendente per il refill RX di mv643xx_eth

**Proposta da verificare offline.** Partire da [C1](c1/README.md) su Linux 6.12.119 r4. Assegnare alla porta fino a 64 tentativi di refill per callback con budget positivo, in turni da 16 al massimo. Al raggiungimento del budget RX usare il credito residuo per le code con refill pendente prima di uscire. Nessun credito aggiuntivo per i buchi precedenti. Il [modello eseguibile](check-c2-refill.py) confronta questa scelta con il solo scorporo del credito e con i riferimenti. C2 è un progetto. Le patch di firmware e il driver restano invariati.

## Riproduzione

Dalla radice del ramo sperimentale, con Python 3 e sola libreria standard.

```sh
tests=docs/evidence/v1.91-rc1/tools/ethernet
python3 -B "$tests/check-c2-refill.py"
```

Per controllare a parte il riferimento C1 sul codice estratto servono il sorgente r4, GNU patch e un compilatore host con ASan e UBSan. [Preparazione dell'albero e verifica C1](c1/README.md#riproduzione)

```sh
python3 -B "$tests/c1/check.py" "$TREE_R4"
```

Il modello riproduce la selezione del lavoro in forma ridotta. Usa ring RX da 128 slot, un contatore di TX recuperabili e bit software distinti dai descrittori e da una causa RX ancora da raccogliere. Ogni pubblicazione simulata assume una mappatura valida. Le prove con errori simulano un'allocazione fallita. Link, TX_END, DMA, sincronizzazione, registri, timer reali e costo CPU richiedono verifiche distinte. La chiamata di completamento è un evento del modello, senza simulare la decisione del core.

## Differenziale proposto

Il budget `B` viene dal core NAPI. Il peso ordinario è 64. Conservare il lavoro di link addebitato da r4 e il suo recupero TX forzato fuori credito. Nel poll C2 restano a carico di `work_done` i descrittori RX consumati, inclusi gli scarti, e il servizio di link. Tenere un contatore RX distinto per il confronto con il contratto NAPI. TX ordinario resta soggetto al credito C1. Il refill ha un terzo contatore locale alla callback. I valori 64 e 16 sono parametri di laboratorio.

1. Conservare il prologo OOM di r4. A budget zero saltare tutto il lavoro, inclusa la fase finale di refill. Restituire zero senza completare né riarmare.
2. Finché `work_done < B`, dare precedenza al link. Ricavare la maschera delle code da TX_END, RX, TX con credito e refill con credito e senza OOM. Conservare `fls` e, nella coda scelta, la precedenza TX_END, TX, RX, refill. Verificare l'idoneità anche nel ramo di servizio quando più bit condividono la stessa coda.
3. Per RX mantenere `min(16, B - work_done)`. Per il refill usare `min(16, 64 - tentativi)`. Chiamare `rxq_refill()` solo con quota positiva e OOM assente. Su r4 l'addebito è il ritorno della funzione più uno se la chiamata ha appena impostato `mp->oom`. Un ritorno breve a ring pieno consuma solo i successi. Una chiamata di conferma a ring pieno può costare CPU senza tentativi di allocazione. Contare anche le chiamate.
4. Se la maschera è vuota e rimane un bit escluso per esaurimento TX o refill, restituire `B` prima di `collect_events()`. Con OOM, i bit refill bloccati per errore non forzano da soli un altro poll. In assenza di lavoro escluso per credito conservare la raccolta r4 e la sua decisione di proseguire o completare.
5. Se `work_done == B > 0`, servire soltanto il refill pendente finché restano tentativi e OOM è assente, nello stesso ordine di coda. Non raccogliere nuove cause in questo tratto. Poi restituire `B` anche se l'ultimo slot è stato pubblicato. Il prossimo poll controllerà i bit residui. Questa fase è l'unica estensione del lavoro dopo l'esaurimento del budget ordinario.
6. In uscita breve conservare `mod_timer` se OOM, `napi_complete_done(napi, work_done)` e la scrittura MAIN di r4. Prima di ogni uscita registrare separatamente il lavoro effettivo, i crediti consumati e le ragioni del ritorno. Il valore `B` può richiedere un altro poll anche con zero RX.

L'IRQ mantiene raccolta e ACK immediati, mascheramento MAIN e `napi_schedule()`. Apertura, stop e timer mantengono le operazioni r4. La frequenza e il momento delle chiamate possono cambiare. In particolare un poll che esegue solo refill può completare con zero, mentre C1 addebita i successi. Verificare il differimento degli IRQ e GRO con il [core NAPI](irq-lifecycle/napi-audit.md), poiché il valore passato al core conta. Resta il riarmo MAIN ereditato anche dopo `false`. Correggerlo richiederebbe un differenziale dedicato.

## Arbitraggio dei casi limite

| Stato al termine del lavoro eleggibile | Uscita prevista | Origine |
| --- | --- | --- |
| Budget ordinario esaurito | Consumare soltanto l'eventuale residuo refill, poi restituire `B`, senza completare | Tratto finale proposto da C2 |
| TX escluso per credito, con RX o refill già assegnati | Servire il lavoro eleggibile, poi richiedere un altro poll se TX resta pendente | C1 |
| Solo refill pendente a quota esaurita, OOM assente | Richiedere un altro poll anche se l'ultimo turno esatto ha lasciato un bit a ring pieno | Nuovo motivo di ritorno in C2 |
| Fallimento al tentativo 64, nessun altro limite attivo | Con 63 pubblicazioni e 1 errore, consentire uscita breve e timer se la raccolta non trova altro lavoro | OOM r4, limite C2 |
| Fallimento al tentativo 64 e TX ancora escluso, con o senza budget ordinario esaurito | Restituire `B` prima del timer. Al prossimo poll positivo si può ritentare. Un ulteriore fallimento in uscita breve arma il timer | Interazione C1 e C2 con il percorso OOM r4 |
| Timer OOM già attivo, richiamo isolato a budget zero | Il prologo cancella il timer e azzera OOM. Il refill può restare pendente senza timer | Limite r4 già presente in C1 |

Il timer opera per porta a `jiffies + HZ/10`. Un errore in q7 ferma temporaneamente anche il refill di q0. L'ingresso in un nuovo poll può anticipare il retry. Il numero di tentativi è limitato per callback, senza una garanzia sulla frequenza dei retry nel tempo. Un TX ancora pendente o il nuovo limite refill possono ritardare la raccolta di un RX presente soltanto nel registro. Il modello include una causa q0 che attende un poll mentre q7 consuma la quota. La priorità fissa non garantisce equità sotto carico persistente.

## Risultati del modello e interpretazione

Primo poll con 63 TX, 40 RX già assegnati, nessun buco iniziale, budget 64 e allocazioni riuscite.

| Politica | TX | RX | Refill riusciti | Buchi in uscita | Ritorno |
| --- | ---: | ---: | ---: | ---: | ---: |
| r4 | 63 | 1 | 0 | 1 | 64 |
| C1 | 63 | 40 | 24 | 16 | 64 |
| r4 con il solo intervento refill C2 | 63 | 1 | 1 | 0 | 64 |
| C1 con solo credito refill, senza fase finale | 63 | 40 | 40 | 0 | 40 |
| C2 completo | 63 | 40 | 40 | 0 | 40 |

Il confronto r4 → C1 attribuisce lo spazio per le altre 39 RX al credito TX. Il confronto C1 → C2 attribuisce le 16 pubblicazioni ulteriori al credito refill. Il controllo su r4 con solo refill mantiene il limite TX di r4. In questa finestra il tratto finale è superfluo con C1 e credito refill.

La differenza emerge con **128 RX già pronti** e due callback consecutive da 64. Senza fase finale i buchi passano da 0 a 64 e poi a 128. Con C2 tornano a zero alla fine di entrambe. Il modello non misura quanto tempo il ring rimanga parzialmente vuoto dentro la callback. Rifornire dopo ogni turno RX da 16 potrebbe ridurre quel tempo, ma cambierebbe anche l'alternanza dei lavori nel ciclo ordinario. Va provato separatamente se la pressione sul ring lo richiede.

La matrice comprende 42.875 carichi finiti su cinque politiche, sette budget, sette quantità TX e 35 coppie valide RX e buchi iniziali. Si provano assenza di guasti e un fallimento ai tentativi 1, 16, 64 o 65 della prima callback positiva, quando raggiungibili. Ogni carico parte con un poll a zero. Il banco assume un nuovo poll positivo per ogni retry richiesto e successo delle allocazioni successive. Tutti i casi si esauriscono entro il limite di 512 callback positive. I controlli mirati esercitano anche gli stati della tabella, una coda alta e una bassa, una conferma senza allocazioni e il deficit preesistente. Il limite di 512 vale per la fixture.

## Avanzamento e arresto nel modello C2

Le prove seguenti usano una porta attiva, code segnalate correttamente, tentativi di allocazione riusciti salvo i guasti indicati e callback positive effettivamente consegnate quando richieste. I nuovi descrittori arrivano fra due callback. La raccolta può trasferire una fotografia delle RX ancora nei registri. Nel modello non arrivano altre cause dentro la stessa callback. Sono esclusi ingressi condivisi, perdite di link, riaperture, errori DMA, rifiuto del completamento e sommario EXT persistente.

### Nuovi buchi e deficit precedente

Indichiamo con `D` la somma dei buchi segnalati all'ingresso del poll e con `R` le RX effettivamente consumate nella callback. Senza errori ogni consumo crea un buco. Con il tratto finale C2, se resta un buco, il poll ha impiegato tutti i 64 tentativi. Altrimenti ha pubblicato esattamente `D + R` slot. Il modello controlla a ogni uscita positiva senza guasti la relazione

```text
D_successivo = max(0, D + R - 64)
```

Per una coda, il test `continuous_rx()` copre le **8.256 coppie** con `1 ≤ B ≤ 128` e `0 ≤ D_iniziale ≤ 128 - B`. All'ingresso di ogni callback ripresenta esattamente `B` RX pronte e 64 TX recuperabili finché il ring lo permette. I turni esatti lasciano impostati i bit software. Ogni callback deve consumare `R = B`, recuperare 64 TX e restituire `B`. Otto sequenze selezionate con budget 1, 8, 63 e 64 e deficit iniziale 0 o 64 proseguono per 4.096 callback ciascuna.

| Caso | Conseguenza della relazione, finché il ring fornisce `R = B` |
| --- | --- |
| `B ≤ 64`, nessun buco iniziale | Il deficit in uscita rimane zero. Il picco durante il poll può essere positivo. |
| `B < 64`, deficit iniziale positivo | Il deficit si esaurisce dopo `ceil(D_iniziale / (64 - B))` callback. Con budget 63 e 64 buchi servono 64 callback. |
| `B = 64`, deficit iniziale positivo | Il numero di buchi resta costante. Il modello non segue l'identità fisica degli slot. |
| `B > 64` | Ogni poll pieno aggiunge `B - 64` buchi. Con 128 slot si possono offrire solo `1 + floor((128 - D_iniziale - B) / (B - 64))` poll pieni consecutivi. A ring inizialmente pieno sono 64 per budget 65 e uno per budget 128. Poi mancano slot per ripresentare il carico richiesto. |

Per ciascuna coppia il test interrompe l'offerta e controlla lo svuotamento. Per `B ≤ 64` verifica anche che, una volta raggiunto il deficit costante, si riproduca lo stesso stato all'ingresso della callback successiva. Le 4.096 iterazioni costituiscono un orizzonte di regressione. La conclusione sul ciclo dipende dalla ripetizione dello stato completo con la stessa regola deterministica di alimentazione.

### Limiti per callback e arresto dopo l'ultimo arrivo

Per `N` code il modello controlla i limiti di 64 TX, `B` RX e 64 tentativi di refill, incluso il fallimento. Controlla inoltre fino a `N + 4` chiamate di reclaim, `2N + ceil(B / 16)` chiamate RX, `2N + 4` chiamate refill e due raccolte. I turni completi consumano la quota, i turni brevi cancellano un bit o bloccano il refill per OOM. Una raccolta può assegnare RX alla fine del primo insieme di lavori, la successiva trova i registri vuoti. Questi limiti sulle chiamate dipendono da tale restrizione del modello. Sul MAC una causa può riapparire durante il poll.

Dopo l'ultimo arrivo, con budget fisso positivo e risorse disponibili, `drain()` verifica il seguente valore intero.

```text
V = TX recuperabili + 2 × RX pronte + buchi
V_inizio - V_fine = TX recuperati + RX consumate + pubblicazioni
```

Le RX pronte includono quelle ancora da assegnare, purché segnalate. Il fattore due copre sia il consumo sia il successivo refill. Ogni ritorno pari a `B` consuma `B` RX oppure esaurisce almeno un credito di 64 operazioni riuscite. Quindi diminuisce `V` di almeno `min(B, 64)`. Un'uscita breve deve aver azzerato il lavoro e i bit residui. Entro `floor(V_iniziale / min(B, 64)) + 1` callback si arriva alla chiamata di completamento, inclusa al più una conferma finale vuota. La prova richiede che ogni repoll richiesto sia servito, senza altre cause né errori.

Il test `idle()` esercita le 64 combinazioni dei bit residui TX, RX e refill su q0 e q7 con ring senza lavoro. Tutte completano al primo poll con budget 1. Sei carichi misti con otto code, 512 TX, 64 RX e 64 buchi per coda verificano il limite ai budget 1, 8, 63, 64, 65 e 128. Sono comprese RX ancora da assegnare. Ulteriori casi isolano il poll di conferma al confine dei crediti.

### Fallimenti ripetuti e retry

In `retries()` q0 ha una RX assegnata e q1 ha 65 TX e 65 buchi. La prima allocazione fallisce per 256 callback consecutive. Il primo ritorno pieno per TX causa un repoll diretto. Le altre 255 callback armano il timer e il test consegna esplicitamente ciascuna scadenza, compresa quella che precede la prima allocazione riuscita. Durante i guasti restano 66 buchi. Tornate disponibili le allocazioni, due poll ripristinano rispettivamente 64 e 2 slot e il secondo completa. Una seconda sequenza da 128 buchi fallisce due volte al tentativo 64, lasciando 65 e poi 2 buchi. L'ultimo retry li riempie.

Il test non assume avanzamento durante OOM permanente. Se il timer non scade, un richiamo a zero lo cancella o il core non consegna un poll richiesto, il recupero appena descritto non è garantito. Le scadenze simulate non misurano il tempo di attesa.

### Controesempi con traffico continuo

Il test `cycles()` osserva ciascuna delle tre sequenze per 4.096 callback a budget 64. Dopo la prima iterazione confronta a ogni passo conteggi, cause raw, bit di lavoro di tutte le code, OOM e timer, prima del poll e dopo il reintegro. Ritrovare esattamente lo stesso stato con identica alimentazione rende ripetibile il ciclo nel modello.

| Offerta continua su q7 | Lavoro su q0 | Esito durante il ciclo |
| --- | --- | --- |
| 64 RX a ogni ingresso | Una RX già assegnata e un buco | q7 consuma sia il budget RX sia il credito finale di refill. RX e buco di q0 restano pendenti. |
| 64 TX a ogni ingresso | Una RX già assegnata | La RX di q0 viene servita e rifornita al primo poll. |
| 64 TX a ogni ingresso | La stessa RX ancora nel registro | Ogni ritorno per credito TX precede la raccolta. La RX di q0 resta in attesa. |

Il reintegro non forza nuove IRQ. Un ultimo lotto è già presente quando l'offerta si interrompe. Due callback ulteriori completano ciascun caso. **L'avanzamento della porta non implica quello di ogni coda.** Per garantire il servizio di q0 servono occasioni in cui le code superiori lascino budget e credito disponibili. Per le cause raw serve anche una raccolta effettiva. Se il carico non concede queste occasioni, C2 da sola non offre quella garanzia.

## Proprietà dei descrittori e vincoli DMA

Per coda e con ring stabile, `D = rx_ring_size - rx_desc_count` misura gli slot da ripristinare. A ogni poll deve valere `D_fine = D_inizio + RX_consumati - refill_pubblicati`, con `0 ≤ D ≤ rx_ring_size`. Il bit software di refill può restare impostato dopo un turno esatto anche con `D = 0`. Distinguere il bit dal deficit reale. All'apertura r4 chiama il refill con `INT_MAX`. Un fallimento iniziale può impostare OOM senza impostare il bit di lavoro della coda. Il modello parte da buchi già segnalati. L'apertura parziale richiede un controllo dedicato.

Il differenziale di credito usa gli helper r4 invariati. In una verifica distinta della durata delle mappature occorre controllare questi punti di Linux 6.12.119 in `drivers/net/ethernet/marvell/mv643xx_eth.c`.

- In `rxq_process()` leggere l'ownership prima dei dati, rispettare `rmb()` e smappare una sola volta sul dispositivo padre con direzione `DMA_FROM_DEVICE` e dimensione originale. Ogni consumo libera uno slot, inclusi i frame scartati.
- In `rxq_refill()` preservare allineamento cache, taglia multipla di otto, due byte aggiunti dal MAC, ordine fra indirizzo, taglia, SKB, barriere e cessione dell'ownership. Il codice r4 incrementa conteggio e indice **prima** di `dma_map_single()` e non controlla `dma_mapping_error()`. La contabilità di successi è valida solo se le mappe riescono. Un errore DMA non è rilevabile dal solo flag OOM.
- In `rxq_deinit()` r4 libera le SKB rimaste senza esplicita smappatura dei buffer RX. Prima di proporre l'adozione occorre qualificare separatamente mappa fallita, indice invariato, rilascio della SKB, nessuna pubblicazione invalida, wrap, apertura parziale, stop e riapertura con una smappatura per ogni mappa riuscita. Tenere separati correzione e confronto sul credito. La [fixture di refill storica](refill/check.py) dipende dai simboli della vecchia serie e va adattata per esercitare l'effettivo codice r4/C2.

## Confine con C3 e condizioni di adozione

Con 64 buchi iniziali, 64 RX e 64 pubblicazioni per callback il modello conserva 64 buchi per otto callback consecutive. Con budget superiore a 64 anche il nuovo debito può crescere. Una successiva C3 potrà valutare un turno extra limitato al deficit reale all'ingresso, oppure una selezione più equa. Variare una sola regola per volta. Le politiche di rotazione, differimento per coda e recupero dei [precedenti ETH-02 ed ETH-04](../../kernel-mv643xx-experiment.md) restano fuori da C2.

Al peso ordinario una callback C2 può sommare 64 TX, 64 RX e 64 tentativi di refill. Un budget piccolo può comunque consentire entrambi i crediti ausiliari per intero. I limiti riguardano operazioni eterogenee e non fissano una durata massima. Restano fuori il reclaim forzato, i kick, i controlli di ring pieno e le riletture di cause, compreso il [sommario EXT persistente](c1/README.md#limiti-ereditati).

Prima della selezione per un banco fisico servono codice estratto e verificato contro queste previsioni, build ARM con diagnostica spenta e accesa, prove NETPOLL, confronti di sequenze IRQ/ACK/NAPI e verifica DMA dedicata. Misurare separatamente per coda debito iniziale e finale, picco, chiamate, tentativi, pubblicazioni, fallimenti, retry, poll senza progresso, motivi sovrapposti di repoll, esiti di completamento e riarmi. Confrontare C1 e C2 a parità di carico e osservatori, includendo RX sostenuto e bidirezionale, poi SMB/NFS. Rapportare CPU, softirq, IRQ e riarmi ai MiB utili verificati sugli stessi estremi. Valutare anche durata dei poll, scarti, overrun, pause applicative e costo della diagnostica. Debito crescente, regressioni dei servizi, errori DMA, arresti della guardia o integrità incerta escludono l'adozione. Il modello da solo non qualifica alcuna immagine.
