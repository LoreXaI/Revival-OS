# Accesso remoto e alimentazione

Il sistema sulla Transcend avvia un supervisore Dropbear separato dal client DHCP. La configurazione SSH iniziale resta la porta 2222 con la chiave del proprietario. RootFS1 conserva il listener di soccorso sulla porta 2222 con la propria identità.

Una porta candidata apre un secondo listener per 120 secondi sullo stesso indirizzo LAN. Accedere con la chiave e il pin già previsti e lanciare `revivalctl remote confirm` dalla sessione sulla nuova porta. Il broker HTTPS può confermare la disabilitazione, mentre la modifica della porta richiede la connessione SSH candidata. Durante una prova senza conferma la configurazione persistente resta intatta e il supervisore rimuove il candidato alla scadenza. La disabilitazione ferma l'accettazione di nuove connessioni. Le sessioni già aperte possono continuare. Il pannello mostra separatamente porta configurata e porta in ascolto. Se una porta persistente diversa da 2222 fallisce all'avvio, Dropbear può ripiegare su 2222 senza riscrivere la configurazione.

Le prove IPv4, SSH e l'accodamento di un comando di alimentazione si escludono. Dopo conferma IPv4, il listener web parallelo viene arrestato prima di verificare che tutti i servizi siano fermi. Indirizzo e sessione SSH restano accessibili fino al riavvio o allo spegnimento fisico.

## SFTP amministrativo

Dropbear avvia `/usr/libexec/sftp-server` per il sottosistema SFTP. SSH e SFTP condividono la porta, l'autenticazione a chiave e la configurazione dell'avvio. Modificare la porta o la disponibilità da **SSH e accesso remoto** applica la stessa politica a entrambi, con la prova e il ripristino già previsti. Il gestore risponde attraverso `GET /api/remote` e `revivalctl remote status`. Lo stato `sftp` combina la presenza dell'eseguibile, il listener SSH osservato e l'eventuale porta di prova. Per la connessione usare l'indirizzo e `active_port`, che riflettono anche il ripiego su 2222.

L'identità autenticata utilizza i permessi Linux e le ACL effettive. Dropbear perde i privilegi prima di avviare il sottosistema esterno. Gli account gestiti per le condivisioni nascono con shell `/bin/false`.

I messaggi di autenticazione del listener condiviso confluiscono nel registro di sistema in RAM, consultabile in **Log e diagnostica** o mediante `revivalctl logs`. Il registro rappresenta l'autenticazione SSH/SFTP condivisa.

## SFTP per i file

Nella pagina **Servizi di rete → SFTP**, abilita il servizio, seleziona gli utenti Linux e pubblica le cartelle del volume dati primario. Per ogni cartella scegli quali gruppi hanno lettura o scrittura. Puoi pubblicare anche tutto il volume. L'utente deve essere abilitato e appartenere a un gruppo autorizzato. Più gruppi sulla stessa cartella concedono il permesso più ampio. I permessi Linux e le ACL effettive rimangono il limite della concessione SFTP.

Il servizio parte disattivato. Per attivarlo occorrono un account Linux con password, una cartella dati e una concessione a un gruppo di cui l'account fa parte. Dopo aver salvato, usa l'indirizzo LAN e la porta attiva mostrati dal pannello. La porta predefinita è 2223 e si può impostare tra 1024 e 65535. Immetti la password alla richiesta del client. Con la porta predefinita il comando è `sftp -P 2223 utente@indirizzo-nas`. Il server presenta una chiave host Ed25519 dedicata e persistente. L'amministratore può verificarne l'impronta con `/usr/libexec/revival/sftp-keygen -lf /var/lib/revival-state/sftp-host-ed25519`.

La porta SFTP dati deve essere libera sull'indirizzo LAN e distinta dalla porta SSH amministrativa salvata, attiva o in prova. La porta 2222 resta riservata al soccorso. Se la porta scelta è occupata, il salvataggio segnala il conflitto prima di arrestare il listener dati già attivo. Una nuova prova SSH rispetta la porta del servizio SFTP dati abilitato e la porta predefinita 2223, usata dalle immagini precedenti.

