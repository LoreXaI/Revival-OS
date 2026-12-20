# Samba S1 nella candidata 1.91

**S1 è incluso come opzione di build.** Il profilo r5 mantiene S0 all’avvio. S1 usa CESA per elaborare in blocchi fino a 120 KiB le risposte SMB cifrate idonee, mantenendo la lettura da 8 MiB del client. Questa decisione riguarda la candidata 1.91. La stabile 1.90 resta invariata.

## Costruzione e selezione

Con gli ingressi preparati del profilo LCD Net, aggiungere `--samba-s1` al comando di assemblaggio. Senza l’opzione si conserva il modello precedente. La costruzione diretta con `build-ext4-root.sh` accetta `REVIVAL_SAMBA_S1=1` e richiede il pacchetto Samba CESA verificato e il servizio di discovery.

~~~bash
bash kit/build-preview-template.sh --samba-s1 "$INPUTS" "$NEW_TEMPLATE_EXT4"
~~~

Per il collaudo del servizio gestito usare il selettore del modo di accesso corrente, a servizio fermo. `s1-enable` richiede la politica CESA già attiva e la verifica degli otto file. Al riavvio di Samba la scelta vale fino al riavvio del NAS. Per il ritorno anticipato fermare Samba, usare `s1-disable`, riavviare nello stesso modo di accesso e verificare S0 da una nuova sessione. La scelta temporanea resta in memoria.

Se la prima apertura del canale di lavoro fallisce prima di qualsiasi invio, la richiesta intatta può tornare a GnuTLS. Dopo un tentativo di invio, un errore comporta lo scarto della risposta. Gli [errori simulati](evidence/samba-s1/r5/accept-errors.csv) coprono entrambi i casi.

## Che cosa è verificato

| Ambiente | Risultato | Limite |
|---|---|---|
| Candidata, host e ARM926 | 15 controlli del manifesto superati. I cinque file prodotti coincidono con la root r5, comprese proprietà e modalità. Le 13 ricevute coincidono con quelle indipendenti di B. | Equivalenza del pacchetto. Il collaudo completo riguarda la specifica immagine r5. |
| TS-419P+ H3/r5 | Con sonde attive, 49 MiB integri per profilo, S0 Nettle e S1 Marvell. In isolamento superate disconnessione, riconnessione, percorso software e convivenza con NFS a RAID inattivo. | Il primo annullamento si è interrotto per timeout del censimento. La replica ha richiesto la correzione offline del calcolo sui dati originali. |
| Servizio Samba ordinario | Sul NAS, S0 → S1 → S0 nello stesso avvio. In tutte e tre le fasi la porta 445 ha negoziato SMB 3.1.1 con firma obbligatoria e limite di lettura di 8 MiB. | L’attivazione precede la prova autenticata sulla root corretta. La manutenzione RAID1 concorrente resta da provare. |
| Servizio autenticato, H3 e p1 `d9cbf831` | Tre GET da 49 MiB con SHA-256 identico in S0 → S1 → S0. Rimossi tutti gli accessi temporanei. | RAID inattivo, provider non osservato, prestazioni escluse. |

### Attivazione sulla porta 445

I cinque file già installati sul NAS coincidevano con la candidata `4213aa2`. Il banco ha attivato il demone S1 dalla root residente. La libreria `tx.so` e il selettore temporaneo erano presenti soltanto nella fase S1. Dopo il ritorno a S0 il modo di accesso era invariato. La prova non ha trasferito dati utente.

Al primo tentativo il controllo immediato dell’annuncio di rete si è interrotto. Il supervisore aggiorna periodicamente il servizio di scoperta. La replica ha osservato la ricomparsa dell’annuncio mDNS per un massimo di 30 secondi senza forzarne l’aggiornamento. Tutte le prime osservazioni sono riuscite. Le durate registrate descrivono le sonde e non misurano il tempo di indisponibilità del servizio.

[Esito per fase](evidence/samba-s1/r5-managed-01/activation.json) · [Manifesto delle ricevute](evidence/samba-s1/r5-managed-01/manifest.json) · [Impronte](evidence/samba-s1/r5-managed-01/SHA256SUMS.txt)

Per i dati [fisici](evidence/rc-int-01/r5-h3-f3-01/results.json) consultare [provenienza](evidence/rc-int-01/r5-h3-f3-01/manifest.json) e [impronte](evidence/rc-int-01/r5-h3-f3-01/SHA256SUMS.txt). La variabilità di MemAvailable ha superato il margine in due delle sei coppie S0. Il confronto prestazionale resta inconcludente. I risultati a sonde spente mantengono il provider ignoto. Nessuna taratura.

