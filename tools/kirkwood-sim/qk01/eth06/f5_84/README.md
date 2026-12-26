# ETH-06 F5 · Dal turno 84 alla verifica indipendente

Su TS-419P+ H3 e P4 derivata abbiamo dati per confrontare ipotesi relative a code, CPU e servizi. Restano da misurare gli eventi interni del Marvell. Questa edizione non cambia SIM-05, K5/K6, le immagini o i parametri del driver. [Risultati e limiti](../../../../../wiki/docs/testing/eth06.md#quali-previsioni-puo-verificare-eth-t0) e [dati](../../../../../wiki/docs/testing/evidence/eth06/f5-84-v1/manifest.json) riguardano il solo ramo sperimentale.

## Riproduzione

Dalla directory `tools/kirkwood-sim/qk01` usare Python 3 con i seguenti comandi.

```sh
python3 -B -m unittest discover -s eth06/f5_84 -t .
python3 -B -m eth06.f5_84 replay
```

Il replay confronta le impronte degli ingressi, ricalcola CPU, rete, servizi e previsioni, poi confronta i byte delle quattro uscite. La serializzazione è UTF-8 JSON a chiavi ordinate, rientro di due spazi e LF finale. Le prove private della composizione e i casi SD1 sono inclusi come estratto verificato per digest. Le immagini non sono distribuite. Ripristinare la revisione del simulatore e i dati indicati dal manifesto per ripetere una versione storica.

- `core.py` riusa le serie F1 e il riduttore 84a. Le osservazioni sui singoli sono posteriori al doppio sullo stesso avvio. Il massimo tra durate e somma dei tempi occupati è un modello ideale senza lavoro aggiuntivo. La finestra CPU a 100 Hz include anche lavoro estraneo. Ogni flusso concorrente vede un intervallo sul medesimo core. Non sommare i due contatori globali.
- `ethernet.py` estende il modello a eventi di `ports`. La fase sincronizzata è primaria. Il ritardo di mezzo periodo e i costi bassi e alti sono analisi di sensibilità. Ogni periodo da 125 ms viene drenato. La previsione ripete 64 periodi e non stima il costo delle discontinuità tra essi. Il consumo per gruppo RX è ipotetico. Non c'è retroazione TCP o spiegazione del singolo riordino.
- `services.py` combina il conteggio MEM-03 con le misure di continuità. I costi S1, i gruppi di consegna al client e la profondità delle richieste sono variabili diverse. I record fisici, ARM926 ed esplorativi restano separati.
- `sd1.py` richiede le fixture sintetiche private active-3. Eseguire `python3 -B -m eth06.f5_84.sd1 "$FIX" "$FIX/host-fixture"` e ripetere sostituendo l'ultimo argomento con `qemu-arm -cpu arm926 -L "$SYSROOT" "$FIX/arm-fixture"`. Verificare che entrambe le uscite coincidano con l'impronta in `preparation.json`. Le interruzioni sono rappresentate da stati statici separati. La variante di controllo che sceglie una diagnostica precedente è stata scartata. Nessuna ripetizione del GET.

## Dal campione fisico alla ricevuta

B custodisce le sessioni madri, l'ordine temporale, i riferimenti agli originali, i relativi alias e il registro monouso. Le sole impronte non provano indipendenza. Identificare prima del carico un avvio distinto per ciascuna sessione. Con un unico avvio diagnostico usare solo `eth06-t0-85-val`. Tenere pendenti `-cal` e `-res`. Vietato ritoccare questa edizione dopo la lettura delle osservazioni. Un modello derivato da dati già aperti richiede un nuovo congelamento e prove ancora indipendenti. Nessun avvio o accesso al banco è implicito.

Su GE0 a 4 MiB/s complessivi, con GE1 scollegata, ogni caso usa la stessa dose di 32 MiB. Rilevare MTU, MSS, funzionalità, tempi monotoni, skew e sovrapposizione misurata sul medesimo host. Verificare due estremi, integrità, servizio, protezioni e rientro. Conservare tutti i casi, compresi quelli mai iniziati. I confronti di perturbazione OFF e F2.5 sono separati dai quattro casi T0 solo. Il campionamento classico seleziona i poll 1, 98 e successivi ogni 97. La distribuzione dei campioni può avere alias. Usare i totali per i conteggi. Un campione perso esclude il caso.

1. Preparare una riga F1 nel formato di `repeats.window` con `direction` TX o RX, C per il singolo, B per la coppia. Usare un unico intervallo CPU e IRQ per caso. Sommare gli incrementi TCP del mittente per socket, conservando ritrasmissioni e byte separati. La differenza fra segmenti dati e ritrasmissioni è uno stimatore.
2. Ricostruire la banca tramite `eth06/t0/decode_h3.py` con la dipendenza storica indicata in `eth06/t0/verify.sh`. Usare `physical=True` solo se attestata. Passare il risultato a `project.project(case, row, bank, ifindex)`. TX conta i descrittori prodotti in `descriptors`, distinti dai reclamati in `tx_desc`. RX usa `rx_desc` incrociato dal decoder con `unmap_rx`. Registrare anche i conteggi IRQ della banca e le differenze dai bordi esterni. L'helper non attesta le condizioni fisiche.
3. Per RX, `rx_flows` ha lo schema di `gro.proxy`. Gli estremi `ipv4_edges` sono due snapshot ammessi da `gro.ipv4`. Con traffico estraneo non delimitabile omettere il rapporto, mantenendo contatori originali, causa e dati mancanti. Non usare il rapporto softnet per riempire il valore IP.
4. Custodire separatamente la previsione originale e l'identificativo Git completo del commit che la contiene. La ricevuta JSON ha schema `eth06-t0-observations-v1`, campi `forecast_sha256`, `freeze_commit`, `profile_sha256` e lista `sessions`. Ogni elemento contiene `parent`, `boot_sha256`, `receipt_sha256` del manifesto grezzo e `cases`. Ogni caso ha `id` e `status`. Per `complete` aggiungere `values` con tutte le metriche previste e `missing_reason` con una motivazione per ogni null. Per `interrupted`, `invalid` o `unstarted` aggiungere solo `reason`. Esempio esclusivamente sintetico in `test_integration.py`.

```sh
python3 -B -m eth06.f5_84 review --forecast-sha256 "$PIN" --freeze-commit "$COMMIT" \
    --receipt "$OBS" --seen "$LEDGER"
```

L'output va sullo standard output. Il custode passa un registro con le liste `parents`, `boots`, `receipts` già consumate, comprese le osservazioni private. Prima di ogni nuovo confronto archiviare il risultato e aggiornare il registro con la proprietà `seen`. Non rilanciare su sessioni consumate. Gli otto riferimenti pubblici vietati dal controllo locale sono un sottoinsieme del registro.

Lo scarto firmato è previsione meno misura, quello percentuale è assente con denominatore zero. Per metrica e sessione riportare copertura, esclusioni, errore medio assoluto, mediana, massimo, MAPE sui valori positivi e inversioni fra casi senza parità. La dispersione degli scarti fra casi non misura ripetibilità. Le fasce F1 sono minimi e massimi storici. Confrontare gli errori assoluti solo a copertura completa per quella metrica. Una parità resta indeterminata. Nessun punteggio globale o promozione automatica.
