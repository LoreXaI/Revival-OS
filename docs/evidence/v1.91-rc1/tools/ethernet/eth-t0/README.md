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