### Lettura autenticata sul servizio ordinario

Il [controllo preliminare](evidence/samba-s1/r5-access-01/report.json) si è fermato prima della creazione dell’account e dei file di prova. Il registro aveva raggiunto il limite di 16 gruppi, due attivi e 14 ritirati. La rimozione di un gruppo conserva il suo identificativo. Il numero di gruppi visibili da solo non indica la capienza disponibile.

Il piano prevedeva una condivisione cifrata dedicata in sola lettura. Il gruppo già abilitato sulla condivisione principale avrebbe dato accesso in scrittura ai dati reali. Quel primo tentativo si è chiuso senza modificare utenti o permessi. [Impronta del rapporto](evidence/samba-s1/r5-access-01/SHA256SUMS.txt)

**Prova fisica superata sulla root corretta.** Il TS-419P+ ha ricevuto la sola p1 `d9cbf831` mediante aggiornamento firmato. Dopo il riavvio sono stati verificati H3, GPT, modulo MD, RAID1 completo e inattivo, zero errori ext4, servizi e pubblicazione degli account. Il kernel in NOR è rimasto invariato.

La sessione `rc191-r5-h3-f3-managed-auth-02` ha usato un nuovo utente nativo, un gruppo dedicato con GID 3116 e una condivisione temporanea cifrata di sola lettura. Il servizio ordinario sulla porta 445 ha consegnato il file sintetico in S0, S1 e ancora S0 sullo stesso avvio. In ciascuna fase sono stati verificati SMB 3.1.1, firma obbligatoria, AES-128-CCM, CMAC, identità del processo, limite READ di 8 MiB e discovery. Il modulo incrementale era caricato nella sola fase S1. Con le sonde disattivate il provider effettivo rimane ignoto. La prova riguarda la correttezza funzionale a RAID inattivo. Il confronto prestazionale e la prova sotto controllo RAID rimangono separati.

Al termine sono stati rimossi file, condivisione, abilitazione Samba, utente e gruppo. Il servizio è tornato a S0. Il catalogo storico, i permessi della condivisione primaria, le altre identità e la configurazione SFTP sono rimasti invariati. Sono tornati visibili i due gruppi iniziali. L’UID e il GID del test restano riservati, senza accesso. Restano 10 posizioni utente e 239 GID estesi.

[Esito autenticato e impronte delle quattro ricevute](evidence/samba-s1/r5-managed-auth-02/result.json) · [Verifica dell’estratto](evidence/samba-s1/r5-managed-auth-02/SHA256SUMS.txt)

Per controllare l’estratto, confrontare ogni campo `sha256` dei trasferimenti con il digest dei 51.380.224 byte nulli del file di prova. Il laboratorio conserva le ricevute originali necessarie per riconciliare il riavvio, la configurazione, i processi e la rimozione delle identità. Per una ripetizione usare una sessione nuova con un’identità dedicata e verificare prima la capienza del registro.

~~~bash
head -c 51380224 /dev/zero | sha256sum
(cd wiki/docs/testing/evidence/samba-s1/r5-managed-auth-02 && sha256sum -c SHA256SUMS.txt)
~~~

### Gruppi nativi nella r5 corretta

La versione `7dafbe4` separa i 16 gruppi contemporanei, incluso `revival-admin`, dai GID assegnati nel tempo. I gruppi 3100–3115 conservano le righe storiche. Dopo il 3115 si possono assegnare altri 240 GID, fino al 3355 compreso. Samba e SFTP dati accettano lo stesso intervallo. Restano 16 concessioni per cartella e 32 posizioni per gli utenti. Con `group_limit` controllare sia i gruppi attivi sia lo spazio di identificativi restante. Ritirare un gruppo libera un posto attivo e conserva la riserva del nome e del GID.

La prima assegnazione estesa crea su p2 il registro `group-ids`, accanto ad `accounts/`. Sotto lo stesso blocco di scrittura, il servizio rende persistente la prenotazione prima di pubblicare il gruppo. Un’interruzione intermedia può consumare un GID senza rendere visibile il gruppo. La prenotazione impedisce che una nuova identità erediti diritti associati a quell’ID. Il registro separato sopravvive anche alle transazioni della vecchia root, che sostituiscono l’intera directory degli account.

