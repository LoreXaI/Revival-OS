# Identità e permessi · TODO architetturale

**Riepilogo corretto nella [candidata 1.91](https://github.com/LoreXaI/Revival-OS/commit/cf205050549800bd6593fad9b82eab1fc34fc8c7).** La qualifica Account e le aree private SMB hanno un percorso distinto. L’export NFS ordinario conserva la propria identità effettiva. ETH-06 prosegue senza modifiche alla gestione degli utenti.

Vedi le qualifiche della candidata per [Account](https://github.com/LoreXaI/Revival-OS/blob/cf205050549800bd6593fad9b82eab1fc34fc8c7/wiki/docs/testing/accounts.md) e [aree private](https://github.com/LoreXaI/Revival-OS/blob/cf205050549800bd6593fad9b82eab1fc34fc8c7/wiki/docs/testing/private-areas.md).

## Riscontro storico

Su [1.90](https://github.com/LoreXaI/Revival-OS/blob/15850a19714bd41dd13674e608ebdb58d1ec97c7/ui/phase4/accounts.js#L162-L167) e sulla [precedente candidata 1.91](https://github.com/LoreXaI/Revival-OS/blob/8caabe228351774008f58f93c66f67821f08e9f4/ui/phase4/accounts.js#L163-L168), il riepilogo può indicare «Sola lettura» anche quando i gruppi concedono la scrittura o nessun accesso. È una discrepanza dell'interfaccia riprodotta con dati sintetici. Le prove non dimostrano che Samba violi una regola configurata. Questa verifica è separata dalla campagna di trasporto.

## Che cosa vede l'amministratore

L'[API](https://github.com/LoreXaI/Revival-OS/blob/8caabe228351774008f58f93c66f67821f08e9f4/buildroot/full-system/access/revival-access.c#L1583-L1619) comunica il valore individuale salvato e il flag della primaria a gruppi. La colonna Account usa il primo per etichettare il collegamento. Il [generatore Samba](https://github.com/LoreXaI/Revival-OS/blob/8caabe228351774008f58f93c66f67821f08e9f4/buildroot/full-system/access/revival-access.c#L693-L803) valuta invece i gruppi correnti della singola condivisione quando la primaria è a gruppi. La [vista delle pubblicazioni](https://github.com/LoreXaI/Revival-OS/blob/8caabe228351774008f58f93c66f67821f08e9f4/ui/phase4/share-permissions.js#L235-L283) segnala altri percorsi e distingue l'export NFS per computer.

Per ciascuna revisione abbiamo eseguito la funzione C di selezione dei permessi con i gruppi di prova del progetto e l'espressione JavaScript originale di Account con quattro risposte sintetiche. Tutti i soggetti sono collegati, attivi e con `permission=groups`, primaria a gruppi, volume scrivibile. Si controllano i componenti isolati. Resta da qualificare l'intero percorso dashboard, generatore e servizio.

| Appartenenza | Concessione della primaria | Account |
| --- | --- | --- |
| Lettori | Lettura | Sola lettura |
| Redattori | Scrittura | Sola lettura |
| Entrambi | Scrittura | Sola lettura |
| Nessuno dei due | Nessuna | Sola lettura |

**Indicazione originaria per la 1.91** · Mostrare «Ereditato dai gruppi» con rinvio alla vista delle pubblicazioni quando manca una decisione effettiva. Distinguere sospensione, nessun accesso diretto, permesso configurato e stato corrente del servizio. Per indicare un diritto effettivo usare lo stesso valutatore del backend. Provare cambio modalità, revoca, gruppo assente, account bloccato, volume in sola lettura e più percorsi verso la stessa foglia. Se un'operazione contraddice la regola del percorso usato o il contratto di isolamento dichiarato, sospendere la promozione fino alla correzione e ripetere l'intera matrice.

## Cosa succede sullo stesso file

Nel guest ARM926 con radice r4 e Samba 4.22.11, quattro condivisioni temporanee puntavano a una directory e a una sottodirectory su RAID1 sintetico. Le 12 operazioni SMB 3.1.1 hanno dato nove successi e tre dinieghi attesi. La modifica attraverso la condivisione di sola lettura è stata respinta in entrambi i versi. L'aggiornamento tramite la condivisione scrivibile era visibile nell'altra perché il file era lo stesso. L'account di prova con UID 1000 ha creato tramite l'identità forzata un file 0600 di proprietà 37:37. La lettura di controllo senza identità forzata è stata negata. Il template è sintetico e non passa dal generatore della candidata. Il primo avvio, fermo prima di SMB, è escluso.

Nelle versioni esaminate il login determina l'ammissione SMB. Nei percorsi gestiti con identità forzata le operazioni sui file avvengono come `revival`. L'[export NFSv3](https://github.com/LoreXaI/Revival-OS/blob/8caabe228351774008f58f93c66f67821f08e9f4/buildroot/full-system/revival-nfs-read-only#L237-L269) applica la politica del computer autorizzato e `all_squash` con UID e GID di servizio. Una regola SMB non limita l'altro protocollo. Le verifiche NFS sono di sorgente. Nessuna deduzione sui permessi di file reali, sull'esercizio storico 1.90 o su SFTP.

| Domanda | Evidenza e limite |
| --- | --- |
| CPU e memoria | I totali di sistema restano validi. L'UID comune non identifica il login. Per imputare costi servono sessione, processo, intervallo e contatori del servizio. Il lavoro del kernel e le scritture differite restano distinti. |
| Quote e limiti | Il profilo H3 esaminato ha QUOTA disattivato. Non è emersa una quota disco per login. Una futura quota per UID sommerebbe i file dello stesso proprietario. I limiti del catalogo utenti e gruppi sono anagrafici. |
| Concorrenza | Sullo stesso inode in tmpfs un lock POSIX esclusivo di un processo ha impedito a un secondo di acquisire il medesimo intervallo, sia a UID uguale sia diverso. Dopo il rilascio entrambi hanno potuto acquisirlo, in successione. Restano da verificare lock SMB, cache e coordinamento NFSv3 sullo stesso file. I lock di avvio dei servizi non li sostituiscono. |
| ACL e gruppi | 16 combinazioni di permessi ordinari e 42 verifiche POSIX ACL nel guest, replicate due volte. Entrambe le viste dello stesso inode rispettano la stessa ACL. Un permesso nominativo sull'UID di servizio vale per entrambi i soggetti così mappati. Una maschera di lettura limita la scrittura. La regola predefinita modifica l'eredità dei nuovi file, lasciando intatto il file preesistente. Il profilo H3 verificato ha EXT4_FS_POSIX_ACL e NFSD_V3_ACL disattivati. |

**TODO strutturale** · Definire se il contratto è per condivisione o per sottoalbero in tutti i servizi. Nel secondo caso valutare identità distinte e radici senza sovrapposizioni, con inventario dei percorsi, prova delle revoche e piano di compatibilità e ritorno. Nessuna migrazione di proprietari o modifica di produzione in questa fase. Nessuna evidenza diretta di degrado del trasporto attribuibile all'UID condiviso e nessun confronto prestazionale fra politiche.

**Banco temporaneo** · Per la sola lettura sintetica basta una radice privata in RAM, fuori dalle pubblicazioni ordinarie, con servizio di prova separato e verifica dei dinieghi. Misura il percorso RAM. Per provare NFS su storage serve una radice di laboratorio separata dagli export e dalle condivisioni correnti. Aggiungere un account RW a un gruppo esistente non separa i lettori che usano la medesima identità al filesystem. Nessuna delle due fixture sul volume ordinario è stata creata.

## Riproduzione e allegati

[Controlli e istruzioni](https://github.com/LoreXaI/Revival-OS/tree/e1991c2b755e23c20957db3d1ef7e5e7535a2a8f/tools/kirkwood-sim/qk01/identity) · [Indice](index.md)

[accounts.txt](evidence/identity/v1/accounts.txt) · [acl-pins.txt](evidence/identity/v1/acl-pins.txt) · [acl.txt](evidence/identity/v1/acl.txt) · [pins.txt](evidence/identity/v1/pins.txt) · [report.txt](evidence/identity/v1/report.txt) · [result.json](evidence/identity/v1/result.json) · [manifest.json](evidence/identity/v1/manifest.json) · [SHA256SUMS.txt](evidence/identity/v1/SHA256SUMS.txt)
