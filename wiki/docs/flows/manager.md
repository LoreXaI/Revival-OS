# Revival OS Manager

[Windows x64 · EXE](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.2.0/RevivalManager-Setup.exe) · [Ubuntu 26.04 x64 · DEB](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.2.0/revival-manager_0.2.0_amd64.deb) · [Manuale italiano · PDF](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.2.0/Revival-OS-Manager-IT.pdf) · [SHA256SUMS](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.2.0/SHA256SUMS)

Il Manager prepara i file sul PC. La dashboard sul NAS gestisce l’installazione degli aggiornamenti e i servizi. Le due applicazioni seguono cicli di rilascio indipendenti.

1. Scarica [Manager 0.2.0](https://github.com/LoreXaI/Revival-OS/releases/tag/manager-v0.2.0). Su Windows x64 verifica il digest prima di avviare il setup per utente, privo di firma Authenticode. Per assemblare usa **Impostazioni → Controlla ambiente**. Se necessario autorizza **Attiva WSL 2**, riavvia e autorizza **Configura Linux**. Su Ubuntu 26.04 x86-64 apri il pacchetto .deb con il gestore software e avvia Revival OS Manager. Il sistema installa le dipendenze. Per l’assemblaggio includi i pacchetti consigliati.
2. In **Aggiungi NAS** prova **Cerca in rete** o inserisci l’indirizzo IPv4 locale mostrato dal router. Confronta il MAC e il modello completo sull’etichetta. Il nome annunciato in rete non certifica l’identità. L’inventario rimane sul PC.
3. Leggi la scheda **Profilo hardware**. La [qualifica RC25 → 1.90](../testing/v1.90.md) riporta i risultati del banco alla data indicata. Per lo stato attuale del NAS usa la dashboard.
4. In **Build e firma** scegli il percorso. La versione 1.90 è una release sorgente. La [cartella locale di esempio](https://github.com/LoreXaI/Revival-OS/blob/main/manager/docs/kit.md) usa il kit storico preview 2. Non usarla per produrre una 1.90. Esegui solo kit di provenienza verificata, perché lavorano temporaneamente con le tue chiavi.
5. Per la **prima preparazione** verifica pannello e ordine dei MAC. Collega l’unità al PC e seleziona **Rileva USB**. Controlla modello, seriale e dimensione. La GUI usa la capacità per creare un file sul PC. Salva il vault cifrato, il nome del dispositivo, la chiave amministrativa e la passphrase in copie separate. Segui i [prerequisiti di installazione](first-install.md).
6. Per un **aggiornamento** servono una copia offline dell’intera USB e il vault già associato al NAS. La modalità guidata ricava la root di rollback. Il file firmato va poi verificato nel [pannello residente](update-recovery.md). Il bundle Revival non va caricato in QTS.

In **Ripristino** puoi copiare e verificare un’immagine locale. I dati SATA vanno salvati separatamente. Dopo un’interruzione controlla l’ultima cartella prima di riprovare, in particolare se hai richiesto nuove chiavi. La diagnostica è esportabile dal registro dopo l’anteprima.

## Scaricare dal catalogo

In **Aggiornamenti** seleziona il prodotto e usa **Cerca versioni**. **Stabili** esclude le anteprime. **Ultima pubblicata** mostra una sola versione anche se sperimentale. **Sperimentali** raccoglie le anteprime. **Archivio** le comprende tutte.

Usa **Scarica e verifica** per le versioni con impronte incluse nel programma. Per le altre apri GitHub e leggi le note. Una cartella completa offre **Usa questo kit** per il template compatibile oppure **Build da sorgenti** per la 1.90. Controlla la disponibilità offline con **Leggi cache**. La modalità di prova usa dati sintetici separati.
