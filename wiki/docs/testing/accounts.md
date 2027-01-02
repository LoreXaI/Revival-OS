# Concessioni Samba nella pagina Utenti e gruppi

**Integrato in `candidate/1.91`**, a partire da [1.91 r5](https://github.com/LoreXaI/Revival-OS/commit/8caabe228351774008f58f93c66f67821f08e9f4). La colonna **Concessione Samba** indica il diritto calcolato sulla condivisione principale, tenendo conto della scrivibilità del volume. La regola individuale salvata resta disponibile per l'editor. Il pannello non concede nuovi diritti. La modifica non è distribuita con la stabile.

[Procedura di controllo](../flows/share-folder.md) · [Servizi e identità](../domains/services.md) · [Indice dei collaudi](index.md)

## Perché il riepilogo poteva contraddire i gruppi

Nella [riproduzione iniziale su 1.90 e 1.91](https://github.com/LoreXaI/Revival-OS/blob/a5c5803c73671ca4637f67810c4b4ed59ac74cbb/wiki/docs/testing/identity.md), con primaria a gruppi, la colonna mostrava «Sola lettura» per quattro account collegati. Solo un lettore aveva davvero quella concessione. Due utenti potevano scrivere e uno era escluso. Il riepilogo interpretava come lettura anche il valore salvato `groups`. Samba generava le liste dalle appartenenze correnti. Il difetto riguardava l'informazione usata dall'amministratore per decidere. Una concessione errata del servizio non è stata dimostrata.

### Un solo criterio per il calcolo

Il programma di gestione conserva il catalogo persistente. All'atto della lettura acquisisce il blocco condiviso di pubblicazione per le identità native collegate, con acquisizione non bloccante. Riusa la conferma di pubblicazione già restituita dalla lettura degli account Linux. Il blocco resta valido durante le consultazioni dei nomi e gruppi, poi viene rilasciato prima dell'invio della risposta. Il calcolo riusa il processo di lettura già previsto dal backend.

1. Per un'identità collegata controlla disponibilità della pubblicazione, associazione dell'UID, sospensione e stato della credenziale Linux. L'assenza di una conferma impedisce di presentare come certo un permesso ricavato da informazioni parziali.
2. La primaria individuale usa la modalità personale. Un collegamento riservato ai gruppi non concede da solo accesso alla primaria individuale. Una primaria gestita da gruppi richiede un account Linux collegato. Si applica il valutatore esistente di Samba, con risoluzione Linux dei gruppi per nome e GID. Prevale la concessione più ampia fra le regole valide della stessa pubblicazione.
3. Il vincolo del volume riduce una concessione di scrittura a lettura quando la scrittura non è disponibile. Il servizio può essere fermo o limitato ulteriormente. Le regole del filesystem e la disponibilità delle altre condivisioni restano verifiche indipendenti.

La risposta di `GET /api/access` aggiunge `users[].primary_permission`. Il valore persistente `permission` resta immutato. Il browser non ricalcola gruppi o precedenze.

| Valore | Significato per la principale |
| --- | --- |
| `read` | Lettura, anche quando il volume limita la scrittura |
| `write` | Scrittura concessa con volume scrivibile |
| `none` | Nessuna concessione su questa pubblicazione |
| `unavailable` | Mancano le condizioni per attestare la concessione dell'account collegato |

Sospensione, credenziale bloccata e collegamento mancante hanno messaggi distinti. Una risposta precedente priva del nuovo campo può indicare l'origine dai gruppi senza dedurne i diritti. Durante il salvataggio o davanti a una contesa la pagina mostra **Permesso temporaneamente non disponibile**. La pagina ripete solo le letture, fino a due volte dopo 400 e 1.200 ms. Una risposta corrente ripristina la concessione e la distingue dalla regola individuale salvata. Se la risposta manca, il browser non ripresenta la regola precedente. All'uscita ignora gli esiti tardivi. Il riepilogo è una lettura puntuale. Cambiamenti successivi e sessioni già aperte richiedono un aggiornamento della vista e una verifica del servizio.

## Risultati sul codice

Il [commit del riepilogo](https://github.com/LoreXaI/Revival-OS/commit/a3f7ae4f1ed6165e46b54e865ae641584a462ef4) ha superato le quattro suite host in modalità ordinaria e con ASan e UBSan. Il confronto delle liste della principale su 2.304 combinazioni con NSS sintetico ha restituito gli stessi byte della candidata. Il caso con 16 utenti SMB e 32 collegati occupa 6.986 degli 8.192 byte del canale. Le verifiche in Firefox usano risposte simulate, compresi il mancato recupero dopo il secondo tentativo e la transizione da stato indisponibile a scrittura.

Il guest ARM926 ha completato dieci gruppi di verifiche sulla base e dieci sulla build finale con il solo gestore sostituito. Il test aggiuntivo ha mantenuto il blocco in scrittura durante la lettura, poi lo ha rilasciato e ha verificato il ritorno del valore corrente. Il risultato preliminare con impronte di ingresso cambiate durante la prova è escluso. La replica finale usa ingressi verificati.

[Verifiche e limiti](evidence/accounts/v1/checks.json) · [Provenienza e riproduzione](evidence/accounts/v1/manifest.json) · [Impronte](evidence/accounts/v1/SHA256SUMS.txt)

## Immagine completa e prova fisica

La revisione indipendente ha riprodotto due volte la stessa immagine di sistema. Cambiano quattro file della r5, il programma di gestione, lo script della pagina e due frammenti HTML. Firefox ha verificato gli asset estratti dall'immagine con risposte simulate. La prima esecuzione ARM926 si è fermata sulla lettura dello stato di cifratura della condivisione principale. La ripetizione ha aggiunto diagnostica in caso di errore, mantenendo le stesse condizioni di riuscita. Ha superato tutti e dieci i blocchi, incluse quattro osservazioni di firma e cifratura. La causa del primo arresto resta indeterminata. Installazione e ritorno sul disco virtuale hanno conservato p2 e GPT.

Nel primo turno il TS-419P+ ha ricevuto la sola correzione della dashboard tramite aggiornamento firmato ordinario. La verifica del nuovo avvio ha confermato immagine, GPT, H3, quattro file, servizi, lettura del riepilogo, S1 attiva e RAID1 sincronizzato senza errori ext4. La conferma esplicita ha restituito codice 3 dopo la lettura dello stato di prova. Il controllo successivo ha trovato il sistema già installato e senza impedimenti. Il servizio di avvio tenta periodicamente la conferma automatica. Il momento esatto della transizione non è documentato. Non è stato ripetuto il comando. Il ritorno è stato provato sul guest. Le combinazioni di account restano casi sintetici, senza modifiche agli utenti del NAS.

## Criteri di integrazione e ritorno

1. Costruire gestore e asset della stessa revisione in un checkout pulito. Verificare che il generatore conservi liste e condizioni di ammissione. Controllare UID e GID validi, errati, ritirati e mancanti, appartenenze multiple, revoca, contesa del blocco, sospensione, sola lettura e ritorno alla modalità individuale. Controllare il limite di risposta del canale amministrativo sulle configurazioni ammesse.
2. Nel guest usare account e dati esclusivamente sintetici. Confrontare la risposta con le regole generate, il contenuto visto dal client SMB e le radici disponibili in Esplora file. In Firefox verificare il riepilogo, gli stati ignoti e il rinvio alle altre pubblicazioni. Verificare anche la combinazione con la vecchia API durante un aggiornamento. Conservare separatamente il risultato delle prove sul codice e quello sull'immagine destinata alla distribuzione.
3. Prima della promozione ripetere sull'immagine completa la pubblicazione degli account, il riavvio, la disattivazione e riattivazione del servizio, il passaggio fra volume scrivibile e in sola lettura, la gestione delle sessioni e il ritorno alla versione precedente. Un'operazione contraria alle regole del percorso usato, un dato inattendibile presentato come diritto certo o una divergenza non spiegata delle liste bloccano la promozione.
4. Per il ritorno rimuovere insieme la modifica al gestore e quella agli asset, ricostruire la revisione precedente e usare il percorso di aggiornamento già qualificato. Verificare di nuovo le liste, lo stato degli account e le aperture attese. La modifica non richiede una migrazione degli archivi, delle proprietà dei dati o degli export. La versione precedente conserva il limite del vecchio riepilogo.

## Perimetro dell'integrazione

La [correzione della dashboard](https://github.com/LoreXaI/Revival-OS/commit/a3f7ae4f1ed6165e46b54e865ae641584a462ef4) e i suoi quattro file sono stati qualificati prima della modifica strutturale. Il [secondo intervento](https://github.com/LoreXaI/Revival-OS/commit/dc10323db91f74748edb7784e5eeec8dced5c940) aggiunge le [aree private sul RAID](private-areas.md), con undici file modificati rispetto alla prima immagine. Le due serie di prove rimangono distinte. L’installazione della candidata su un volume ordinario lascia la creazione delle aree a una decisione esplicita.

## TODO architetturale per le condivisioni ordinarie

Le condivisioni ordinarie continuano a usare l’identità di servizio dove prevista. L’UID dell’autore viene conservato nelle nuove aree private. Il [laboratorio sulle identità](https://github.com/LoreXaI/Revival-OS/tree/a5c5803c73671ca4637f67810c4b4ed59ac74cbb/tools/kirkwood-sim/qk01/identity) copre modalità POSIX, ACL in tmpfs, lock locali e pubblicazioni SMB sovrapposte. La verifica del percorso NFS resta di sorgente. Nessuna conclusione prestazionale sul trasporto.

| Obiettivo | Procedura per la revisione strutturale |
| --- | --- |
| Confine di autorizzazione | Stabilire se la promessa all'utente riguarda un nome di condivisione oppure l'intero sottoalbero. Inventariare condivisioni superiori, secondarie, export e applicazioni che raggiungono lo stesso oggetto. Segnalare le vie ancora aperte durante la revoca. |
| Identità e ACL | Riutilizzare account e gruppi Linux pubblicati, UID e GID persistenti e controlli di appartenenza. In un guest separato confrontare identità per servizio e per persona. NFS con `all_squash` opera per computer autorizzato. Un gruppo aggiuntivo non separa soggetti con la stessa identità effettiva. Prima di proporre ACL verificare kernel e filesystem. H3 esaminato non abilita ACL POSIX ext4 o ACL NFSv3. |
| Contabilità | Tenere distinti login, sessione, PID e proprietario dei file. I totali CPU e memoria dell'host restano disponibili. Per imputare consumi usare intervalli e contatori del servizio e lasciare espliciti lavoro differito e costi non attribuibili. Non ricavare consumi personali dal solo UID di servizio. |
| Quote | H3 esaminato non abilita le quote disco. Una quota per l'UID comune aggrega più persone. Prima di decidere fra budget per utente, gruppo o area dati verificare supporto del volume, allocazioni, file già presenti e costi di gestione. Le soglie del catalogo identità non sono quote di spazio. |
| Concorrenza | Provare sullo stesso file sintetico accessi simultanei da SMB e NFS, lock su intervalli, cache, revoca, rinomina e scritture differite. Il conflitto POSIX locale osservato fra due processi non dimostra l'interoperabilità fra i protocolli. |
| Migrazione | Progettare prima il controllo in sola lettura delle differenze, poi una copia di prova con verifica di integrità, account tecnici e ritorno completo. Nessuna trasformazione automatica dei file esistenti. |

Per dati esistenti verificare tutti i percorsi prima di modificare i permessi. L’area privata del collaudo SMB è disattivata e non costituisce un nuovo export NFS per le prove di trasporto.

## Posti disponibili dopo la cancellazione di un utente

**UID-191, candidata 1.91, [patch ac6e8980](https://github.com/LoreXaI/Revival-OS/commit/ac6e8980303b5e84f19c1f4f59add0d7d18420c3).** Una cancellazione libera un posto per un altro utente. Il blocco della password mantiene il posto occupato. Il limite simultaneo resta di 32 persone. Nome e UID ritirati restano riservati per impedire che il nuovo utente erediti file o concessioni. La versione precedente contava anche i ritirati nel limite di 32. Sul [banco E256-M16](grow-phy-01.md) erano presenti quattro utenti pubblicati e 28 prenotazioni ritirate.

### Persistenza e ritorno

Le prime 32 righe conservano gli UID da 3000 a 3031. Dopo l'ultima riga storica, il gestore riserva in ordine fino a 224 ulteriori identificativi da 3032 a 3255. Il registro è finito. Come per i [gruppi](samba-s1.md#gruppi-nativi-nella-r5-corretta), una creazione interrotta dopo la prenotazione può consumare un identificativo senza pubblicare l'utente. Il gestore conserva su p2 il file privato `user-ids` accanto ad `accounts/`, sotto il medesimo blocco di scrittura. La prenotazione viene sincronizzata prima della pubblicazione. Dopo la cancellazione di un utente esteso il suo nome resta nel registro. Ripristinare insieme l'intera p2, comprese prenotazioni, account e autorizzazioni. La perdita del solo registro dopo il ritiro di tutti gli utenti estesi è indistinguibile da una configurazione storica.

Per la prima creazione estesa attendere che la p1 compatibile sia installata e confermata. Una sostituzione temporanea in RAM consente di verificare la lettura del vecchio stato. Al riavvio la RC2 originale `67d1d758` rifiuterebbe un registro con UID estesi attivi, con rischio di perdere anche l'accesso amministrativo. Per il ritorno programmato verificare prima che rimanga un amministratore valido fra gli utenti storici. Ritirare con le operazioni autorizzate le concessioni SMB e SFTP e le identità estese, verificare la pubblicazione, conservare `user-ids` sulla p2 e solo allora ripristinare la p1 precedente. In caso di impedimento mantenere la versione compatibile.

### Prova riproducibile nel guest

Su p2 sintetica la RC2 ha riprodotto il rifiuto con quattro utenti presenti e 28 ritirati. La patch ha assegnato 3032, conservato utenti e gruppi al riavvio e respinto un registro mancante o incoerente con l'identità attiva. Dopo il ritiro, la RC2 ha pubblicato l'amministratore e modificato i gruppi. Ripristinando la patch, il nome ritirato è rimasto indisponibile e l'UID successivo è stato 3033.

Gli undici avvii ARM926 comprendono cinque per gli utenti, due di regressione ordinaria e quattro per i gruppi. Per questi ultimi il riferimento storico è la r5 `6312a8a4`. La RC2 comprende già i GID estesi. Le prove host includono limiti dei permessi SMB e SFTP, appartenenze, ultimo bit della maschera, record malformati e saturazione. Il controllo web usa identità sintetiche. Restano distinti l'avvio dei servizi reali e le misure di trasferimento.

[Esiti e impronte ELF](evidence/accounts/uid-191-c-v1/checks.json) · [Manifesto, riproduzione ed esclusioni](evidence/accounts/uid-191-c-v1/manifest.json) · [Impronte](evidence/accounts/uid-191-c-v1/SHA256SUMS.txt)

La [ricetta ba504abd](https://github.com/LoreXaI/Revival-OS/tree/ba504abdd2e74cd846cfe2e8d6da7c9768060c0a/tools/uid-191) ha riprodotto i quattro ELF e la p1 `b87a22aa` con 88 blocchi da 4 KiB modificati. Per ripetere la prova servono le immagini del manifesto, un disco di prova ARM926 con p2 vuota e i quattro eseguibili ARM nelle posizioni relative sotto `OVERLAY`. Usare copie di laboratorio. Il runner duplica il disco prima di preparare la fixture.

~~~bash
bash buildroot/full-system/access/test-group-ids.sh
probe=buildroot/full-system/access/test-native-accounts-qemu.py
args=(--qemu "$QEMU_ARM" --kernel "$KERNEL" --dtb "$DTB" --dtc "$DTC" --cc "$CC"
      --disk "$TEST_DISK" --overlay "$OVERLAY" --root "$RC2")
python3 -B "$probe" "${args[@]}" --log "$OUT/base.log"
python3 -B "$probe" "${args[@]}" --log "$OUT/users.log" --saturated-users --legacy-root "$RC2"
python3 -B "$probe" "${args[@]}" --log "$OUT/groups.log" --saturated-groups --legacy-root "$R5"
~~~

### UID-191 sul TS-419P+

La p1 di laboratorio e quella preparata per il NAS hanno la stessa impronta `b87a22aa`. L'etichetta `1.91-rc2` da sola non distingue la variante dalla p1 originale `67d1d758`. Il [manifesto delle immagini](evidence/accounts/uid-191-a-v1/images.json) riporta i quattro file cambiati, le prove di avvio e il ritorno. Su ARM926 il programma di scrittura ha completato andata e inversa con p2 e GPT invariate. Ha rifiutato la firma errata e la p2 montata.

Il [riscontro Samba e RAM](evidence/accounts/uid-191-a-v1/checks.json) distingue due prove. Nel guest, con quattro utenti e 28 prenotazioni storiche, la copia con UID 3032 ha restituito i byte attesi. La prova copre anche la rotazione della credenziale, il recupero dopo interruzione della scrittura di passdb e la revoca. Sul NAS, prima di aggiornare, il programma eseguito in RAM ha letto gli stessi quattro utenti e confermato lo stesso amministratore. Il registro è rimasto invariato. La prova di lettura non sostituisce il riavvio del broker con la nuova p1.

Il 2 gennaio 2027, dopo il riavvio ordinario, la [verifica fisica](evidence/accounts/uid-191-a-v1/physical.json) ha confermato la p1 completa, la fase `installed`, il kernel E256-M16, gli stessi quattro utenti, RAID1 con read-ahead MD di 128 KiB, BBL libera, SMART esteso 2/2 e servizi attivi. Le 28 identità ritirate restano riservate. Escluderle dal conteggio degli utenti attivi evita di riassegnare la proprietà di file preesistenti.

### Quanto rende un download SMB ordinario?

**13,14 MiB/s** su una singola lettura cifrata di 264 MiB in 20,091 s. Con la nuova p1 è stato possibile creare una quinta identità permanente senza privilegio amministrativo e con un solo gruppo dedicato alla lettura. Il servizio Samba ordinario ha riportato SMB 3.1.1, cifratura AES-128-CCM e campo firma AES-128-CMAC. Il digest SHA-256 del contenuto ricevuto coincide con quello della sorgente. Al termine è stato rimosso il file sintetico.

Per riprodurre la misura usare la condivisione di prova e un file noto da 276.824.064 byte. A sessione aperta, inviare un solo GET con `smbclient` 4.23.6 in modalità cifrata, raccogliere i dati in RAM sul PC e misurare con orologio monotono fino all'ultimo byte. La [serie cumulativa per MiB](evidence/accounts/uid-191-a-v1/smb.json) conserva le pause. Calcolare la banda dividendo 264 per il tempo finale in secondi. Il tempo esclude autenticazione, scrittura sul disco del PC e verifica finale del digest. La prova non identifica il motore crittografico usato, non controlla la residenza in cache e non misura la dispersione. Non confrontarla direttamente con l'istanza privata di [GROW-PHY-01](grow-phy-01.md).

Verificare le [impronte degli estratti](evidence/accounts/uid-191-a-v1/SHA256SUMS.txt) con `sha256sum -c SHA256SUMS.txt` nella directory degli allegati. I riferimenti `private_sha256` rimandano alle ricevute e ai programmi locali, necessari per ricostruire gli estratti originali. Identità e credenziali sono escluse dalla pubblicazione.

I 264 intervalli mostrano consegne a raffiche. Per evitare che il solo svuotamento del buffer venga interpretato come velocità di rete, raggruppare i tempi cumulativi in 16 blocchi consecutivi da 16 MiB. Per ogni blocco calcolare `16 × 10⁹ / (t[fine] − t[inizio])`, con tempi in ns e origine zero. La mediana è 13,71 MiB/s. Il minimo di 9,84 MiB/s ricade tra gli offset 64 e 80 MiB, il massimo di 14,29 tra 80 e 96 MiB. Gli ultimi 8 MiB raggiungono 13,24 MiB/s e rientrano nella media complessiva. Gli estremi descrivono questa copia alla scala scelta.

**Che cosa conferma il controllo CESA?** Nello stesso avvio il demone ordinario `samba-s1/smbd` era partito prima del processo della copia. Il riscontro successivo in sola lettura ha confermato `REVIVAL_CCM_LAB=afalg`, GnuTLS CESA e il bridge S1 TX caricati. I driver `mv-ecb-aes` e `mv-cbc-aes`, usati per comporre CCM, avevano priorità 300 e autotest superato. È confermato il percorso canonico configurato. La raccolta comprendeva gli interrupt SATA e mancavano sia i contatori CESA durante il GET sia una traccia S1. Non è possibile quantificare la quota elaborata in hardware o escludere ripieghi software. Il riscontro è incluso nella [sezione CESA della stessa copia](evidence/accounts/uid-191-a-v1/smb.json).
