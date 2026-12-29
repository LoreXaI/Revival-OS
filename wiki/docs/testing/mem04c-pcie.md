# Quanto può trasferire il check RAID1 sul PCIe della 96?

**TS-419P+ · REF 96 · acquisizione passiva RAID1-OPT-02 · Metodo Revival 1.1.** La porta Kirkwood e il controller 88SX7042 hanno negoziato Gen1 ×1. Entrambi usano un payload massimo di 128 B. Con due copie sane che risalgono lo stesso collegamento, il tetto logico dopo la sola codifica è **119,21 MiB/s**. Pacchetti pieni con 20 o 24 B di overhead danno rispettivamente **103,10 e 100,39 MiB/s**. La banda sostenibile resta da misurare.

## Che cosa ha misurato B?

Nell'[estratto passivo di REF](evidence/mem04c-pcie/v1/pcie.json) la topologia è verificata prima e dopo la lettura. Il simulatore ricontrolla i registri di capacità e controllo, lo stato del link e i valori sysfs. Si applica a questo percorso con entrambi i membri su `sata_mv`. Per schede, cablaggi o avvii diversi va riconfermato.

| Punto | Larghezza massima / attiva | MPS massimo / attivo | MRRS |
|---|---|---|---|
| 11ab:6282 · 00:01.0 | ×1 / ×1 | 128 / 128 B | 512 B |
| 11ab:7042 · 01:00.0 | ×4 / ×1 | 256 / 128 B | 512 B |

MRRS riguarda richieste di lettura PCIe. Qui il controller scrive i dati letti dai dischi nella memoria dell'host. La dimensione effettiva dei pacchetti può essere inferiore al MPS. Una lettura SATA da 256 KiB può richiedere migliaia di transazioni.

## Come si passa dalla configurazione al limite?

