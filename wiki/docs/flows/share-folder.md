# Pubblicare una cartella

La pubblicazione richiede un volume disponibile e una cartella con permessi coerenti con il servizio scelto. Prima di abilitare l'accesso, controlla nel pannello la destinazione effettiva, l'identità che userà il client e il livello di accesso previsto.

| Servizio | Informazioni da verificare |
| --- | --- |
| Samba | Condivisione, utenti o gruppi ammessi e modalità di accesso. Firma e cifratura dipendono dalla configurazione e dalla negoziazione del client. |
| NFS | Volume e percorso esportato, client ammessi e modalità di accesso. |
| SFTP dati | Account Linux abilitato, cartella concessa al gruppo, permessi effettivi e porta in ascolto. |

## Verificare un account Samba

Nella candidata 1.91 la colonna **Concessione Samba** si riferisce solo alla condivisione principale.

1. In **Utenti e gruppi** aggiorna lo stato e verifica il nome della condivisione accanto al permesso. Durante il salvataggio attendi il recupero automatico. Se resta «Permesso temporaneamente non disponibile» usa **Rileggi** appena la pubblicazione è terminata. Uno stato indisponibile non certifica una revoca.
2. In **Utenti Samba** verifica se la principale usa regole individuali o di gruppo. In **Permessi per cartella** verifica le appartenenze e le altre condivisioni che raggiungono il percorso, comprese le cartelle superiori. Controlla separatamente gli export NFS per computer e le concessioni SFTP.
3. Per stabilire se l'accesso è utilizzabile controlla il servizio, il volume e i permessi Linux della cartella. Per un collaudo di scrittura usa esclusivamente una directory di prova autorizzata. Un diniego su una condivisione non implica lo stesso esito attraverso un'altra.

[Comportamento del riepilogo e criteri di ritorno](../testing/accounts.md)

## Usare un’area privata nella candidata 1.91

1. Prima di pubblicare la prima area fai verificare i [prerequisiti del volume e la procedura di predisposizione](../testing/private-areas.md). L’operazione richiede una breve pausa dei servizi dati. Non convertire una cartella esistente.
2. In **Utenti e gruppi** verifica i membri del gruppo scelto. Per uso personale mantieni un solo membro. Chi entra nel gruppo può leggere anche i file creati prima del suo ingresso.
3. In **Utenti Samba** collega l’account Linux. Se l’utente deve accedere soltanto tramite gruppi, evita di concedere la principale e verifica tutte le sue appartenenze.
4. In **Permessi per cartella → Aree private SMB** scegli gruppo e accesso. Verifica la condivisione indicata con un client SMB3 cifrato. Il cambio di concessione può riavviare Samba.
5. Per revocare l’accesso verifica la sessione già aperta e una nuova connessione. Disattivare la pubblicazione conserva i dati e occupa ancora uno dei sei posti disponibili.

## Concedere accesso via SFTP

1. Verifica che il volume dati primario sia disponibile e individua il percorso relativo della cartella.
2. In **File e accessi → SFTP dati**, abilita il servizio dati, seleziona l'account Linux con password e pubblica il percorso per il gruppo previsto. Scegli lettura o scrittura. L'account deve appartenere al gruppo ammesso e disporre dei permessi Linux necessari.
3. Usa **Salva configurazione** e controlla **Porta in ascolto**. La porta dati predefinita è 2223. Una porta riservata o già occupata può impedire l'applicazione.
4. Verifica con l'account previsto che il client raggiunga soltanto le cartelle concesse. Per una concessione in sola lettura, controlla la lettura e il rifiuto della scrittura.

Il [servizio SSH amministrativo](../domains/services.md) dispone di un listener separato. Per la terminologia delle concessioni e il comportamento durante smontaggio o revoca, consulta la [documentazione SFTP accanto ai sorgenti](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/remote-access/README.md).
