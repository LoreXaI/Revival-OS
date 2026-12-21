# QK · sei porte SATA e un solo core

**Esperimento sintetico.** Il replay collega fino a quattro porte del 7042 ed altre due del Kirkwood al MAC C2. Sul banco storico il SATA del SoC era senza driver associato. Porte fisiche, cablaggio, pinmux e prestazioni richiedono una verifica hardware separata. Il [contratto QK-01](bridge/README.md) e le catture a quattro porte restano invariati.

In [shared.simulate](shared.py) il parametro facoltativo `soc_members` elenca in ordine i membri assegnati al secondo controller. Gli altri conservano il loro ordine sul PCIe. Ometterlo mantiene il replay originario. Una lista vuota chiede il controllo di contabilità Orion sul solo PCIe. La topologia aggiuntiva è esplicita, senza replicare le richieste MD.

- Ogni [Storage](bridge/model.py) possiede code, identificativi EDMA e maschere locali. `storage` descrive il 7042, `storage_soc` il SoC. Entrambi usano coalescenza 0/0 e una sola operazione in volo per porta. Ogni lettura trasferisce dopo il servizio disco, ogni scrittura prima. Flush e barriera conservativa per FUA non aggiungono DMA o un secondo I/O importato.
- Una sola [banca Orion](../core/orion.py) su una CPU. Bit 9 via INTx per il 7042, 21 diretto per il SoC, 11 per il MAC. I numeri sono bit del modello. Uno snapshot può servire più linee visibili in ordine decrescente. L'IRQ sintetico facoltativo di CESA rimane addebitato a parte.
- Bus condiviso da `sata`, `sata_soc`, `rx` e `tx` a 256 MiB/s con turni da 4 KiB. La somma delle attese tra richieste può superare il tempo trascorso. I prezzi `mid` sono ipotetici. Cambiare controller cambia anche la definizione di attesa fra proprietari.

## Riproduzione

Dalla directory `qk01`, con soli oggetti sintetici e Python.

~~~sh
python3 -B six_ports.py
python3 -B six_ports.py | sha256sum
python3 -B -m unittest bridge.test_bridge test_shared test_dma test_net_replay test_core_memory test_six_ports
(cd .. && python3 -B -m unittest tests.test_k5_events)
~~~

SHA-256 dell'output con newline `87673a2f4e0b6b5eeea2754457cef1c1d24120245fbff6b7060b4faadfed6173`. I test controllano le impronte del replay e della matrice preesistenti, l'ingresso simultaneo 21/11/9, il saldo dei byte, gli attraversamenti dei ring, le barriere e l'avanzamento fino allo svuotamento. Come per ogni modifica al simulatore, l'impronta del codice richiesta per riprendere un checkpoint precedente cambia.

## Confronto

18 cicli ogni 3 ms per porta con lettura e scrittura da 64 KiB, FUA a cicli alterni e flush esplicito. Nei casi con rete si offrono 360 trame RX da 80 B e 360 TX da 1.514 B in 54 ms, con RX/TX 250/0 µs. Gli arrivi sono imposti. Le richieste ancora in coda a 54 ms proseguono fino al termine.

| Porte PCIe + SoC | MAC | I/O completati | Callback 9 / 21 / 11 | CPU occupata, ns | p95 RX / TX, ns |
|---|---|---:|---|---:|---|
| 4 + 0 | fermo | 216 | 144 / 0 / 0 | 898.560 | — |
| 4 + 0 | C2 | 216 | 144 / 0 / 539 | 4.157.170 | 308.456 / 68.439 |
| 2 + 2 | C2 | 216 | 72 / 72 / 539 | 4.157.170 | 308.456 / 68.439 |
| 4 + 2 | C2 | 324 | 143 / 72 / 537 | 4.594.365 | 342.083 / 100.295 |

A parità di domanda, la sola riallocazione di due porte mantiene qui CPU e p95 delle trame invariati. Il p95 comprende l'attesa dal momento dell'offerta fino al completamento del modello. Con sei porte cresce del 50% anche il lavoro dei dischi. Attribuire al secondo controller il peggioramento osservato in quest'ultima simulazione confonderebbe topologia e carico. Nessuna taratura.
