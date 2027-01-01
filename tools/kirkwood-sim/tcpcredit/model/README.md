# TCP-CREDIT-01 · ciclo chiuso di sensibilità

**Preselezione favorevole a REF.** Con le ipotesi e le tolleranze di
[PLAN.md](PLAN.md) nessuna alternativa supera i vincoli in entrambe le
fasi. Vale anche per la riserva. Non si può escludere un effetto su
carichi diversi. Il modello non giustifica una regola appresa.

Da `tools/kirkwood-sim` in experimental/kirkwood-sim, senza rete o guest,
usare una cartella nuova. Nessun pacchetto Python esterno.

```sh
python3 -B -m unittest tcpcredit.model.test_loop
python3 -B -m tcpcredit.model /percorso/nuovo
```

`screen.json` riassume apertura, prima fase e selezione bilaterale.
`model.json` mantiene gli input per caso, entrambe le fasi,
conteggi per flusso e lavoro residuo. I gruppi initial, comparisons e
reserve sono sintetici. Le sole misure importate sono i controlli di
scala da H3 e la quiete RC2. Impronte in sources. I tempi sono interi in
ns a meno di unità dichiarata nel campo. L'istante zero è l'avvio
dei dati, esclusi i tempi di connessione. decision_ns ed effect_ns sono
relativi al cambio del profilo a 20 ms. Il secondo è il primo arrivo di
un ACK la cui finestra è cambiata rispetto al calcolo libero nel medesimo
stato. Un null indica assenza dell'evento. first_native_ack_arrival_ns
è il tempo assoluto del primo ritorno senza limite dopo un effetto.
drain_ns va dall'ultimo invio al termine, query comprese. I dati ancora
da inviare, da consegnare a TCP e da leggere a 55 ms sono in
remaining_at_55ms. Il tempo completo del fondo è done_ns.

## Riutilizzo e ipotesi

* Slot Ethernet da SIM-07C, MTU 1500, MSS 1.448 con timestamp, 12.304 ns.
  Come in G13 l'invio dipende dai ritorni. Qui il bordo avanza con
  l'ACK, il consumo e la scala, con un tetto cwnd iniziale di 10 MSS,
  raddoppio per byte confermato fino a 512 MSS. Nessun riuso degli
  istanti storici di invio. La dose finita di 8 MiB è disponibile
  dall'inizio e si divide in parti uguali nel doppio. Una sola linea,
  selezione circolare, ultimo segmento occupa uno slot. Le unità da
  64 KiB sono traguardi di consegna sullo stream. Il mittente attende
  credito per MSS pieni salvo coda. Non modella il persist timer.
* DMA dopo uno slot aggiuntivo. Ring RX128, inizio NAPI dopo 250 µs
  arrotondati a slot, 64 pacchetti per servizio, refill idealizzato.
  Un ACK cumulativo per flusso servito per poll, raggruppato per ipotesi,
  più le possibili riaperture da cleanup. Il caso defer verifica anche
  il confronto con l'ultima finestra di __tcp_ack_snd_check, il successivo
  consumo e timer di 40 ms, con quickack semplificato in apertura.
  Mancano l'esatta coalescenza, le soglie quickack, il backlog del socket,
  il lavoro TX e il doppio anello fisico.
* I 120 µs per verso sono ipotetici. longer_path li sostituisce con 350 µs.
  Nessuna trasposizione della periodicità del Ryzen ricevente.
  Nella riserva holdout due flussi, 300 µs per verso, blocco ACK
  di 2,2 ms e pressione CPU/lettore. loss e group tolgono uno o quattro
  segmenti originali. group riordina anche un altro segmento.
  Ogni buco o scarto riceve un nuovo invio a 20 ms dal difetto, costo
  della linea compreso, con riordino per sequenza. È un oracolo di
  recupero sintetico. Non rappresenta il rilevamento della perdita,
  CUBIC, RACK, DSACK, TLP o RTO. overload forza overflow e può premiare
  molto il limite in base a questa sola ipotesi. Mai usarlo come
  previsione di beneficio o probabilità di replica.
* Capacità utile iniziale 64 KiB con rapporto 1/2, massimo 2 MiB.
  Per i flussi già caldi si ipotizzano 512 KiB e cwnd a regime.
  I cambia il SYN e W può cambiare anche la scala. Prima ricezione
  modellata come riscrittura del clamp, tranne cold_slow. Restano le
  riscritture per crescita. S è una riduzione del clamp a 20 ms,
  R indica richiesta SO_RCVBUF prima dell'apertura con crescita
  bloccata. Sono controprove semplificate, da confrontare col guest.
  Soglia di crescita approssimata per segmento, stima RTT costante dal
  primo intervallo (due tratte più moderazione), zero sotto 1/16 o MSS
  quando poco spazio. Il selettore conserva il bordo già concesso,
  incluso l'allineamento. Zero e riapertura provati separatamente al
  bordo esatto in test_loop.py. Le serie a MSS interi possono lasciare
  un residuo minore di MSS che blocca l'invio senza annunciare zero.
