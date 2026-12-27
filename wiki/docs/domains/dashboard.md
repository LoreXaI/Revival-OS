# Dashboard e CLI

Per la candidata dopo la composizione 96 consulta [Dashboard 1.91, funzioni e prove](../testing/console-191.md). Le schermate precedenti restano riferimenti storici.

![Panoramica di Revival OS 1.90 con volume, RAID, risorse e rete](../images/dashboard-1.90.png)

Schermata Firefox degli asset della candidata 1.90 con telemetria di esempio. [Collaudo del NAS fisico](../testing/v1.90.md) · [Programma desktop](../flows/manager.md)

La dashboard riunisce telemetria, configurazioni e controlli dei servizi. Questa guida segue le etichette del sorgente corrente. Le etichette e l’organizzazione del menu possono variare con la build installata. Lighttpd espone il pannello HTTPS e instrada le richieste ai gestori nativi. Le azioni amministrative passano attraverso il broker locale, che controlla il ruolo e l’operazione richiesta. Le richieste di modifica dal browser verificano anche l’origine. [Piano della dashboard](https://github.com/LoreXaI/Revival-OS/blob/main/docs/dashboard-plan.md) · [Listener HTTPS](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/package/revival-lan-observer/lighttpd.conf) · [Broker locale](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/package/revival-lan-observer/admin-broker.c)

## Come valutare una nuova interfaccia

Nella candidata 1.91 il progetto richiede un giudizio visivo distinto dalle verifiche tecniche. Per una modifica sostanziale confrontare almeno due composizioni nel browser, sullo stesso compito. Se è stato fornito un modello da riprendere, confrontarlo alla stessa dimensione della finestra e poi a parità di spazio utile. Valutare proporzioni, stati, leggibilità, facilità di scelta e qualità della resa. Correggere gli scostamenti ingiustificati e ripetere il confronto.

Conservare il prima e il dopo per ogni vista. Indicare il parere dello specialista quando disponibile oppure l’autoverifica, insieme ai limiti e alle verifiche funzionali. I [criteri per il collaudo](../testing/index.md#revisione-visiva-della-dashboard) e la [procedura completa nel ramo](https://github.com/LoreXaI/Revival-OS/blob/candidate/1.91/docs/ui-review.md) guidano le prossime revisioni. Le schermate già pubblicate documentano la rispettiva versione.

## Ruoli e navigazione

Sul listener nativo l’autenticazione usa gli account Linux gestiti. L’appartenenza a `revival-admin` abilita la sessione amministrativa. Il profilo utente ordinario apre **Esplora file** e limita le operazioni alle concessioni disponibili e ai permessi effettivi sul filesystem. Un profilo di osservazione espone le viste di monitoraggio previste dal listener. Le voci applicative dipendono dalle funzionalità integrate nell’immagine e dallo stato dei pacchetti opzionali. [Ruolo amministrativo nel backend](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/package/revival-lan-observer/web-session.c#L137-L176) · [Profilo Esplora file](https://github.com/LoreXaI/Revival-OS/blob/main/ui/phase4/login.js#L54-L116) · [Visibilità delle viste](https://github.com/LoreXaI/Revival-OS/blob/main/ui/phase4/observer.js#L30-L82)

All’apertura, dopo una ricarica e alla riattivazione della scheda, **Verifica dell’accesso…** copre la dashboard fino alla conferma della sessione. Se la sessione è scaduta o sono cambiati utente o ruolo, il login spiega il motivo e conserva il collegamento di partenza. Quando il servizio è temporaneamente indisponibile, **Riprova** consente di ripetere il controllo. [Prove del login](https://github.com/LoreXaI/Revival-OS/blob/main/ui/phase4/test-login.py)

| Area | Informazioni e funzioni |
| --- | --- |
| **Panoramica** | Avviso storage attivo, disponibilità del volume dati, stato RAID e riepilogo di attività. |
| **Archiviazione** | Dischi e volumi, manutenzione ed eventi. Gli amministratori possono gestire il RAID. |
| **File e accessi** | Esplora file, permessi per cartella, identità Linux, utenti Samba, SMB, NFS e SFTP dati. |
| **Rete** | Interfacce e traffico, indirizzamento IPv4, accesso HTTPS e accesso remoto. |
| **Applicazioni** | Download Station e Revival Media, secondo i componenti disponibili. |
| **Sistema** | Stato dei servizi, identità e orario, hardware e ventola, energia e standby, log, configurazioni, aggiornamenti e pacchetti. |

Su schermo stretto **Menu** apre le destinazioni, mentre **Console** raccoglie i comandi consentiti dal profilo. La [guida ai servizi](services.md) descrive i permessi per protocollo. Le [applicazioni](applications.md) descrivono Download Station e i pacchetti opzionali. [Menu del pannello](https://github.com/LoreXaI/Revival-OS/blob/main/ui/phase4/observer.js)

La Panoramica carica gli asset della sola consultazione iniziale. Le viste operative si caricano alla prima apertura. La candidata è stata verificata con fixture Firefox, una root ARM926 e una review indipendente. Il confronto delle risorse e le condizioni per promuovere un firmware sono nel piano di collaudo. [Esito della candidata sorgente](https://github.com/LoreXaI/Revival-OS/blob/main/docs/dashboard-plan.md#esito-della-candidata-sorgente)

## Primo volume dati e frontale

Nella candidata 1.91, **Archiviazione → Dischi e volumi → Gestione RAID** presenta **Crea il volume dati principale** quando il NAS riconosce due dischi SATA interni vergini idonei e il volume principale è ancora da configurare. Entra con un amministratore, scegli esplicitamente i due dischi, verifica il piano e leggi l’identità e gli effetti sui dati prima di confermare. Il piano crea e registra il RAID1. Usa poi **Monta volume** per abilitarne l’accesso. Con il volume in lettura e scrittura la dashboard apre i percorsi per utenti e condivisioni. Le concessioni si assegnano esplicitamente.

Per una prima configurazione Samba, apri **File e accessi → Utenti Samba** dopo aver montato il volume in scrittura. **Configura SMB in lettura e scrittura** inizializza il registro degli accessi vuoto quando il servizio è ancora da configurare. Scegli poi a quale utente concedere l’accesso e avvia Samba da **Stato servizi**. Gli utenti Linux e gli utenti dedicati a Samba possono ricevere concessioni secondo le regole della condivisione.

### Dischi e volumi

In **Dischi e volumi**, seleziona un membro del RAID1. Sulle porte qualificate, **Identifica disco** fa lampeggiare il LED verde con una breve serie di letture. Se il disco è in standby puoi annullare prima del risveglio. La cornice sul frontale indica il disco scelto. Per rivedere una registrazione apri **Dettagli RAID e filesystem → Verifica baie**. [Disponibilità e limiti nella candidata](../testing/console-191.md#quale-comportamento-e-previsto-dopo-la-qualifica).

Nella candidata 1.91 (4ea6c1b), **Panoramica** mostra il frontale una sola volta. Seleziona un disco per vedere a quale volume appartiene. **SMART** apre la scheda del disco e permette di confrontarla con le altre. **Gestione RAID** apre configurazione, partizioni e operazioni consentite. La scelta del disco nel piano resta esplicita. I collegamenti precedenti e il pulsante Indietro continuano a funzionare.

Il primo inventario completo del controller 7042 legge da sysfs il numero di porta SATA e, quando disponibile, l’identità WWID usata da SMART. Il servizio conserva in RAM la corrispondenza per quella connessione. Un nuovo inserimento o un riavvio cambia la chiave. La cache serve solo alla visualizzazione. Non aggiunge interrogazioni SMART, timer o risvegli programmati. Se manca il numero della porta, la vista mostra i dischi rilevati con il nome ATA disponibile. L’ordine di Linux non identifica i vassoi. La sequenza di [avvio dei dischi](../testing/bay-01.md) è una verifica separata.

**Esplora file** permette di selezionare la riga o l’icona e apre la cartella dal nome. La barra della selezione mostra le azioni consentite. Esc o × annullano la selezione. Nei testi dei comandi abbiamo seguito le [indicazioni di Designers Italia](https://designers.italia.it/design-system/fondamenti/linguaggio/) e usato la [raccolta di formule ricorrenti](https://en.wikipedia.org/wiki/Wikipedia:Signs_of_AI_writing) come promemoria di revisione.

[Panoramica](../testing/evidence/dashboard/baie-v2/sata-1280.png) · [SMART](../testing/evidence/dashboard/baie-v2/smart-1280.png) · [Gestione RAID](../testing/evidence/dashboard/baie-v2/gestione-1280.png) · [Telefono](../testing/evidence/dashboard/baie-v2/volumi-320.png) · [Esplora file](../testing/evidence/dashboard/baie-v2/file.png)

**BAIE-02.** In Firefox su dati sintetici la panoramica conserva 12 richieste oltre al documento a 320, 390, 768 e 1280 px. I cinque asset modificati che usa crescono di 3.045 byte compressi. Il guest ARM926 ha servito tutti i 44 asset attesi. La prova copre anche il [percorso magnet](../testing/rtorrent.md). Resta da misurare il costo sulla CPU del NAS. Per tornare alla versione precedente usare il [percorso di ripristino](../flows/update-recovery.md) con la coppia P4 precedente. [Esiti](../testing/evidence/dashboard/baie-v2/results.json) · [Manifesto](../testing/evidence/dashboard/baie-v2/manifest.json) · [Impronte](../testing/evidence/dashboard/baie-v2/SHA256SUMS.txt)

### Verifica sul TS-419P+

La verifica delle baie sul NAS di collaudo risale alla candidata 1.91 con codice `4ea6c1b` e profilo P4. Il [successivo aggiornamento di Download Station](../testing/rtorrent.md#verifica-sul-ts-419p) ha sostituito il solo gestore dei torrent. Le porte SATA 1 e 2 coincidono con `port_no` di Linux e i due dischi corrispondono alle rispettive identità SMART. Entrambi hanno superato la verifica SMART (28 e 26 °C). RAID1 con entrambi i membri presenti, nessuna ricostruzione e protezione normale. Le porte 3 e 4 e la corrispondenza completa con i vassoi restano da verificare.

Il primo controllo HTTPS ha restituito un errore. La ripetizione separata nello stesso avvio ha verificato CA, nome del server e identità dei sei file web confrontati. Nessuna operazione sui file o sulle sessioni torrent. Il rientro alla versione precedente è stato provato su ARM926. [Esiti fisici](../testing/evidence/dashboard/baie-v2-nas/results.json) · [Manifesto fisico](../testing/evidence/dashboard/baie-v2-nas/manifest.json) · [Impronte fisiche](../testing/evidence/dashboard/baie-v2-nas/SHA256SUMS.txt)

### Collaudo precedente del primo volume

Il tema chiaro è quello iniziale. La scelta del tema scuro si conserva nel browser. In QEMU ARM926 due dischi sintetici hanno superato creazione e rimontaggio del RAID1. Un utente Linux collegato a Samba ha scritto, riletto e rimosso un file tramite SMB3 cifrato. [Schermata chiara](../testing/evidence/dashboard/baie-v1/frontale-chiaro.png) · [Schermata scura](../testing/evidence/dashboard/baie-v1/frontale-scuro.png) · [Esiti](../testing/evidence/dashboard/baie-v1/results.json) · [Manifesto](../testing/evidence/dashboard/baie-v1/manifest.json) · [Impronte](../testing/evidence/dashboard/baie-v1/SHA256SUMS.txt)

## Come leggere stato e diagnostica

La telemetria si aggiorna ogni 15 secondi nelle viste che la usano, quando la scheda è visibile. Dopo un errore il browser indica l’ultima ricezione riuscita e dirada i tentativi automatici. La Panoramica mostra la velocità di rete dell’intervallo corrente, anche quando vale zero. Quando l’intervallo è indisponibile, **Interfacce e traffico** conserva l’ultimo dato valido con durata, età e interfacce coinvolte. L’età SMART appartiene al campione del singolo disco. Una configurazione abilitata indica che la policy consente il servizio. La presenza di un listener, la disponibilità del volume e la prontezza dell’API sono osservazioni separate. Per esempio, aMule può avere il motore attivo mentre recupera l’API web e SFTP dati può avere una porta salvata mentre il servizio è fermo. [Telemetria](https://github.com/LoreXaI/Revival-OS/blob/main/ui/phase4/observer.js) · [Stato SFTP](https://github.com/LoreXaI/Revival-OS/blob/main/ui/phase4/settings.js) · [Stato aMule](https://github.com/LoreXaI/Revival-OS/blob/main/apps/amule/revival-amule)

**Eventi storage** presenta le 32 voci più recenti di un registro limitato a 48. La presa visione di un avviso riguarda l’episodio attivo. **Svuota storico** usa la revisione visualizzata e lascia consultabili gli avvisi attivi, le prese visione e le serie SMART. **Log e diagnostica** legge il registro di sistema. **Nascondi righe già viste** avanza il cursore della vista, preservando il registro originale. [Registro storage](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/storage-events/README.md) · [Vista dei log](https://github.com/LoreXaI/Revival-OS/blob/main/ui/phase4/observer.html#L905-L926) · [Cursore del registro](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/config/revivalctl.c#L769-L827)

## Configurazione e controllo

**Sistema → Configurazioni** raccoglie i domini disponibili. **Verifica** controlla i valori, **Salva** registra la revisione desiderata e **Applica** la consegna al gestore del dominio. **Ripristina precedente** riapplica la revisione precedente conservata. Il pannello può mostrare differenze fra impostazioni desiderate, applicate e rilevate. L’applicazione della configurazione può riavviare il servizio interessato. I controlli specializzati di rete, account, pacchetti e preparazione dischi espongono i rispettivi gestori. [Pulsanti e campi del Configuration Manager](https://github.com/LoreXaI/Revival-OS/blob/main/ui/phase4/observer.html#L1135-L1165) · [Revisioni e comandi CLI](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/config/revivalctl.c#L629-L659)

In **Aggiornamenti e pacchetti**, la riga **Sistema in uso** mostra versione e modalità della root. La vista riusa un campione recente o effettua una lettura all’ingresso. **Rileggi il sistema** aggiorna il dato su richiesta. Durante una procedura in corso, la vista segue l’avanzamento tramite l’API dell’aggiornamento. **Installa un pacchetto** agisce sulle applicazioni. Un’app installata può restare ferma e il suo stato si controlla dalla vista del servizio o dalla CLI amministrativa. [Vista aggiornamenti](https://github.com/LoreXaI/Revival-OS/blob/main/ui/phase4/observer.html) · [Distribuzione e firme](https://github.com/LoreXaI/Revival-OS/blob/main/docs/releasing.md)

### Riferimento per le letture CLI

| Informazione | Comando |
| --- | --- |
| Domini disponibili e impostazioni di un servizio | `revivalctl config catalog` e `revivalctl config get samba` oppure `revivalctl config get nfs` |
| Identità Linux e concessioni Samba | `revivalctl accounts get` e `revivalctl access shares-get` |
| Stato SSH, SFTP amministrativo e SFTP dati | `revivalctl remote status` e `revivalctl sftp get` |
| Salute, avvisi e serie storage | `revivalctl storage health`, `revivalctl storage events`, `revivalctl storage smart` e `revivalctl storage protection` |
| Registro diagnostico | `revivalctl logs` |
| Versioni applicative e stato dei servizi opzionali | `revivalctl apps list`, `revivalctl amule summary` e `revivalctl media status` |
| Stato dell’aggiornamento di sistema | `revivalctl system-update status` |

La CLI amministrativa e le API del pannello richiamano i gestori nativi. Le viste del browser organizzano le risposte secondo il ruolo e le funzionalità della release. [Instradamento dei comandi amministrativi](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/config/revivalctl.c#L662-L718) · [Letture CLI della RC25](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/config/revivalctl.c#L954-L1028)

## Collaudi

Le prove Firefox usano gli asset estratti dalla candidata con risposte di prova. Coprono navigazione, ruoli, telemetria, configurazione dei servizi e flussi applicativi. I banchi ARM926 esercitano listener HTTPS, sessioni, rifiuto delle richieste non autorizzate e operazioni su uno storage virtuale. Sul TS-419P+ sono documentati il ritorno di HTTPS dopo il riavvio ordinato RC25 e lo stato osservato dei servizi. Le prove del browser attestano la logica della vista. Gli esiti dei gestori e dei listener sono verificati nei rispettivi banchi. [Suite Firefox](https://github.com/LoreXaI/Revival-OS/blob/main/ui/phase4/test-settings.py) · [Autenticazione web in ARM926](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/package/revival-lan-observer/test-web-auth-qemu.py) · [Registro di qualificazione RC25](https://github.com/LoreXaI/Revival-OS/blob/main/docs/evidence/v1.0-rc25/README.md)
