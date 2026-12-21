# Contratto dei pacchetti per le aree private

L'installazione di un pacchetto non attribuisce alcun diritto sulle aree private. La stessa regola vale per aggiornamento, ripristino e avvio dopo un cambio del firmware. I dati dei servizi restano nelle directory ammesse dal gestore. L'installatore non importa i permessi del dispositivo di sviluppo.

## Confine di responsabilità

Il codice di sistema prepara la vista dei dati, convalida i punti di mount e assegna l'identità di servizio. Il payload riceve soltanto la vista già preparata. Non deve eseguire script di installazione o di avvio come root con accesso generale al filesystem. Una firma valida identifica l'origine del pacchetto e non estende le autorizzazioni sui dati.

1. Assegnare un UID e un GID di servizio riservati dal sistema. Verificarne nomi, valori numerici e unicità nell'immagine. Non usare l'identità di una persona, i gruppi collaborativi o il gruppo di attraversamento. Un'eventuale interfaccia amministrativa dell'applicazione non modifica gli UID o i GID ammessi.
2. Costruire la vista a partire da directory esplicitamente autorizzate. Verificare anche la provenienza del mount e l'identità della directory. Evitare alias del volume intero, bind di cartelle private e link simbolici. Se il controllo non è possibile, rinunciare all'avvio. Anche indicizzazione, anteprime, lettori multimediali, importatori e operazioni in background devono rispettare lo stesso perimetro.
3. I launcher C usano `app_enter_service` prima di eseguire il payload. Il chiamante verifica i tre flussi standard e non deve usarli per passare file del volume. L'unico altro descrittore ammesso è l'eventuale blocco di servizio verificato. Il passaggio chiude i descrittori non previsti, cambia radice, svuota i gruppi supplementari, imposta tutte le identità reali, effettive e salvate, attiva `no_new_privs` e verifica i set di capacità. Il fallimento deve terminare il figlio senza eseguire il payload.
4. Non affidare la separazione all'interfaccia utente o al fatto che un nome sia nascosto. Il gruppo tecnico vuoto e il modo della radice protetta rendono inaccessibile il percorso ordinario alle applicazioni senza elenchi di esclusione specifici per pacchetto.

## Collaudo

Usare una fixture sintetica con file ordinario leggibile e file privato riservato. Controllare UID, GID, gruppi supplementari, capacità, descrittori e vista effettiva di ogni processo. Provare sia l'accesso diretto sia quello via cartella superiore. Ripetere dopo aggiornamento e ritorno. Il test di `test-private-identity.c` controlla il passaggio al contesto di servizio in QEMU e non viene installato nel prodotto. Il test non sostituisce la verifica della configurazione del launcher di ogni classe di servizio.
