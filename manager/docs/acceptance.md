# Qualificazione incrementale e integrazione firmware

Revival OS Manager 0.1.0, anteprima desktop del 16 dicembre 2026. Firmware di confronto `v1.0-rc25-preview.2`, commit `d633b8b9388d798132407d3263877e02d12adcef`. Checkout iniziale `3bd438603ced520cfe1af2efac16a7857638f925` con sviluppo firmware parallelo. Il [collaudo fisico RC25 → 1.90](../../docs/evidence/v1.90/README.md) è riuscito. Il Manager ne mostra il risultato storico. Il collaudo ha usato il percorso di aggiornamento residente.

## Cosa rimane valido

Il TS-419P+ del banco ha evidenze reali di avvio, soccorso, ritorno QNAP, aggiornamento e servizi nei rispettivi perimetri. Vedere [prima installazione](../../wiki/docs/flows/first-install.md), [aggiornamento](../../wiki/docs/flows/update-recovery.md) e [prove RC25](../../wiki/docs/testing/rc25.md). La migrazione completa con gli esatti artefatti preview 2 resta distinta. Il Manager non modifica la qualifica del firmware. L’orchestrazione desktop aggiunge rischi propri di selezione, trasferimento, interpretazione dei risultati e interruzione.

## Decisioni

Python 3.12 e Qt Quick in un unico frontend permettono di riutilizzare i contratti Python del kit. Un secondo runtime web o un fork di un imager aggiungerebbero una seconda interfaccia da mantenere. PyInstaller onedir mantiene Qt dinamico. La distribuzione candidata resta da verificare su installazioni pulite, inclusi licenze e aggiornamento del Manager. SQLite memorizza impostazioni ed eventi locali. Un lock per utente impedisce job simultanei del servizio. Al riavvio si marcano interrotti i job incompleti senza rieseguirli. Il registro conserva impronte. Non ricostruisce da solo lo stato fisico. I report di assemblaggio restano nella destinazione privata. I comandi kit e vault diretti usano gli adattatori senza passare dal registro GUI.

La selezione da cartella locale è esplicita e richiede fiducia personale nel codice. TUF usa una radice separata per le prove. Nessuna chiave di produzione è stata generata o installata. Decisioni e licenze in [catalogo](adr/catalog.md), [supporti](adr/storage.md) e [kit](kit.md). Prima di distribuire pubblicamente completare la revisione delle licenze Qt/PySide6, Python, librerie native e transitive e le offerte di sorgente applicabili. Le icone SVG sono locali. I pacchetti APT di sviluppo e la copia della release non fanno parte del deb.

## Matrice A01–A14

Sul PC Linux x86-64, Python 3.12.14, Qt/PySide6 Essentials 6.12.1, suite completa con archivi reali e identità sintetiche, 66 test passati in 43,72 s. Verifica riproducibile dalla directory manager con `REVIVAL_TEST_PREVIEW_2` impostata sulla directory degli archivi e gli strumenti nel PATH, poi `python -m pytest -q`. Le immagini con chiavi di prova restano temporanee. La suite misura il Manager separatamente dal collaudo fisico della 1.90.