OpenSSH offre esclusivamente il sottosistema SFTP. Ogni sessione trova una radice confinata che contiene le proprie cartelle pubblicate, anche quando il volume sottostante viene usato da altri servizi. I mount in sola lettura impediscono la scrittura anche su cartelle scrivibili per lo stesso utente tramite un altro protocollo. Le modifiche agli account o alle concessioni chiudono le sessioni SFTP aperte per applicare i nuovi permessi. Lo smontaggio coordinato del volume ferma il servizio e il rimontaggio ripristina quello precedentemente attivo.

Su ARM EABI gli header della toolchain congelata omettono il nome di `clock_gettime64`, utilizzato dalla libc sul kernel corrente. La patch del pacchetto fornisce la costante mancante affinché OpenSSH includa la propria regola seccomp per questa chiamata. [Tabella delle chiamate ARM del kernel](https://raw.githubusercontent.com/torvalds/linux/v6.12/arch/arm/tools/syscall.tbl)

`revivalctl sftp get` mostra la configurazione, la porta attiva e lo stato. `revivalctl sftp save` accetta da standard input la revisione corrente, `enabled`, `accounts` (UID), `shares` (nome pubblico, percorso relativo e concessioni `read` o `write` per GID) e la porta opzionale `port`. Omettere `port` conserva la porta già configurata. Il pannello usa `GET /api/sftp-data` e `POST /api/sftp-data?action=save` con una sessione amministrativa nativa. La porta è registrata separatamente dalle concessioni. Un'immagine di ripristino precedente legge account e concessioni e usa la propria porta fissa 2223. Se SSH amministrativo occupava già la 2223 prima dell'aggiornamento, le due configurazioni possono contendersi la porta sulla vecchia immagine. Dropbear conserva il ripiego su 2222.

## Alimentazione

Il pannello invia il boot ID corrente e la conferma dell'azione. Una risposta di accettazione indica che il lavoro è accodato. L'arresto del pannello precede lo smontaggio dei volumi. Per verificare uno spegnimento preparato, leggere `revival-orderly-power status` dalla sessione SSH o attendere il messaggio LCD qualificato. La fase `safe-poweroff` è attestata dal gestore nativo. Per verificare un riavvio, confrontare il boot ID al ritorno. Il comando **Spegni NAS** è disponibile sui profili LCD Lab e LCD Net quando il gestore nativo verifica UART1 e trova il binario Qcontrol previsto. Invia la stessa richiesta di spegnimento ordinato usata dal pulsante fisico. Controllare sul NAS che l’alimentazione si sia interrotta. Su HW1 il pannello offre la preparazione allo spegnimento manuale e il riavvio. [Gestore di arresto](../revival-orderly-power)

## Profilo Telnet di laboratorio

L'immagine normale include SSH/SFTP. Il quarto argomento facoltativo di `install-remote-access.sh` integra gli applet Telnet del bundle prodotto da `build-telnet-busybox.sh` a partire dall'archivio BusyBox 1.37.0 fissato. Il profilo parte spento. Il proprietario imposta una credenziale dedicata dal pannello mTLS prima di attivarlo. Il listener usa IPv4 privato e accetta client nella sottorete della porta LAN attiva. La sessione opera con UID 453 e nessun gruppo supplementare. La credenziale è separata da SSH e dalle configurazioni esportabili. Telnet trasmette in chiaro ed è previsto per prove LAN sorvegliate.

## Prove

`test-remote-access.py` usa socket loopback locali e un gestore di alimentazione simulato. Verifica scadenza, conferma, disabilitazione, accodamento e stato SFTP sulla porta effettiva. `test-remote-qemu.py` usa una copia di lavoro dell'immagine ARM. Verifica chiavi SSH/SFTP, trasferimento SFTP, registro di autenticazione, conferma dalla sessione candidata reale, password Telnet, UID e arresto del listener. `test-sftp-data-qemu.py` avvia OpenSSH su ARM926 e usa un RAID1 virtuale per verificare l'isolamento, le concessioni dei gruppi, la revoca e l'accesso a un volume verificato. La regolazione del PIC e lo spegnimento elettrico restano verifiche fisiche distinte.