**Ritorno alla r5 precedente.** Prima di creare il primo gruppo esteso attendere la conferma di installazione della nuova p1. Per un ritorno programmato verificare che nessun gruppo attivo o permesso SMB e SFTP faccia riferimento a GID superiori a 3115. In caso contrario sospendere il ritorno. Rimuovere con le funzioni del sistema soltanto le concessioni e le identità di cui è autorizzato il ritiro. Conservare e ripristinare insieme registro, account e autorizzazioni della stessa p2. Una copia parziale priva del registro, dopo il ritiro dell’ultimo gruppo esteso, sarebbe indistinguibile da uno stato storico. Il semplice cambio di p1 lascia p2 intatta.

Le due compilazioni ARM hanno prodotto la stessa p1 `d9cbf831`, con variazioni limitate a `revival-accounts`, `revival-access` e `revival-sftp-data`. In QEMU ARM926 il controllo sulla vecchia p1 `6312a8a4` ha riprodotto il rifiuto. Con la stessa p2 sintetica, quattro avvii hanno verificato assegnazione e ritiro di 3116, modifica degli utenti con la vecchia root, rifiuto dei nomi riservati e successiva assegnazione di 3117. Altri due avvii hanno verificato la pubblicazione degli account. Il soccorso ARM926 ha provato separatamente installazione e ritorno delle due p1 con p2 e GPT invariate.

[Esiti delle prove](evidence/samba-s1/r5-groups-02/checks.txt) · [Versioni e impronte delle fonti](evidence/samba-s1/r5-groups-02/review.json) · [Verifica degli allegati](evidence/samba-s1/r5-groups-02/SHA256SUMS.txt)

Per ripetere i test host occorrono GCC, Jansson, OpenSSL, ASan e UBSan. Impostare `JANSSON_PREFIX` se si usa una build statica locale. Per il guest preparare un disco di prova ARM926 con p2 sintetica vuota e un overlay vuoto. Usare le immagini esatte del manifesto, senza sonde supplementari nella prova di passaggio fra versioni.

~~~bash
bash buildroot/full-system/access/test-group-ids.sh
python3 -B buildroot/full-system/access/test-native-accounts-qemu.py \
  --qemu "$QEMU_ARM" --kernel "$KERNEL" --dtb "$DTB" --dtc "$DTC" --cc "$CC" \
  --disk "$TEST_DISK" --overlay "$EMPTY_DIR" --log "$LOG" \
  --root "$NEW_P1" --saturated-groups --legacy-root "$OLD_P1"
(cd wiki/docs/testing/evidence/samba-s1/r5-groups-02 && sha256sum -c SHA256SUMS.txt)
~~~

Il controllo negativo usa la stessa procedura con la vecchia p1 anche come `--root`. Verificare che l’errore sia `group_limit` alla creazione del diciassettesimo record. I test sul parser SFTP riguardano il formato delle concessioni. Per il risultato fisico consultare la [prova autenticata](#lettura-autenticata-sul-servizio-ordinario).

## Ripetere le verifiche offline

Usare Bash, percorsi assoluti, una destinazione nuova e le immagini r5 identificate nel [manifesto del pacchetto](evidence/samba-s1/r5/manifest.json). Il replay richiede `CC` ARMv5, `HEADERS` del target, `QEMU` per ARM e `PATCHELF` di Buildroot. I file completi restano nel laboratorio.

~~~bash
python3 -B buildroot/full-system/samba-s1/test-manifest.py
bash tools/smb-s1/replay.sh "$S0_IMAGE" "$REPLAY"
python3 -B tools/smb-s1/image.py "$REPLAY" "$S1_IMAGE" 6312a8a4bc722ce571069265bd9421e6bc6faec09405e3604b6743a8c306bcee
d=wiki/docs/testing/evidence/samba-s1/r5
cmp "$REPLAY/overlay.sha256" "$d/overlay.sha256"
cmp "$REPLAY/results.sha256" "$d/results.sha256"
(cd "$d" && sha256sum -c SHA256SUMS.txt)
~~~

Consultare [controlli](evidence/samba-s1/r5/checks.csv), [selettore](evidence/samba-s1/r5/service.txt), [file del pacchetto](evidence/samba-s1/r5/overlay.sha256), [ricevute del replay](evidence/samba-s1/r5/results.sha256) e [impronte locali](evidence/samba-s1/r5/SHA256SUMS.txt). Alla chiusura della release A e B trasferiranno il risultato definitivo nelle sezioni Servizi e Collaudi della wiki di main.
