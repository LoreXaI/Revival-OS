# Scambio K5 v1

Dalla radice `tools/kirkwood-sim` eseguire `python3 -B -m adapters.k5_exchange contracts/k5-v1/fixture`. Sostituire il percorso con quello di un pacchetto estratto dal commit concordato. La [fixture](fixture/manifest.json) è scritta a mano, interamente sintetica e riferita al codice di fase 4. Escluderla dalla taratura. Lo SHA del commit di consegna viaggia a parte.

Lo [schema](schema.json) descrive i record di ogni file mediante la definizione omonima in `$defs`. I campi aggiuntivi sono ammessi con significato e unità documentati. Il [validatore](../../adapters/k5_exchange.py) verifica anche SHA-256 dei byte UTF-8 prima della lettura delle tabelle, legami, univocità, intervalli, host e motivi di assenza. Un solo manifest e un profilo per batch. Chiave finestra composta da session_id, run_id e window_id. Aggiungere flow_id per i flussi e poll_id o histogram_id per i campioni. Gli identificativi sono stringhe anonime. Nessun dato di connessione, payload, segreto o identificativo reale. Il filtro automatico richiede comunque review prima della pubblicazione.

- Valori sconosciuti null con motivo per campo in missing_reason. Un successo ha stop_reason nullo. Numeri interi in ns e byte. NFS assente a 0 B/s, libero con null e motivo uncapped. READ effettivo indica la taglia osservata con metodologia esplicita, distinta dal limite configurato. Documentare separatamente i residui. IRQ per vettore Linux come chiave stringa. Il vettore 35 nella fixture è associato al 7042. Per ogni osservazione in storage indicare controller_id e port (indice locale da zero), null con motivo se ignota. Gli host dichiarano il numero di porte del controller, indipendentemente dal binding.
- Dichiarare i domini app e counter. Il rapporto CPU/MiB usa solo estremi e copertura identici, con CPU inclusiva di softirq. Il clock del poll è distinto. Le sequenze main_ns ed ext_ns sono letture software. rearm_ns è la scrittura MMIO. Restano ignoti gli effetti elettrici. Nessuna traccia da C0 aggregato. Istogrammi con bordi crescenti, intervalli semiaperti, conteggi e perdite esplicite.
- tcp.jsonl può essere vuoto. Per continuità del socket assente o incerta entrambi i delta sono null con motivo. Le unità delle ritrasmissioni sono dichiarate dal produttore. Le finestre interrotte restano nella tabella. Nessuna replica aggiuntiva dai flussi.

## Consumo di un batch pubblicato

Con l'oggetto Git disponibile nel clone, dalla directory del laboratorio

```bash
python3 -B -m adapters.import_k5 "$SHA_ETH" "$BATCH_ID" > "$OUT/import.json"
```

L'importatore usa solo `git ls-tree` e `git show` sul commit completo. Legge il pacchetto sotto `docs/evidence/v1.91-rc1/k5-exchange/` in una directory temporanea. Mantiene l'identità di sessione e riporta il collegamento fra chiavi esterne e run_id v1. Le finestre fisiche entrano in una campagna di validazione separata. Il profilo sintetico di esempio consente la sola verifica del contratto. Nessun record TCP o poll genera una nuova replica. I timestamp assoluti restano in provenienza, l'asse locale parte da zero solo per una finestra interamente coperta. I dati dei contatori rimangono in raw_deltas anche quando il rapporto CPU/MiB non è disponibile. I campioni di sonda non diventano etichette di decisioni del simulatore. Per il nuovo lotto usare uno SHA immutabile e controllare gli identificatori di acquisizione prima di qualunque unione futura.
