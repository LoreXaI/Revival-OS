# Finestre fisiche e riferimento aggregato

## Riproduzione

Dalla radice del laboratorio, con la sola libreria standard, il primo comando controlla dati, split e riduzione. I successivi scrivono TSV su stdout. L'integrazione v1 chiama `adapters.physical.add_physical(campaign)`. Ogni finestra ha origine locale 0 e indice originale. Il campo `session_id` lega finestre contigue. Nessuna decisione locale viene sintetizzata.

~~~sh
python3 -B -m unittest tests.test_physical
python3 -B -m adapters.physical.calibrate
python3 -B -m adapters.physical.calibrate --pairs
~~~

[Osservazioni](physical/observations.jsonl) e [inventario](physical/sources.json) sono autonomi. Per ripetere anche la riduzione dai grezzi privati occorrono la radice dell'archivio della serie C e un clone con i tre oggetti Git già disponibili. L'importatore legge soltanto file nominati, verifica i digest e scrive un nuovo file solo dopo la verifica. Nessun programma dell'archivio viene eseguito.

~~~sh
python3 -B -m adapters.physical.extract "$ARCHIVE" "$REPO" --output reduced.jsonl
cmp reduced.jsonl adapters/physical/observations.jsonl
~~~

L'inventario lega le misure alle impronte di 152 file. Per le immagini Ethernet confrontiamo la firma del kernel avviato con `images.tsv` e la zImage con la qualifica a `3d40776c54bf49a00fc706f52dc1fc9c4d3e793c`. Il DTB specifico del dispositivo resta privato. Fonti storiche MD a `16f0401fae4cf247e626e9d286f1d2ab44a0ad4f`, GnuTLS a `a7ea1b4ac7088a586804c0d31ba2ab07faddc455`. Si applica la licenza del repository GPL-3.0-or-later per il codice originale. Le misure locali sono pubblicate solo in sintesi. Nessun contenuto trasferito, indirizzo, identificativo macchina o connessione in chiaro.

## Campione e separazione

Il [piano per sessione](physical/split.json) è stato fissato prima del calcolo dei coefficienti, SHA-256 `5ba80c29ac5eeb7e3deada4e7ea7a082525ed077b76f2778f4812932e79d12c0`. Ogni gruppo di acquisizioni indipendenti mantiene unite tutte le varianti, le repliche e i tentativi. I carichi fisici sono regolati dal sistema. Le sequenze di arrivi effettive non sono note. L'ordine nominale delle offerte NFS, 8/libera/libera/8/8/libera con SMB cifrato concorrente, è comune alle serie Ethernet.

| Split | Serie | Finestre | Uso |
|---|---|---:|---|
| train | observer | 14 | r4 OFF e r4+C0, guardia attiva |
| train | mac | 18 | r4+C0, C1+C0 e C1+C2+C0, con frame MAC |
| train | samba | 2 | CPU software per chiamata da 8 MiB utili |
| validation | tcp | 26 | nuove sessioni C2 con osservatore TCP, RX 250 e TX 0/32/64/128 µs |
| test | md | 15 | immagini MD A/D/B, controllo SATA 0/0 |
| test | daily | 1 | plausibilità esterna, due istantanee |

Le serie TCP hanno letture iniziali, attive e di rientro indipendente a 250/0 per sessione. Mancano riletture per singola finestra. Nelle serie precedenti i timer sono nulli nel dataset per assenza di una rilettura collegata alla sessione. Le prove RX in corso all'apertura della fase sono fuori dal campione.

Due sessioni sono interrotte per `heartbeat-expired`. In r4+C0 la seconda finestra termina dopo 5,786 s, nel primo TX 128 dopo 8,469 s. I campioni della guardia IRQ non mostrano cambio di unhandled né superamento della soglia. La causa del ritardo di salute resta indeterminata. Conserviamo anche la prima finestra valida di ciascun tentativo. Entrambe le sessioni sono escluse dalla taratura e dai confronti, la ripetizione TX 128 è separata. Il taglio SMB programmato con prefisso integro è un esito valido per la misura della finestra. In una finestra r4 sono esclusi altri 8 MiB locali ricevuti oltre il termine.

## Riduzione physical-1

