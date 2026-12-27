# ETH-06 F6 · moduli Samba per il listener D

Il confronto su ARM926 conferma l'ABI di Samba 4.22.11 e il rientro a Direct120. Le tre varianti sono moduli sperimentali separati. La P4 e il suo demone restano invariati. Base della selezione [ae9b216](https://github.com/LoreXaI/Revival-OS/blob/ae9b216535bac9185c75f1d1230e66c6ba1bb799/wiki/docs/testing/eth06-f6.md). Restano da misurare sul TS-419P+ il provider CESA, le quote reali dei socket, la CPU e la continuità del servizio.

## Che cosa cambia rispetto al lotto 87

La [fixture 87](../s1lab/README.md) richiede `OFFLINE_CHECKS`. Qui `iov.patch` seleziona un solo profilo alla compilazione della libreria. La patch mantiene l'ammissione del ponte, la durata sincrona dei vettori, i due figli AF_ALG distinti, gli algoritmi Marvell espliciti, la catena CBC, il padding e la pubblicazione finale del tag. Non aggiunge opzioni al servizio. Il controllo si costruisce dai sorgenti integri.

| Profilo | CBC + ECB per 1 MiB | CBC + ECB per 8 MiB | Raccolta per READ intera in B | Workspace in B |
|---|---:|---:|---:|---:|
| Direct120 | 9 + 9 | 69 + 69 | 122.816 | 122.912 |
| iov120 | 9 + 9 | 69 + 69 | 0 | 122.912 |
| iov132 | 8 + 8 | 63 + 63 | 0 | 135.200 |
| first128, controllo | 8 + 8 | 64 + 64 | 0 | 131.248 |

Le chiamate sono riscontrate su binario ARM con il kernel del PC. Il primo CBC dei tre profili usa un solo `sendmsg` di quattro vettori quando la parte prestata copre blocchi interi. Per first128 il primo lotto vale 131.216 B in CBC e 131.168 B in ECB, i successivi 131.072 B. Una coda che richiede padding resta nel workspace. La raccolta misura i byte copiati dall'adattatore Samba. Restano la copia AF_ALG all'ingresso, le operazioni in sede, la cancellazione e i trasferimenti specifici del provider.

## Come riprodurre

Usare la radice QK-01, le variabili `CC`, `HEADERS` e `QEMU` del banco SMB, una copia locale verificata dell'immagine P4 a9cf1df4 e un percorso di uscita nuovo senza spazi. Occorrono `debugfs`, binutils, QEMU user per ARM926 e i driver AES-NI AF_ALG del PC. Il test estrae le librerie dalla copia, senza montaggi o connessioni di rete. L'estrazione non richiede la proprietà root dei file. Le impronte verificano il contenuto.

```bash
bash eth06/f6_smb/run.sh "$P4" "$OUT"
(cd "$OUT" && sha256sum --quiet -c SHA256SUMS)
python3 -B -m eth06.f6_smb.check "$OUT" | cmp - "$OUT/results.json"
python3 -B -m unittest eth06.f6_smb.test_limit
```

- `target/` contiene i moduli ARM con provider Marvell. Direct120 viene confrontato byte per byte con la libreria P4. `isolated/` cambia i soli percorsi del modulo e del CSV, conservando la lunghezza esatta. Demone e riferimento così ricostruiti hanno le impronte del turno 81d. Il caricatore sceglie la libreria isolata e una sola GnuTLS privata. Ogni avvio locale usa soltanto `--version`. Il rientro ricontrolla Direct120, esercita la libreria ripristinata con traccia spenta e rimuove la copia di lavoro.
- `twin/` è **solo per QEMU user**. Collega lo stesso sorgente con `host_only.c` per sostituire i due nomi al bind, forzare e rileggere 180.224 B su ciascun buffer dei figli e iniettare guasti. Il ponte originale scrive la stringa `marvell` a trasformazione riuscita. In queste tracce il provider è **AES-NI del PC**. Il riduttore controlla anche le lunghezze e i vettori osservati. Non usare il gemello nel listener.
- Per profilo, 27 andate e ritorni positivi sul gemello, di cui 14 attraversano il percorso accelerato. La fixture usa l'API privata Samba, confronta testo cifrato e tag con il riferimento GnuTLS lineare e decifra il messaggio. Tre errori di allocazione nel percorso piccolo sono rifiutati. Diciotto rifiuti prima dell'invio conservano il ripiego su GnuTLS, nove con la libreria isolata senza CESA e nove al primo accept del gemello. Sono prove su PDU sintetiche, separate dai GET.
- Quattro guasti per profilo richiedono scarto senza nuovo invio, errore Samba, azzeramento dei vettori e nessun tag. Coprono EINTR in invio, invio realmente corto di 8.192 B con quota ridotta, errore al secondo accept e EINTR in ricezione dopo un lotto ECB già applicato. Le verifiche storiche di revoca concorrente restano quelle della fixture 87.

