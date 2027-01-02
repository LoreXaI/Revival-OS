# GROW-THRESHOLD-01 · Quando rallenta il secondo lettore?

**Una soglia più alta può spostare il rischio in avanti.** Osservare una sola apertura del secondo file può persino invertire il giudizio al variare della posizione iniziale del marcatore. I risultati sono confronti deterministici tra scenari impostati. Non stimano la frequenza dei rallentamenti sul NAS.

## Confronti ripetibili

[threshold_peer.py](threshold_peer.py) riutilizza [il calendario GROW-FINAL-01](model.py), [le posizioni ALIGN](../align01/offsets.py) e [l'orologio a eventi PIPELINE-01](../pipeline01/concurrency.py). Da tools/kirkwood-sim nel ramo sperimentale eseguire i comandi seguenti.

~~~sh
nice -n 19 python3 -B -m growfinal.threshold_peer
nice -n 19 python3 -B -m unittest growfinal.test_threshold_peer
~~~

Il replay ripete a parità di scenario il confronto fra G512 installata e M16, M8, M4, M2 e M1. Accetta eventuali ulteriori soglie in KiB a passi di 128 come argomenti. Verifica gli scarti contro i 204 punti originali di ALIGN con fase p64 e i risultati assoluti dei due scenari streaming per G512 e M16. Mantiene i criteri descrittivi ALIGN di variazione oltre 1 ms sul primo MiB del secondo e perdita aggregata oltre lo 0,1%. I due criteri vengono letti separatamente.

Due file indipendenti distanti 1 GiB. CPU 6 ms/MiB su un core, bus 512 MiB/s, due dischi da 100 MiB/s, 10 ms a primo accesso e riposizionamento. Una porta da 110 MiB/s senza coda di consegna oppure due da 76,5 MiB/s con coda di 320 KiB ciascuna. Le due geometrie sono quelle delle criticità storiche. Cambiano insieme due parametri, quindi la differenza non identifica il costo della singola porta. Il primo lettore richiede 264 MiB. Il calendario avanza a passi di 64 KiB senza barriera di RPC completa.

Le due aperture condividono la stessa ipotesi di fase. Il primo indice idoneo è a 32 pagine da 4 KiB nella sequenza ordinata ARM926 o a 64 nella fase storica READ-04. Il marcatore di crescita cade una soglia più avanti. Il primo invio largo inizia altre 32 pagine oltre il marcatore. La crescita è imposta e continua, senza simulare la perdita del credito. Un secondo accesso da 1 MiB resta interamente nativo anche con M1.

## Qual è il prezzo delle aperture anticipate?

Numero di casi in cui il primo MiB del secondo lettore richiede più di 1 ms aggiuntivo rispetto a G512. Fra parentesi i miglioramenti oltre 1 ms. Ogni colonna copre entrambe le fasi ed entrambe le geometrie. Le finestre assolute usano un passo di 1 ms.

| Soglia | 50–70 ms, 84 casi | 470–530 ms, 244 casi | Dopo l'ingresso, 80 casi |
|---|---:|---:|---:|
| M1 | 29 (16) | 46 (87) | 24 (13) |
| M2 | 26 (15) | 50 (90) | 22 (14) |
| M4 | 4 (4) | 54 (92) | 22 (14) |
| M8 | 0 (0) | 56 (94) | 22 (14) |
| M16 | 0 (0) | 48 (89) | 10 (26) |

* A 60 ms su due porte G512, M16 e M8 impiegano 48,01 ms per il secondo utente. M1 e M2 richiedono 82,46 ms con p32 e 24,99 ms con p64. M4 registra 83,76 e 48,69 ms.
* Nelle 244 aperture tardive il peggiore scarto di tutte le E256 sul primo MiB è +92,09 ms e il minimo delta di banda aggregata è −1,71%. Rispetto alla sola M16, M1 rallenta il secondo in 13 casi e lo accelera in 12. La mediana dei delta di avvio è zero.
* La terza colonna confronta ciascuna variante con G512 alle stesse date in valore assoluto, ma il centro cambia da una variante all'altra. Si rileva l'evento READ che raggiunge il primo marcatore di crescita in assenza del concorrente, senza alterare la sequenza. Si apre il secondo file da 1 a 20 ms dopo quell'evento, passo 1 ms. Nel calendario il primo evento cade fra 22,54 e 36,46 ms con M1 e fra 218,62 e 321,42 ms con M16. La maggiore soglia sposta il rischio oltre le attese brevi da 50 a 70 ms. Il confronto relativo trova invece uno scarto massimo di +92,34 ms con M1, M2, M4 e M8, e +92,09 con M16. M16 e G512 condividono il primo ingresso, il loro differenziale emerge al rinnovo.

Non sommare le colonne per ottenere una percentuale globale. Le date sono controlli di sensibilità, senza distribuzione reale di arrivo. La quantizzazione del calendario e la durata ipotizzata dei riposizionamenti influenzano gli scarti.

## Due trasferimenti lunghi e streaming

Con due letture da 264 MiB, partenza del secondo tra 10 e 14 ms a passi di 100 µs, nessuna delle cinque varianti peggiora il primo MiB di oltre 1 ms o la banda aggregata di oltre lo 0,1% rispetto a G512 nei 164 confronti per variante. I ritardi di apertura precedono qui tutte le soglie. Il controllo misura un rischio iniziale condiviso. Nel caso streaming il secondo lettore parte insieme al primo e richiede 32 MiB a 8 MiB/s. Tutti i profili consegnano 8 MiB/s e l'intervallo massimo rimane 125 ms nelle quattro combinazioni di fase e trasporto. Questo limite di consumo è imposto alla consegna del secondo utente.

Il file peer.json riporta in groups le 496 celle per modalità a tempo assoluto, in relative le 80 coppie aggiuntive per variante. I tempi di apertura sono in µs, i tempi di consegna in ms dall'apertura rispettiva. Ogni riga conserva la banda totale e dei due utenti, il primo MiB e il massimo intervallo fra MiB del secondo, il totale dei salti dei membri. Il massimo intervallo è assente per le letture da un solo MiB. Il modello non misura latenze fisiche, CPU effettiva o soglie ottime universali.
