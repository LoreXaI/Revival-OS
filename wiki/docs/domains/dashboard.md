# Dashboard e CLI

La dashboard della RC25 riunisce telemetria, configurazioni e controlli dei servizi. Lighttpd espone il pannello HTTPS e instrada le richieste ai gestori nativi. Le azioni amministrative passano attraverso il broker locale, che controlla il ruolo e l’operazione richiesta. Le richieste di modifica dal browser verificano anche l’origine. [Listener HTTPS](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/package/revival-lan-observer/lighttpd.conf) · [Gestione delle richieste](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/package/revival-lan-observer/management-cgi.c) · [Broker locale](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/package/revival-lan-observer/admin-broker.c)

## Ruoli e navigazione

Sul listener nativo l’autenticazione usa gli account Linux gestiti. L’appartenenza a `revival-admin` abilita la sessione amministrativa. Il profilo utente ordinario apre **Esplora file** e limita le operazioni alle concessioni disponibili e ai permessi effettivi sul filesystem. Un profilo di osservazione espone le viste di monitoraggio previste dal listener. Le voci applicative dipendono dalle funzionalità integrate nell’immagine e dallo stato dei pacchetti opzionali. [Ruolo amministrativo nel backend](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/package/revival-lan-observer/web-session.c#L137-L176) · [Profilo Esplora file](https://github.com/LoreXaI/Revival-OS/blob/main/ui/phase4/login.js#L54-L116) · [Visibilità delle viste](https://github.com/LoreXaI/Revival-OS/blob/main/ui/phase4/observer.js#L30-L82)

| Area | Informazioni e funzioni |
| --- | --- |
| **Panoramica** | Riepilogo dei volumi, traffico di rete e segnalazioni storage. |
| **Archiviazione** | Volumi e RAID, dischi e SMART, manutenzione, eventi e preparazione dischi secondo il profilo. |
| **Condivisioni** e **Utenti e gruppi** | Samba, NFS, permessi per cartella, Esplora file, identità Linux e accessi Samba. |
| **Rete** | Interfacce, traffico e impostazioni amministrative per IPv4 e HTTPS. |
| **Servizi di rete** | Stato di Samba, NFS e rTorrent, SFTP dati, accesso amministrativo SSH, Download Station e Revival Media. |
| **Sistema** | Identità, orario, hardware e ventola, standby, log, configurazioni, aggiornamenti e pacchetti. |

La [guida ai servizi](services.md) descrive i permessi per protocollo. Le [applicazioni](applications.md) descrivono Download Station e i pacchetti opzionali. [Menu del pannello](https://github.com/LoreXaI/Revival-OS/blob/main/ui/phase4/observer.html#L30-L84)

## Come leggere stato e diagnostica

Il browser aggiorna la telemetria a intervalli quando la scheda è visibile. Se una lettura fallisce, segnala che l’ultimo dato disponibile può essere obsoleto e mantiene l’ora del campione precedente. Una configurazione abilitata indica che la policy consente il servizio. La presenza di un listener, la disponibilità del volume e la prontezza dell’API sono osservazioni separate. Per esempio, aMule può avere il motore attivo mentre recupera l’API web e SFTP dati può avere una porta salvata mentre il servizio è fermo. [Aggiornamento della telemetria](https://github.com/LoreXaI/Revival-OS/blob/main/ui/phase4/observer.js#L1221-L1264) · [Stato SFTP](https://github.com/LoreXaI/Revival-OS/blob/main/ui/phase4/settings.js) · [Stato aMule](https://github.com/LoreXaI/Revival-OS/blob/main/apps/amule/revival-amule)

**Eventi storage** presenta le 32 voci più recenti di un registro limitato a 48. La presa visione di un avviso riguarda l’episodio attivo. **Svuota storico** usa la revisione visualizzata e lascia consultabili gli avvisi attivi, le prese visione e le serie SMART. **Log e diagnostica** legge il registro di sistema. **Nascondi righe già viste** avanza il cursore della vista, preservando il registro originale. [Registro storage](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/storage-events/README.md) · [Vista dei log](https://github.com/LoreXaI/Revival-OS/blob/main/ui/phase4/observer.html#L905-L926) · [Cursore del registro](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/config/revivalctl.c#L769-L827)

## Configurazione e controllo

**Sistema → Configurazioni** raccoglie i domini disponibili. **Verifica** controlla i valori, **Salva** registra la revisione desiderata e **Applica** la consegna al gestore del dominio. **Ripristina precedente** riapplica la revisione precedente conservata. Il pannello può mostrare differenze fra impostazioni desiderate, applicate e rilevate. L’applicazione della configurazione può riavviare il servizio interessato. I controlli specializzati di rete, account, pacchetti e preparazione dischi espongono i rispettivi gestori. [Pulsanti e campi del Configuration Manager](https://github.com/LoreXaI/Revival-OS/blob/main/ui/phase4/observer.html#L1135-L1165) · [Revisioni e comandi CLI](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/config/revivalctl.c#L629-L659)

**Aggiornamenti e pacchetti** mostra la versione della root, lo stato della preparazione dell’aggiornamento firmato e l’inventario delle applicazioni. Un’app installata può restare ferma. Lo stato si controlla dalla vista del singolo servizio o dalla CLI amministrativa. [Vista aggiornamenti](https://github.com/LoreXaI/Revival-OS/blob/main/ui/phase4/observer.html#L1088-L1134) · [Distribuzione e firme](https://github.com/LoreXaI/Revival-OS/blob/main/docs/releasing.md)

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
