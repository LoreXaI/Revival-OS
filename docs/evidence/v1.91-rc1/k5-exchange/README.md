# Scambio K5 v1 sul ramo Ethernet

[Contratto del simulatore](https://github.com/LoreXaI/Revival-OS/tree/204446d15deacef234326f52c92be5b8f9cff76e/tools/kirkwood-sim/contracts/k5-v1) · [Esportatore](../tools/ethernet/k5_export.py) · [Test locali](../tools/ethernet/test_k5_export.py)

## Fixture ETH-T0

[eth-t0-model-01](eth-t0-model-01/manifest.json) contiene **otto poll inventati**. La fonte è la [fixture del decodificatore](https://github.com/LoreXaI/Revival-OS/blob/35fd328f47e91cc4a025f7d33ac393b4cdebc062/docs/evidence/v1.91-rc1/tools/ethernet/eth-t0/synthetic.jsonl). Escludere questo pacchetto da taratura e stime fisiche. Il riepilogo è la somma degli otto esempi, incluso un poll a budget zero. Il budget 64 della finestra è quello nominale. Il secondo esempio conserva la scrittura dopo un esito negativo di completamento.

- `complete_result_ns` segue il ritorno di NAPI. `tail_ns` è il limite interno della sonda. Uscita esterna e IRQ sovrapposti rimangono ignoti. `rearm_ns` indica la scrittura MMIO. L'effetto elettrico non è osservabile qui.
- `main_ns` ed `ext_ns` riportano le letture effettivamente rappresentate nella fixture. Le liste vuote indicano zero letture nel caso modellato. I flag `no_rearm_*` conservano il motivo del decodificatore. `complete_calls` conta le richieste, `refill_failed` i fallimenti. I tentativi della fixture sommano successi e fallimenti.

## Qualifica e riproduzione

Dalla radice del repository, con Python 3.10 o successivo e i commit indicati disponibili localmente, i comandi seguenti generano solo directory temporanee. L'esportatore rifiuta una destinazione già presente. Il controllo locale ammette i soli profili del produttore B. Il secondo controllo usa il codice esportato dal ramo simulatore, inclusa la sua fixture di riferimento.

```sh
set -eu
OUT=$(mktemp -d)
E=docs/evidence/v1.91-rc1
K="$E/tools/ethernet/k5_export.py"
python3 -B "$E/tools/ethernet/test_k5_export.py"
python3 -B "$K" fixture "$OUT/eth-t0-model-01"
diff -r "$OUT/eth-t0-model-01" "$E/k5-exchange/eth-t0-model-01"
python3 -B "$K" historical "$OUT/historical-01"
mkdir "$OUT/sim"
git archive 204446d15deacef234326f52c92be5b8f9cff76e:tools/kirkwood-sim | tar -xf - -C "$OUT/sim"
(cd "$OUT/sim"
 python3 -B -m adapters.k5_exchange contracts/k5-v1/fixture
 python3 -B -m adapters.k5_exchange "$OUT/eth-t0-model-01"
 python3 -B -m adapters.k5_exchange "$OUT/historical-01")
```

La prova `historical` usa le sole [tabelle pubblicate a 5ae6103](https://github.com/LoreXaI/Revival-OS/tree/5ae610359aea6580335a93343b0538ef2c437ac5/docs/evidence/v1.91-rc1/smb-server-data/ethernet-c-series) di coalescenza C2. In questo test `acquisition_sha` punta alla revisione delle riduzioni anonime. `build_sha` identifica la sezione kernel `.notes`. Il profilo dei due controller riprende il [riferimento r4](https://github.com/LoreXaI/Revival-OS/blob/16f0401fae4cf247e626e9d286f1d2ab44a0ad4f/docs/evidence/v1.91-rc1/sata-mv/hardware.md), senza una nuova verifica per finestra. **Il pacchetto temporaneo non va aggiunto all'importazione storica di A.**

Il test copre 42 finestre ammesse, 840 risposte dashboard e 84 coppie TCP. Gli arresti fuori dalle tabelle rimangono nel [rapporto della serie C](../kernel-mv643xx-c-series-results.md). La durata utile e quella dei socket sono disponibili, gli estremi restano nulli. Nessun recupero di CPU, IRQ o tempi NAPI dai rapporti pubblicati. `censored` registra il limite programmato SMB. Il riduttore richiede che i byte verificati coincidano con quelli ricostruiti da durata e tasso utile.

## Semantica delle misure

Gli identificativi dei flussi sono ordinali locali alla finestra. `bytes_delta` deriva da TCP_INFO bytes_sent, `retrans_delta` da total_retrans in segmenti, `bytes_retrans` da bytes_retrans. `elapsed_ns` descrive solo i due campioni TCP dello stesso socket. Cambio di socket, ambiguità o regressione dei contatori escludono i delta. Nessuna identità del socket è esportata.

`mac_frames` conta i buoni frame MAC TX. `tx_descriptors` conta i descrittori recuperati. `rx_processed` e `refill_success` sono due contatori distinti. `rx_discard` può includere scarti di filtro. La CPU cumulativa include softirq. Il rapporto CPU/MiB richiede identità di clock, estremi e copertura utile. `storage` mantiene l'array e i membri su righe separate con settori da 512 B. Un vettore SATA si conta una volta sola. Una porta locale non identifica una baia. Il controller integrato privo di driver resta distinto dal 7042.
