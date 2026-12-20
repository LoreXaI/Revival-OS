# Kirkwood · Ethernet e SATA sullo stesso core

**Fase 5 sperimentale · TS-419P+ · Linux 6.12.119 r4**

Sul Kirkwood il lavoro di rete può ritardare la consegna di una lettura già terminata dal disco. Il laboratorio riproduce sul PC una porta Ethernet, il percorso PCIe del Marvell 7042 con due porte attive e la domanda CPU di un produttore. Il SATA integrato rimane inattivo come nella [configurazione r4](sata-mv.md).

Per passare da questi scenari sintetici alle richieste prodotte da Linux MD consultare [QEMU e Kirkwood](qk01.md).

## Fase 5 · la lettura delle cause cambia il risultato

Il modello precedente applicava gli effetti del poll all'ingresso. Il nuovo fa avanzare il tempo durante recupero TX, RX e refill e distingue la lettura MAIN dalla successiva scrittura di riarmo. Un interrupt SATA può sospendere il poll. Un arrivo Ethernet a linea mascherata resta nel registro finché il driver raccoglie la causa.

Con fase TX di 320 µs e costi alti, nel nuovo modello C2 recupera i TX nello stesso poll. In tre repliche C2 risparmia 82,8 µs di CPU rispetto a C1 nei 6 ms osservati. Il p95 RX mediano sale però da 404,02 a 480,48 µs. A fase 402 µs la graduatoria CPU si inverte e C1 risparmia 39,44 µs. A 400 µs il risultato cambia fra le repliche. Sono esempi costruiti per individuare una misura discriminante, senza previsioni dirette per il NAS.

Sul banco occorre sincronizzare ingresso, letture MAIN e scrittura del riarmo nello stesso poll con il numero di TX, RX e refill. I contatori C0 disponibili non forniscono questi tempi. ETH-T0 richiede una build separata da qualificare.

[Metodo SIM-05](https://github.com/LoreXaI/Revival-OS/blob/c82a97f9a78e56ed4a2f725c6ff07a33591aa09f/tools/kirkwood-sim/SIM05.md) · [Confronti e intervalli](https://github.com/LoreXaI/Revival-OS/blob/c82a97f9a78e56ed4a2f725c6ff07a33591aa09f/tools/kirkwood-sim/examples/k5/contrast.tsv) · [Importazione delle 99 finestre storiche](https://github.com/LoreXaI/Revival-OS/blob/c82a97f9a78e56ed4a2f725c6ff07a33591aa09f/tools/kirkwood-sim/adapters/k5_ethernet/README.md) · [Studio SATA](https://github.com/LoreXaI/Revival-OS/blob/12e54f2eaa2b3f826e2174d1f8cb88e06dbf00c4/docs/evidence/v1.91-rc1/sata-mv/k5/README.md)

## Riserva fisica · due coppie C2

B ha acquisito quattro nuove finestre da 60 secondi dopo il congelamento del modello. Con NFS a 8 MiB/s, passando da READ di 8 MiB a 256 KiB la pausa massima del file scende da 8,70 a 1,70 s e la velocità SMB scende da 2,40 a 1,95 MiB/s. Con NFS libero la pausa scende da 14,10 a 0,70 s e la velocità sale da 1,07 a 1,21 MiB/s. Il totale SMB più NFS diminuisce in entrambi i casi. Una sola coppia per carico. Il riferimento aggregato di fase 4 prevedeva parità sulle pause perché non distingue il limite READ. SIM-05 non rappresenta la retroazione del client.

Nel caso libero il 7042 registra 185,2 e 184,8 IRQ/s. Il tasso quasi invariato non misura la durata degli interrupt. In tutte le 30 finestre complete i settori letti sull'array coincidono con la somma dei settori letti sui due membri. Il preflight SSH fallito rimane separato. Nessuna modifica al profilo SATA 0/0 o al limite READ di produzione.

[Rapporto esterno, errori e riproduzione](https://github.com/LoreXaI/Revival-OS/blob/60a2292803c0fa23290ff9ab5be4b8f60faf3fed/tools/kirkwood-sim/EXTERNAL.md) · [Consegna ad Astra B](https://github.com/LoreXaI/Revival-OS/blob/60a2292803c0fa23290ff9ab5be4b8f60faf3fed/tools/kirkwood-sim/HANDOFF.md)

## Fase 4 · controllo atomico

### Cosa cambia quando gli interrupt si sovrappongono

Nella prova minima il produttore è pronto a 3 µs. Una completion SATA rende visibile il proprio interrupt mentre il core sta già eseguendo un poll Ethernet. Il poll si interrompe, riprende e infine lascia spazio al completamento differito del disco. Il produttore attende 21,75 µs. Spostando la completion oltre la fine del lavoro applicativo l'attesa scende a 15,51 µs. In entrambi i casi il core lavora per 38,991 µs in totale. Questi tempi sono simulati.

### Quale politica conviene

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

La campagna di controllo comprende 505 simulazioni, incluse prove interrotte, errori e timeout. Le 76 finestre fisiche provengono da archivi precedenti. Nessuna installazione sul NAS o modifica alla candidata.

[Laboratorio e istruzioni](https://github.com/LoreXaI/Revival-OS/blob/49f411b0041a63bbb82ac361b6b3e3becd113966/tools/kirkwood-sim/README.md) · [Rapporto e cronologia](https://github.com/LoreXaI/Revival-OS/blob/49f411b0041a63bbb82ac361b6b3e3becd113966/tools/kirkwood-sim/REPORT.md) · [Matrice simulata](https://github.com/LoreXaI/Revival-OS/blob/49f411b0041a63bbb82ac361b6b3e3becd113966/tools/kirkwood-sim/examples/full-matrix.tsv) · [Misure fisiche e limiti](https://github.com/LoreXaI/Revival-OS/blob/49f411b0041a63bbb82ac361b6b3e3becd113966/tools/kirkwood-sim/adapters/physical.md)
