# TCP-CREDIT-02 · Cosa trasferire da ICTCP

**Mantenere REF su H3.** TCP-CREDIT-01 dimostra che si può intervenire sul credito
di una sessione esistente. Resta da dimostrare la presenza del problema specifico
che giustifica il controllo coordinato di più finestre.

## Meccanismo verificato

Wu, Feng, Guo e Zhang, [ICTCP, ACM CoNEXT 2010, §§2–5](https://sigcommconfs.hosting2.acm.org/co-next/2010/CoNEXT_papers/13-Wu.pdf).
Il problema è la saturazione della coda sull'ultima tratta quando molti mittenti
sincronizzati convergono sul ricevitore. Conta l'ultimo completamento.

* Per interfaccia si alternano misura del traffico totale e concessione degli
  incrementi entro `max(0, 0,9 C − traffico)`. La durata di ciascuna fase è
  l'RTT medio ponderato per traffico. Ridurre una finestra non ricrea quota.
* Sotto 2 ms di RTT, ogni connessione decide su ACK già dovuti a intervalli
  di almeno due RTT. Confronta la velocità filtrata con il massimo fra questa
  e finestra/RTT. Scarto relativo entro 10% o MSS/finestra ammette crescita
  con quota, prima raddoppio poi al più un MSS. Oltre 50% per tre RTT si
  sottrae un MSS rispettando il bordo destro e il minimo di due MSS.
  Con quota sotto 20% della capacità interviene anche l'equità fra flussi.
* Il filtro Windows misura l'RTT con timestamp a 100 ns.
  [Nel confronto a quattro mittenti da 256 kB, §6.1](https://sigcommconfs.hosting2.acm.org/co-next/2010/CoNEXT_papers/13-Wu.pdf),
  prima del collasso, TCP raggiunge 879 Mbit/s e ICTCP 607.

## Confronto con Revival 1.91

I risultati seguenti provengono da [history](../history/README.md) e dal
[riduttore ARM926](../guest/reduce.py). Il guest usa combined-8 `464d73db`.
Le misure storiche GE1 appartengono alla DIAG v2. La RC2 `67d1d758`
fornisce il contesto a riposo.

| Ipotesi | Controprova e conseguenza |
|---|---|
| Le repliche indicano collasso da incast | GE1 diretto, i3 singolo, 12 dosi FULL, 279 repliche, 279 DSACK, zero RTO. Le raffiche sono sullo stesso flusso. Le due porte RX di ETH-06 84a condividono la CPU, ma hanno ultime tratte distinte. Il duplex GE0 usa due versi. Nessuna serie isola il riempimento di una coda comune da più mittenti. |
| Basta iniziare con poco credito | In wire1, I8 riduce il SYN-ACK da 65.160 a 11.584 B con identici primi 5.792 B osservati. W64 cambia la scala da 5 a 1. Sono controlli di apertura, non implementazioni ICTCP. |
| Il consumo applicativo scandisce le decisioni | Durante la pausa C1 ha zero aggiornamenti su 32 selezioni della finestra. C2 applica il limite interno 178 volte su 184 selezioni. Questi contatori indicano occasioni nel kernel. Solo la traccia prova le offerte effettive e il credito precedente resta spendibile. |
| Limitare il flusso migliora il servizio | Con C2 a 64 KiB il p99 del concorrente migliora di 245 e 215 µs, entro 3.948 µs A/A. Il completamento del fondo si allunga di 60.916 e 22.303 µs, oltre 7.074 µs A/A. Su NFS WRITE persistente anche nf3 e nf4 senza cattura impiegano di più con C1 e C2 rispetto a entrambe le REF adiacenti, incluso fsync. |
| La capacità di porta descrive il collo di bottiglia | A 1 Gbit/s la soglia del 90% equivale a 107,29 MiB/s lordi. La COPY supervise-event/0 supera 110 MiB/s utili a regime. La FULL scende intorno a 75 con il verificatore. In quest'ultimo caso il core può saturarsi mentre la porta ha ancora margine. Non usare la banda utile come misura del traffico totale. |

## Criterio di riapertura

Conservare il principio di valutare il lavoro aggregato prima di concedere
incrementi, separando la disponibilità della porta dalla capacità del core.
I tempi osservati in ricezione sul Ryzen non misurano il ritorno degli ACK
verso H3. Una decisione a RTT richiederebbe una misura locale affidabile
anche con traffico unidirezionale. Il modello a due flussi serializza prima
della ricezione e non ricostruisce lo switch a monte.

Riaprire solo con evidenza di trasferimenti sincronizzati da più peer verso
la stessa porta e di un peggioramento ripetibile dell'ultimo completamento.
Confrontare con avvii sfalsati a identica domanda, poi con un mittente solo.
Separare scarti dello switch, perdite RX locali, ritardi applicativi e RTO.
Un eventuale limite coordinato deve ridurre la coda finale senza rallentare
il flusso singolo e senza arretrare il bordo destro. Nessun costo fisico
del filtro Windows è trasferito al Feroceon. La prova attuale lascia aperto
l'incast autentico e chiude l'adozione generalizzata sulla candidata.
