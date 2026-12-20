# B2 · Riuso del temporaneo TX a 120 KiB

**P1 resta un prototipo di laboratorio.** Su una READ piena idonea elimina due richieste all'allocatore GnuTLS. Restano 245.920 B di copie del messaggio e si aggiungono 122.976 B di pulizia. A 48 MiB con NFS su r4 la coppia AF_ALG valida ha 6.263 fault minori in meno, CPU del worker uguale, RSS finale più alto di 896 KiB e 6 MiB in meno serviti via NFS. In software una sola coppia utilizzabile suggerisce un beneficio. Manca una replica che distingua l'effetto dal rumore e dall'ordine. Nessun cambio alla r4 installata, al servizio ordinario, al provider, ai limiti globali o alla sicurezza.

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

## Verifica su r4 e primo GET in un worker nuovo

[Guida dell'adattatore isolato, helper e controlli](../../../tools/smb-datapath/p1/RUN.md). Nei quattro ambienti diagnostici iniziali l'helper autonomo ha confermato pagine da 4.096 B, assenza di tutte le 31 pagine nel figlio e 122.976 B azzerati nel padre. Il controllo riguarda un fork a riposo. Non riproduce un distacco TCP o un fork durante la chiamata. Il supervisore ha verificato l'eseguibile, le librerie, l'ambiente e l'identità di master e worker del solo servizio privato. Ogni sessione negozia SMB 3.1.1 con massimo READ 120 KiB, firma obbligatoria e AES-128-CCM.

Quattro GET integri da 16 MiB, senza NFS, ciascuno in un ambiente e worker nuovi. Nei lotti `closure-p1-proof-1`…`4` la traccia del temporaneo copre per ciascun GET 136 messaggi da 122.960 B e uno da 65.616 B. I due profili software sono identificati da binari e selettore. Per ciascun profilo AF_ALG la traccia del provider e le lunghezze sul filo confermano 137 TX CESA, zero fallback. I due casi stock riportano 137 chiamate stock ciascuno. I due riusi riportano ciascuno una nuova mappatura e 136 prestiti successivi. La contabilità applicabile per GET è quella della riga 16 MiB. Si evitano 274 richieste di riallocazione.

| Ordine e profilo | CPU thread ms | Fault minori prima risposta | Successive 136 | Fault/MiB |
|---|---:|---:|---:|---:|
| 1 · software stock | 2.062,12 | 30 | 92 | 7,63 |
| 2 · software P1 | 2.087,30 | 31 | 0 | 1,94 |
| 3 · AF_ALG P1 | 684,80 | 91 | 0 | 5,69 |
| 4 · AF_ALG stock | 658,77 | 90 | 1.599 | 105,56 |

| CPU thread P1 in ms | Preparazione | Raccolta | Chiamata contigua | Ridistribuzione | Pulizia e rilascio |
|---|---:|---:|---:|---:|---:|
| Software | 2,50 | 34,86 | 1.992,48 | 39,56 | 17,89 |
| AF_ALG | 4,13 | 36,58 | 583,08 | 43,68 | 17,33 |

In entrambi i casi P1 i 31 fault di raccolta si concentrano sulla prima risposta. AF_ALG aggiunge 60 fault nella prima chiamata contigua. Gli altri tratti P1 non registrano fault. Lo stock fornisce i soli estremi. I delta del thread coprono il solo intervallo interno alla funzione, con quattro punti interni aggiuntivi nel riuso. La pulizia è compresa nel costo finale e non viene sottratta. I tempi delle due diagnosi con riuso superano i rispettivi controlli di 25,17 e 26,02 ms. Il client aveva affinità limitata a una parte del PC condiviso. Sono dati diagnostici, inadatti a stimare un vantaggio temporale. Non si trasferiscono al worker o all'intero sistema.

## Confronto a sonde interne spente e decisione

Ogni finestra completa di 60 s del confronto `fixed` comprende tre GET SMB integri da 16 MiB a +2, +22 e +42 s sullo stesso worker con NFS offerto a 8 MiB/s. Il worker è nuovo a ogni finestra. Massimo READ 120 KiB, stesso DSO privato e stessi dati. Sonde del temporaneo e del provider spente. Restano tracciamento del client, contatori agli estremi e guardiani. Si confrontano i **profili richiesti**. Il provider e il prestito effettivi per singola risposta restano ignoti. Non attribuire la rotta alle IRQ. Il volume SMB è imposto, quindi dividere 48 MiB per 60 s non misura la velocità disponibile.

| Lotto e ordine | Profilo | Worker user + sys, s | ms CPU/MiB | Minflt | Minflt/MiB | RSS inizio → fine, KiB | Anon inizio → fine, KiB | HWM KiB |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 1.1 | Software stock | 6,51 + 0,46 | 145,21 | 2.288 | 47,67 | 12.920 → 15.344 | 1.656 → 3.928 | 18.036 |
| 1.2 | Software P1 | 6,52 + 0,58 | 147,92 | 2.999 | 62,48 | 12.504 → 18.088 | 1.660 → 7.156 | 19.344 |
| 2.1 | Software P1 | 6,44 + 0,61 | 146,88 | 2.049 | 42,69 | 12.724 → 15.184 | 1.656 → 4.056 | 16.924 |
| 2.2 | Software stock | 6,55 + 0,56 | 148,13 | 3.860 | 80,42 | 12.728 → 24.664 | 1.656 → 13.508 | 25.748 |
| 2.3 | AF_ALG stock | 1,41 + 1,60 | 62,71 | 11.581 | 241,27 | 12.648 → 13.100 | 1.680 → 2.016 | 13.716 |
| 2.4 | AF_ALG P1 | 1,24 + 1,77 | 62,71 | 5.318 | 110,79 | 12.652 → 13.996 | 1.680 → 2.880 | 13.996 |

| Lotto e ordine | Prima READ ms | Primo GET s | Mediana dei due GET successivi s | Somma GET s | Pausa max s | Inattività finale SMB s | NFS MiB | Dashboard p95 s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1.1 | 22,35 | 5,360 | 6,489 | 18,338 | 1,292 | 9,760 | 475 | 1,753 |
| 1.2 | 57,48 | 8,699 | 6,550 | 21,800 | 1,093 | 12,088 | 470 | 1,518 |
| 2.1 | 51,53 | 6,792 | 5,007 | 16,807 | 0,364 | 12,767 | 475 | 1,307 |
| 2.2 | 76,57 | 4,995 | 7,608 | 20,211 | 4,302 | 12,098 | 472 | 1,848 |
| 2.3 | 49,89 | 2,699 | 2,447 | 7,594 | 0,060 | 15,455 | 477 | 1,087 |
| 2.4 | 30,21 | 3,598 | 2,922 | 9,441 | 0,073 | 15,687 | 471 | 1,465 |

La CPU del worker ha granularità di 10 ms fra estremi che includono l'attesa, escludono login, uscita, master e figli già attesi. RSS e VmHWM sono valori del processo agli estremi. La durata GET va dal comando al termine del trasferimento, prima del controllo del digest. La prima READ è relativa al comando. La pausa massima considera l'avanzamento contiguo entro ciascun GET, incluso il primo progresso ed esclusi gli intervalli pianificati. L'inattività SMB va da fine trasferimento finale a fine finestra, con carico NFS ancora presente. Dati SMB preparati con lettura preliminare senza misura di residenza, cache fredda richiesta per NFS.

**Primo blocco escluso dalla stima dell'effetto netto e della deriva.** I dati restano integri e descrittivi. Nel software la seconda finestra registra 130 ms in più di CPU del worker, 711 fault minori in più e 2.744 KiB in più di RSS finale. La distanza in RSS supera di molto i 124 KiB del mapping e non è spiegata dalla sola area P1. I tre GET richiedono in totale 3,461 s in più e NFS serve 5 MiB in meno, benché pausa e p95 siano minori. Dashboard 20 campioni utili per finestra senza errori. Ritardo massimo di invio entro 0,114 ms. Contatori TCP continui con zero ritrasmissioni SMB e 47 → 81 segmenti ritrasmessi NFS. Il tempo occupato del sistema è 54,85 su 67,255 s e 55,19 su 68,375 s. I suoi estremi sono più larghi di quelli applicativi. Pagine esaminate in recupero diretto 1.848 → 3.752, zero scambi in swap, fault maggiori od OOM registrati. Un thread agli estremi, contatori dei figli attesi invariati. Nessun dato PSS o PSI disponibile.

La [ricevuta di esclusione](../../../tools/smb-datapath/p1/fixed-1-context.json) conserva i riferimenti senza duplicare le finestre. Il log dpkg del PC registra la sostituzione di tre librerie client da revisione .4 a .8 alle 05:24:58–59 UTC. Con lo scarto fra orologio monotono e civile misurato successivamente dall'operatore, il primo campione IRQ della finestra 1.3 a 58.070,615950225 s corrisponde a circa 05:26:14,633 UTC. Applicando le differenze monotone, 1.2 copre circa 05:24:48,437–05:25:48,437 e il primo GET 05:24:50,437–05:24:59,136. La sostituzione coincide quindi con la finestra P1 e probabilmente con il primo GET. La conversione è retrospettiva, con deriva sconosciuta e log a risoluzione di un secondo. Non misura il disturbo né collega clock del NAS e del PC.

Nella diagnosi successiva lo stesso eseguibile falliva già alla richiesta di versione per incompatibilità ABI. Ripristinate nel solo ambiente privato le librerie .4 da archivio firmato, il controllo di accesso ha avuto esito positivo. La sequenza è compatibile con il successivo arresto di 1.3. Il codice di uscita osservato nella diagnosi non identifica quello del tentativo originario.

La finestra 1.3, AF_ALG P1, è interrotta al primo controllo dell'albero dopo la sonda di negoziazione a 122.880 B. Nessuna sessione confermata, traccia READ o misura di GET. La finestra 1.4, AF_ALG stock, non è iniziata. Il controllo accorpa annullamento e indisponibilità del processo client. Non si conserva il codice di uscita in quel punto. I due guardiani riportano codice 0, nessuna variazione delle IRQ non gestite e salute regolare all'ultimo campione. Anche i tre supervisori sono usciti con codice 0. La pulizia ha confermato rilascio, rimozione dell'area privata e servizio ordinario invariato. Causa irrisolta. Il caso rimane nel denominatore dei tentativi, con byte sconosciuti. Non è un errore osservato del prestito e non permette un confronto AF_ALG.

Per ripetere il controllo sull'archivio privato di `closure-p1-fixed-1`, la ricevuta di negoziazione ha impronta nel manifest. Il SHA-256 degli eventi del caso 1.3 è `58a52d56bf712c07301b645f272422f588a6df77318674263adbceb661c62fbd`, quello della sorveglianza IRQ è `8b6fa1805b4ca4b1382b1ded07e3a4aec198b4cdcc2d7e1725f00683e34b2145` e quello degli eventi dei supervisori è `bcc4d48cda68f4a04e5e665840334c9ef7b0ec67f196ec1ce7f0eff31992b9c2`. Per gli eventuali lotti successivi il solo cambiamento del supervisore di misura riguarda l'eccezione di controllo dell'albero. Prima di fermare il processo registra il codice di uscita se presente, il flag di annullamento e la presenza della traccia. Non ricostruisce a posteriori il caso 1.3.

**Secondo blocco.** Le quattro finestre nell'ordine inverso previsto per ciascun provider sono complete dopo il ripristino delle librerie private. Per ciascuna, tre GET, 411 READ e 48 MiB verificati, con ritardo massimo di invio inferiore a 0,118 ms e 20 campioni dashboard senza errore. A parità di provider resta una sola coppia utilizzabile. I numeri che seguono sono differenze P1 meno stock.

- Software, P1 per primo. La CPU del worker cala di 60 ms, con 110 ms in meno in spazio utente e 50 ms in più nel kernel. Si osservano 1.811 fault minori in meno, RSS finale inferiore di 9.480 KiB, picco inferiore di 8.824 KiB e NFS superiore di 3 MiB. La somma dei GET cala di 3,404 s, la pausa massima di 3,939 s. La pausa stock più lunga da sola supera la differenza di durata. L'ampia escursione di RSS supera la capacità trattenibile dal singolo mapping. Non si può separare l'effetto delle altre allocazioni e delle code.
- AF_ALG, stock per primo. La CPU del worker rimane a 3,01 s. I 170 ms risparmiati in spazio utente ricompaiono nel kernel. Si osservano 6.263 fault minori in meno, RSS finale superiore di 896 KiB, picco superiore di 280 KiB, NFS inferiore di 6 MiB. I GET richiedono 1,848 s in più e la pausa massima cresce di 13 ms. La riduzione dei fault, anche oltre il 50%, non basta a giustificare il riuso.

| Finestra | CPU occupata sistema / intervallo s | Pagine esaminate in recupero diretto | TCP SMB / NFS ritrasmissioni | Settori MD letti |
|---|---:|---:|---:|---:|
| 2.1 | 53,18 / 66,325 | 4.928 | 41 / 543 | 973.136 |
| 2.2 | 52,84 / 66,570 | 3.414 | 11 / 226 | 966.912 |
| 2.3 | 49,86 / 67,215 | 3.216 | 0 / 23 | 977.160 |
| 2.4 | 49,68 / 66,840 | 3.258 | 12 / 32 | 964.864 |

Tutti gli otto flussi TCP del secondo blocco sono continui. Le differenze di ritrasmissioni, di recupero pagine e di NFS servito sconsigliano di attribuire i tempi del client al solo P1. Nessun incremento di swap, fault maggiori o OOM osservato. Un thread per worker agli estremi e nessuna variazione dei contatori dei figli attesi. Mancano PSS e PSI. Nessun campionamento interno nelle attese. Il dato finale è relativo a un worker ancora attivo a distanza di 12–16 s dall'ultimo GET, senza misura del singolo mapping.

## Ventinove richieste distanziate

Il lotto `closure-p1-pace` controlla se la riduzione dei fault con lo stesso worker si conserva quando la cadenza non dipende dal completamento dell'ultima risposta. Quattro finestre integre a sonde interne spente, 29 aperture e GET da una READ ciascuno a +2, +4, …, +58 s, pari a 3.563.520 B per finestra. Stessa offerta NFS e stessi profili. Tra comandi consecutivi passano 1,999979–2,000023 s, tra prime submission READ 1,96298–2,04439 s. Il ritardo massimo di invio è inferiore a 0,135 ms. Dopo l'ultimo GET rimangono circa 1,97–1,98 s. Non esiste un intervallo interno fra due READ dello stesso GET.

| Ordine e profilo | Worker user + sys, ms | CPU ms/MiB | Minflt | Minflt/MiB | RSS inizio → fine, KiB | Anon inizio → fine, KiB | HWM KiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1 · software stock | 550 + 60 | 179,49 | 869 | 255,71 | 12.668 → 12.908 | 1.656 → 1.740 | 13.020 |
| 2 · software P1 | 540 + 60 | 176,55 | 84 | 24,72 | 12.940 → 13.188 | 1.660 → 1.856 | 13.188 |
| 3 · AF_ALG P1 | 140 + 220 | 105,93 | 141 | 41,49 | 12.704 → 13.212 | 1.684 → 2.120 | 13.212 |
| 4 · AF_ALG stock | 180 + 200 | 111,82 | 924 | 271,89 | 12.548 → 12.976 | 1.684 → 2.004 | 13.088 |

| Ordine | Prima READ ms | Primo GET ms | Mediana dei 28 successivi ms | Somma GET ms | Pausa max ms | NFS MiB | TCP SMB / NFS ritrasmissioni | Dashboard p95 ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 22,19 | 22,29 | 34,06 | 1.254,53 | 143,10 | 475 | 0 / 201 | 1.097 |
| 2 | 34,02 | 34,10 | 56,71 | 1.716,23 | 114,92 | 477 | 16 / 952 | 1.070 |
| 3 | 38,01 | 38,10 | 36,68 | 1.164,81 | 112,35 | 476 | 0 / 734 | 1.132 |
| 4 | 56,69 | 56,77 | 32,75 | 1.068,61 | 72,42 | 473 | 1 / 870 | 926 |

Le quattro finestre hanno 20 campioni dashboard ciascuna senza errori, otto flussi TCP continui in totale, nessun incremento di fault maggiori, swap od OOM. I tempi occupati del sistema sui rispettivi intervalli sono 46,21/66,380, 47,94/68,415, 48,28/66,805 e 47,59/67,865 s. Il numero di ritrasmissioni NFS varia molto anche a pari domanda.

P1 registra 785 fault minori in meno in software e 783 in meno con AF_ALG. Il segno concorda con la previsione sul ripopolamento. La vicinanza ai 785 fault di raccolta per braccio del controllo storico non prova che tutti i fault evitati siano di quel sito. Qui i contatori comprendono l'intero worker. Il calo di CPU è di uno e due tick, mentre la somma dei GET cresce di 462 e 96 ms. NFS serve 2 e 3 MiB in più. Il valore finale di RssAnon è maggiore di 116 KiB in entrambe le coppie. Rispetto alla propria base la crescita aggiuntiva è di 112 e 116 KiB. Non si può identificare l'area tramite RSS.

## Decisione

Sette ambienti isolati, sette verifiche native riuscite. Dei 16 casi previsti nei sette lotti eseguiti, 14 integri, uno interrotto e uno mai iniziato. Fra gli integri si distinguono quattro diagnosi, due finestre conservate solo come descrizione e otto finestre utili distribuite su due carichi differenti. Le diagnosi con worker nuovi provano il riuso e l'assenza di fault interni dopo la prima risposta in quei GET. Nelle finestre pulite il conteggio dei prestiti resta condizionato al modello. Manca una seconda serie diagnostica al termine.

**Scartare P1 per la candidata.** Con AF_ALG il minore numero di fault a parità di lavoro non produce un vantaggio netto. Per il software il dato favorevole a tre GET resta singolo, con una lunga pausa nel controllo e senza ordine inverso affidabile. Le 29 aperture danno un forte calo di fault ma memoria anonima finale più alta e tempi complessivi di trasferimento maggiori. Non emerge un risparmio netto replicato per uno dei due profili. Nessuna copia esplicita viene rimossa. Non installare il DSO, conservare il percorso stock per queste risposte.

## Riproduzione delle tabelle e perimetro

I manifest in `tools/smb-datapath/p1/sim06` identificano ogni estratto, con SHA-256 di build, script, fonti ed export, ordine e stato. Le fonti originali restano nell'archivio privato. Verificare ogni lotto con le istruzioni della [guida](../../../tools/smb-datapath/p1/RUN.md). CPU del thread da `p1.thread.total`, fault del regime per differenza rispetto a `p1.first.total`. Per le finestre complete dividere `worker_cpu_ns` per 10⁶ e per i MiB verificati, leggere `worker.minflt` e gli estremi in `worker.points`. Per ciascun elemento di `gets` usare `pull_end_ns − sent_ns`. Non sommare CPU del thread, del worker e del sistema. Non trasferire queste misure ai lotti precedenti o alla riserva K5.

Riferimento stabile consultato in `main` a `8791b53a3867d55b9c648b61bcb85d4208e19049`, sezioni collaudi e prestazioni. Le misure RC25 con carichi e protezioni diversi e la prova sperimentale di stream32 a 8 MiB non sostituiscono P1. Il prototipo usa il launcher privato su r4 e un singolo eseguibile ARM nel replay QEMU. Non modifica immagini, pacchetti, aggiornamento, recupero, Manager o dashboard. Per il ritorno chiudere il servizio privato e verificarne la rimozione. Il listener normale resta col profilo precedente. Una proposta richiederebbe vantaggio netto replicato sopra deriva, più worker nativi, disconnessione pendente, controllo di pulizia e progresso degli altri client. Nessuna modifica alla candidata.

## Review incrociata

B3 ha ricontrollato il conteggio dei tre GET e il lettore diagnostico rispetto alle prime tracce offline. Le somme per tratto si riconciliano con gli estremi. La review ha motivato l'eliminazione di acquisizioni di lock nei callback di fork. B2 ha verificato la contabilità del dossier B1 `03d7e52` contro il sorgente C2. I due invii da 123.024 e 122.976 B sono seriali. Per invio integro contiguo e budget sufficiente si distinguono 31 pagine TX aggiuntive, 31–32 RX utente secondo allineamento e almeno 65 porzioni dati con 1.920 B utili. I pin non sono una seconda copia privata e le porzioni non danno il numero dei descrittori. L'ipotesi a 8 MiB per AEAD richiederebbe 2.049 pagine TX e coprirebbe 2.049–2.050 pagine RX contigue del chiamante. Nessuna misura kernel o prestazionale è implicata.