* Profilo ipotetico fornito gratis da 20 a 55 ms, C1 lo campiona al primo
  avanzamento ammesso dal filtro RTT, C2 alla selezione. Entrambi
  rinunciano al limite dopo il disarmo. stale simula un produttore che
  pubblica esplicitamente il disarmo a 25 ms. Non dimostra scadenza
  automatica del prototipo ARM. Il modello usa stato per flusso,
  senza collisioni degli slot sperimentali. Il limite è per socket.
  Le varianti W/I/S/R sono indipendenti dai comandi C1/C2.
* Core singolo con continuazioni non interrompibili per singolo lotto.
  Priorità all'impulso esterno, poi ai poll, alle query e alla lettura
  per blocchi di massimo 16 KiB. 144 richieste sensibili a distanza
  di 400 µs con fase 0 o 193 µs. I due ordini invertono anche la
  successione delle varianti. I confronti sono deterministici a
  stato pulito. La dispersione fra fasi non è rumore misurato.
  pulse inietta 650 µs ogni 8 ms nel tratto conteso, dirty ipotizza
  8 µs per KiB supplementari in quel tratto, deficit 7,5 µs per KiB
  sempre. pause blocca il lettore per 12 ms all'attivazione. Ciò
  esplora un costo di servizio senza modellare pagine, I/O NFS,
  allocazione, RAID o reclaim in dettaglio.
* Ordine di grandezza di processo COPY/FULL dal GE0 DIAG v2 con LCD-EVENT
  e supervisore C, 256 MiB supervise-event/0 e /2. Si ripartisce
  l'inviluppo misurato fra pacchetti e copia usando il prezzo SIM-07 high
  per pacchetto, più un costo ipotetico per poll dalla voce IRQ della
  stessa tabella. Non è attribuzione fisica di softirq. Il confronto
  di scala riusa il costo di ingresso, quindi è interno. A 256 MiB
  il modello dà 112,14 / 76,68 MiB/s contro 110,34 / 75,05 fisici,
  ma il p99 FULL è 0,935 ms contro 1,303 ms. Non è calibrato per
  selezionare piccoli scarti di latenza sul silicio. Quiete RC2
  solo contestuale, nessuna somma o sottrazione a carico.

## Discriminanti

Nell'impulso di 650 µs il p99 delle query migliora di 172 e 98 µs con C2
a 64 KiB, ma la lettura finisce 837 e 738 µs dopo REF. Sul percorso più
lungo la stessa variante ritarda la conclusione di circa 13,9 ms in
entrambe le fasi. Con lettore fermo per 12 ms l'effetto sul primo ACK di
C2 appare a +0,375 ms nella prima fase, contro +13,085 ms per C1.
Il credito già concesso mantiene il picco di coda vicino al riferimento.
Nella riserva a due flussi il p99 delle query migliora di 76 µs nella
prima fase e di zero nell'altra. Non ci sono etichette causali affidabili
per C3, né una giustificazione per applicare un limite a tutti i socket.

## Addendum · addestramento offline per direzione

```sh
python3 -B -m tcpcredit.model.learning /altra/cartella/nuova
```

`learning.json` contiene le cinque selezioni e i digest delle serie complete
rigenerabili. RX usa lo stesso anello con entrambi i timer, che in questa
controprova riguardano il solo pacing del mittente locale. TX e duplex
confrontano un risveglio ideale HR al primo slot utile e un estremo HZ100
in cui ogni attesa di pacing deve arrivare al tick successivo alla scadenza,
senza alcun callback alternativo. Questo estremo di sensibilità non è una
misura dello stack H3. L'originale RX si riproduce byte per byte con
`tx=None`.

Ogni direzione usa gli stessi otto casi applicativi di sviluppo e le
stesse sei controprove escluse dall'addestramento. L'unità è l'intero
scenario, con entrambe le fasi. La riserva principale holdout cambia
congiuntamente ritardo di percorso (300 µs per tratta), temporaneo blocco
ACK (2,2 ms), CPU (460 µs) e pressione del lettore (5 µs in più per KiB),
con due ricevitori quando è presente RX. Le altre cinque controprove sono
stress, non cinque osservazioni indipendenti. Alcune coincidono per TX
puro, ad esempio defer che riguarda il solo ricevitore locale. I profili
sono astrazioni delle pressioni considerate da MEM, SIM-07C, ETH-06 e
ASYM-01. In assenza di interventi accoppiati sui sistemi fisici, non sono
etichette ricavate direttamente dai loro esiti. La periodicità degli ACK
resta sintetica.

