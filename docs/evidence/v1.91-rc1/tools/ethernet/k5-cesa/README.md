# Controprova CESA · estensione K5 v1

I lotti fisici `cesa-*` riusano lo schema `k5-v1` e aggiungono `extension=cesa-trial-1`. Ogni finestra ha la chiave `session_id, run_id, window_id` e il blocco `cesa_trial` con selettore, osservazioni e copertura. Gli esiti precedenti restano immutati. I lotti sono destinati alla verifica e al confronto, con `fit_allowed=false`.

Il manifest collega il guardiano pubblico (`acquisition_sha`), la build tramite le note del kernel, il DTB, la revisione dei risultati sul ramo Samba e l'hash del programma privato di acquisizione. Il controllo locale usa liste chiuse di campi, valori numerici e motivi di assenza. Rimangono privati credenziali, indirizzi, nomi, PID, istanti di nascita dei processi, cookie, file e contenuti. Gli ordinali di processo e di socket valgono nella sola finestra. Nomi di dispositivi e porte non accertate non vengono inferiti.

## Preflight fisico acquisito

[cesa-preflight-01](../../../k5-exchange/cesa-preflight-01/manifest.json) · [Rapporto Samba](https://github.com/LoreXaI/Revival-OS/blob/084482a4da938dd4358e1c923d5ccde76d25c54e/docs/evidence/v1.91-rc1/smb-k5-cesa-provider.md) · [Riduttore di origine](https://github.com/LoreXaI/Revival-OS/blob/084482a4da938dd4358e1c923d5ccde76d25c54e/docs/evidence/v1.91-rc1/tools/smb-datapath/provider/counterproof.py)

Le sessioni s6, s7 e s8 rappresentano tre lanci successivi. La verifica del worker si è interrotta al primo tentativo software e al primo tentativo AF_ALG. Per queste righe `missing_telemetry` conserva la causa, con provider, byte e integrità ignoti. Il precedente esito software positivo di s7 rimane separato dalla sequenza completa di s8. I due GET software verificati a 120 KiB usano Nettle sulla base di configurazione e binario. Il GET AF_ALG a 120 KiB ha 137 eventi dati CESA, incluso il residuo. A 128 KiB lo stesso selettore ha prodotto 128 fallback dati per dimensione. Gli eventi di controllo sono distinti dai dati.

`proof_sha256` copre la ricevuta privata anonima del singolo trasferimento. Il lettore verifica anche l'uguaglianza fra tutte le coppie evento e lunghezza del backend e le attese derivate dalle lunghezze osservate in entrambe le direzioni. I vettori di guardia sono osservazioni amministrative separate, ordinate per ricezione sul client e seguite dalle chiusure prive di tempo. Non delimitano il GET e non forniscono tassi, CPU per MiB o IRQ per finestra. Il manifest qualifica il solo riscontro di protocollo con `timing_eligible=false`. L'hash del launcher e del lettore di framing è confermato per il terzo lancio. Ogni tentativo riporta l'hash del suo orchestratore.

## Finestre temporizzate a READ costante

[Primo blocco](../../../k5-exchange/cesa-same-read-01/manifest.json) · [Rapporto Samba di origine](https://github.com/LoreXaI/Revival-OS/blob/5f4b449e6270931f985af2c639ab81be56be83c0/docs/evidence/v1.91-rc1/smb-k5-cesa-performance.md)

Il piano di 21 posizioni alterna i due selettori software e AF_ALG a READ massimo di 122.880 B in coppie da 60 secondi, per tre repliche con SMB esclusivo, NFS a 8 MiB/s e NFS libero. Un controllo software a 131.072 B per replica rimane separato. Il confronto a taglia costante usa lo stesso `pair_id` nella stessa sessione e replica. I due socket non sono repliche. Il campo `nfs_offer_Bps` vale zero per SMB esclusivo, 8.388.608 per NFS limitato e null con motivo `uncapped` per l'offerta libera. Il TSV Samba usa invece `NA`, `8`, `0` nello stesso ordine.

In `manifest.inventory`, `original` segue il piano iniziale e `sequence` segue il singolo lancio. Le posizioni `not_started` sono solo inventario. Ogni tentativo effettivo ha una riga di `windows.jsonl`, anche se interrotto. Una ripresa usa una nuova sessione e il numero di tentativo dello stesso braccio originario viene incrementato. L'esito del primo tentativo resta separato da quello di una coppia ripetuta.

In s9 sono conclusi i quattro bracci delle prime due coppie. Nel quinto, software a NFS libero, la richiesta 4 del guardiano salute è scaduta 7,162362930 s dopo l'inizio, dopo 6,642486740 s di attesa. Il marker `guard-health` conserva invio e scadenza sul client. Il risultato è `guard_stop` con motivo `heartbeat_expired`. Non si deduce un timeout di protocollo né una causa nel driver. Del piano iniziale sono rimaste 16 posizioni senza avvio.

[La ripresa s10](../../../k5-exchange/cesa-same-read-02/manifest.json) completa le repliche 2 e 3 per SMB esclusivo e NFS limitato. Sono otto finestre con digest verificati e 58 campioni ciascuna. Le quattro coppie conservano l'ordine interno del piano originario. [Risultati Samba di s10](https://github.com/LoreXaI/Revival-OS/blob/c9ba6be98222039659bc40f3d55aa93f2d2a5c6f/docs/evidence/v1.91-rc1/smb-k5-cesa-performance.md)

[La ripresa s11](../../../k5-exchange/cesa-same-read-03/manifest.json) riguarda NFS libero, con nove finestre e 18 flussi TCP. La posizione 5 del piano è stata eseguita una seconda volta dopo lo stop di s9. Dei sei bracci a READ 120 KiB si sono conclusi i tre AF_ALG e due software. Il braccio software della replica 2 ha avuto un timeout. Sono scaduti anche tutti e tre i controlli software a 128 KiB. [Risultati Samba di s11](https://github.com/LoreXaI/Revival-OS/blob/96aba661d707fa720edcf9b2c38743098261dc96/docs/evidence/v1.91-rc1/smb-k5-cesa-performance.md)

Per i quattro timeout `read_observation.failures` conserva la richiesta READ e la fine del GET con stato 0xc00000b5. `request` è il progressivo locale della chiamata, zero per la chiusura del GET. Le richieste fallite sono distinte da quelle pendenti. `integrity=true` riguarda solo il prefisso SMB disponibile e i byte NFS verificati. `coverage_ns` riguarda la finestra comune di 60 secondi, proseguita con NFS. `censored` nel JSONL identifica il taglio imposto dal banco. Per il confronto di prestazioni SMB le righe `status=timeout` restano esiti interrotti anche con un prefisso valido. Non sono finestre di successo né campioni da rimuovere.

### Confini delle osservazioni

- **Traccia READ.** `read_observation` considera eventi terminati entro `start_ns + useful_ns` sul monotono del client. Per r9-5 risultano 137 richieste, 46 callback riuscite con 5.652.480 B, offset minimo 8.478.720 B, 91 pendenti e nessuna scrittura locale. Le callback possono arrivare fuori ordine. Il contatore di scrittura `sink_bytes` e il progresso applicativo osservato al taglio sono misure distinte. I 114.294.784 B NFS parziali rimangono senza verifica. Mancano il digest SMB, il secondo estremo di sistema e l'attribuzione del provider.
- **Provider.** `arm` descrive la configurazione. Il riscontro di s8 è collegato con `proof_reference`. Per il controllo software a 128 KiB vale solo per il selettore software. `nettle_by_verified_process_configuration` richiede il binario e il lancio verificati dal banco, completamenti alla taglia attesa e traccia backend vuota. Per `cesa_for_observed_full_size` il numero di eventi di cifratura alla taglia READ più 80 B deve coprire i completamenti interi senza fallback a quella taglia, errori di autenticazione o driver mancante. L'istogramma backend copre l'intera connessione, mentre i completamenti sono limitati alla finestra. Non si presume una corrispondenza temporale per ogni messaggio. L'IRQ 37 globale non prova il provider dei singoli READ.
- **Sistema.** Gli estremi CPU e IRQ usano uptime NAS, l'applicazione il clock monotono del client. L'IRQ 30 riguarda Ethernet, il 35 il controller PCIe 7042 dei due membri RAID1, il 37 il motore CESA. Il controller SATA del SoC non è associato a un driver. I contatori Ethernet hanno estremi SSH adiacenti, con marker propri. La CPU comprende i softirq. Il valore grezzo `counter_busy_ns` resta disponibile anche se l'arrotondamento dei tick supera l'intervallo e rende inutilizzabile `cpu_ns`.
- **Processi.** `worker.records` contiene le letture periodiche su monotono NAS del master e del gruppo isolato. L'ordinale zero è il master. Si verificano localmente identità e stabilità del processo. `adjacent` esplicita le coppie di letture consecutive con lo stesso ruolo e ordinale. Gli incrementi di utime e stime propri sono convertiti a 100 tick/s. I tick dei figli terminati restano separati. `child_cpu_ns` somma i soli figli diretti abbinati, inclusi eventuali ausiliari. Può perdere la nascita, la coda e i processi brevi. Il costo del singolo worker sull'intera finestra resta ignoto. Nessuna somma fra processi e CPU di sistema.
- **Copertura.** Le finestre s9 riuscite hanno 58 letture in circa 57 s. La quinta ne ha 12 e il campionatore termina con codice 255. `host_launch_ns` e `host_reaped_ns` delimitano sul client l'avvio e la raccolta del processo di osservazione. Il costo CPU cumulativo della sonda è quello all'ultima lettura. I fault riguardano il processo, i context switch il solo leader. La somma dei valori RSS simultanei può contare pagine condivise più volte.
- **Intersezioni.** `intersections` usa il clock monotono NAS comune a TCP e campionatore. Si prendono solo letture interamente interne alla coppia TCP dello stesso socket. `inner_span_ns` è il limite inferiore fra fine della prima lettura e inizio dell'ultima. Tick e IRQ sono differenze fra letture, senza interpolazione ai bordi. Le intersezioni dei due socket possono sovrapporsi e non si sommano. Non si allineano uptime, monotono NAS e monotono client tramite offset presunti. Nessun costo CPU/MiB di sistema deriva da finestre disallineate.

## GET programmati

[Il lotto s12](../../../k5-exchange/cesa-matched-01/manifest.json) contiene tre coppie, sei finestre riuscite e 18 GET completi. Ogni finestra ha 48 MiB SMB verificati. L'offerta NFS è costante, i byte NFS verificati variano tra 469 e 480 MiB. Il piano usa gli istanti +2, +22 e +42 s e ammette 250 ms di ritardo massimo. [Risultati Samba di s12](https://github.com/LoreXaI/Revival-OS/blob/74cf8512ab86ed71e8fd6c403d96af2317f5c6d8/docs/evidence/v1.91-rc1/smb-k5-cesa-performance.md)

Il profilo `scheduled_gets` documenta appuntamenti, decisione di invio, trasferimento, controllo del digest e scadenza per ogni GET di 16 MiB. L'obiettivo è la stessa domanda SMB nella coppia. NFS ha l'offerta fissata a 8 MiB/s e il numeratore verificato misurato separatamente. Le pause globali includono le attese programmate. Il massimo intervallo fra scritture dentro al singolo GET è `max_active_sink_gap_us`. Il programma ridotto e gli eventuali piloti costituiscono gruppi distinti.

Il worker isolato è identificato per albero SMB e parentela prima e dopo i GET. Si esportano i tick propri, gli intervalli di lettura sui due clock e gli incrementi dei fault. L'RSS del worker è osservato ai due estremi in modo indipendente. Non si stima un picco dai due valori. Il primo riscontro termina prima del carico e il secondo parte dopo la scadenza. La differenza include l'attesa fra comandi ed esclude il login, la chiusura del client, il master e i figli terminati. Non si trasferisce questa attribuzione ai campioni periodici delle prove a tempo. La residenza del file SMB dopo la preparazione non è misurata.

## Diagnostica AEAD

[Il lotto s13](../../../k5-exchange/cesa-aead-diag-01/manifest.json) contiene otto GET verificati di 16 MiB con READ massimo a 120 KiB. Per ogni selettore e replica si alternano osservatore spento e acceso. La seconda replica inverte la sequenza. Il campo `pair_id` abbina le due condizioni dello stesso selettore. [Risultati Samba di s13](https://github.com/LoreXaI/Revival-OS/blob/fb1197c94050b6739ffb1c503ddd4f019558afc5/docs/evidence/v1.91-rc1/smb-k5-cesa-performance.md)

Il framing diagnostico delimita il GET sul clock monotono del client. Comprende la preparazione e le verifiche di questa sonda. Il profilo ha `timing_eligible=false` e la durata diagnostica `client_wall_ns` non alimenta il confronto primario di throughput. I due estremi NAS in `cesa_trial.system` riportano otto contatori cumulativi di sistema e l'uptime in millisecondi. Il loro delta include SSH, guardiani e lavoro concorrente.

Le quattro finestre con sonda attiva conservano in `cesa_trial.aead.records` il tempo monotono NAS e il tempo CPU del thread misurato attorno a ogni chiamata di cifratura GnuTLS. `full` riassume 136 messaggi dati interi di 122.960 B, `residue` un messaggio di 65.616 B, `combined` entrambe le classi. Sono quindi 548 chiamate dati complessive e 242 controlli esclusi dai totali. Il controllo verifica l'istogramma delle dimensioni contro il framing e distingue il costo del thread dal tempo trascorso. La traccia backend di AF_ALG rimane attiva anche quando la sonda temporale è spenta. I confronti acceso/spento includono la variabilità tra esecuzioni. Non si sottraggono ai tempi CPU misurati. Nessun allineamento temporale dei singoli messaggi fra i clock.

## Controlli pubblici

Dalla radice del repository, con Python 3.10 o successivo, i comandi seguenti verificano file, popolazione, contatori, campi ammessi e coperture.

```sh
E=docs/evidence/v1.91-rc1
T="$E/tools/ethernet/k5-cesa"
python3 -B "$T/preflight.py" "$E/k5-exchange/cesa-preflight-01"
for batch in "$E"/k5-exchange/cesa-same-read-*; do
    python3 -B "$T/timed.py" "$batch"
done
python3 -B "$T/matched.py" "$E/k5-exchange/cesa-matched-01"
python3 -B "$T/aead.py" "$E/k5-exchange/cesa-aead-diag-01"
python3 -B -m unittest discover -s "$T"
```

Le opzioni di riduzione richiedono gli input locali privati. Gli script non aprono connessioni e rifiutano di sovrascrivere lotti esistenti. L'importatore K5 del simulatore conserva la chiave e il digest della finestra. Le osservazioni aggiuntive sono leggibili nel JSONL di origine.