| ID | Esito osservato e limite |
|---|---|
| A01 | Linux, avvio nativo del binario e avvio offscreen dalla copia estratta del deb. Installazione pulita e Windows da provare. Ricetta Inno Setup e workflow separato predisposti. |
| A02 | tests/unit/test_catalog.py, fixture TUF firmata, alterazioni, scadenze, revoche e cache. Download GitHub simulato. Manca l’ancora ufficiale. |
| A03 | tools/stage_local.py ha verificato tag, kit e sorgenti reali. Archivi esterni al pacchetto. Il canale ufficiale rimane da attivare. |
| A04 | tests/test_kit.py e tests/test_service.py, immagine, soccorso, firma e confronto col kit diretto. Buildroot completo e overlay ARM da verificare. |
| A05 | Vault cifrato, chiavi sintetiche, importazione e creazione, rifiuto dispositivo errato, aggiornamento con ancoraggi esistenti. Nessuna integrazione portachiavi OS. |
| A06 | tests/unit/test_storage.py, test_linux_lab.py, tests/integration/test_storage_kit.py. Copia e rilettura di 512 MiB e controlli p1/p2 su file. Helper Linux separato solo per laboratorio. Scrittura USB fisica e Windows non provate. |
| A07 | tests/test_service.py, blocco concorrenza, riapertura journal, verifica fallita, nessun replay. Riconciliazione post-boot e ripresa parziale non implementate. |
| A08 | Guida QTS offline e piano senza scritture. Inventario dichiarato, nessuna migrazione automatica. |
| A09 | Firma offline anche con estrazione automatica della root di rollback. Invio, manutenzione, rollback e verifica dopo il riavvio restano al sistema residente. |
| A10 | Guida per profili aMule e ReadyMedia. Stato e versioni da leggere nella dashboard. Nessuna installazione remota né catalogo applicativo operativo. |
| A11 | Sei condizioni di recovery, guida locale, copia e verifica file. Guida QNAP esterna, nessuna immagine proprietaria inclusa. |
| A12 | tests/test_desktop.py, otto viste IT/EN, help via tastiera ed Escape, screenshot 1280×860 e 1024×700. Smoke Qt offscreen anche 125%, 150%, 200%. Accessibilità completa e Windows da verificare. |
| A13 | Anteprima ed export JSON esclusivo da elenco di campi, senza IP, percorsi o chiavi nei report diagnostici. Annunci Bonjour su richiesta, test dei candidati e inventario manuale. Un candidato osservato senza conferma del modello. |
| A14 | Build locale e deb senza firma pubblica, licenze delle due librerie incluse nel pacchetto nativo. Riproducibilità binaria, audit completo e installazione Windows aperti. |

## Nota per gli sviluppatori firmware e prossimo audit

Mantenere identificabili commit, profilo, template, versione del contratto, manifest, formati degli artefatti, codici d’uscita e witness macchina. Segnalare le variazioni di layout, chiavi, boot, recovery, aggiornamento e pacchetti. Nessuna modifica firmware è richiesta dal prototipo.

Il [confronto con v1.90](firmware-1.90.md) è completato. Per le release successive usare `python tools/audit_release.py TAG --repo ..`. Il confronto del tag di riferimento con sé stesso ha prodotto zero modifiche. Il risultato è una lista di revisioni da esaminare, non una qualificazione automatica. Verificare anche i file non classificati, le dipendenze indirette, il manifest effettivo e gli artefatti pubblicati. Mantenere i witness ancora pertinenti e ripetere soltanto i controlli il cui input, ambiente o significato è cambiato.

| Contratto | Autorità della baseline | Verifica del delta |
|---|---|---|
| Preparazione | kit, sorgenti Git, BUILD-INFO, SHA256SUMS, kernel.release | Legare commit e kit, controllare preflight, UUID, layout, coppia di avvio e report. |
| Aggiornamento | buildroot/package/revival-lan-observer/management-cgi.c e ui/phase4/settings.js | Verificare /api/system-update, stato e azioni begin, chunk, verify, arm, cancel. Rivedere sessione, identità, autorizzazioni e risultati prima di integrare il client remoto. |
| Applicazioni | /api/apps e buildroot/full-system/apps | Verificare elenco, inspect, install, rollback, uninstall, versioni, ABI e persistenza. Non inferire capacità dai soli servizi presenti. |
| Ripristino | RootFS1, preflight NOR, guide del profilo e vendor | Separare rollback in prova, root in servizio, disponibilità del soccorso e stato loader. |

### Prove residue da concordare dopo il riavvio

1. Prima della prova registrare revisione esatta, modello, configurazione, stato iniziale, backup verificati, piano di ritorno, consenso e risultato atteso. Iniziare dalla lettura dell’identità e del sistema effettivamente avviato.
2. Su PC e USB di laboratorio dedicata controllare identità, capacità, disco di sistema escluso, rimozione e sostituzione, interruzione e rilettura indipendente. Su Windows verificare WSL 2 e separatamente lo storage nativo. Il probe attuale non importa distribuzioni e non esegue build WSL.
3. Confrontare prima gli artefatti offline. Sul solo banco autorizzato confermare le fasi coinvolte, includendo versione dopo reboot, chiavi, servizi, p2 e volumi ove applicabile. Interrompere se identità o prerequisiti divergono. Conservare witness, limiti e stato finale. Nessuna riscrittura NOR o prova di recupero vendor per una sola modifica applicativa.