## Raccordo con la prova fisica

Il [delta di configurazione del turno 84](../../../../../wiki/docs/testing/evidence/eth06/turn84-v1/read-1024.patch) riproduce le impronte 8 MiB e 1 MiB del guest 86. Quel guest provava il demone ordinario. La configurazione D va invece costruita dal responsabile del banco. Dopo il controllo del profilo isolato e prima di registrare le impronte di staging, `limit.read_limit(control, pin, size)` restituisce i byte invariati per 8 MiB o aggiunge la singola direttiva per 1 MiB. Il chiamante attesta host, restrizioni, identità, nome, permessi, credenziali effimere, cifratura e hash a ogni passaggio. Per il ritorno ripartire sempre dai byte originali.

A parità di READ e con una richiesta in volo, separare il limite del server dal buffer client. Con un GET di 49 MiB attendersi 7 READ a 8 MiB con coda da 1 MiB, oppure 49 READ a 1 MiB. Controllare nuova sessione, firma, cifratura, provider, crediti osservabili, impronta, ritardi di consegna e CPU. Separare le verifiche di percorso con traccia dal costo a traccia spenta. Non dedurre il provider dalla sola integrità. Verificare anche la consegna sotto concorrenza. La copia Linux da 4.097 MiB resta subordinata a SD1 coerente attraverso i rinnovi. Conservare separatamente il sintomo Windows. Nessuna autorizzazione al banco e nessun cambiamento alla candidata.

## Riduzione del turno applicativo 92

Il banco di B usa il lettore [delivery92](delivery92.py) dopo la verifica indipendente di custodia, identità del client e impronta del file. Conservare CSV originali, tabella delle READ, ricevute e manifest nel laboratorio privato. Verificare i pin prima dell'uso. Non pubblicare identificatori di albero o socket.

La configurazione del server e il buffer esplicito del client cambiano insieme. L'ordine Direct120 è 8, 1, 1, 8 MiB. Il confronto misura le due configurazioni a QD1 osservata. Il controllo con buffer automatico resta separato. Il tempo fra due consegne comprende le attese del client, il servizio remoto e il trasferimento. La latenza del callback va dal termine di submit al termine di recv. La latenza nel campo sink_metrics misura invece la sola scrittura locale. Per 7 e 49 osservazioni il p99 empirico al rango superiore coincide col massimo. Il minimo su cinque secondi manca se la finestra utile è troppo corta.

[session92](session92.py) riusa le misure di CPU del worker e del sistema. Le due coppie di bordi hanno ampiezze diverse. La CPU del sistema copre anche il lavoro fuori dal GET. Le due differenze appaiate sono sempre 1 meno 8 MiB, con segno interpretato per metrica. Il controllo di continuità del socket, la prova del percorso CESA, le guardie e il rilascio restano di competenza del banco. Nessuna promozione automatica.

Dalla radice QK-01, con le cartelle private delle sessioni storiche 81d e 86. Il replay usa le impronte delle due sessioni fisiche storiche e del lotto guest, senza aprire connessioni.

```bash
python3 -B -m eth06.f6_smb.replay92 "$ARCHIVE_81D" "$ARCHIVE_86_SMB"
python3 -B -m unittest eth06.f6_smb.test_delivery92 eth06.f6_smb.test_limit
```

[physical92](physical92.py) riproduce il confronto Direct120 dal registro di B. Per ogni tentativo conserva l'identificativo effettivo, l'impronta del manifesto e la posizione prevista. Una finestra interrotta rimane nel registro con la fase e il numero di record disponibili, anche se il file è integro. La posizione avanza soltanto dopo un esito ammesso sullo stesso avvio. Il confronto appaiato rimane assente nelle serie incomplete.

```bash
python3 -B -m eth06.f6_smb.physical92 "$ARCHIVIO_B" "$REGISTRO_JSON"
python3 -B -m unittest eth06.f6_smb.test_physical92
```

Per interpretare la diversa frequenza delle consegne, il replay ricava anche i tempi per raggiungere gli stessi confini di 8 MiB dalle consegne originali, senza interpolazione. Il primo intervallo comprende l'avvio del GET. La coda da 1 MiB resta separata. Questo confronto descrittivo aiuta a distinguere la continuità percepita dalla capacità di servire lo stesso volume. Le due differenze appaiate restano quelle previste.
