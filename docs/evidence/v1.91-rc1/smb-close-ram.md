# B2 · Riuso del temporaneo TX a 120 KiB

**P1 resta un prototipo offline.** Su una READ piena idonea elimina due richieste all'allocatore GnuTLS. Restano 245.920 B di copie del messaggio e si aggiungono 122.976 B di pulizia. Manca una misura del costo netto sul Kirkwood. Il vincolo emerso al fork in emulazione richiede un controllo nativo separato. Nessun cambio alla r4, al servizio ordinario, al provider, ai limiti negoziati o alla sicurezza.

[Previsione prima del replay](../../../tools/smb-datapath/p1/PREDICTION.md) · [Codice reversibile](../../../tools/smb-datapath/p1/reuse.c) · [Evidenza storica](smb-8m-memory.md). Base `f5d0fb125865539cc2de4867d8305f29dbcf39e2`. La prova usa le librerie già verificate e una propria interposizione privata. Nessuna modifica alle sorgenti crittografiche, al generatore CESA, a stream32 o ai lotti precedenti.

## Dove si può riusare memoria

Il [server Samba 4.22.11](https://github.com/samba-team/samba/blob/samba-4.22.11/source3/smbd/smb2_server.c#L3675-L3822) conserva `req->first_enc_key` con `smb2_signing_key_copy`. La [copia](https://github.com/samba-team/samba/blob/samba-4.22.11/libcli/smb/smb2_signing.c#L88-L136) crea un oggetto azzerato, copia identificatori e blob, poi il [TX](https://github.com/samba-team/samba/blob/samba-4.22.11/libcli/smb/smb2_signing.c#L656-L788) inizializza l'handle quando serve. Il distruttore della copia lo deinizializza. L'handle può quindi cambiare a ogni risposta nella stessa sessione. Aggiungere lo spazio al singolo handle non garantirebbe alcun riuso fra queste READ.

Per D byte di dati, M = D + 64 + 16. In [crypto-api.c di GnuTLS 3.8.13](https://github.com/gnutls/gnutls/blob/3.8.13/lib/crypto-api.c#L1603-L1716), SHA-256 locale `3e733b8bc5cc3609f945da05695e9ab53bab077de7a4d51412e5549756b78c2c`, il ramo CCM di `aead_cipher_encryptv2_fallback` crea due store. [append_from_iov e iov_store_grow](https://github.com/gnutls/gnutls/blob/3.8.13/lib/crypto-api.c#L1343-L1424) chiedono rispettivamente 32 B per AAD, M B per la raccolta e una crescita a M + 16 B per il tag. Il provider usa quest'ultimo buffer sul posto. Solo al successo il ramo ridistribuisce M byte e restituisce il tag separato. Libera i due store anche in errore. Il lock interno dell'adattatore AF_ALG comincia dopo la raccolta.

P1 intercetta soltanto l'ambito sincrono di `smb2_signing_encrypt_pdu` sulla ABI privata controllata e la chiamata a `gnutls_aead_cipher_encryptv2`. Delega alla stessa API pubblica contigua `gnutls_aead_cipher_encrypt` con lo stesso handle, nonce di 11 B, AAD di 32 B, tag di 16 B e lunghezza totale. Mantiene uno store AAD autonomo, la raccolta e la ridistribuzione. Replica il ramo vettoriale del TX ammesso fuori dalla libreria. L'ingresso nella funzione contigua rimane lo stesso, il chiamante cambia. L'interposizione ha un costo proprio.

## Proprietà e uscita

- Sono ammesse risposte READ riuscite AES-128-CCM fuori FIPS, una per transform di 52 B, 1 ≤ D ≤ 122.880 B, header di 64 e 16 B, vettori scrivibili di proprietà Samba, disgiunti anche dal tag e dal campo della sua lunghezza. Controllo dell'handle, del transform, delle lunghezze e degli alias prima di copiare. Padding, compound, controlli, altri algoritmi, dimensioni eccedenti e forme escluse passano all'originale senza troncamento.
- Un solo mapping privato anonimo per processo inizializzato al bisogno, allineato alla pagina. La capacità logica è 122.880 + 80 + 16 = 122.976 B. Al provider si passa il solo M + 16 effettivo. Il puntatore allo scope Samba è locale al thread e viene ripristinato al ritorno. Il worker conserva soltanto spazio anonimo pulito. Nessuna chiave, sessione, identità del client o riferimento a una richiesta nella cache. Il proprietario è la chiamata che ha ottenuto il mutex privato prima della raccolta. Un'altra chiamata, anche annidata, usa stock se il mutex è occupato. Il chiamante continua a garantire la validità esclusiva della propria risposta e del proprio handle.
- Mapping indisponibile, rifiuto di `MADV_DONTFORK` o `MADV_DONTDUMP`, mancata allocazione dello store AAD o indisponibilità del prestito comportano delega prima dell'uso. Anche stock può fallire. La riuscita di mmap non garantisce memoria fisica al primo tocco. Non si può recuperare da OOM killer. Nessun incremento di quota o privilegio. La consegna ai vettori Samba avviene solo dopo esito positivo e lunghezza esatta. Errore o risultato incompleto comportano scarto, pulizia e unmap senza nuovo tentativo. L'eventuale fallback del provider r4 ha semantica propria e resta invariato.
- Si sospende la cancellazione pthread prima del prestito e la si ripristina dopo pulizia e rilascio. Il provider sincrono deve terminare. Il percorso supporta la cancellazione differita, senza promesse su longjmp, segnali fatali o uscita anticipata dal provider. Una disconnessione richiede al server di scartare la risposta pendente. Il test locale non verifica la coda TCP.
- `explicit_bzero` copre i primi M + 16 B ad ogni operazione, anche su errore parziale. Il mapping è inizialmente a zero. Il suffisso inutilizzato resta a zero anche dopo una risposta più corta. L'AAD viene liberato come nell'originale. Dopo fine sessione un worker persistente può trattenere una sola area vuota fino a errore o uscita. Alla distruzione si esegue munmap se libera. Il kernel recupera le risorse del processo anche su uscita non ordinaria. Un problema interno di rilascio che viola le invarianti termina il solo processo privato.
- Fork ammesso a worker quiescente. Un figlio del listener ancora senza cache può crearne una locale. Nel figlio di un worker con cache già creata un callback `pthread_atfork` invalida l'identità della cache senza lock, syscall o allocazioni. Il controllo sotto mutex forza stock prima di qualsiasi accesso o unmap dell'indirizzo ereditato. Il mapping Linux richiede comunque DONTFORK. Nessun riuso in un figlio di worker caldo. Altri metodi di clonazione e scaricamento dinamico durante TX sono fuori dal contratto.

## Contabilità

[Modello e lettore](../../../tools/smb-datapath/p1/account.py). Casi ideali senza errori o contesa. Il massimo viene negoziato a 120 KiB, ogni GET è completo e la coda può arrivare fuori ordine. Si ipotizza un worker nuovo che resta lo stesso per riga.

| Lavoro | Chiamate | Copie M andata + ritorno, B | Richieste realloc stock → P1 | Pulizia aggiunta, B |
|---|---:|---:|---:|---:|
| READ piena | 1 | 245.920 | 3 → 1 | 122.976 |
| 29 READ piene | 29 | 7.131.680 | 87 → 29 | 3.566.304 |
| 16 MiB | 137 | 33.576.352 | 411 → 137 | 16.790.368 |
| 3 × 16 MiB | 411 | 100.729.056 | 1.233 → 411 | 50.371.104 |

P1 aggiunge una mmap e due madvise al primo uso riuscito, poi 410 riusi nell'ultima riga. Un worker nuovo ad ogni GET implica tre inizializzazioni e 408 riusi. Restano sei memcpy dei vettori per chiamata, la copia AAD e i due trasferimenti del tag. **Zero byte di copie esplicite risparmiati.** Eventuali spostamenti interni all'allocatore sono ignoti. La pulizia indicata si aggiunge a quella già propria di ciascun provider.

A pieno carico lo spazio logico dei due store è 123.008 B per chiamata sia stock sia P1. P1 trattiene fino a 31 pagine da 4.096 B, cioè 126.976 B o 124 KiB per worker, compreso arrotondamento. Due worker caldi possono trattenere 248 KiB, otto 992 KiB, anche inattivi. Si aggiungono 32 B logici transitori per AAD quando in uso. Ogni contemporanea chiamata stock può aggiungere un temporaneo proprio. I 393.296 B dei tre array r4 per processo, la risposta Samba, le code, lo stack, il DSO, i metadati e gli eventuali trasferimenti kernel restano distinti. RSS, PSS e residenza effettiva non derivano da queste capacità. L'uguaglianza di indirizzi non prova identità fisica.

## Riproduzione e limite osservato

Usare la directory già verificata di [tx-buffers](tools/smb-datapath/tx-buffers/README.md), il compilatore ARM e gli include comuni GnuTLS/Nettle di quella procedura. La [verifica](../../../tools/smb-datapath/p1/verify.sh) controlla gli hash prima della build ed esegue soltanto test locali. Impostare percorsi assoluti. I binari generati rimangono nel laboratorio.

```sh
export REPLAY="$out/tx-replay" CC="$toolchain/bin/arm-linux-gcc"
export QEMU="$qemu/bin/qemu-arm" HEADERS="$headers/usr/include"
export O="$out/p1-fresh"
D=tools/smb-datapath/p1
bash "$D/verify.sh"
python3 -B "$D/account.py"
```

[Prova di ciclo vita](../../../tools/smb-datapath/p1/check-host.c) con ASan e UBSan host, librerie esterne non strumentate. Errori simulati prima dell'uso su mapping e AAD, errore e lunghezza errata dopo scrittura del temporaneo, controllo di risposta e tag ancora intatti, verifica dell'intera area ripulita anche dopo un READ corto, altro thread sotto contesa con chiave diversa e cancellazione differita, fork a riposo e distruzione. L'iniezione appartiene all'eseguibile sintetico. La libreria del listener ne è priva.

[Replay ARM926](../../../tools/smb-datapath/p1/check-arm.c) su Samba e GnuTLS r4, solo software, una chiave diversa per risposta. Ciascun profilo stock e reuse con e senza log ha completato 16 risposte. Otto ammesse con D fra 1 e 122.880 B, comprese 15, 16, 17, 65.536, 122.879 e due piene. Otto escluse con D pari a 122.881, M pari a 131.071, 131.072 e 131.073, un controllo, padding, indicatore di compound e dati suddivisi. Le ultime forme verificano il filtro all'interfaccia, senza scambio completo sul filo. Confronto integrale di testo cifrato e tag con la chiamata contigua GnuTLS, rifiuto della modifica al tag, apertura corretta e protezione degli estremi. L'osservatore dell'eseguibile misura richieste 32, M, M+16 B in stock e nel fuori filtro. Nel riuso ammesso rimane solo quella da 32 B. Il riferimento usa la stessa libreria. Le prove precedenti su [vettori standard](smb-8m-qualification.md) restano distinte dal differenziale P1.

**Vincolo emerso al fork.** Nel primo stress ARM il test stretto si è fermato. QEMU user ha restituito successo per madvise DONTFORK, poi mincore nel figlio ha visto la prima pagina ancora mappata. Su host Linux si è ottenuto ENOMEM come atteso. Di conseguenza il figlio di un worker caldo ora deve passare a stock anche in presenza di una vecchia mappatura. Il test di emulazione distingue questa condizione e la segnala. Il test nativo resta stretto. Per riprodurre lo stop in emulazione usare `"$QEMU" -cpu arm926 -L "$REPLAY/root" "$O/native.arm"`. Uscita 7 indica che almeno una verifica di assenza nel figlio è fallita. Nessun risultato temporale di QEMU entra nel confronto.

## Decisione e confronto fisico ancora necessario

[Guida dell'adattatore isolato, helper e controlli](../../../tools/smb-datapath/p1/RUN.md). Prima di ammettere P1 servono verifica nativa delle 31 pagine assenti nel figlio e profili integri con copertura completa dei GET diagnostici. L'assenza di prove fisiche P1 lascia ignoti risparmi di fault, CPU, RSS, PSS e progresso. Nessuna deduzione dai 205 contro 1.629 fault storici nella copia continua o dai 785 per braccio a passo di due secondi.

Con massimo fisso 120 KiB confrontare stock e riuso a provider invariato, prima software poi automatico, invertendo gli ordini nella replica. Ogni sessione deve usare stessi dati, protezioni e cadenza. Separare GET continuo, 29 GET da una READ ogni circa due secondi e tre GET da 16 MiB a +2, +22 e +42 s con NFS a 8 MiB/s. Distinguere prima risposta, regime, riaperture, idle e worker nuovi. Rilevare ritardi di invio effettivi. Le tracce P1 distinguono i cinque tratti del riuso. Le tracce stock non misurano i siti interni, che richiedono una prova dedicata. Verificare gli stessi profili prima e dopo le coppie a sonde spente.

Valutare su byte verificati CPU user/sys, fault per MiB, avanzamento, code dei servizi e memoria dopo inattività. Pubblicare simultaneamente gruppo e figli con copertura e granularità. Non sommare tempi del thread, del worker e del sistema. Con più client e una disconnessione pendente verificare integrità, pulizia e progresso degli altri. Se cala solo il numero dei fault e cresce la RAM trattenuta, scartare. Nessuna proposta di promozione senza vantaggio netto replicato sopra deriva e sicurezza concorrente verificata.

## Review incrociata

B3 ha ricontrollato il conteggio dei tre GET e il lettore diagnostico rispetto alle prime tracce offline. Le somme per tratto si riconciliano con gli estremi. La review ha motivato l'eliminazione di acquisizioni di lock nei callback di fork. B2 ha verificato la contabilità del dossier B1 `03d7e52` contro il sorgente C2. I due invii da 123.024 e 122.976 B sono seriali. Per invio integro contiguo e budget sufficiente si distinguono 31 pagine TX aggiuntive, 31–32 RX utente secondo allineamento e almeno 65 porzioni dati con 1.920 B utili. I pin non sono una seconda copia privata e le porzioni non danno il numero dei descrittori. L'ipotesi a 8 MiB per AEAD richiederebbe 2.049 pagine TX e coprirebbe 2.049–2.050 pagine RX contigue del chiamante. Nessuna misura kernel o prestazionale è implicata.
