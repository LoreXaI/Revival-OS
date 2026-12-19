# Kirkwood · Ethernet e SATA sullo stesso core

**Fase 4 sperimentale · TS-419P+ · Linux 6.12.119 r4**

Sul Kirkwood il lavoro di rete può ritardare la consegna di una lettura già terminata dal disco. Il laboratorio riproduce sul PC una porta Ethernet, il percorso PCIe del Marvell 7042 con due porte attive e la domanda CPU di un produttore. Il SATA integrato rimane inattivo come nella [configurazione r4](sata-mv.md).

## Cosa cambia quando gli interrupt si sovrappongono

Nella prova minima il produttore è pronto a 3 µs. Una completion SATA rende visibile il proprio interrupt mentre il core sta già eseguendo un poll Ethernet. Il poll si interrompe, riprende e infine lascia spazio al completamento differito del disco. Il produttore attende 21,75 µs. Spostando la completion oltre la fine del lavoro applicativo l'attesa scende a 15,51 µs. In entrambi i casi il core lavora per 38,991 µs in totale. Questi tempi sono simulati.

## Quale politica conviene

r4 addebita trasmissione, ricezione e rifornimento dei buffer allo stesso budget. C1 separa la trasmissione. C2 separa anche il rifornimento. Su dodici lotti distanziati di 400 µs, a parità di domanda esterna, si osservano i seguenti ordini per CPU crescente.

| Fase TX rispetto agli ACK | Costi CPU ipotizzati | Ordine |
|---|---|---|
| 80 µs | intermedi o alti | C2, poi r4 e C1 a pari merito |
| 320 µs | intermedi | C2, poi r4 e C1 a pari merito |
| 320 µs | alti | C1, r4, C2 |

L'ultimo risultato dipende dal punto in cui il modello riabilita gli interrupt del MAC. Sul TS-419P+ la misura più utile sarà il tempo fra ingresso nel poll e riarmo della linea, associato al lavoro svolto nella stessa callback. Rimangono invariati driver, Device Tree e coalescenza SATA 0/0.

## Ripetere le prove

Nel ramo `experimental/kirkwood-sim`, da `tools/kirkwood-sim`, il seguente controllo usa Python 3 e libreria standard.

```bash
python3 -B -m unittest discover
python3 -B runner.py validate examples/sample
```

La campagna comprende 505 simulazioni, incluse prove interrotte, errori e timeout. Le 76 finestre fisiche provengono da archivi precedenti. Nessuna installazione sul NAS o modifica alla candidata.

[Laboratorio e istruzioni](https://github.com/LoreXaI/Revival-OS/blob/49f411b0041a63bbb82ac361b6b3e3becd113966/tools/kirkwood-sim/README.md) · [Rapporto e cronologia](https://github.com/LoreXaI/Revival-OS/blob/49f411b0041a63bbb82ac361b6b3e3becd113966/tools/kirkwood-sim/REPORT.md) · [Matrice simulata](https://github.com/LoreXaI/Revival-OS/blob/49f411b0041a63bbb82ac361b6b3e3becd113966/tools/kirkwood-sim/examples/full-matrix.tsv) · [Misure fisiche e limiti](https://github.com/LoreXaI/Revival-OS/blob/49f411b0041a63bbb82ac361b6b3e3becd113966/tools/kirkwood-sim/adapters/physical.md)
