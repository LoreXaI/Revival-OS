# Confronto di Revival OS con TrueNAS e OpenMediaVault

Il confronto parte da Revival OS `d633b8b9388d798132407d3263877e02d12adcef` e dal perimetro del QNAP TS-419P+. I dossier collegano ogni proposta al sorgente da cui nasce, al percorso già disponibile in Revival e a una prova che ne renderebbe valutabile l’adozione. L’ordine qui sotto indica i punti da discutere per primi, prima di scegliere un piano. [Qualificazione RC25](../v1.0-rc25/README.md) · [Inventario del TS-419P+](../storage-native/README.md) · [Piano e budget della dashboard](../../dashboard-plan.md)

| Dossier | Punti per il confronto |
| --- | --- |
| [Dashboard](dashboard.md) | Freschezza del dato, azione RAID, finestre delle metriche CPU e dettagli di rete. Presentazione e interazioni nel browser, con riuso dei campioni e dei dati esistenti. |
| [Storage, SMART e RAID](storage.md) | Motivi di esclusione del ricambio, copertura della manutenzione dopo una sostituzione, interpretazione SMART e visibilità dello spazio. Conservare il costo passivo di consultazione e le garanzie dell’assemblaggio Linux MD. |
| [Configurazione e servizi](services.md) | Ridurre le interruzioni durante modifiche di policy, rendere visibili gli effetti di configurazione e rendere verificabile il ripristino. |
| [Aggiornamento e ripristino](updates.md) | Riconoscere la root in uso, la candidata e il rollback. Mostrare precondizioni verificabili e rientro dei servizi in base alla configurazione effettiva. |

## Decisioni da discutere per prime

1. **Rendere leggibile lo stato operativo nella dashboard.** Una fixture Firefox ha mostrato «RAID Regolare» su una rilevazione di dieci minuti prima e «CPU 25%» come media dell’intera pausa. La suite polling conferma che la scheda nascosta sospende le letture. I dati già disponibili permettono di qualificare l’età, l’intervallo CPU e l’azione RAID, con dettagli espandibili. Il carico si valuta con i budget già definiti per byte iniziali, richieste per vista, CPU, RSS e risvegli. [Design della console](../../../design.md#confine-fra-client-e-nas) · [Dossier dashboard](dashboard.md)
2. **Limitare gli effetti delle modifiche amministrative.** Con client invariati e servizio attivo, cambiare la sola scelta di avvio automatico NFS ha prodotto stop e start in quattro casi su quattro su una fixture host. L’effetto su una copia in corso richiede una misura dedicata. [Adattatore NFS](https://github.com/LoreXaI/Revival-OS/blob/d633b8b9388d798132407d3263877e02d12adcef/buildroot/full-system/config/adapters/nfs#L59-L64) · [Apply comune](https://github.com/LoreXaI/Revival-OS/blob/d633b8b9388d798132407d3263877e02d12adcef/buildroot/full-system/config/data-policy.sh#L464-L485) · [Dossier servizi](services.md)
3. **Rendere spiegabili recuperi e verifiche.** L’identità del ricambio, il ruolo atteso e la ripresa della sostituzione sono già protetti. Il confronto riguarda soprattutto la spiegazione degli esiti e la continuità dell’evidenza quando cambia un membro. Alla stessa esigenza risponde un riepilogo verificato dell’aggiornamento con candidata, rollback e accesso amministrativo. [Recupero RAID in Revival](../storage-native/raid-recovery.md) · [Dossier storage](storage.md) · [Dossier aggiornamenti](updates.md)

## Revisioni di riferimento

| Progetto | Revisione ispezionata |
| --- | --- |
| TrueNAS Middleware | `TS-27.0.0`, [36ca4ae9897249b551ef3cc0b9f1849668f347d2](https://github.com/truenas/middleware/commit/36ca4ae9897249b551ef3cc0b9f1849668f347d2) |
| TrueNAS WebUI | `TS-27.0.0`, [17cc4bd26e76c73b75f01a5c1da8ab442f8be634](https://github.com/truenas/webui/commit/17cc4bd26e76c73b75f01a5c1da8ab442f8be634) |
| OpenMediaVault | `master`, al 15 dicembre 2026, [f419071e9e76e901a01da866a9a54e2f2f6c612a](https://github.com/openmediavault/openmediavault/commit/f419071e9e76e901a01da866a9a54e2f2f6c612a) |

I dossier riprendono comportamenti e criteri dal sorgente. Un eventuale riuso diretto richiede l’attribuzione e la verifica dell’intestazione del file e delle dipendenze coinvolte. TrueNAS pubblica un testo separato per le parti Middleware marcate Enterprise. OpenMediaVault dichiara GPL-3 con eccezioni specifiche per alcuni file e asset. [Licenza Middleware](https://github.com/truenas/middleware/blob/36ca4ae9897249b551ef3cc0b9f1849668f347d2/LICENSE) · [Termini Enterprise](https://github.com/truenas/middleware/blob/36ca4ae9897249b551ef3cc0b9f1849668f347d2/LICENSE.IX) · [Licenza WebUI](https://github.com/truenas/webui/blob/17cc4bd26e76c73b75f01a5c1da8ab442f8be634/LICENSE) · [Attribuzioni OMV](https://github.com/openmediavault/openmediavault/blob/f419071e9e76e901a01da866a9a54e2f2f6c612a/deb/openmediavault/debian/copyright) · [Avvisi Revival](../../../THIRD_PARTY_NOTICES.md)

## Interventi qualificati

- La dashboard usa i campioni esistenti per l’età e l’azione RAID, l’intervallo CPU e il traffico per porta. Icone, indicatori e grafico riprendono la palette e la gerarchia di Revival. [Risultati nel piano dashboard](../../dashboard-plan.md)
- Cambiare l’avvio automatico NFS a client e accesso invariati aggiorna la preferenza senza riavviare il servizio. La regressione ARM926 verifica i PID, gli export e la continuità del mount del client. [Fixture NFS e Samba](../../../buildroot/full-system/test-data-write-services-qemu.py)
- Il turno RAID del 15 dicembre ha portato a una correzione distinta della scrivibilità di sysfs e del recupero delle verifiche rimaste senza esito. [Audit della manutenzione](../storage-native/maintenance-audit.md#turno-raid-del-15-dicembre-2026)

## Estensione della candidata

- **Storage.** Il piano di sostituzione spiega i vincoli del disco ricavati dal controllo nativo e offre un aiuto contestuale. In Manutenzione la copertura dei membri attuali è distinta dagli esiti storici. La diagnostica SMART mantiene distinti l’ultimo self-test, le ambiguità di attribuzione e gli errori precedenti. Il preavviso spazio si estende ai volumi aggiuntivi gestiti, con isteresi e campioni già previsti. [Storage, SMART e RAID](storage.md)
- **Condivisioni.** Il dettaglio della cartella mostra condivisioni SMB dirette e superiori, configurazione dei client NFS ed export riscontrato. L’anteprima SMB usa gli stessi dati per spiegare le conseguenze prima di confermare. [Configurazione e servizi](services.md)
- **Aggiornamento.** La pagina mostra i riferimenti alle immagini verificate e i blocchi già individuabili, con una lettura esplicita sul rientro dei servizi. La provenienza dell’identità in uso dipende dalla verifica dell’immagine e dalla ricevuta del writer del soccorso. [Aggiornamento e ripristino](updates.md)