Con la codifica 8b/10b, 2,5 GT/s danno 250 milioni di byte/s per direzione. Seguendo il [modello di efficienza TLP di AN 456, pagina 2](https://cdrdv2-public.intel.com/655013/an-456-1_4.pdf#page=2), per payload P e overhead H il limite logico è `250000000 × P / (P + H) / 2 / 1048576`. Le due copie consumano la stessa direzione. Per altre attività usare i settori effettivi dei membri e separare i flussi. Il rapporto 2 vale qui per il check sano completo.

| P | H | Tetto del check | Quota al riferimento preliminare di 78,04 MiB/s |
|---:|---:|---:|---:|
| 128 B | 20 B | 103,10 MiB/s | 75,7% |
| 128 B | 24 B | 100,39 MiB/s | 77,7% |
| 128 B | 28 B | 97,81 MiB/s | 79,8% |
| 64 B | 20 B | 90,83 MiB/s | 85,9% |

Il [calcolo riproducibile](evidence/mem04c-pcie/v1/model.json) include anche pacchetti corti. Sono scenari ideali. Traffico di gestione, intervalli inattivi, altri accessi DMA, dischi e CPU possono abbassare il massimo. Il primo plateau LDMIA serve solo per il confronto descrittivo. Dai [settori misurati sui due membri](evidence/mem04c-pcie/v1/windows.json) risultano 156,063 MiB/s, il 65,46% della capacità dopo la codifica. La dose logica e i settori possono differire ai bordi. Nelle finestre REF e C4 si ottengono rispettivamente 71,972 e 140,481 MiB/s. Le tre finestre storiche differiscono per regione e composizione del lavoro. La configurazione rilevata sul successivo REF è applicata retrospettivamente come ipotesi. Una misura di occupazione richiede la distribuzione effettiva dei pacchetti e degli intervalli.

## Come separare capacità e costo?

Per un costo globale c in ms CPU per MiB logico, il simulatore prende il minore fra 1000/c e il tetto PCIe scelto. A velocità comune v la differenza di occupazione in punti CPU è `v × (c_prima − c_dopo) / 10`. Questo calcolo presuppone che i costi per MiB si trasferiscano alla velocità scelta.

Esempio condizionato al primo dato LDMIA di 12,768 ms/MiB. Un risparmio ipotetico del 15% porta il costo a 10,853 ms/MiB. Il tetto CPU sale da 78,32 a 92,14 MiB/s, ancora sotto i 100,39 MiB/s dello scenario 128/24. Un guadagno osservato di appena il 5% richiederebbe di cercare altri limiti o un diverso regime di costo. Da solo non identifica il PCIe. A 32 MiB/s il risparmio varrebbe 6,13 punti CPU.

Per verificarlo, affiancare alla prova libera un confronto a pari avanzamento effettivo, regione, durata e carico. Riportare CPU globale per MiB logico, settori e richieste dei membri, IRQ, memoria, p95, massimo e lavoro applicativo completato. Verificare che il margine arrivi al servizio e distinguere lavoro differito e drenaggio finale. La [rete](mem04c-servizi.md) e le [notifiche SATA](mem04c-sata.md) hanno costi propri.

## Quanto cambia con il riuso dei buffer a 64 KiB?

Il [profilo separato RAID1-OPT-02](evidence/mem04c-pcie/opt02-v2/data.json) confronta cinque finestre isolate sulla 96. U-02 è la replica ammessa di LDMIA-U, con 9 campioni in 49,40 s. Il tentativo di 5,95 s è escluso. Le medie delle letture comprendono entrambi i membri. I [risultati per intervallo](evidence/mem04c-pcie/opt02-v2/report.json) conservano anche i controlli con R. I contatori consentono di ricostruire le medie per intervallo, mentre le dimensioni delle singole richieste restano ignote.

| Variante | MiB/s logici | ms CPU/MiB | KiB/lettura | Letture/MiB logico |
|---|---:|---:|---:|---:|
| REF | 34,77 | 28,766 | 129,41 | 15,825 |
| LDMIA | 71,02 | 14,076 | 272,48 | 7,518 |
| LDMIA-U | 76,58 | 12,852 | 217,04 | 9,432 |

Con U si osservano più richieste per MiB e un costo globale per MiB inferiore dell’8,69% rispetto a LDMIA. A 32 MiB/s il margine aggiuntivo stimato è 3,92 punti CPU se il costo specifico resta costante. Regioni e condizioni delle finestre differiscono. Manca una misura del beneficio per i servizi a pari avanzamento RAID. Il riuso può richiedere 8 MiB aggiuntivi per array oltre ai metadati. Per l’integrazione sperimentale si conserva LDMIA come alternativa a LDMIA-U. R resta da valutare in SCHED-01.

Da `tools/kirkwood-sim` eseguire `python3 -B -m raid1_opt02.opt02` e `python3 -B -m unittest raid1_opt02.test_opt02`. Il [manifesto del profilo](evidence/mem04c-pcie/opt02-v2/manifest.json) e le [impronte](evidence/mem04c-pcie/opt02-v2/SHA256SUMS.txt) identificano gli ingressi. I replay precedenti conservano i propri coefficienti.

## Riproduzione

Dal ramo `experimental/kirkwood-sim`, base `295f13f`, eseguire in `tools/kirkwood-sim` i comandi seguenti.

```sh
python3 -B -m mem04c.pcie
python3 -B -m unittest mem04c.test_pcie
python3 -B -m mem04c
```

Per variare lo scenario usare `mem04c.pcie.compare(c_prima, c_dopo, v, payload_B, overhead_B)`. La funzione rifiuta obiettivi oltre uno dei due tetti. Il profilo dedicato preserva i replay di [MEM-04C](mem04c.md) e [SIM-08](sim08.md). Il modello PCIe v1 conserva i riferimenti precedenti. Il [manifesto](evidence/mem04c-pcie/v1/manifest.json) e le [impronte](evidence/mem04c-pcie/v1/SHA256SUMS.txt) collegano codice, estratto e derivato. La fonte privata di B resta identificata da `raw_sha256` nell'estratto. A custodisce il dossier RAID1-OPT-02. L’integrazione in main resta in carico ai responsabili della promozione.
