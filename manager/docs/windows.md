# Windows x86-64 · Manager 0.4.1

![Finestra installata su Windows](screenshots/windows.png)

## Installazione

Il file [RevivalManager-Setup.exe](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.4.1/RevivalManager-Setup.exe) installa l'applicazione nel profilo dell'utente. Confronta l’impronta con [SHA256SUMS](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.4.1/SHA256SUMS) e confermala attraverso una fonte indipendente e attendibile prima di eseguire il file. La radice TUF inclusa nella 0.4.1 serve a verificare il catalogo dopo l’installazione. Un installer privo di firma Authenticode non autentica l'editore. Il menu Start contiene **Revival OS Manager** e le note sulle licenze. Python e Qt sono inclusi. L'installazione non configura WSL e non modifica il NAS o i supporti esterni. Per la rimozione usa **Impostazioni → App → App installate**. Conserva separatamente backup, identità e file di lavoro.

## Installation

Verify the SHA-256 of `RevivalManager-Setup.exe` through an independent trusted channel before running it. The bundled TUF root verifies the catalog after installation. An unsigned installer does not authenticate the publisher. Setup is per user and adds Start menu shortcuts for the desktop and notices. Python and Qt are bundled. Setup leaves WSL, the NAS and external media unchanged. Use **Settings → Apps → Installed apps** to remove the program. Keep separate copies of your backups, identity files and work directories.

## Build and verification

Use a fresh Windows x64 checkout, Python 3.12 x64 in a virtual environment and Inno Setup 6. Run from `manager` in PowerShell.

```powershell
python -m pip install -e ".[dev]"
python -m pytest -q
python tools/freeze.py
& "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe" tools\windows.iss
Get-FileHash -Algorithm SHA256 dist\RevivalManager-Setup.exe
```

The version comes from `pyproject.toml`. Keep the checkout rules in `.gitattributes` intact. The signed demo catalog must retain exact bytes even on a host using CRLF. PyInstaller includes the Manager adapter sources needed for the WSL exchange. It does not ship a firmware kit.

The Windows job uses an isolated hosted runner. It installs the unsigned candidate into a temporary directory, launches the installed executable from outside the application folder, checks the synthetic preview and download, renders the Qt desktop with the native Windows platform plugin, then uninstalls it. A passing manual desktop job uploads the installer, SHA-256 and `desktop-smoke.png`. The Linux job exercises the standalone build separately. These checks cover installation and startup. Interactive Windows rendering, WSL provisioning, physical USB behavior and NAS operations require separate evidence.

## Redistribution checks

The application directory includes the project license, `notices/Python.txt`, `notices/Qt.txt`, the GNU LGPL v3, available dependency notices and wheel SPDX inventories. Qt remains dynamically loaded in `_internal`. Before public distribution, review every shipped library, preserve applicable third-party notices and arrange access to corresponding source and build instructions for the exact distributed versions. The wheel inventories describe their upstream packages and may include components outside the frozen bundle. See [project notices](../../THIRD_PARTY_NOTICES.md), [Qt licensing guidance](https://www.qt.io/development/open-source-lgpl-obligations) and [Qt third-party licenses](https://doc.qt.io/qt-6/licenses-used-in-qt.html).

## Scrittura USB sperimentale

Il comando separato `python -m revival_manager.storage.windows_lab --help` è riservato al banco autorizzato. Il desktop resta senza privilegi elevati. Per la prova servono una preparazione standard verificata, la cartella `output/usb`, il rapporto `output/report.json`, l’impronta approvata, il seriale esatto e una nuova destinazione di backup. Il supporto deve essere rimovibile, senza partizioni e interamente a zero. La conferma riguarda la sovrascrittura dell’intero dispositivo. Sono esclusi i supporti in servizio e i dischi dati.

La rilettura verifica i byte scritti. In caso di interruzione, errore o assenza della ricevuta finale conservare il backup e controllare il supporto separatamente prima di qualsiasi altra operazione. Nessun tentativo automatico. Le [prove del backend](adr/storage.md#windows-lab-boundary) distinguono i test sintetici e il VHDX dalle prove fisiche ancora necessarie.
