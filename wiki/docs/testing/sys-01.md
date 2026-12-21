# SYS-01 · Quanto costa sorvegliare il NAS?

**Ricerca su base 1.91 r5.** Il controllo web autonomo e quello termico possono creare meno processi per giro. Nel guest, però, la fase delle verifiche cambia e alcuni campionamenti incontrano più spesso un lock occupato. **Entrambe le modifiche restano sperimentali.** Sul NAS non è stato installato nulla per SYS-01. Il risparmio di CPU sul Kirkwood resta da misurare.

[Collaudi](index.md) · [Termica](../domains/thermal.md) · [Dashboard](../domains/dashboard.md) · [Copertura ETH-06](https://github.com/LoreXaI/Revival-OS/blob/experimental/kirkwood-sim/wiki/docs/testing/eth06-coverage.md)

## Quale configurazione è in uso?

B ha verificato una volta i metadati in RAM, sullo stesso avvio H3/S1 della quiete ordinaria. Il lanciatore web autonomo controllava due server lighttpd, con stato operativo e marcatore TLS presente. Il controllo termico era adattivo, con pannello pronto, PIC campionato e controllo del pulsante attivo. Erano presenti il supervisore, Avahi, wsdd2 e crond. Entrambi i dischi erano in standby. Nessuna lettura dei dati, nessun risveglio richiesto.

La configurazione osservata dà priorità allo scenario autonomo della [prima serie QK-01](https://github.com/LoreXaI/Revival-OS/blob/0c2a6be14bf2f991424fbe4a4b9aa10aad275def/wiki/docs/testing/eth06.md#quiete-dei-servizi-r5-in-qemu). In quel guest abbiamo contato 8.858 creazioni in 300 s, circa 29,53/s. Il NAS aveva registrato 222 creazioni in 8 s, circa 27,75/s, poi 129 in 3 s. Una lettura successiva e due frequenze vicine non ricostruiscono la genealogia dei processi nella finestra fisica.

## Quanto si risparmia a parità di controllo?

| Percorso completo nel guest | Prima | Dopo | Verifiche conservate |
|---|---:|---:|---|
| Web autonomo, tra le uscite di due sleep | 36 | 30 | Rilettura rete, portante, nome, identità TLS e digest |
| Termica con cache ancora valida | 15 | 12 | Stato RAID, sensore, PIC e pubblicazione |
| Termica con riesame di entrambi i dischi | 31 | 22 | Anche ruolo, partizione, unità rotante, percorso e generazione |

L'unità è una creazione di task, inclusi i figli senza exec. In ogni giro web completo gli exec di awk scendono da otto a sei. Restano una chiamata al backend di rete, una al controllo TLS, una a sha256sum e due a stat. Il [primo intervento](https://github.com/LoreXaI/Revival-OS/commit/1a70772b8034ef3527b9cd42ceed09d818c1f13e) accorpa in awk la verifica dell'indirizzo, il calcolo della sottorete e la verifica del prefisso, evitando pipeline ridondanti. Nessuna memorizzazione della decisione di accesso. Su host, il solo frammento rete e TLS passa da 30 a 24 creazioni. Il validatore generale mantiene la tolleranza preesistente per alcuni separatori anomali. Una correzione di formato richiede una verifica distinta dei chiamanti.

Il [secondo intervento](https://github.com/LoreXaI/Revival-OS/commit/2e84a54a19c7f8151d5ceb4d1f4e59cdde273a80) verifica nove valori sysfs con la primitiva read della shell. Esige una sola riga testuale completa. Un valore troncato o una riga aggiuntiva provoca il ripiego prudenziale. Il controllo conserva cat su sync_action e sullo stato di ciascun membro. In Linux 6.12.119 questi attributi usano `__ATTR_PREALLOC` e la funzione show può essere richiamata a ogni lettura parziale. Una shell che legge un byte alla volta rischia di combinare stati diversi. Riferimenti nel kernel della prova in `drivers/md/md.c` alle righe 3139 e 5176 e in `fs/sysfs/file.c` alle righe 100–129. Scartata la prima proposta che sostituiva anche queste letture. Nessun processo residente aggiunto.

## Che cosa cambia su cinque minuti?

Due avvii distinti per configurazione, temperatura sintetica 36 °C, controllo PIC attivo, orologio virtuale icount shift 3. Ogni cella riporta i due avvii nello stesso ordine.

| Configurazione | Creazioni totali | CPU guest (s) | Giri web interi | Valutazioni storage da termica | Intervallo massimo tra pubblicazioni termiche stimate (s) |
|---|---:|---:|---:|---:|---:|
| Riferimento | 8.928 / 8.770 | 134,53 / 132,34 | 110 / 108 | 9 / 9 | 33,13 / 33,79 |
| Web | 8.284 / 8.111 | 129,06 / 127,17 | 112 / 111 | 9 / 8 | 61,14 / 62,49 |
| Termica | 8.152 / 8.192 | 124,07 / 124,34 | 109 / 110 | 7 / 7 | 60,90 / 61,80 |
| Entrambe | 7.466 / 7.591 | 118,07 / 119,77 | 112 / 112 | 6 / 7 | 60,69 / 69,84 |

Il tempo CPU somma gli incrementi del contatore Linux sum_exec_runtime registrati ai cambi di contesto della macchina virtuale. Include il pilotaggio del guest e può attraversare i bordi. Nessuna conversione in punti CPU del NAS. La combinazione riduce le creazioni medie da 8.849 a 7.528,5, circa il 14,9%. **Il lavoro complessivo non è identico.**

Il campionatore può terminare correttamente se trova occupato uno dei due lock. Nei due avvii combinati, rispettivamente tre e due tentativi della termica hanno incontrato il primo o il secondo lock. Contiamo solo invocazioni intere arrivate a storage-protection con uscita riuscita. Il massimo intervallo interno comprende anche il campionatore avviato da cron. Stimiamo la pubblicazione della cache termica dall'uscita del penultimo mv riuscito nella sequenza finale di [revival-storage-health](https://github.com/LoreXaI/Revival-OS/blob/cf205050549800bd6593fad9b82eab1fc34fc8c7/buildroot/full-system/revival-storage-health#L814-L820). La stima esclude cicli tagliati ai bordi e non misura direttamente la freschezza dei dati SMART. Il servizio eventi può a sua volta richiamare la protezione senza pubblicare questa cache.

Nel controllo con termica e storage isolati, entrambe le versioni completano nove valutazioni con intervalli massimi di 34,06 e 33,15 s. Nel profilo completo a 52 °C anche il riferimento arriva a 62,07 s. Cambiando lo shift a 2 il massimo scende a 33,38 s nel riferimento e 32,78 s nella combinazione. La fase relativa tra i servizi è quindi una variabile da controllare. Restano da verificare la contesa sul ferro e il tempo tra campioni realmente utilizzabili.

## Come ripetere e come decidere

La matrice comprende 16 avvii e 80 intervalli controllati contro il contatore globale del guest. Alle otto prove principali si aggiungono web isolato, termica con storage, temperatura alta e orologio alternativo, due configurazioni per confronto. Le finestre 8, 30, 60 e 300 s sono annidate. La coda di 3 s segue i primi 8. Rete chiusa, nessun client, RAID1 sintetico, seriali e stato ATA simulati. Il codice di partenza è la p1 `6a9f0aad` archiviata, con gli adattamenti QK-01. La prima serie è esclusa integralmente perché il lanciatore del guest ha scambiato il secondo server per un duplicato. La ripetizione distingue i due file PID, ricontrolla i due server e conserva tutti i fallimenti. Le 24 prove precedenti con web mostrano entrambi i processi nelle console archiviate.

Le prove di regressione hanno verificato 60 casi web per versione su dash e BusyBox, errori di selezione e rinnovo e il comportamento durante una modifica concorrente. Per la termica sono stati esercitati guasti su 12 attributi, ritorno al regime ordinario, scadenze, sensore, standby e PIC. In modalità utente ARM i test impiegano il kernel host. Le protezioni del NAS restano invariate.

Il guardiano del banco segue un percorso separato. Due processi C sintetici hanno superato 4 sequenze valide e 11 anomale per ruolo su host e ABI ARM926. Su pipe locali il supervisore PC ha acquisito due campioni di salute e cinque IRQ con copertura finale, ha interrotto per perdita simulata di portante e per annullamento, e ha raccolto entrambi i figli nei tre casi. L'equivalenza con il trasporto remoto e il profilo dei dischi resta da dimostrare. Nessun guardiano di prova installato.

| Priorità | Passo discriminante |
|---|---|
| Immediata, banco | Qualificare avvio, annullamento, scadenze, ultimo campione, chiusura e ripristino sul profilo ammesso. Separare misura del prodotto e costo del guardiano. |
| Altissima, web e termica | Variare la fase di cron rispetto alla termica. Verificare con lock contesi e dati scaduti il ripiego sicuro, il rinnovo della cache e la continuità del pulsante. |
| Alta, supervisione e storage | Verificare se si possono evitare i 21 readlink per aggiornamento osservati con Samba, mantenendo identità e conferma del socket. Separare acquisizione, pubblicazione e valutazione della protezione. |
| Media, cron e manutenzione | Valutare il costo di normalizzazioni duplicate senza spostare o disattivare scadenze e controlli. |
| Rientro ETH-06 | Proseguire le prove funzionali indipendenti. Riprendere i confronti prestazionali dopo guardie equivalenti e fondo ripetibile, con nuovo controllo S1 appaiato. Nessun nuovo fit Ethernet sui tempi di queste prove. |

B conserva l'esclusiva del banco. Prima di ogni eventuale misura occorrono un nuovo controllo di ammissione e un accordo sullo stop degli altri lavori. Per la quiete del prodotto si propone un ordine A–B–B–A con quattro finestre di 300 s e fase civile omologa. I cinque punti percentuali di CPU sono un obiettivo esplorativo. Per ritirare le proposte usare come riferimento la base `cf20505`, oppure annullare i due commit indipendenti su un ramo di prova. Nessun rollback richiesto sul banco.

[Ricetta e test](https://github.com/LoreXaI/Revival-OS/tree/8cd0348355e796a1cb13f14641bf61dc48bdc351/tools/sys-01) · [Tracce aggregate](evidence/sys-01/v1/traces.json) · [Risultati](evidence/sys-01/v1/results.json) · [Controlli](evidence/sys-01/v1/checks.json) · [Manifesto](evidence/sys-01/v1/manifest.json) · [Impronte](evidence/sys-01/v1/SHA256SUMS.txt)
