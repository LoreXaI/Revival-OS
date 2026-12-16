# Qualificazione di Revival OS Manager 0.2.0

Questa matrice riguarda il rilascio 0.2.0. Per gli sviluppi successivi consulta le [prove incrementali della 0.3.0](candidate-0.3.md).

Anteprima desktop del 16 dicembre 2026 per TS-419P+. La verifica del Manager riguarda i file prodotti sul PC, i trasferimenti e l’interfaccia. Il [collaudo fisico RC25 → 1.90](../../docs/evidence/v1.90/README.md) è riuscito tramite il sistema residente. La scheda hardware riporta quel risultato storico. Non dimostra una nuova installazione o un aggiornamento dal desktop.

## Perimetro e prove ripetibili

Il checkout iniziale era `3bd438603ced520cfe1af2efac16a7857638f925`. Il kit generico di riferimento è `v1.0-rc25-preview.2`, commit `d633b8b9388d798132407d3263877e02d12adcef`. Il tag `v1.90`, commit `15850a19714bd41dd13674e608ebdb58d1ec97c7`, pubblica sorgenti e wiki italiana. La sua preparazione da sorgenti richiede una build separata. Il template della preview 2 produce la preview 2.

Restano valide le evidenze del TS-419P+ del banco entro i rispettivi perimetri. Vedere [prima installazione](../../wiki/docs/flows/first-install.md), [aggiornamento](../../wiki/docs/flows/update-recovery.md) e [prove RC25](../../wiki/docs/testing/rc25.md). La migrazione completa con gli esatti artefatti preview 2 resta distinta.

