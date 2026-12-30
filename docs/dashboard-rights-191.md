# Quali regole riguardano una persona e una cartella?

Nel ramo [`experimental/dashboard-191`](https://github.com/LoreXaI/Revival-OS/tree/8b29e065118d6c5cbf47646b90be5228896f5d58) per la candidata 1.91, aprire **Permessi per cartella → Accessi per persona e cartella**. Scegliere una persona e indicare un percorso relativo. La vista descrive le regole pubblicate per il volume dati. L'accesso a un file specifico richiede una verifica distinta. Le aree private mantengono il proprio pannello.

## Come leggere il risultato

Con la cartella `foto/viaggi` la regola diretta di Viaggi può indicare sola lettura. Una seconda pubblicazione, Foto, può assegnare allo stesso gruppo lettura e scrittura su `foto`. Entrambe le vie compaiono con origine e cifratura separate. Modificare la prima lascia invariata la seconda. La modalità del volume e lo stato di Samba restano visibili perché possono impedire la scrittura.

- **Tutte le regole** conserva la vista di partenza. La selezione di una persona restringe il riepilogo SMB. Le regole individuali valgono per la condivisione principale configurata in modalità individuale. Se il valore `primary_permission` riportato dal NAS differisce dalla regola salvata, compaiono entrambi. L'assenza del valore resta esplicita.
- **Gruppi Linux** richiede la corrispondenza di nome e UID per l'utente collegato a Samba e di nome e GID per i gruppi. Gli account solo Samba mantengono la loro regola individuale. Con identità discordanti, account in sincronizzazione o revisione degli accessi cambiata il riepilogo sospende l'attribuzione personale. La revisione Samba non rende atomiche le letture di servizi diversi.
- **NFS** mostra i computer autorizzati indipendentemente dalla persona selezionata. Il risultato SMB non stabilisce i diritti del filesystem, di SFTP o di Esplora file. Anche la mancanza di una regola nominativa lascia aperte le altre vie di accesso.

## Costo e verifica

Il [modulo della vista](../ui/phase4/share-permissions.js) riusa le tre letture di ingresso già presenti, `/api/accounts`, `/api/access` e `/api/share-permissions`. Il [servizio di accesso](../buildroot/full-system/access/revival-access.c) espone il permesso principale e la revisione. Cambiare persona o percorso esegue il confronto nel browser. Nessuna scansione di cartelle o nuova persistenza. Uscendo dalla pagina si svuotano persone, filtro e risultati.

Dalla radice eseguire `python3 -B ui/phase4/test-share-permissions.py` con Firefox e geckodriver. La [prova sintetica](../ui/phase4/test-share-permissions.py) è passata con regole sovrapposte, esclusione del prefisso simile `foto2`, gruppo rinominato, UID differente, account scollegato, solo Samba, sincronizzazione in corso, permesso principale indisponibile, revisione obsoleta e uscita dalla vista. I contatori delle richieste sono rimasti fermi durante i cambi di filtro. Rimangono attive le regressioni su revoca, stato NFS, salvataggi e aree private.

Con gli asset generati e le stesse risposte sintetiche, Chromium a 1440 e 390 px ha mostrato entrambe le versioni esaminate senza eccedere la larghezza della finestra. Nel primo impaginato una lista verticale rendeva difficile confrontare regole concorrenti. Nella variante scelta le tre vie si leggono affiancate su desktop e in sequenza sul telefono. Con molte condivisioni serve ancora scorrere. Le prove riguardano la dashboard locale. Per confermare accessi reali, revoche e sessioni già aperte servono verifiche separate dei protocolli.
