# Download e archivio

[Changelog della candidata 1.91](../../wiki/docs/changelog.md) · [Immagine installata e verifiche residue](../../wiki/docs/testing/h3-191.md)

[Code signing policy](../../manager/docs/code-signing.md) · [Prove e compatibilità della 0.4.1](../../manager/docs/candidate-0.4.md) · [Contribuire](../../CONTRIBUTING.md) · [Segnalazioni di sicurezza](../../SECURITY.md)

[Ultima stabile · firmware 1.90](https://github.com/LoreXaI/Revival-OS/releases/tag/v1.90) · [Tutte le pubblicazioni](https://github.com/LoreXaI/Revival-OS/releases)

## Sul PC · Manager 0.4.1 in anteprima

| Obiettivo | File e procedura |
| --- | --- |
| Installare su Windows x64 | [Windows x64 · EXE](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.4.1/RevivalManager-Setup.exe) · [Installazione per utente e WSL 2](../../manager/docs/windows.md) |
| Installare su Ubuntu 26.04 x86-64 | [Ubuntu 26.04 x64 · DEB](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.4.1/revival-manager_0.4.1_amd64.deb) · [Primo avvio](../../manager/README.md) |
| Consultare i manuali | [Manuale italiano · PDF](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.4.1/Revival-OS-Manager-IT.pdf) · [English manual · PDF](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.4.1/Revival-OS-Manager-EN.pdf) |
| Leggere la wiki senza rete | [Wiki italiana 0.3.0 · ZIP di archivio](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.3.0/Revival-OS-1.90-Manager-0.3.0-wiki-it.zip) · Estrai la cartella e apri `index.html` |
| Sviluppare il Manager | [Sorgenti Manager · TAR.GZ](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.4.1/revival_manager-0.4.1.tar.gz) · [Python wheel](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.4.1/revival_manager-0.4.1-py3-none-any.whl) · [Test e limiti](../../manager/docs/candidate-0.4.md) |
| Controllare le impronte | [SHA256SUMS](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.4.1/SHA256SUMS) · [Pagina della release](https://github.com/LoreXaI/Revival-OS/releases/tag/manager-v0.4.1) |

**L’installer Windows è privo di firma Authenticode.** Verifica l’origine e confronta lo SHA-256 del download con la voce esatta nell’elenco. Prima di installare il Manager, conferma l’impronta del pacchetto tramite un canale indipendente e attendibile. Il pacchetto sorgente del Manager contiene il progetto desktop. Gli archivi automatici del tag includono l’intero repository.

Da **Panoramica → Attività NAS** consulta i turni SMART e RAID. La pianificazione resta nella dashboard. [Guida e compatibilità](../../manager/docs/candidate-0.4.md)

La 0.4.1 permette di inviare un bundle di sistema a Revival per la verifica e di installare un pacchetto applicativo con conferma separata. Il riavvio in manutenzione si autorizza dalla dashboard. Le prove di queste operazioni hanno usato un server HTTPS locale. La verifica su disco virtuale Windows non qualifica le scritture su USB fisica.

## Per il TS-419P+

| Canale | Contenuto | Riferimenti |
| --- | --- | --- |
| Stabile | [1.90](https://github.com/LoreXaI/Revival-OS/releases/tag/v1.90) · Sorgenti e strumenti | [Note](v1.90.md) · [Prova su hardware](../evidence/v1.90/README.md) · [Build](../releasing.md) |
| Candidata 1.91-rc2 | [Tag sorgente](https://github.com/LoreXaI/Revival-OS/tree/v1.91-rc2) · Nessuna immagine pubblica o modifica TUF | [SMART e OPT-04](https://github.com/LoreXaI/Revival-OS/blob/v1.91-rc2/wiki/docs/testing/smart-final-01.md) |
| Anteprima precedente | [1.91-rc1 r4](https://github.com/LoreXaI/Revival-OS/releases/tag/v1.91-rc1-r4) · Sorgenti e SHA-256 | [Qualifica storage](https://github.com/LoreXaI/Revival-OS/blob/v1.91-rc1-r4/docs/evidence/v1.91-rc1/storage-r4.md) |
| Anteprima precedente | [1.91-rc1 r2](https://github.com/LoreXaI/Revival-OS/releases/tag/v1.91-rc1-r2) · Stessa etichetta firmware, nuova revisione | [Note](v1.91-rc1.md#revisione-tecnica-r2) · [Verifiche](../evidence/v1.91-rc1/README.md) |
| Prima anteprima | [1.91-rc1](https://github.com/LoreXaI/Revival-OS/releases/tag/v1.91-rc1) · Nessuna immagine pronta da installare | [Note](v1.91-rc1.md) · [Prove](../evidence/v1.91-rc1/README.md) |
| Kit sperimentale | [RC25 Preview 2](https://github.com/LoreXaI/Revival-OS/releases/tag/v1.0-rc25-preview.2) · Kit generico per la preparazione guidata | [Procedura e verifiche](v1.0-rc25-preview.2.md) · [Input di build](preview-build-inputs.md) |
| Storico | [RC25 Preview 1](https://github.com/LoreXaI/Revival-OS/releases/tag/v1.0-rc25-preview.1) e [RC25](https://github.com/LoreXaI/Revival-OS/releases/tag/v1.0-rc25) | [Prima anteprima](v1.0-rc25-preview.1.md) · [Sorgenti RC25](v1.0-rc25.md) |

Nel Manager apri **Aggiornamenti** e seleziona prima il prodotto. **Ultima pubblicata** può mostrare un’anteprima. **Stabili** la esclude. **Sperimentali** mostra le anteprime e **Archivio** comprende tutti i tag pubblicati come release del prodotto. I file e le chiavi per una macchina restano privati.

La 0.4.1 incorpora la radice pubblica TUF e le impronte SHA-256 della stabile 1.90. Targets 3 autorizza gli archivi sorgente di `v1.91-rc1` e `v1.91-rc1-r2`. Per r4 usa la release GitHub e le relative impronte. Anche RC25 e le release del Manager si scaricano da GitHub.

La [composizione H3 installata](../../wiki/docs/testing/h3-191.md) ha un dossier di qualifica separato. Per identificare la revisione installata confronta l’impronta della root oltre alla stringa comune `1.91-rc1`.

Il template RC25 produce una RC25. Per preparare una 1.90 servono gli input della 1.90. Non inviare gli archivi sorgente o un bundle Revival a QTS.
