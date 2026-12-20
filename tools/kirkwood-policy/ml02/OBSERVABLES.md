# ML-02 · osservazioni causali e due euristiche senza addestramento

[Selector](online.py) decide all'ingresso del poll, nello stesso motore C2.
Le azioni sono terne di crediti massimi TX, RX e refill. Il profilo ordinario
è `BASE = (64,64,64)`. Le due cadenze condividono regole e soglie. Sono
ipotesi sperimentali host. La loro efficacia richiede un confronto a ciclo
chiuso a domanda e stato iniziale uguali.

## Cronologia e segnali

Ogni istanza appartiene a un replay. L'interfaccia riceve lo storico K5
append-only, l'istante corrente e i crediti già in uso. Un cursore consuma al
massimo una volta ciascuna callback conclusa. Alla prima voce senza uscita
o con uscita successiva a ora si ferma prima di leggere stato e lavoro.
Lo storico precedente al cursore non viene riletto. Gli aggregati riguardano
solo le conclusioni già disponibili alla decisione successiva. L'ultima
callback prima della fine di una prova può quindi rimanere fuori dai conteggi.
L'assenza di callback future non è un segnale.

| Segnale | Origine, operazione e limite |
|---|---|
| TX, RX e refill | Somme di `delta.tx`, `rx` e `refill`. Lavoro concluso, senza lettura dei ring. |
| TX segnalato | Conteggio del flag software `state.work_tx` visto all'ingresso delle callback concluse. Non indica quanti descrittori siano pronti. |
| Pressione TX | Numero di poll con almeno 64 TX e `returned == 64`. Il ritorno a budget indica richiesta di altro lavoro. Anche RX o refill possono averla causata. |
| Possibile ritardo TX | Conteggio dei casi con flag TX, 128 TX, repoll e 1–16 RX. È un indizio di esaurimento del credito con poco RX, senza misura dell'attesa effettiva. |
| Debito refill | `state.holes + delta.rx − delta.refill`. Memorizziamo ultimo e massimo. K5 sottrae solo gli slot pubblicati. |
| Variabilità | Somma delle differenze assolute fra TX e RX di poll consecutivi, separatamente. La prima osservazione dopo avvio o guasto non ha predecessore. Include il salto dalla finestra precedente. |
| Tempo e frequenza | Somma di uscita meno ingresso, inclusa eventuale prelazione. Nelle finestre non vuote `count × 1000` stima poll conclusi al secondo su 1 ms. |
| Sicurezza | Flag OOM precedente e delta di allocazioni fallite, mappe fallite, stallo o drop. Il drop sintetico è un allarme del replay. La disponibilità di un contatore equivalente sul ferro va verificata. |

Non si ricava la frequenza IRQ dai poll, dalle richieste di repoll o dai
nanosecondi di sovrapposizione. La callback K5 non fornisce un conteggio
affidabile degli ingressi IRQ Ethernet osservati in quell'intervallo. Il
selettore non usa la cronologia Orion, la linea, l'istante di MAIN, lo stato
hardware del MAC, gli arrivi, gli identificativi, il carico nominato, i semi,
i costi sintetici, gli esiti futuri o il tempo residuo. Non legge registri.
Il tempo aggregato, i conteggi cumulati e la variazione restano diagnostica,
senza soglie apprese.

## Quando si decide

- `callback` valuta ogni callback normale conclusa alla successiva entrata.
- `window` attribuisce ogni callback per intero all'intervallo di 1 ms
  contenente la sua uscita. Gli intervalli sono aperti a sinistra e chiusi
  a destra, con zero assegnato al primo. La valutazione avviene al primo
  ingresso dopo la chiusura, anche se ritardato da inattività. Una finestra
  parziale resta in accumulo. Non viene creato un timer. Le finestre vuote
  interrompono la serie dei voti, senza contare come campioni né imporre
  cambi durante il silenzio. Un credito può quindi restare attivo durante
  una pausa.