| Ambiente | Verifica e risultato |
| --- | --- |
| Linux locale x86-64, Python 3.12.14, Qt 6.12.1 | Su 0.2.0 sono passate 93 prove con gli archivi reali della preview 2, compresi i due test di `tests/test_github_desktop.py` sulla selezione del canale, la cache offline e il mantenimento del tag in QML durante un aggiornamento dell’elenco. Il programma autonomo ha scaricato la fixture e renderizzato un fotogramma di 1200×790. Il controllo dei file ha confrontato gli adattatori WSL inclusi con i sorgenti locali. |
| [Ubuntu 24.04 in CI](https://github.com/LoreXaI/Revival-OS/actions/runs/49697846756), commit `0282b5e` | 89 prove superate e 4 escluse. Creato il deb e verificato il programma autonomo con catalogo sintetico e avvio Qt fuori schermo. Su Ubuntu 26.04 verificati localmente la risoluzione delle dipendenze in simulazione e gli otto pannelli dalla copia estratta. Resta la prova su installazione pulita. |
| [Windows Server 2025 in CI](https://github.com/LoreXaI/Revival-OS/actions/runs/49697846756), commit `0282b5e` | 77 prove superate e 16 escluse. Inno Setup ha installato il programma per utente. Verificati catalogo, JSON portabile tra codifiche, [rendering nativo con caratteri italiani](screenshots/windows.png) e disinstallazione. La configurazione WSL 2 completa resta da provare. |

Dalla directory `manager`, eseguire `python -m pytest -q`. Su Linux, per includere le prove con archivi reali, impostare `REVIVAL_TEST_PREVIEW_2` sulla cartella degli archivi verificati e rendere disponibili gli strumenti indicati nella [guida al kit](kit.md). Le prove usano identità sintetiche e immagini temporanee. I numeri della CI riguardano il commit indicato. I test che richiedono archivi locali o un altro sistema operativo rimangono esclusi dove i prerequisiti mancano.

## Matrice A01–A14

| ID | Funzione verificata | Limite o controllo residuo |
| --- | --- | --- |
| A01 | Ubuntu usa Python e Qt di sistema. Il candidato Windows per utente include il runtime. [Procedura Windows](windows.md). | Verificare installazione pulita, avvio e aggiornamento sui sistemi desktop dichiarati. |
| A02 | `tests/unit/test_catalog.py` verifica la fixture TUF firmata, alterazioni, scadenze, revoche e cache. `test_public_catalog.py` copre canali, cambi di tag e asset, cache e controlli degli indirizzi GitHub. | La selezione GitHub usa gli hash distribuiti col Manager. Manca una radice TUF di progetto approvata. Il canale stabile indica lo stato della pubblicazione, senza qualificare un percorso hardware. |
| A03 | [Prova di download](adr/catalog.md) di undici allegati e cinque archivi sorgenti per commit, confronto con Git ed esportazione offline. Firmware e kit rimangono esterni. | Le release nuove o modificate si possono consultare. Per abilitarne l’esportazione occorre verificare e aggiornare i dati incorporati. La cache offline non rileva ritiri successivi. |
| A04 | `tests/test_kit.py` e `tests/test_service.py` verificano preparazione standard, coppia di soccorso e firma in confronto al kit diretto. `tests/kit/test_wsl.py` copre consenso, ripresa, scambio e corruzione. | Su Linux il processo ospite ha assemblato e firmato immagini della preview 2 senza usare WSL. Restano da verificare la configurazione reale di Windows, la build Buildroot completa e l’overlay ARM. |
| A05 | Vault cifrato per dispositivo, importazione e creazione, rifiuto delle identità errate e confronto con gli ancoraggi della root in servizio. | Chiave SSH amministrativa e passphrase richiedono copie separate. Manca l’integrazione con il portachiavi del sistema operativo. |
| A06 | [Prove storage](adr/storage.md) su immagini, copia e rilettura di 512 MiB, digest di p1 e p2, errori di I/O e sostituzione del target. La GUI usa la capacità per preparare il file. Su [Windows Server 2025](https://github.com/LoreXaI/Revival-OS/actions/runs/49700856363/job/153097571409) sono riusciti il backup, la scrittura e la doppia rilettura di un VHDX da 64 MiB. | Selezione USB simulata nei test. Strumenti Linux e Windows separati per supporti di laboratorio interamente vuoti. Scrittura fisica fuori dalla GUI e non qualificata. Una prova su VHDX riguarda soltanto il disco virtuale. |
| A07 | `tests/test_service.py` verifica esclusione reciproca, ripresa del registro SQLite e verifica fallita. Un’operazione interrotta non riparte automaticamente. | Il registro non riconcilia lo stato del NAS dopo il riavvio. I comandi diretti kit e vault non passano dal registro della GUI. |
| A08 | Inventario dichiarato, guida QTS offline e piano con blocchi espliciti. | Nessuna migrazione automatica o modifica della NOR. |
| A09 | Preparazione e firma offline con estrazione della p1 di rollback da una copia completa della USB. | Invio, manutenzione, rollback e verifica dopo il riavvio restano al sistema residente. |
| A10 | Guida ai profili aMule e ReadyMedia. | Stato e versioni da leggere nella dashboard. Nessuna installazione remota né catalogo applicativo operativo. |
| A11 | Sei condizioni di recovery, guida locale, copia e verifica dei file. | Guida QNAP esterna, nessuna immagine proprietaria inclusa. I dati SATA e lo stato p2 richiedono protezione dedicata. |
| A12 | `tests/test_desktop.py` esercita le otto viste IT/EN, aiuto da tastiera ed Escape. Riferimenti a 1280×860 e 1024×700. | Il rendering fuori schermo non copre il ridimensionamento del desktop reale, i lettori di schermo o tutti i livelli di zoom. |
| A13 | Anteprima ed esportazione JSON con soli campi selezionati. Annunci Bonjour su richiesta, test dei candidati e inventario manuale. | Un annuncio non autentica il modello. Conservare separatamente le informazioni private dell’inventario e dei supporti. |
| A14 | Workflow desktop indipendente, versioni ricavate dal progetto, checksum del candidato e [note sulle dipendenze](../../THIRD_PARTY_NOTICES.md). | Firma pubblica, riproducibilità binaria e verifica completa di avvisi e sorgenti corrispondenti restano aperte. |

## Distribuzione e fiducia

L’esecuzione di un kit locale richiede consenso e fiducia nel codice scelto. La [prova TUF](adr/catalog.md) usa un’autorità sintetica separata. Nessuna chiave di produzione è stata creata o installata. I dati di verifica inclusi nel Manager riguardano le release già esaminate e dipendono dall’integrità del pacchetto desktop.

Il deb include i sorgenti Python di TUF e jsonschema con le rispettive licenze. La ricetta Windows mantiene Qt dinamico e raccoglie licenze e inventari SPDX disponibili. Dal commit `8f9f3e0` include anche la licenza del runtime CPython. Verificare ogni nuovo pacchetto contro l’elenco effettivo delle librerie. I file raccolti nell’ambiente di build possono includere strumenti di sviluppo e omettere componenti nativi. Le icone SVG sono locali. I pacchetti APT di sviluppo, le copie delle release e la distribuzione Ubuntu Base per WSL restano esterni.

## Nota per gli sviluppatori firmware e prossimo audit

Mantenere identificabili commit, profilo, template, versione del contratto, manifest, formati degli artefatti, codici d’uscita e witness macchina. Segnalare le variazioni di layout, chiavi, boot, recovery, aggiornamento e pacchetti. Nessuna modifica firmware è richiesta dal prototipo.

Il [confronto con v1.90](firmware-1.90.md) è completato. Per le release successive usare `python tools/audit_release.py TAG --repo ..`. Il confronto del tag di riferimento con sé stesso ha prodotto zero modifiche. Il risultato è una lista di revisioni da esaminare, non una qualificazione automatica. Verificare anche i file non classificati, le dipendenze indirette, il manifest effettivo e gli artefatti pubblicati. Mantenere i witness ancora pertinenti e ripetere soltanto i controlli il cui input, ambiente o significato è cambiato.

| Contratto | Autorità della baseline | Verifica del delta |
|---|---|---|
| Preparazione | kit, sorgenti Git, BUILD-INFO, SHA256SUMS, kernel.release | Legare commit e kit, controllare preflight, UUID, layout, coppia di avvio e report. |
| Aggiornamento | buildroot/package/revival-lan-observer/management-cgi.c e ui/phase4/settings.js | Verificare /api/system-update, stato e azioni begin, chunk, verify, arm, cancel. Rivedere sessione, identità, autorizzazioni e risultati prima di integrare il client remoto. |
| Applicazioni | /api/apps e buildroot/full-system/apps | Verificare elenco, inspect, install, rollback, uninstall, versioni, ABI e persistenza. Non inferire capacità dai soli servizi presenti. |
| Ripristino | RootFS1, preflight NOR, guide del profilo e vendor | Separare rollback in prova, root in servizio, disponibilità del soccorso e stato loader. |

### Prove residue sul banco autorizzato

1. Prima della prova registrare revisione esatta, modello, configurazione, stato iniziale, backup verificati, piano di ritorno, consenso e risultato atteso. Iniziare dalla lettura dell’identità e del sistema effettivamente avviato.
2. Su PC e USB di laboratorio dedicata controllare identità, capacità, disco di sistema escluso, rimozione e sostituzione, interruzione e rilettura indipendente. Su Windows verificare WSL 2 e separatamente lo storage nativo. Provare attivazione, riavvio, importazione della distribuzione dedicata, gestione dello spazio e preparazione attraverso WSL 2 su un host autorizzato.
3. Confrontare prima gli artefatti offline. Sul solo banco autorizzato confermare le fasi coinvolte, includendo versione dopo reboot, chiavi, servizi, p2 e volumi ove applicabile. Interrompere se identità o prerequisiti divergono. Conservare witness, limiti e stato finale. Nessuna riscrittura NOR o prova di recupero vendor per una sola modifica applicativa.
