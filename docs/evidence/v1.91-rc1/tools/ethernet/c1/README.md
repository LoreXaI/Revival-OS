# C1, credito TX sul driver Ethernet r4

[La patch C1](../../../../../../kernel/patches/6.12/ethernet/experiments/c1-mv643xx-native-tx-credit.patch) parte direttamente dal driver r4 di Linux 6.12.119. Rimane fuori da `series` e dalla build del firmware. L'esperimento valuta se il recupero dei descrittori TX possa lasciare spazio alle RX già assegnate al poll.

## Riproduzione

Dalla radice del repository, con Python 3, GNU patch e un compilatore C host con ASan e UBSan. Usare un percorso nuovo per preparare l'albero stock. Se è già disponibile, basta il secondo comando.

```sh
kernel/scripts/prepare-mv643xx-lab.sh "$LINUX_6_12_119_TAR_XZ" "$TREE_R4" stock
python3 -B docs/evidence/v1.91-rc1/tools/ethernet/c1/check.py "$TREE_R4"
```

Il runner verifica le impronte del driver e del completamento Linux, applica la patch senza fuzz a una copia temporanea e compila r4 e C1. Il sorgente C1 verificato ha SHA-256 `f52d4cb79ddeeee88383b229d45a50422c885685d2afd995d58a2130a643cee4`. Il confronto riusa la [fixture Orion](../irq-lifecycle/README.md#propagazione-mac-e-controller) e aggiunge prove sui ring con il vero `napi_complete_done()` estratto da `net/core/dev.c`. Anche i percorsi IRQ, poll, RX, refill, TX, link e timer provengono dal sorgente. Registri, descrittori, servizi DMA, scheduler, stack e scadenze sono simulati.

## Modifica isolata

In `mv643xx_eth_poll()` ogni callback con budget positivo può recuperare fino a 64 descrittori TX ordinari, in gruppi di 16 al massimo, condividendo il credito fra code. I due valori provengono dal laboratorio e restano da qualificare sul dispositivo. Il recupero forzato dopo la perdita di link conserva il limite del ring. RX, refill riusciti e link continuano a consumare il budget r4. Il valore residuo di `work_done` può quindi includere lavoro diverso dai pacchetti RX.

Esaurito il credito si esclude solo `work_tx` dall'insieme eleggibile e dal relativo ramo di servizio, anche quando TX e RX condividono la coda. Restano la selezione con `fls`, TX_END e le priorità fra i lavori eleggibili. Se resta solo TX rinviato, il poll restituisce il budget intero prima di raccogliere nuove cause. Il core può richiamarlo senza bisogno di un'altra IRQ. A 64 descrittori esatti, anche a ring vuoto o con il descrittore successivo posseduto da DMA, un altro poll serve a confermare che si può cancellare il bit di lavoro TX.

Il codice di riconoscimento delle cause, mascheramento, programmazione NAPI, lock, timer OOM e riarmo resta quello di r4. Cambiano la quantità di lavoro per callback, i valori consegnati al core e talvolta la cadenza dei completamenti. L'ordine locale delle operazioni permette un confronto fra le due contabilità. L'identità delle tracce per qualsiasi carico sarebbe incompatibile con questa modifica.

## Risultati offline

Per ciascuna variante si ottengono 1.750 righe Orion identiche, 1.660 casi sui ring e un controllo separato di sommario persistente. Le prove sui ring comprendono 1.620 combinazioni di budget, TX e RX con un richiamo iniziale a budget zero. Le altre 40 coprono code simultanee, TX_END, stop e risveglio della coda, ownership DMA, confine fra descrittori della stessa skb, perdita del link, OOM, cause tardive e completamenti. Le prove con un nuovo RX iniettano la causa nel registro dopo il primo gruppo di recuperi TX.

| Caso | r4 | C1 |
| --- | ---: | ---: |
| 63 TX, 16 RX già assegnati e 16 refill, budget 64, numero di poll positivi | 2 | 1 |
| 129 TX e nuovo RX, budget 8, poll del primo ACK RX | 17 | 3 |
| Stesso evento, budget 64 | 3 | 3 |
| Stesso evento, budget 128 | 2 | 3 |
| 65 TX iniziali e 32 aggiunte da 64 TX, budget 64, poll del primo ACK RX | 34 | 34 |

Il peso NAPI ordinario è 64. I valori 8 e 128 sono casi di prova. A 128 il primo ACK peggiora.

## Avanzamento e condizioni di chiusura

Nelle 1.620 combinazioni a coda singola, dopo la chiamata iniziale a zero il budget `B` è fisso e positivo. Le cause sono acquisite, i `T` descrittori TX e gli `R` descrittori RX sono pronti, ogni RX richiede un refill, le allocazioni riescono e non ci sono nuovi arrivi, variazioni del link o rifiuti del completamento. Il simulatore controlla i progressi cumulativi dopo ogni poll, lo svuotamento TX, il ripristino degli slot RX, l'assenza di cause e lavoro pendenti e un solo completamento con riarmo. Nelle combinazioni provate, includendo il poll di conferma quando si esaurisce esattamente il credito, si ottengono questi conteggi.

| Variante | Poll a budget positivo fino alla chiusura | Massimo nella matrice | Massimo di TX ordinari + RX + refill in un poll con B = 64 |
| --- | --- | ---: | ---: |
| r4 | `1 + floor((T + 2R) / B)` | 769 | 64 |
| C1 | `1 + max(floor(T / 64), floor(2R / B))` | 257 | 128 |

I massimi di durata in poll si osservano con `B=1`, `T=512` e `R=128`. Il limite per callback riguarda le unità di lavoro conteggiate. Il recupero forzato dopo la perdita di link, i tentativi falliti, TX_END e le letture MMIO rimangono fuori dalla somma. Non si ricava un limite sul tempo di esecuzione.

**RX nel registro durante TX continuo.** A differenza delle RX già acquisite, questa causa richiede una nuova lettura. Con 65 TX iniziali, budget 64 e 64 nuovi TX dopo ogni poll, il banco controlla in entrambe le versioni il recupero di 64 TX alla volta e la persistenza della causa RX. Dopo le ricariche 8, 16, 24 e 32 coincidono byte per byte stato della porta, registri, code, descrittori e buffer simulati. Il confronto esclude contatori di osservazione e limiti del banco. A parità di input e senza altre IRQ che raccolgano la causa, il modello deterministico può ripetere questo ciclo di otto poll senza servire RX. Interrompendo gli arrivi dopo 32 ricariche il ritardo è finito. I due poll successivi completano i 2.113 TX totali e una RX con relativo refill, riarmando la porta una volta.

**Sommario EXT persistente.** Il controllo avverso impone che un bit estraneo mantenga alto il sommario anche con MAIN mascherata. A ogni nuova lettura MAIN il banco verifica lo stesso stato e l'assenza di lavoro e scritture. Interrompe il primo poll all'ingresso nella lettura MAIN numero 1.024, dopo 1.023 letture EXT. Entrambe le versioni ripetono il percorso di raccolta dentro una singola callback, senza ACK, completamento o riarmo. Questo controesempio dipende dalla semantica imposta al sommario. Non identifica la causa fisica degli incidenti.

## Completamento e limiti ereditati

Con una singola TX, r4 passa uno a `napi_complete_done()` e C1 passa zero. Con impostazioni predefinite entrambe completano. Con `napi_defer_hard_irqs=1` e `gro_flush_timeout=10000` ns simulati, r4 ottiene `false` e richiede un timer, C1 ottiene `true` senza timer. Con GRO pendente e il solo timeout, entrambe ottengono `true` e solo r4 chiede di trattenere i pacchetti recenti. Con `MISSED` entrambe ottengono `false`, riaccodano il poll e riarmano comunque MAIN. Le impostazioni runtime del NAS non sono documentate in queste misure.

- Il riarmo dopo `false` contrasta con la [guida NAPI](../irq-lifecycle/napi-audit.md). Con budget zero entrambe le versioni saltano il recupero TX e il completamento. Se OOM è impostato all'ingresso cancellano il timer anche a budget zero. Un richiamo isolato può lasciare un refill pendente senza timer. Se OOM coincide con l'esaurimento del credito TX, il repoll precede la programmazione del timer e il successivo poll positivo può ritentare.
- La riasserzione di TX senza altro descrittore dopo il riarmo dà due IRQ rivendicate e un solo recupero.
- In una verifica distinta, la compilazione dei quattro oggetti ARMv5TE con e senza NETPOLL ha dato un simbolo poll di 1.348 byte per r4 e 1.420 per C1. Il simbolo IRQ misura 80 byte in entrambe. Il runner host esegue solo i test software. Il numero di poll non misura latenza, costo CPU, IRQ per MiB o sicurezza del caricamento sul NAS.
