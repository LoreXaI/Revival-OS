# SMART-ADMIN per la 1.91 sperimentale

Il broker accetta la gestione del database e la pausa dei test soltanto da una sessione amministrativa nativa. Il CGI usa i controlli di origine, tipo di contenuto e intestazione della dashboard. Tutte le operazioni passano su `/api/storage-layout?action=...`.

| Metodo | Azione | Effetto |
| --- | --- | --- |
| GET | `smart-db` | Stato in RAM, versione e disponibilità del verificatore. Nessun aggiornamento automatico. |
| POST | `smart-update` | Acquisizione manuale e verifica della tabella completa. |
| POST | `smart-rollback` | Ritorno alla generazione precedente verificata, oppure a quella incorporata. |
| POST | `smart-short-pause`, `smart-long-pause` | Sospende gli avvii secondo le regole del pianificatore. |
| POST | `smart-short-resume`, `smart-long-resume` | Consente al pianificatore di rivalutare gli avvii. |

Il corpo del POST deve essere esattamente `{}`. Le azioni e gli argomenti del programma sono fissi. Il broker resta sincrono. Durante l'aggiornamento gli altri comandi amministrativi possono attendere. I limiti sono 3 secondi per la connessione, 7 secondi per ciascuna richiesta e 25 secondi con ulteriori 3 secondi di grazia nel broker. In caso di timeout rileggere lo stato prima di decidere se ripetere l'operazione.

## Provenienza e attivazione