* Durata effettiva del client misurata con fine meno inizio. Le richieste nominali durano 60 s. Contatori server su punti medi delle letture di uptime, con ampiezze degli estremi conservate. Nelle 56 finestre complete i contatori coprono 61,49–63,83 s. Mancano sincronizzazione e sottointervalli comuni misurati. Usiamo B/s solo sul client, IRQ e poll/s sul server. La CPU totale del server è in `counter_busy_ns`, senza sommare di nuovo i contesti. Il tempo utente, nice, sistema, IRQ e softirq è quantizzato a 10 ms. CPU/MiB Ethernet rimane mancante.
* IRQ del vettore 30 e azioni C0 sono prelievi distinti. I pacchetti netdev, i frame MAC e i descrittori recuperati hanno contatori diversi. Nessuna inferenza su SKB, tentativi di refill, booleano di completamento, riarmo o causa EXT. Le 12 regressioni di tx_bytes restano coppie di estremi con delta mancante. Non si dimostra il numero di wrap. Unhandled è osservato come stato. Rx_discard può includere filtraggio.
* Pause SMB comprensive di attesa iniziale e coda. Percentili dashboard per rango superiore con numero di campioni ed errori. Con 20 campioni il p99 equivale al massimo. Per TCP ogni coppia univoca è identificata solo entro sessione, indice e protocollo. Ritrasmissioni e byte TCP mantengono la propria durata. RTT assente.
* Su MD campioni interni alla prova da 40 s, non intercambiabili con l'intera finestra client. Settori da 512 B letti e scritti distinti per array e membri. GiB logici = md_rw_bytes / 2³⁰, GiB fisici = member_rw_bytes / 2³⁰. Avanzamento separato in check_kib. Per esempio B2 in 15,51 s dà 201.195.520 B logici, 590.086.144 B sui membri e 189.568 KiB di check. Nessuna validazione dei profili di coalescenza SATA B–E.
* Uso quotidiano di r4+C0 per 1.722,855 s tra punti medi. Non è disponibile una finestra distinta da 15 minuti. Conserviamo un blocco con 82.929 azioni IRQ e 87.382 poll sulla porta attiva. Le due letture non permettono di isolare SMB, NFS o altri servizi.
* GnuTLS, mediana di CPU thread per 8 MiB utili di 1,0643516 s da solo (10 chiamate) e 1,14478202 s con NFS (4). Nel misto, 4,58395833 s di CPU per i 32 MiB delle quattro chiamate interamente osservate danno 143,249 ms/MiB. Due chiamate esterne escluse. Le mediane delimitano scenari osservati, senza intervallo di confidenza. Costi di copie e preparazione inclusi. Il tempo globale ha un intervallo diverso. Non si attribuiscono a CESA né questo costo né gli IRQ di sistema.

## Cosa spiega la taratura

[Calcolo](physical/calibrate.py) per build e offerta sui soli avvii freddi. Per IRQ/s, poll/s e frazione softirq il coefficiente è la mediana della metrica divisa per frame MAC/s in train. Si applica al tasso di frame osservato nella sessione esterna. È un controllo aggregato condizionale a posteriori. Per velocità, pausa e percentili si usa la mediana train della stessa metrica indipendentemente dai contatori. Nessuna di queste formule predice i tempi di una callback. Non si adattano parametri alle sessioni TCP. Le differenze di timer sono prove di trasferibilità del riferimento. La nuova strumentazione e l'ordine sequenziale restano fattori confondenti.

Il TSV di validazione riporta numero, estremi, mediane, media degli errori assoluti (MAE) e media percentuale degli errori assoluti relativi al singolo osservato (MAPE, vuota per divisore nullo). Estratto C2 con tre repliche fredde per riga.

| NFS | TX µs | MAE IRQ/s | MAPE IRQ | MAE poll/s | MAPE poll | MAPE byte/s |
|---|---:|---:|---:|---:|---:|---:|
| 8 | 0 | 71,49 | 13,20% | 52,05 | 7,32% | 2,27% |
| libera | 0 | 53,58 | 4,03% | 35,36 | 2,02% | 1,82% |
| libera | 64 | 319,17 | 20,02% | 244,50 | 12,43% | 0,81% |
| libera | 128 | 297,43 | 18,97% | 232,29 | 12,05% | 2,96% |

Il TSV delle coppie confronta solo posizioni fredde comuni. Riporta escursione fra repliche e numero di differenze individuali con segno opposto alla differenza delle mediane. A 8 MiB/s r4 ha 777 poll/s mediani, C2 786 e C1 847. Fra r4 e C2 una replica su tre inverte l'ordine. A NFS libera nelle due coppie fredde con r4 si osservano 1.723,5 poll/s per C2 contro 1.801,9 per r4. Il vantaggio di C2 sul throughput in queste coppie è di soli 43.695 B/s mediani, con un'inversione e un'escursione di 262.141 B/s per C2. A NFS libera C0 su r4 ha 134 IRQ/s mediani in più rispetto a OFF, con escursione di 240 IRQ/s per C0. Il costo assoluto del guardiano rimane incluso. Manca una sessione esterna per r4 e C1 che verifichi le graduatorie.

La misura più discriminante sarebbe la distribuzione della CPU per callback NAPI completa, associata a TX recuperati, RX, refill ed esito del completamento nella stessa invocazione, con costo sonda e interruzioni sottratti. Ripetere su r4, C1 e C2 contro i rispettivi controlli, con estremi comuni ai byte client. I costi elementari del simulatore restano esplorativi.