Per ciascuna cella si consegnano 8 MiB per verso, inclusi i residui.
In duplex i due versi condividono la CPU e alternano la produzione TX
con il consumo RX quando entrambi sono pronti. Link separati per verso.
Un solo mittente locale, credito remoto ipotetico di 512 KiB, TSQ per
byte invece di truesize esatto, tetto conservativo di 255 segmenti per
due descrittori a segmento, TSO massimo 20 segmenti (sensibilità storica)
e autosizing da SIM-07C `half.limits`. Il rilascio del lotto è idealizzato
a fine serializzazione. L'ACK arriva dopo altre due tratte, con ritardo
addizionale sui difetti sintetici. Le perdite TX sono astratte da
blocco in ordine di 20 ms, senza predire le azioni di recupero. Si
riutilizza come scala il costo di processo GE0 TX di 2,304 ms/MiB,
con altri 3 µs per lotto per ipotesi. La funzione di pacing stima il
prossimo istante dai byte divisi per la velocità con sconto massimo
pari a metà intervallo. Dal decimo segmento la politica può agire
sull'intero lotto. Si ipotizza la ripresa del rate a 250 MB/s al primo
ACK dopo il ritiro. Lo stato di pacing rimane sul socket, quindi il
tentativo successivo può ancora incontrare la temporizzazione. Non
sono simulati gli eventi del qdisc o la politica completa del mittente.
Il regolatore Marvell e EJP restano riferimenti futuri senza effetto
nel modello.

Le scelte di stadio sono confronti distinti. In apertura si confronta
la costante 8 MSS RX e 4 MSS TX con i valori iniziali REF, senza
assegnare l'RTT futuro alla decisione. Alla prima richiesta di una
connessione già calda si verifica una costante attiva per 5 ms,
128 KiB RX e 96 MiB/s TX. A regime l'evento sintetico a 20 ms
sceglie in `actions`, coppie di KiB RX e MiB/s TX dove zero è libero.
Una costante ottimizzata, una regola manuale (64 KiB, 96 MiB/s, secondo
verso) e un albero intero con potatura a profondità 0 o 1 competono
sulle stesse coppie. Il ritiro è a 55 ms o a 25 ms nel caso stale.
Il costo di pubblicazione e classificazione è assunto nullo per favorire
la proposta. Le decisioni iniziali non vengono concatenate se già
dominate.

Per ogni azione l'algoritmo massimizza il numero di guadagni che
soddisfano tutti i vincoli del piano. Punteggio +1 se migliora il
p99 delle query in entrambe le fasi, 0 se indistinguibile e −100
per una regressione superiore alla tolleranza anche in una sola
fase (p99, massimo delle query, durata totale o per verso, p99 dei
traguardi oppure aumento degli scarti). Soglie candidate sui tre
interi in `x` al momento della variazione, in KiB, coda corrente
e byte letti dal primo flusso RX e dati locali TX non confermati.
Il replay esige ingressi identici fra azioni prima dell'intervento.
Nessun dato del mittente remoto, del futuro o della causa nascosta.
Ogni foglia deve conservare almeno due famiglie e la stessa decisione
per le due fasi del singolo caso. Un pareggio conserva il ramo più
semplice, con REF per primo. La regressione `test_selects_separable_policy`
controlla la capacità di apprendere una soglia su dati discriminanti
e di ritirarla se instabile.

Tutti e cinque gli addestramenti potano alla costante REF. Nessun
guadagno a regime supera il filtro complessivo. Il vantaggio isolato
dell'apertura RX sotto overflow è un caso della riserva e non giustifica
riadattamento. Esempio nella prima fase TX sul carico regular, 8 MiB e
query. L'azione a 96 MiB/s porta il p99 delle query da 84,752 a
77,040 µs con timer HR, sotto la sensibilità di due slot, mentre TX
finisce in 75,642 ms contro 71,483 ms. Dopo il ritiro rimangono 83
lotti gestiti con pacing nella sensibilità HR. Con solo tick e nessun
altro risveglio il tempo sale a 2.020,338 ms, valore condizionale
dominato dai 200 armamenti del timer. L'esito raccomanda di lasciare
il socket nativo. Per provare un ritorno completo servirebbe anche
l'attestazione del percorso senza pacing, per esempio su una connessione
nuova.