Per smartmontools 7.4 il [ramo della tabella](https://github.com/smartmontools/smartmontools/tree/drivedb/7.3) è 7.3. Il [programma ufficiale](https://github.com/smartmontools/smartmontools/blob/main/src/update-smart-drivedb.in) fornisce la chiave pubblica rinnovata fino al 2030. L'impronta ammessa è `DEC7AE47968B7C875947F2A9EA74AB25721042C5`. Il programma usa HTTPS con verifica dell'host e della CA e rifiuta i reindirizzamenti. Scarica tabella e firma. Nella variante con rinnovo preleva prima anche il programma ufficiale come dati, senza eseguirlo. Nessuna identità del disco viene trasmessa. La firma distaccata copre i byte originali della tabella. Non usare il file con gli identificatori SVN espansi.

La revisione incorporata è 5528. Il programma convalida la firma con gpgv, la revisione del ramo, la sintassi con smartctl, la compatibilità e la ricostruzione dei profili già noti. Nessun dispositivo ATA è passato al comando. L'operazione di aggiornamento non accetta versioni inferiori al massimo conservato. Per la riproduzione storica la revisione 6398 ha SHA-256 `5044e5affc3c2241c6fa496a9dbb2c91b82d8fdedca3c06047c3304f3b973471` e la firma `f01804a72de798de3203d75487ef471a95cdf78dbf4e79c0fa373a2c0e38c96e`.

In `/var/lib/revival-state/smart-drivedb` il file `state` descrive in una sola registrazione generazione attiva, precedente e revisione massima. La scrittura dei file comprende sincronizzazione, rinomina e sincronizzazione della directory. L'ultimo passo rende visibile il digest in `/run/revival-drivedb/active`. Una sola transazione può pubblicare alla volta. Dopo un'interruzione tra i due passaggi il riavvio ricostruisce la RAM dal manifest persistente. Le generazioni storiche restano disponibili per eventuali lettori in corso. L'archivio può crescere al ritmo degli aggiornamenti manuali.

`S42revival-smart-db` segue l'orologio RTC e precede Health. Se il manifest manca, resta valida la tabella incorporata. Se la generazione corrente risulta danneggiata, il ripristino tenta la precedente e in ultima istanza quella incorporata, segnala il problema e lascia inalterata p2. Un manifest non interpretabile richiede verifica amministrativa. Il ripristino non accede alla rete e non aggiorna le chiavi. Se la data non è attendibile o la chiave scade, la verifica può fallire. La disponibilità indicata in dashboard verifica i prerequisiti locali, senza provare il collegamento o la scrivibilità di p2.

## Riproduzione

Usare `sh prepare-verifier.sh NUOVA_DIRECTORY` solo sul PC con rete disponibile per acquisire gli ingressi pubblici. La composizione offline riutilizza una copia controllata, con `sh install-verifier.sh INGRESSI OVERLAY` su una directory di staging vuota. Gli eseguibili armel e le relative librerie provengono dall'indice Debian 13 trixie di novembre 2026, SHA-256 di Packages.xz `d5de45b78321fc3c9da4b58d073478f71017b0830a7f88b869298b0f92470c49`. Le impronte dei pacchetti e dei binari installati sono fissate negli script. La composizione sperimentale deve conservare i riferimenti di licenza e prevedere la disponibilità dei sorgenti corrispondenti prima della distribuzione.

`python3 -B test-admin.py INGRESSI` usa il verificatore reale, il controllo sintattico smartctl dell'host e sostituti locali per il trasporto, il pianificatore, p2 e i due comandi sperimentali. La variabile `SMART_TEST_LIBS` consente di specificare gli header e le librerie se diversi dai normali strumenti di sviluppo. Le prove del broker si trovano nei due file `test-admin-broker.c` e `test-management-cgi.c` del pacchetto web.

`sh test-fetch.sh P1 INGRESSI NUOVA_DIRECTORY` richiede le variabili `CC`, `QEMU`, `ROOTFS`, `LAB` dell'ambiente ARM e una richiesta esplicita di accesso HTTPS dal laboratorio. Verifica le librerie della p1, la funzione di acquisizione sotto qemu-arm con CPU ARM926, la firma e il rifiuto di un archivio CA non valido. Usa la rete del PC. Non simula avvio, perdita di alimentazione o persistenza fisica USB.

## Esperimento opzionale di rinnovo

Solo con `REVIVAL_SMART_GPG` impostata sulla directory degli ingressi di `install-gpg.sh --prepare`, il POST amministrativo cerca un unico blocco pubblico nell'aggiornatore upstream. Le operazioni locali usano esclusivamente i certificati già presenti. GnuPG 2.4.7 elabora le autocertificazioni e le revoche con un portachiavi temporaneo, senza importare nel sistema. Il filtro ammette una primaria con impronta e creazione fissate nella root, capace di firmare, autocertificazioni valide per ciascuna identità utente, scadenza futura e nessuna revoca o sottochiave. Il cambio di primaria richiede autorizzazione separata. Il rinnovo deve rispettare la scadenza minima della root e quella della copia precedente ancora valida. La firma distaccata della tabella deve superare anche i controlli di stato, data, algoritmo e identità. Il codice di uscita di gpgv da solo è insufficiente.

Il certificato ammesso viene pubblicato in p2 come `certificate.asc` dopo i controlli della tabella, anche quando il database è invariato. Pubblicazione del certificato e del manifest sono due rinomine separate. Un'interruzione può lasciare il certificato nuovo e la tabella precedente. Il ripristino ricontrolla la coppia e può ripiegare sulla tabella incorporata. La revoca va osservata nei dati disponibili. Senza rete non si può conoscere una revoca successiva. Si presuppongono data attendibile e stato p2 integro. Nessun aggiornamento tacito, nessuna autorizzazione di una nuova identità e nessuna garanzia contro la sostituzione integrale del supporto persistente.

Per la transizione storica estrarre il solo certificato pubblico dalle righe 403–486 di `update-smart-drivedb.in` del tar 7.4 e controllare il digest atteso in `test-admin.py`. Eseguire `python3 -B test-admin.py INGRESSI --renew OLD_ASC`, `python3 -B test-renewal.py INGRESSI OLD_ASC` e `python3 -B test-revocation.py`. Il primo usa la vecchia radice e il vero certificato nuovo, trasporto locale simulato e nessuna comunicazione con il NAS. Il terzo sostituisce identità e data di creazione solo nella fixture sintetica.
