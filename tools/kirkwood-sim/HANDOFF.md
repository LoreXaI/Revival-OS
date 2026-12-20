# Consegna K5 da A a B

**Banco esclusivo di B.** A ha usato soltanto Git, copie d'archivio e simulazioni locali. Nessun accesso di A a NAS, client o router. Nessuna installazione di ETH-T0 o SATA-01.

## Revisioni di riferimento

| Oggetto | Commit | Percorso |
|---|---|---|
| Motore e modello congelati | `85fcc996e4d66e0a69399f6d064ca707acbd8c66` | `tools/kirkwood-sim/` |
| Risultati congelati | `c82a97f9a78e56ed4a2f725c6ff07a33591aa09f` | `tools/kirkwood-sim/examples/k5/` |
| Protocollo prospettico | `1c57c802b7aef9337de46d08c19802807d19fdae` | [HOLDOUT.md](HOLDOUT.md) |
| Studio SATA e scheda d'intervento | `c6033672f863268b6b09c48972534d5944078812` | `docs/evidence/v1.91-rc1/sata-mv/k5/` |
| Controlli precedenti B | `5ae610359aea6580335a93343b0538ef2c437ac5` | [Importazione e deduplicazione](adapters/k5_ethernet/README.md) |
| Prima consegna Ethernet B | `6c405bb087850471627ec7fdb0860542c143d473` | `docs/evidence/v1.91-rc1/k5-exchange/` |
| Risultati Samba B | `5d164ba993f3ce40127950156b5f9f7c9586ff15` | [Confronti fisici appaiati](https://github.com/LoreXaI/Revival-OS/blob/5d164ba993f3ce40127950156b5f9f7c9586ff15/docs/evidence/v1.91-rc1/smb-k5-physical.md) |

Il [rapporto SIM-05](PHASE5.md) riporta i test, i confronti nativi e la sensibilità. Con costi alti, CPU C2 meno C1 su 6 ms a fase 320 µs pari a −82,800 µs per tutti i semi. A 400 µs da −21,680 a +8,880 µs. A 402 µs +39,440 µs per tutti i semi. Il p95 RX può peggiorare mentre migliora la CPU totale. Il risultato dipende dalla posizione delle raccolte di eventi. Le priorità fisse e i costi della fase 4 sono ancora ipotesi.

**Una misura prioritaria per il prossimo ciclo** è la distribuzione congiunta, per singola callback, di ingresso, ultima MAIN e scrittura del riarmo, classificata per TX/RX/refill, esito di completamento e sovrapposizione IRQ osservabile. Registrare anche le callback senza scrittura. B conferma che serve una nuova build ETH-T0, con verifica OFF/ON e costo del clock. L'attuale C0 non permette di ricostruire questi tempi. L'effetto elettrico non si ricava dalla scrittura MMIO.

## Controllo dell'interscambio

Usare la [procedura di lettura locale](contracts/k5-v1/README.md) sul commit Ethernet della tabella. Due importazioni distinte hanno superato la verifica di schema e digest.

- [pause-01](examples/k5/exchange/pause-01.json) comprende 14 finestre fisiche valide al termine previsto, 24 delta TCP continui su dodici finestre miste, nessun campione di poll. Due GET isolati da 25 s restano separati. Le copie SMB sono censurate. L'export non produce CPU/MiB perché client-monotonic e nas-uptime coprono intervalli distinti. Nel caso r1-10 la CPU cumulativa eccede l'intervallo stimato fra i contatori di 25 ms. I tick rimangono nel sorgente, cpu_ns è assente. I byte dopo il limite utile restano esclusi.
- [eth-t0-model-01](examples/k5/exchange/eth-t0-model-01.json) contiene otto poll costruiti e nessuna osservazione fisica. Il secondo esemplifica il riarmo anche con esito negativo della completion. Il limite interno della sonda è distinto da un'uscita esterna. Non sono stati assegnati tempi ignoti a IRQ o uscita.

I controller in pause-01 corrispondono al 7042 su IRQ 35, NCQ 31, 0/0 e host SoC privo di binding. Nessuna posizione fisica è stata ricavata dagli indici dei membri. Il clocksource dichiarato da B è orion_clocksource. La risoluzione e il costo di due letture nel percorso effettivo restano da misurare.

### Cosa confrontare con il NAS

SIM-05 riproduce meccanismi di attesa sul core, arrivi che si accumulano a linea mascherata, preemption da storage e l'effetto sul numero di IRQ di una diversa lettura di MAIN. Non implementa la negoziazione READ, il percorso di un PDU completo, le finestre TCP o la retroazione del client. Con NFS libero B ha osservato la pausa massima mediana passare da 14,0 a 2,7 s riducendo READ da 8 MiB a 256 KiB. I 6,24 µs della prova SATA non spiegano questi secondi. Manca anche l'attribuzione del provider per PDU. Non ricavare una raccomandazione di default da questo confronto.

La matrice di fase 5 conserva 99 finestre storiche. Le consegne di B restano lotti esterni verificati separatamente. Una nuova versione delle stesse acquisizioni sostituisce le precedenti a parità di intervalli. Nessuna nuova replica a partire da un aggregato, una coppia TCP o un pacchetto aggiornato.

## Chiusura della riserva s3

[Confronto, errori e istruzioni riproducibili](EXTERNAL.md) · [Registro dei cinque lotti](examples/k5/exchange/bench.json) · [Tabella della riserva](examples/k5/exchange/prospective/scores.tsv)

Il commit Ethernet `a5e7acba405c4e00af4efe4fa7a882d64c572b1e` e il ramo Samba a `f7177db6f48d1347055eef99b9b8836a0f9e3d45` sono stati verificati sul remoto. La nuova esportazione pause-02 sostituisce pause-01 senza aggiungere repliche. Il controllo su 31 record comprende 30 snapshot completi e una precondizione SSH fallita. La riserva s3 contiene quattro finestre distinte. SHA-256 del TSV di valutazione `ffc3af9f0a9db5c86c205dd24a55193266d8a91b570d9cae7f405af7a336ac27`.

Con READ da 256 KiB il riferimento K4 sovrastima la pausa massima di 6,80 s con NFS limitato e 12,80 s con NFS libero. Il throughput SMB si riduce nel primo caso e aumenta nel secondo. Una sola coppia per carico. Si mantiene l'astensione sulla scelta di un nuovo default e resta prioritaria la misura ETH-T0 proposta sopra. Nessun dato s3 ha modificato SIM-05 o la calibrazione K4.
