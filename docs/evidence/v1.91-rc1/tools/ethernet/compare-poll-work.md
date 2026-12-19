# Confronto del lavoro per poll

Dalla radice del ramo sperimentale, il confronto fra r4, C1, C2 e l'ipotesi C3 usa Python 3 e la libreria standard. L'opzione `--tree` aggiunge i contatori raccolti nel banco sui ring, compilato con gli estratti r4 e C1, GNU patch, ASan e UBSan. [Preparazione dell'albero stock](c1/README.md#riproduzione)

```sh
tool=docs/evidence/v1.91-rc1/tools/ethernet/compare-poll-work.py
python3 -B "$tool" > poll-work-model.tsv
python3 -B "$tool" --tree "$TREE_R4" > poll-work.tsv
```

Il TSV separa due fonti.

| Fonte | Contatori |
| --- | --- |
| `poll-model` | Callback, raccolte di cause previste dal modello, richieste di completamento, tentativi di allocazione, TX, RX, refill, lavoro massimo per callback, attesa e lavoro rimasto pendente. |
| `ring-source` | Callback, letture e scritture MMIO intercettate, acquisizioni del lock TX nel banco, scritture di riarmo MAIN, tentativi di allocazione e operazioni sui descrittori dei percorsi stock e C1 estratti. |

Un campo vuoto indica che il banco non rileva quella metrica. Il modello C2/C3 non esegue il codice MMIO o di sincronizzazione. Una richiesta di completamento nel modello non equivale a un riarmo hardware. Nel banco a estratti i contatori MMIO includono la prima consegna IRQ e tutte le callback fino alla quiete. Le righe modellate partono con il lavoro già assegnato, salvo il controllo con RX ancora nel registro. I due banchi usano gli stessi numeri di descrittori nei casi `mixed` e `rx-full`.

`peak_tx_rx` è il massimo di descrittori TX e RX serviti in una callback. `peak_work` aggiunge i tentativi di refill alla stessa somma. Le classi di lavoro restano distinte perché un tentativo di allocazione può avere un costo diverso da un reclaim. Nel modello, l'attesa va dall'ingresso in coda al servizio, espressa in callback e distinta dall'età del più vecchio lavoro ancora pendente a fine prova. Il modello usa ordine FIFO all'interno di ciascuna classe della coda. La domanda RX è identica fra le politiche, mentre l'ammissione può variare in base agli slot disponibili. Le metriche non rappresentano tempi di esecuzione o cicli ARM.

## Evidenze

| Carico nel modello | r4 | C1 | C2 | Ipotesi C3 |
| --- | ---: | ---: | ---: | ---: |
| 63 TX e 40 RX, poll fino alla quiete | 3 | 2 | 1 | 1 |
| 128 RX, poll fino alla quiete | 5 | 5 | 3 | 3 |
| 512 RX offerti in otto callback, 64 buchi all'inizio, RX serviti | 256 | 256 | 512 | 512 |
| Stesso carico, tentativi di refill | 256 | 256 | 512 | 576 |
| Stesso carico, buchi alla fine | 64 | 64 | 64 | 0 |

L'ipotesi C3 concede nella fase finale al massimo un turno aggiuntivo di 16 tentativi, limitato dal deficit all'ingresso e dagli slot ancora vuoti. Nel carico continuo con debito iniziale, il primo poll senza buchi è il quarto. I 64 tentativi in più rispetto a C2 sono il costo modellato per recuperare quei 64 slot. Il test RX ancora nel registro con TX continuamente rifornito lascia lavoro RX in attesa con tutte e quattro le politiche.

Nel banco con gli estratti, la prova mista passa da tre a due poll. R4 e C1 eseguono ciascuna quattro letture MMIO, quattro scritture, quattro acquisizioni del lock TX, un riarmo MAIN e quaranta allocazioni. Il massimo di TX, RX e refill per callback sale da 64 a 127. La prova mostra meno chiamate al poll, con lo stesso numero di queste operazioni e più lavoro concentrato in una singola callback. Il costo CPU e la conseguenza per Samba restano da misurare sul Kirkwood.
