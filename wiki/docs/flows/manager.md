# Revival OS Manager

**[Manager 0.4.1 · anteprima](https://github.com/LoreXaI/Revival-OS/releases/tag/manager-v0.4.1)** · [Windows x64 · EXE](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.4.1/RevivalManager-Setup.exe) · [Ubuntu 26.04 x64 · DEB](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.4.1/revival-manager_0.4.1_amd64.deb) · [Sorgenti Manager · TAR.GZ](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.4.1/revival_manager-0.4.1.tar.gz) · [Wheel Python](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.4.1/revival_manager-0.4.1-py3-none-any.whl) · [SHA256SUMS](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.4.1/SHA256SUMS)

[Manuale italiano · PDF](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.4.1/Revival-OS-Manager-IT.pdf) · [English manual · PDF](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.4.1/Revival-OS-Manager-EN.pdf) · [Wiki italiana 0.3.0 · ZIP di archivio](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.3.0/Revival-OS-1.90-Manager-0.3.0-wiki-it.zip)

Il Manager prepara i file sul PC e può comunicare con il NAS se esegue già Revival. Il firmware stabile resta la versione 1.90. La dashboard controlla il riavvio in manutenzione e i servizi.

[Code signing policy](https://github.com/LoreXaI/Revival-OS/blob/main/manager/docs/code-signing.md) · [Prove e compatibilità della 0.4.1](https://github.com/LoreXaI/Revival-OS/blob/main/manager/docs/candidate-0.4.md) · [Contribuire](https://github.com/LoreXaI/Revival-OS/blob/main/CONTRIBUTING.md) · [Segnalazioni di sicurezza](https://github.com/LoreXaI/Revival-OS/blob/main/SECURITY.md)

## Preparare file sul PC

Nel [percorso di prima installazione del ramo di sviluppo](https://github.com/LoreXaI/Revival-OS/blob/main/manager/src/revival_manager/ui/Main.qml) i collegamenti alle guide si aprono nel browser quando la modalità Offline è disattivata. Puoi anche consultare qui i [controlli prima dell’installazione](first-install.md), il [ritorno a QTS](https://github.com/LoreXaI/Revival-OS/blob/main/wiki/docs/flows/qnap-recovery.md) e le [opzioni di soccorso](update-recovery.md#scegliere-il-percorso-di-recupero).

1. Scarica [Manager 0.4.1](https://github.com/LoreXaI/Revival-OS/releases/tag/manager-v0.4.1). Su Windows x64 verifica il digest prima di avviare il setup per utente, privo di firma Authenticode. Per assemblare usa **Impostazioni → Controlla ambiente**. Se necessario autorizza **Attiva WSL 2**, riavvia e autorizza **Configura Linux**. Su Ubuntu 26.04 x86-64 apri il pacchetto .deb con il gestore software e avvia Revival OS Manager. Il sistema installa le dipendenze. Per l’assemblaggio includi i pacchetti consigliati.
2. In **Aggiungi NAS** prova **Cerca in rete** o inserisci l’indirizzo IPv4 locale mostrato dal router. Confronta il MAC e il modello completo sull’etichetta. Il nome annunciato in rete non certifica l’identità. L’inventario rimane sul PC.
3. Leggi la scheda **Profilo hardware**. La [qualifica RC25 → 1.90](../testing/v1.90.md) riporta i risultati del banco alla data indicata. Per lo stato attuale del NAS usa la dashboard.
4. In **Build e firma** scegli il percorso. La versione 1.90 è una release sorgente. La [cartella locale di esempio](https://github.com/LoreXaI/Revival-OS/blob/main/manager/docs/kit.md) usa il kit storico preview 2. Non usarla per produrre una 1.90. Esegui solo kit di provenienza verificata, perché lavorano temporaneamente con le tue chiavi.
5. Per la **prima preparazione** verifica pannello e ordine dei MAC. Collega l’unità al PC e seleziona **Rileva USB**. Controlla modello, seriale e dimensione. La GUI usa la capacità per creare un file sul PC. Salva il vault cifrato, il nome del dispositivo, la chiave amministrativa e la passphrase in copie separate. Segui i [prerequisiti di installazione](first-install.md).
6. Per un **aggiornamento** servono una copia offline dell’intera USB e il vault già associato al NAS. La modalità guidata ricava la root di rollback. Puoi inviare il file firmato dal Manager oppure dal [pannello residente](update-recovery.md). Il bundle Revival non va caricato in QTS.

In **Ripristino** puoi copiare e verificare un’immagine locale. I dati SATA vanno salvati separatamente. Dopo un’interruzione controlla l’ultima cartella prima di riprovare, in particolare se hai richiesto nuove chiavi. La diagnostica è esportabile dal registro dopo l’anteprima.

## Collegarsi a un NAS con Revival

Seleziona un TS-419P+ autorizzato con **Revival** già attivo, verifica l’indirizzo e disattiva **Offline** e **Catalogo di prova**. Il Manager usa HTTPS sulla porta 8443. Esporta il certificato pubblico del server in formato PEM dalla dashboard. Prima di inserire le credenziali confrontane l’impronta SHA-256 con quella ottenuta da una fonte indipendente e attendibile. Non selezionare la chiave privata.

- **Aggiornamenti**. Seleziona il certificato e premi **Leggi stato**. Se il NAS è disponibile e c’è spazio, seleziona il bundle di sistema `.swu` firmato per quel dispositivo e autorizza **Invia per verifica**. Attendi lo stato `ready`. Controlla gli eventuali impedimenti nella dashboard e segui la [procedura di aggiornamento](update-recovery.md) per il riavvio in manutenzione e i controlli al rientro.
- **Pacchetti**. Seleziona il certificato e un pacchetto applicativo `.swu` fino a 8 MiB. Dopo **Invia per verifica** controlla nome, versione, ABI e SHA-256. Salva i dati e ferma il servizio. **Installa pacchetto** richiede una nuova autenticazione e conferma. Controlla il servizio e i dati nella dashboard.

Se la connessione si interrompe, controlla lo stato nella dashboard prima di riprovare. Le prove del Manager hanno usato un server HTTPS locale con certificati temporanei. L’aggiornamento RC25 → 1.90 su NAS fisico è avvenuto tramite il sistema residente. Per la scrittura da Windows è stato provato un disco virtuale VHDX. La scrittura su USB fisica resta sperimentale.

## Scaricare dal catalogo

In **Aggiornamenti** seleziona il prodotto e usa **Cerca versioni**. **Stabili** esclude le anteprime. **Ultima pubblicata** mostra una sola versione anche se sperimentale. **Sperimentali** raccoglie le anteprime. **Archivio** le comprende tutte.

Usa **Scarica e verifica** per la 1.90, con le impronte incluse nel Manager, o per i sorgenti di `v1.91-rc1` e `v1.91-rc1-r2` autorizzati dal catalogo TUF. La [r4 si scarica da GitHub](https://github.com/LoreXaI/Revival-OS/releases/tag/v1.91-rc1-r4) con le sue impronte. Per la candidata successiva consulta la [distinta H3 installata](../testing/h3-191.md). Una cartella completa offre **Usa questo kit** per il template compatibile oppure **Build da sorgenti** per la 1.90. Controlla la disponibilità offline con **Leggi cache**. La modalità di prova usa dati sintetici separati.