Servono due proposte consecutive identiche, diverse dal profilo corrente,
per cambiare terna. L'istanza parte con BASE qualificata. Dopo ogni cambio
occorrono almeno tre nuovi campioni non vuoti prima di un altro cambio.
La permanenza si conta per callback o per finestre, senza promettere un
intervallo minimo di tempo fisico fra due scritture. Un ritorno al profilo
corrente cancella il voto precedente.

Un allarme già osservato prevale subito alla decisione successiva, anche
entro una finestra parziale. Impone BASE, azzera voti, permanenza e aggregati
e scarta il campione compromesso. Un allarme ancora presente può ripetere
il ritorno. Nessuna decisione annulla un errore già avvenuto. Se lo stallo
impedisce la fine del poll o manca un'altra entrata, il selettore non può
intervenire. Un replay con tempi invertiti, storico troncato o conteggi
impossibili viene respinto.

## Regola comune

Per un campione di N callback concluse si propone TX 128 quando più della
metà indica pressione. A TX 128 si mantiene il credito anche con almeno un
terzo di poll in pressione e almeno 48 TX medi per poll. In assenza di tali
condizioni si propone TX 64. Si propone refill 128 se restano almeno 16
slot di debito alla fine del campione, mantenendolo fino ad azzeramento
quando è già attivo. Altrimenti si propone refill 64.

RX resta 64. Si propone 32 solo con TX 128 già in uso, pressione confermata,
oltre metà delle callback con possibile ritardo TX, picco RX non superiore
a 16 e nessun debito osservato nel campione. L'ipotesi è contenere il lavoro
RX prima del prossimo tentativo TX quando le ricezioni precedenti erano
leggere. Una raffica improvvisa potrebbe peggiorare l'RX durante la permanenza.
Il credito non supera mai il budget del chiamante. Il motore conserva
la semantica del repoll quando si esaurisce il limite RX interno.

## Contabilità e controlli

Il costo logico è costante per callback elaborata e per campione valutato.
Lo storico appartiene già al motore. Il selettore mantiene due aggregati
di dimensione fissa e il precedente paio TX/RX. Nessuna scansione del ring
o MMIO aggiuntivo, nessuna allocazione proporzionale alla durata del replay.

- `observed` conta le conclusioni consumate, comprese quelle con allarmi.
  Un record normale richiede due timestamp, tre campi di stato software
  e otto campi delta. Si aggiornano nove somme o contatori di servizio,
  due massimi e il debito. Con un predecessore si aggiungono due differenze
  assolute e due somme. La finestra richiede anche il calcolo del suo indice.
- `checks` conta i campioni normali non vuoti valutati. Ciascuno richiede
  confronti e prodotti interi per le proporzioni, un confronto della terna
  e l'aggiornamento dei voti e della permanenza. Contare le sole valutazioni
  sottostima il costo delle finestre, che aggregano comunque ogni callback.
- `changes` conta transizioni effettive, comprese quelle di sicurezza.
  `fallbacks` conta le decisioni di emergenza anche se BASE era già in uso.
  Le due quantità possono sovrapporsi. Il profilo ordinario non incrementa
  da solo `fallbacks`.

Queste unità permettono di applicare separatamente un costo per ingresso,
osservazione, valutazione ed effettiva transizione. Il selettore non aggiunge
automaticamente costi al clock simulato. Una stima dei cicli reali richiede
misura dedicata, in particolare per orologio, sincronizzazione dei contatori,
disponibilità del flag e accesso agli errori senza letture hardware ulteriori.

Dalla directory `tools/kirkwood-policy` eseguire i soli [test mirati](test_online.py)
con `python3 -B -m unittest -v ml02.test_online`. Comprendono uno storico
parziale inaccessibile, limiti temporali, voti, guasti e una raffica sintetica
attraverso il motore.
