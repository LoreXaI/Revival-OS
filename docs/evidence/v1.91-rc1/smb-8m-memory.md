# B1 · Memoria e copie nel GET SMB cifrato

Base sperimentale `9131d2989d3b01e17fb86486ccf0ddc3f273c942`. I confronti a 120 KiB riguardano il solo listener privato. Il massimo ordinario resta 8 MiB. Le misure di CPU del worker comprendono tutti i suoi thread. Non vanno sommate ai tick del NAS o della singola chiamata.

**Il sito con più fault minori è la copia dei dati nel temporaneo GnuTLS.** Con un GET continuo da 16 MiB si osservano 205 fault in software e 1.629 con AF_ALG in questa copia. Con 29 GET da una risposta a intervalli di 2 s se ne osservano 785 per braccio. La residenza del temporaneo cambia fra le richieste anche quando ricorre lo stesso indirizzo virtuale. Manca un riuso qualificato per questo buffer, quindi P1 resta differito.

## Riferimento K5 ricalcolato

[Sei finestre originali](smb-server-data/k5-cesa/matched-01.tsv), tre GET da 16 MiB sullo stesso worker per finestra e NFS offerto a 8 MiB/s. Cache SMB preparata con una lettura, residenza non misurata. [Verifica della selezione](smb-k5-cesa-provider.md) e [prestazioni](smb-k5-cesa-performance.md).

| 48 MiB SMB | Fault minori | Per MiB | Per GET | Per 4.096 B utili | CPU worker mediana, ms/MiB |
|---|---:|---:|---:|---:|---:|
| Software | 2.223–3.461 | 46,31–72,10 | 741,00–1.153,67 | 0,181–0,282 | 146,88 |
| AF_ALG | 11.917–11.956 | 248,27–249,08 | 3.972,33–3.985,33 | 0,970–0,973 | 64,38 |

Zero fault maggiori in entrambe le serie. A parità di 48 MiB e tre GET si ottengono rapporti medi. Per separare il termine per GET da quello per MiB occorre variare i due fattori. Un contatore di fault può includere ritorni sulla stessa pagina, primo accesso, cambio di mapping o copy-on-write. Non identifica le pagine uniche, le copie o l'I/O fisico. Il denominatore storico di 12.288 unità da 4.096 B è aritmetico.

Nel [GET diagnostico K5](smb-server-data/k5-cesa/aead-diag-01.tsv), per una risposta piena da 122.960 B la CPU mediana del thread dentro GnuTLS era 15,09–15,13 ms software e 4,85–4,87 ms AF_ALG. Per il file intero si osservavano 136 risposte piene e un residuo da 65.616 B. Queste prove senza NFS sono distinte dalle finestre sopra. L'osservatore del provider AF_ALG scrive anche la traccia.

## Proprietà dal file alla rete

La mappa segue il READ riuscito singolo cifrato, senza padding né compound. `D` indica i byte restituiti, `M = D + 80` il messaggio, `R` la lunghezza M arrotondata a 16 B. Le dimensioni allineate non implicano un indirizzo allineato alla pagina. La prova [Samba ARM in QEMU](tools/smb-datapath/tx-buffers/README.md) verifica il ramo vettoriale. Il [controllo B2](smb-8m-provider.md) identifica la sorgente r4. Il backend effettivo richiede verifica in ogni prova.

| Sito e livello di evidenza | Proprietà e dimensioni | Primo uso, alias e fine vita |
|---|---|---|
| [AIO Samba 4.22.11](https://github.com/samba-team/samba/blob/samba-4.22.11/source3/smbd/smb2_aio.c#L351-L435) o [lettura sincrona](https://github.com/samba-team/samba/blob/samba-4.22.11/source3/smbd/smb2_read.c#L590-L691), sorgente | Cache file del kernel e buffer talloc privato della lettura, lungo quanto richiesto. Indirizzo dell'allocatore, nessun vincolo di pagina dimostrato | Il pread scrive nella memoria Samba. La risposta conserva D byte e ne trasferisce la proprietà con talloc_steal. Il percorso cifrato esclude sendfile. Ramo AIO effettivo e traffico di cache per richiesta ignoti |
| [Risposta Samba](https://github.com/samba-team/samba/blob/samba-4.22.11/source3/smbd/smb2_server.c#L3660-L3905) e [firma](https://github.com/samba-team/samba/blob/samba-4.22.11/libcli/smb/smb2_signing.c#L656-L788), sorgente e replay ARM | Richiesta proprietaria di header SMB2 64 B, corpo 16 B, vettore dati D e transform 52 B. Descrittori puntano a buffer scrivibili separati. Tag locale 16 B sullo stack | Samba prepara intestazioni e crediti. I 32 B associati riferiscono il transform a offset 20, inclusi gli 11 B del nonce. Il tag torna nel transform solo al successo. L'handle GnuTLS appartiene alla chiave e sopravvive alla chiamata |
| [GnuTLS 3.8.13](https://github.com/gnutls/gnutls/blob/3.8.13/lib/crypto-api.c#L1603-L1710), sorgente e contatori ARM a 8 MiB | Due temporanei privati ottenuti con gnutls_realloc. Prima 32 B di AAD e M B di messaggio, poi crescita di M a M + 16 B. Nessun requisito di pagina. Possibile spostamento | append_from_iov copia gli input. Il provider lavora in place nel temporaneo cresciuto. copy_to_iov ridistribuisce M byte, il tag va nello stack Samba. Su uscita anche per errore i due store sono liberati. Spostamenti interni ed eventuale riuso dell'allocatore ignoti |
| [Backend r4](../../../cesa/smb-ccm-transform-lab/prepare.py) e [corpo incorporato](../../../cesa/src/ccm-batch-fixture.c), sorgente rigenerata | Array statici per processo sotto lock. mac_input 131.136 B a byte, stream_words 131.088 B a uint32_t, private_plain 131.072 B a byte. Totale 393.296 B di capacità virtuale per processo | In TX riuscito mac_input riceve prefisso e M byte, stream_words viene scritto a parole. Aree distinte dal temporaneo GnuTLS. Ogni ritorno operativo pulisce le zone usate e il tag locale. Il lock delimita il riuso. private_plain serve alla ricezione. La disponibilità degli array non implica residenza |
| AF_ALG, sorgente e [test delle lunghezze](tools/smb-datapath/provider/README.md) | Coppia di socket legata al contesto. Un socket operativo per invio, chiuso dopo l'operazione. Iovec e controllo sullo stack. CBC R + 64 B, ECB R + 16 B | Su successo sendmsg poi recv sullo stesso buffer utente per ciascuna operazione. L'output è combinato nel temporaneo GnuTLS. Conservare separati byte API in entrambe le direzioni, scritture, XOR e pulizie. Byte delle copie interne, pin, DMA e riuso kernel ignoti |
| [Coda TCP Samba](https://github.com/samba-team/samba/blob/samba-4.22.11/source3/smbd/smb2_server.c#L4790-L4950), sorgente | La richiesta trattiene i vettori fino all'avanzamento completo. La coda può avere più risposte vive sullo stesso worker | Dopo cifratura riuscita il percorso sendmsg avanza le iovec sulle scritture parziali. Il contesto è liberato allo svuotamento o trattenuto nella coda ACK quando richiesta. Il kernel gestisce il socket e il successivo invio. Nessuna deduzione di zero-copy |

In RX il percorso di apertura usa memoria privata fino alla verifica, copia al successo e cancella il temporaneo. Con contesa il profilo guard-contention può usare un temporaneo dinamico RX. Questa attività riguarda anche i comandi in ingresso. Non si aggiunge al conteggio delle copie TX. Il sorgente generato è quello con `--hardware-only --guard-contention --optimized-ccm`, SHA-256 `94c712926e56fb6327ff4b25bae0eeb37a94cd67f7b8b8bdf0fcb15f0282252c`. L'API GnuTLS locale ispezionata ha SHA-256 `3e733b8bc5cc3609f945da05695e9ab53bab077de7a4d51412e5549756b78c2c`.

## Bilancio strutturale

[Calcolo ripetibile](../../../tools/smb-datapath/memory-8m/memory_model.py). Per singola risposta stock, la raccolta e ridistribuzione copiano 2M B in sei memcpy sui tre vettori. Si aggiungono 32 B associati e due trasferimenti del tag da 16 B ciascuno. Le tre richieste all'allocatore sommano 2M + 48 B con picco logico M + 48 B per chiamata. La crescita può riusare l'indirizzo o causare una copia interna aggiuntiva. Esclusi la risposta Samba, i metadati e i dettagli interni delle librerie.

| Domanda SMB a 120 KiB | Chiamate dati | Coda per GET, B inclusi header | Raccolta + ridistribuzione, B | Copia dati in CBC se tutto CESA, B | Richieste realloc |
|---|---:|---:|---:|---:|---:|
| 1 × 48 MiB | 410 | 73.808 | 100.728.896 | 50.364.448 | 1.230 |
| 3 × 16 MiB | 411 | 65.616 | 100.729.056 | 50.364.528 | 1.233 |
| 12 × 4 MiB | 420 | 16.464 | 100.730.496 | 50.365.248 | 1.260 |

I conteggi a 120 KiB derivano dalla geometria prevista e dai siti sorgente. Per tre GET da 16 MiB interamente CESA si aggiungono 50.364.528 B di XOR dati, 50.390.832 B CBC e 50.371.104 B ECB richiesti a **ciascuna** direzione API e 100.761.936 B di pulizia dei due array. Non includono scritture dei contatori, controllo e piccoli campi di servizio. Il picco logico GnuTLS per chiamata piena è 123.008 B. Con N processi e una chiamata piena contemporanea per processo, tali temporanei richiedono N × 123.008 B oltre a N × 393.296 B di capacità statica. I dati Samba ancora in coda dipendono dal numero di risposte vive. L'RSS del sistema non si ricava sommando questi valori.

A 8 MiB un READ pieno stock supera la soglia hardware. [Contatori ARM](tools/smb-datapath/tx-buffers/summary.csv) e [coppie staged/direct](tools/smb-datapath/tx-pairs/README.md) confermano 16.777.376 B di copie esplicite evitabili per risposta. Il livello vettoriale stock passa da 8.388.736 B a 232 B nel cursore software, delta 8.388.504 B. Il diverso controllo staged include già i 232 B. Il [pilota storico con MAC originale](smb-copy-qualification.md) osservava una riduzione del picco RSS di 7,48–8,23 MiB per stream32 in tre coppie. Il passaggio cambia anche l'ingresso nel provider. Questi risultati non quantificano alcun risparmio per CESA a 120 KiB.

## Protocollo B1 e attribuzione

Il [runner](../../../tools/smb-datapath/memory-8m/fault_runner.py) è un adattatore del banco privato matched K5. L'avvio fisico resta al coordinatore. La pianificazione, il modello dei byte, i [confronti ricostruiti dalle finestre pubbliche](../../../tools/smb-datapath/memory-8m/contrast.py) e i test sintetici usano solo la libreria standard.

```sh
cd tools/smb-datapath/memory-8m
python3 -B fault_runner.py --plan pilot
python3 -B fault_runner.py --plan shape
python3 -B memory_model.py
python3 -B contrast.py b1-pilot-01
python3 -B contrast.py b1-probe-01
python3 -B contrast.py b1-geometry-01
python3 -B site_summary.py pace-2s-sites-1pair-01
python3 -B site_summary.py b1-sites-02
python3 -B -m unittest discover
```

- A 120 KiB si alternano software e AF_ALG. Il pilota prevede prima tre GET da 16 MiB a +2, +22 e +42 s e poi due sessioni inattive in ordine inverso. La durata è 60 s anche per il controllo senza GET, con NFS offerto a 8 MiB/s. La matrice shape alterna 1 × 48 MiB, 12 × 4 MiB a passo 5 s e 3 × 16 MiB. Fixed varia il totale su tre GET. Fresh ripete un GET da 16 MiB con nuovo worker per finestra. Nei piani ogni braccio riparte su un listener privato nuovo e usa un solo worker persistente fra i GET. Solo le prove completate e verificate entrano nei confronti.
- La verifica del PID e dello starttime avviene a ogni lettura del worker isolato. Minflt, majflt, utime e stime provengono dal processo con tutti i thread. I campi dei figli restano separati. RSS e VmHWM sono in KiB. VmHWM è cumulativo dalla creazione del processo, incluso l'accesso iniziale. MemAvailable, swap, reclaim, refault e pressione appartengono al sistema. I dati opzionali mancanti sono nulli. Il confronto di oom_kill dove disponibile affianca il guardiano obbligatorio. La dimensione di pagina deriva dalla sonda di residenza eseguita sul NAS per la fixture NFS prima e dopo il blocco.
- I segmenti vanno dalla lettura precedente al campione dopo il completamento del GET successivo. Comprendono attese deliberate, metadati e attività dello stesso worker. I tempi di risposta e progresso contiguo sono invece interni al GET. La lettura termina prima del controllo del digest locale. Dopo l'ultimo GET si osserva anche la coda della finestra. Il controllo finale dell'albero e quit hanno un intervallo client separato. Non è disponibile un ultimo delta del worker dopo la scomparsa dell'albero.
- La [sonda di fault](../../../tools/smb-datapath/memory-8m/aead-faults.c) avvolge la chiamata TX vettoriale originale e la chiamata contigua al suo interno, senza modificare gli argomenti o l'esito. Il [riduttore](../../../tools/smb-datapath/memory-8m/fault_probe.py) rifiuta delta negativi, chiamate dati mancanti o sovrapposte, coda diversa e divergenze dai controlli del relay. Conserva separati gli eventi del thread durante le chiamate, quelli del processo durante gli intervalli esterni delle stesse chiamate e quelli fra chiamate. Il denominatore di processo parte appena prima della prima risposta dati e finisce subito dopo l'ultima. Esclude preparazione antecedente, login e chiusura. Non si può sottrarre questo conteggio dai GET con NFS e durata diversa.
- Due letture getrusage sul thread racchiudono la misura con gli orologi monotono e CPU. Altre due letture dello stesso thread delimitano la chiamata contigua. Le letture di processo esterne includono i thread concorrenti. Il logging della sonda è successivo all'intervallo. Il log del provider, quando attivo, è interno. L'opzione paired abbina la sonda attiva a un controllo spento per provider in due ordini. Eventi di altre attività sullo stesso thread e costo degli orologi rimangono nel tratto osservato. Non si ricavano mmap, munmap, numero di pagine fisiche o costo DMA dai soli contatori.

La chiamata GnuTLS contigua è interponibile nella libreria ARM r4 (`R_ARM_JUMP_SLOT` per `gnutls_aead_cipher_encrypt@@GNUTLS_3_4`). L'osservatore esige un solo passaggio interno con stessa lunghezza per ogni risposta dati. L'intervallo precedente comprende raccolta, allocazione e controlli. Il tratto centrale comprende il provider, l'adattatore GnuTLS e la sua eventuale traccia. Il tratto successivo comprende ridistribuzione e rilascio. Una misura a vuoto con orologi e contatore precede ogni chiamata. Si riporta separatamente. Non corregge i risultati per il costo del tracciatore, le prime risoluzioni dei simboli o l'effetto sullo stato dell'allocatore.

[Controllo di riduzione](../../../tools/smb-datapath/memory-8m/reduce_b1.py) su lotti chiusi e con pulizia verificata. La proiezione elimina PID e istante d'avvio oltre a nomi e percorsi privati. Gli identificativi di campagna sono distinti dai blocchi K5. La riproduzione fisica richiede il banco privato qualificato e l'esclusiva del coordinatore. `matched.py` deve avere SHA-256 `44cbe4802c9ebb608999417b5ed33da7257fdc1faa08df00eb1fbddaa68d5758`. Per la sonda è necessario il launcher K5 `3508f5b28c9279402128d73642252325224bafe340a4830d549712615ae8946b`. Il percorso di prova locale ricostruisce solo la sonda, usando il toolchain ARM del banco e la directory già verificata di [tx-buffers](tools/smb-datapath/tx-buffers/README.md).

```sh
python3 -B fault_probe.py --provider-dir "$B1_PRIVATE_HARNESS" --probe b1-faults.arm.so --build
O="$REPLAY" QEMU="$QEMU" bash smoke.sh
```

La build con `-O2 -Wall -Wextra -Werror -fPIC -shared` e `-ldl` ha prodotto un oggetto ARM EABI5 soft-float con SHA-256 `eed725a8698d57d84ba2faae24f550af19978247ac6daef2ab58488a7a107e96` dal [sorgente](../../../tools/smb-datapath/memory-8m/aead-faults.c) `109b4a9b201122444ccec44bb55cbab643c81f4b1bd4d535fcdc1bb6bf68485e`. Lo [smoke test](../../../tools/smb-datapath/memory-8m/smoke.sh) ha verificato sullo stub host propagazione degli errori ed errno con e senza log. Sotto QEMU ARM926 le cinque chiamate software su Samba r4 hanno conservato il risultato di riferimento, apertura e rifiuto delle alterazioni. La copertura della chiamata interna è risultata 5/5. Questi esiti qualificano il funzionamento dell'osservatore. I conteggi di QEMU non stimano i fault sul NAS.

## Preflight fisico prima di B1

Tra P0 e B1 il coordinatore ha confermato una pagina da 4 KiB in `/proc/self/smaps`, MemAvailable 477.928 KiB, swap a zero, 1.365.663.716 KiB disponibili sul volume e guardia C2 verificata. Questo campione a riposo è separato dagli estremi delle finestre. Con questa granularità 48 MiB utili corrispondono a 12.288 unità di pagina.

## Pilota B1 fisico a 120 KiB

[Quattro finestre da 60 s](../../../tools/smb-datapath/qualification-8m/sim06/b1-pilot-01/windows.jsonl) chiuse con controllo di ripristino, due attive e due senza GET, tutte con offerta NFS a 8 MiB/s. Il runner ha SHA-256 `35696e117638ec252e1564a1443b1bc52ce31d86149eeeec49e1390f771e6ae9`. Tre digest da 16 MiB verificati per braccio attivo. I campioni NFS confermano 4.096 B per pagina prima e dopo ciascuna finestra. I due worker attivi hanno ricevuto gli stessi 411 READ dati. La traccia TX AF_ALG comprende 408 successi da 122.960 B e 3 da 65.616 B. L'attribuzione software usa binario e configurazione del worker. La traccia con controllo delle lunghezze non misura il tempo dei singoli messaggi.

| Ordine e profilo | NFS MiB | CPU worker user + sys, s | Minflt nei tre segmenti | Minflt/MiB | VmRSS iniziale → finale, KiB | VmHWM finale, KiB |
|---|---:|---:|---:|---:|---:|---:|
| 1 software | 479 | 6,40 + 0,64 | 1.372 / 1.668 / 167 | 66,81 | 12.928 → 20.900 | 21.464 |
| 2 AF_ALG | 471 | 1,48 + 1,61 | 4.020 / 3.956 / 3.963 | 248,73 | 12.748 → 13.092 | 13.572 |
| 3 AF_ALG inattivo | 477 | 0 + 0 | 0 / 0 / 0 | — | 12.864 → 12.864 | 12.864 |
| 4 software inattivo | 476 | 0 + 0 | 0 / 0 / 0 | — | 12.640 → 12.640 | 12.640 |

Il pilota riproduce gli intervalli storici di CPU (146,67 e 64,38 ms/MiB) e fault (3.207 e 11.939, cioè 0,261 e 0,972 per pagina utile). Con AF_ALG i segmenti successivi conservano quasi tutto il costo del primo. La sola inizializzazione della sessione non lo spiega. La coda fra l'ultima lettura e l'estremo finale non registra nuovi fault. Nessun fault maggiore del worker o incremento di OOM, swap o refault anonimi. Lo zero della CPU inattiva è alla risoluzione di 10 ms dei tick. Sul worker software l'RSS anonimo aumenta di 7.972 KiB, su AF_ALG di 344 KiB. RSS file e condiviso rimangono invariati ai due estremi.

Nell'intero sistema pgscan_direct e pgsteal_direct crescono di 2.997 pagine nel primo caso e 5.415 nel secondo, ma anche di 1.425 e 1.652 con il solo albero SMB inattivo e NFS in corso. I refault file aumentano di 294 nel primo caso e zero negli altri. MemAvailable passa da 464.068 a 453.556 KiB nel primo e da 466.896 a 461.844 KiB nel secondo. PSI memoria non disponibile. La differenza NFS di 8 MiB e il diverso costo dei controlli escludono una stima del risparmio di sistema a pari lavoro da questa coppia.

Il primo READ del primo GET termina rispettivamente a 180,89 e 94,44 ms dall'invio del comando. Con il software 131 completamenti su 411 hanno offset inferiori ancora in sospeso, con AF_ALG zero. Il massimo intervallo fra completamenti nello stesso GET è 332,27 e 84,63 ms. La pausa massima del progresso contiguo, includendo il ritardo iniziale per GET, è 1.637,24 e 96,18 ms. Una sola coppia con sonde non determina il vantaggio prestazionale.

Il campione SSH successivo a ogni GET dura 3,48–5,32 s sul client. Un periodo di 5 s fra comandi renderebbe l'osservatore incompatibile con la domanda. Il piano geometry mantiene per ciascun braccio solo i due estremi del worker, registra `sample_after_get=false` e conserva le verifiche di ogni READ. Il pilota mantiene i segmenti intermedi e resta un lotto a parte.

## Dove si verificano i fault a 120 KiB

[Otto GET completi da 16 MiB](../../../tools/smb-datapath/qualification-8m/sim06/b1-probe-01/windows.jsonl) sul NAS senza NFS. Due coppie ON/OFF per provider, invertendo l'ordine. In ciascun GET il relay e il client hanno confermato 136 risposte da 122.960 B e una coda da 65.616 B. Il braccio AF_ALG ha sempre usato CESA per i dati. Le quattro prove ON coprono 548 chiamate dati, con un singolo ingresso contiguo della stessa lunghezza per ciascuna. Le misure di fault si riferiscono a questi quattro GET.

| Ordine e profilo ON | Processo, dal primo all'ultimo dato | Processo, dentro gli intervalli | Processo, fra gli intervalli | Thread prima della chiamata contigua | Thread nella chiamata contigua | Thread dopo |
|---|---:|---:|---:|---:|---:|---:|
| 2 software | 3.934 | 1.140 | 2.794 | 1.024 | 0 | 0 |
| 3 AF_ALG | 3.798 | 2.358 | 1.440 | 1.629 | 60 | 0 |
| 6 AF_ALG | 3.809 | 2.333 | 1.476 | 1.663 | 60 | 0 |
| 7 software | 3.979 | 1.151 | 2.828 | 846 | 0 | 0 |

**Il costo ripetuto osservato sul thread si concentra prima dell'ingresso contiguo.** In entrambe le prove AF_ALG il tratto interno conta 60 fault minori solo sul primo READ e zero sui restanti 136. Il dato è compatibile con il primo accesso alle aree statiche, ma nessun indirizzo di pagina è stato rilevato. Prima della chiamata, rispettivamente 54 e 55 risposte piene contano 30 o 31 fault minori. Il caso software presenta 34 e 28 risposte piene con 30 fault. Queste quantità sono compatibili con le pagine di un messaggio di 122.960 B. Non distinguono il primo accesso durante la raccolta dai movimenti di memoria interni alla crescita o dalle operazioni dell'allocatore.

Le chiamate vettoriali spiegano temporalmente sul thread il 44,47% e 45,23% dei fault di processo nel tratto osservato AF_ALG, contro 26,03% e 21,26% in software. Il resto comprende eventi fra chiamate e altri eventi negli intervalli esterni di processo, inclusi possibili thread concorrenti. Nessuna attribuzione automatica alla lettura del file o al kernel. Tutti i fault maggiori e i conteggi della misura a vuoto sono zero. Il GET senza NFS non riproduce il divario dei tre GET persistenti a NFS 8 MiB/s. La diversa pressione e il diverso ciclo di vita del worker impediscono di trasferire quelle percentuali direttamente ai 48 MiB.

| Profilo e replica | CPU mediana thread per chiamata piena, ms | CPU thread ms/MiB | ON meno OFF client, ms | ON meno OFF CPU NAS, ms | ON meno OFF durata campione NAS, ms |
|---|---:|---:|---:|---:|---:|
| Software 1 | 15,141 | 129,62 | +297 | +110 | +100 |
| AF_ALG 1 | 4,862 | 41,99 | +1.700 | +1.510 | +1.410 |
| AF_ALG 2 | 4,823 | 41,51 | −2.500 | −1.480 | −1.580 |
| Software 2 | 15,142 | 129,74 | +300 | −180 | −110 |

Il segno del confronto AF_ALG cambia fra i due ordini. Il relay, il controllo del worker e le altre attività del sistema restano inclusi nelle misure esterne. La dispersione e le durate diverse non consentono di correggere la CPU del thread con queste differenze. L'assenza di fault nell'intervallo a vuoto non esclude altri effetti della sonda.

### Decisione P1 dopo il primo controllo interno

Rinviare il riuso aggiuntivo. Il backend riusa già i propri array e non presenta fault ricorrenti nel tratto interno del thread. Trattenere un ulteriore buffer nel worker impegnerebbe RAM per una causa non ancora isolata. Nessuna patch RAM è stata applicata a 120 KiB. I byte evitati da una tale modifica rimangono ignoti.

Il controllo ha motivato una sonda diagnostica isolata che conti i fault del thread prima e dopo ciascuna richiesta di memoria in append_from_iov e iov_store_grow, separando la raccolta dei vettori e indicando soltanto dimensioni, spostamento o riuso, picco e sito. Per la quota esterna serve un contatore separato attorno al pread nel thread che lo esegue. Ripetere sullo stesso schema persistente con e senza NFS e controlli della strumentazione spenti. Prima di scegliere la patch servono riallocazioni o primi accessi ripetibili nello stesso sito e misure dei costi di pulizia, dei picchi per worker e del reclaim.

## Variazione della dimensione e del numero di GET

[Dieci finestre verificate](../../../tools/smb-datapath/qualification-8m/sim06/b1-geometry-01/windows.jsonl) da 60 s, in ordine AB BA AB BA AB. Il runner ha SHA-256 `a2584c229b59e854aace92e6c58778ba408846a10ce9d90d69df0708bc9dbfa1`. I GET dello stesso braccio mantengono lo stesso worker, mentre il braccio successivo riparte con un worker nuovo. La sessione da un solo GET di 16 MiB verifica il caso di worker nuovo alla taglia storica. Tutti i bracci hanno completato i comandi e verificato i digest, inclusi i dodici GET da 4 MiB. La finestra dei contatori contiene le attese imposte. Il pilota con campionamento intermedio resta separato.

| GET × MiB | Minflt software → AF_ALG | Minflt/MiB | Minflt/GET | CPU worker ms/MiB | VmHWM KiB | NFS effettivo MiB |
|---|---:|---:|---:|---:|---:|---:|
| 1 × 48 | 1.961 → 11.961 | 40,85 → 249,19 | 1.961 → 11.961 | 146,88 → 65,00 | 17.508 → 13.816 | 475 → 475 |
| 3 × 16 | 3.191 → 11.843 | 66,48 → 246,73 | 1.063,67 → 3.947,67 | 145,83 → 64,58 | 18.508 → 13.740 | 475 → 476 |
| 3 × 4 | 2.125 → 3.079 | 177,08 → 256,58 | 708,33 → 1.026,33 | 148,33 → 65,83 | 14.384 → 13.412 | 474 → 477 |
| 1 × 16 | 1.102 → 4.050 | 68,88 → 253,13 | 1.102 → 4.050 | 146,25 → 64,38 | 16.300 → 13.412 | 475 → 472 |
| 12 × 4 | 2.681 → 11.933 | 55,85 → 248,60 | 223,42 → 994,42 | 146,67 → 65,42 | 17.440 → 13.696 | 468 → 477 |

Zero fault maggiori del worker. Nei bracci AF_ALG tutti i 410, 411, 105, 137 e 420 messaggi dati attesi, code comprese, hanno un evento TX corrispondente e nessun fallback dati.

**A numero di GET fisso** l'incremento tra 16 e 48 MiB su un GET è di 26,84 fault/MiB in software e 247,22 con AF_ALG. Fra 12 e 48 MiB su tre GET è di 29,61 e 243,44. Le differenze di traffico NFS sono rispettivamente 0 e +3 MiB, +1 e −1 MiB. Nel profilo AF_ALG il costo cresce quasi come il numero di blocchi utili da 4 KiB.

**A 48 MiB fissi** da uno a tre GET cambiano in media +615 e −59 fault per GET aggiunto. Da tre a dodici GET cambiano −56,67 e +10. Fra gli estremi uno e dodici si ottengono +65,45 e −2,55, con −7 e +2 MiB NFS. Le differenze cambiano segno. Non identificano un costo costante di apertura. Dimensioni del file, cadenza, code e stato dell'allocatore variano insieme. Si tratta di differenze finite tra singole osservazioni, senza repliche indipendenti per cella.

## Osservazione diretta dei siti di allocazione e copia

La [sonda dei singoli siti](../../../tools/smb-datapath/memory-8m/sites.md) distingue in ogni chiamata le due allocazioni iniziali, le copie dei vettori, la crescita, la funzione contigua, la ridistribuzione e i due rilasci. Il [controllo ARM926](../../../tools/smb-datapath/memory-8m/verify-sites.sh) ha verificato 42 eventi su 42 in due risposte piene e un residuo, usando la GnuTLS privata e la libreria Samba della r4. Il confronto con e senza sonda conserva il codice di ritorno e errno, la verifica contro il riferimento e i test di apertura e rifiuto. Sorgente `sites.c` SHA-256 `02ec1d7a5cd5e293811bb4d4ae1f93e2579faea7a698127ddae45dd27d628dd1`, DSO `b6b6cb3d5565cc6e0700c9d5080d9040c2a7ec8f15a4d68d5f5e27b8b94dab82`.

I campioni mincore coprono il temporaneo iniziale di M byte dopo l'allocazione, poi dopo le prime scritture visibili a offset 0, 64 e 80 B. Per una risposta piena le tre lunghezze sono 64, 16 e 122.880 B. Dopo la crescita il temporaneo misura 122.976 B. I controlli registrano separatamente l'offset di pagina della sorgente, del temporaneo iniziale e di quello cresciuto. I riscontri di residenza si riferiscono a pagine intere, comprese quelle di bordo. Il primo store dell'allocatore o del kernel e l'esatta pagina del fault restano ignoti. Un indirizzo virtuale usato di nuovo non dimostra il riuso della stessa memoria fisica.

### GET singoli da 120 KiB a passo 2 s

[Controllo senza sonda dei siti](../../../tools/smb-datapath/qualification-8m/sim06/pace-2s-basic-1pair-01/windows.jsonl) e [controllo strumentato](../../../tools/smb-datapath/qualification-8m/sim06/pace-2s-sites-1pair-01/windows.jsonl). Un GET con una sola risposta dati ogni 2 s da +2 a +58 s sullo stesso worker. Ciascun braccio completa 29 GET, con 3.563.520 B verificati e NFS offerto a 8 MiB/s. La traccia del provider AF_ALG rimane attiva in entrambi i confronti. In assenza della sonda dei siti lo scarto assoluto fra i 28 intervalli di invio appaiati ha mediana 12,89 ms e massimo 30,73 ms. Con la sonda si osservano 12,57 e 34,42 ms. Il banco pareggia le scadenze dei GET, lasciando al client la sottomissione effettiva dei READ.

| Profilo e sonda dei siti | Fault minori worker | CPU worker, ms | CPU thread TX, ms | Mediana submit → completamento READ, ms | NFS MiB |
|---|---:|---:|---:|---:|---:|
| Software OFF | 871 | 610 | — | 45,835 | 472 |
| AF_ALG OFF | 924 | 390 | — | 21,357 | 470 |
| Software ON | 864 | 630 | 458,11 | 44,439 | 475 |
| AF_ALG ON | 922 | 390 | 150,38 | 27,891 | 468 |

**Il maggior numero di fault si concentra durante la copia dei dati nel temporaneo GnuTLS in entrambi i bracci.** Si contano, per ciascun braccio ON, 785 fault nel tratto della memcpy di 122.880 B e 29 durante l'allocazione iniziale del messaggio. Con AF_ALG si aggiungono 60 fault nella prima chiamata contigua e zero nelle altre. I restanti siti, compresa la crescita per il tag, riportano zero. Su 58 risposte gli 812 eventi osservati coincidono con i 14 previsti per chiamata. Il thread TX conta quindi 814 e 874 fault, interamente conciliati coi siti. La differenza fra i totali worker e le chiamate sul thread include anche lavoro esterno e concorrente. Nessun fault maggiore del worker o del thread. Nessun fault nelle misure a vuoto. Il confronto ON meno OFF sul worker vale −7 e −2 fault, +20 e 0 ms di CPU. Il singolo confronto per braccio non separa il costo della sonda dalla variazione fra esecuzioni.

Per ogni braccio sono state osservate 87 richieste all'allocatore, 58 rilasci e 7.133.072 B richiesti cumulativamente. Il temporaneo di raccolta cresce sul posto in tutte le risposte. Il picco logico dei due store è 123.008 B. Le copie di raccolta e ridistribuzione totalizzano 7.131.680 B per braccio, escluse le copie più piccole di AAD e tag.

Nel registro privato ciascun braccio presenta un solo offset di pagina per sorgente, temporaneo iniziale e temporaneo cresciuto. Le tre basi virtuali corrispondono ciascuna a quella della risposta precedente in 28 confronti su 28. Gli offset puntuali restano esclusi dall'esportazione. Il riscontro di residenza è identico nei due bracci.

| Risposta per braccio | Sorgente residente | Temporaneo appena allocato | Dopo 64 + 16 B di header | Dopo 122.880 B di dati | Dopo la crescita | Minflt nella copia dati |
|---|---:|---:|---:|---:|---:|---:|
| Prima | 31/31 | 2/31 | 2/31 | 31/31 | 31/31 | 29 |
| Successive 28 | 31/31 | 4/31 | 4/31 | 31/31 | 31/31 | 27 ciascuna |

Il contatore della copia e l'aumento della residenza coincidono numericamente in 58 risposte su 58. Il medesimo indirizzo virtuale non ha mantenuto tutte le pagine residenti fra i GET. Il riscontro non distingue rilascio del mapping, restituzione di pagine all'allocatore o altri meccanismi fra due chiamate. Il buffer sorgente in tabella è la iovec utente di Samba, distinta dalla cache file del kernel. Nessuna deduzione della residenza della fixture SMB dai settori dell'array.

### Confronto continuo con la sonda dei siti

Nel [primo tentativo](../../../tools/smb-datapath/qualification-8m/sim06/b1-sites-01/windows.jsonl) il riduttore richiedeva erroneamente la coda da 65.616 B all'ultima posizione. La risposta di coda compare alla posizione 135 su 137. Le lunghezze sul relay e quelle osservate coincidevano, il digest era valido. Il tentativo interrotto rimane escluso. Il [controllo successivo](../../../tools/smb-datapath/memory-8m/sites_continuous.py) esige ancora esattamente 136 risposte da 122.960 B e una da 65.616 B, con la stessa distribuzione sul relay. Conserva l'ordine reale delle chiamate senza dedurne gli offset del file.

I [due GET ripetuti](../../../tools/smb-datapath/qualification-8m/sim06/b1-sites-02/windows.jsonl) da 16 MiB senza NFS hanno superato la verifica del contenuto e delle dimensioni sul relay. La coda compare alla posizione 132 in software e 137 con AF_ALG. I registri originali e l'esportazione anonima coincidono per tutte le 274 chiamate sui campi condivisi. La sonda ha osservato 3.836 eventi sui 3.836 attesi.

| Profilo | Minflt thread TX | Allocazione messaggio | Copia header da 64 B | Copia dati, incluse code | Chiamata contigua | CPU thread TX, ms |
|---|---:|---:|---:|---:|---:|---:|
| Software | 212 | 7 | 0 | 205 | 0 | 2.087,85 |
| AF_ALG | 1.752 | 61 | 2 | 1.629 | 60 | 675,43 |

I 60 fault interni AF_ALG riguardano il primo READ. Gli altri siti, inclusi crescita e rilasci, contano zero. Nessun fault maggiore sul thread, nessun fault minore fuori dai siti durante le chiamate o nelle letture a vuoto. Per GET si osservano 411 richieste di memoria per 33.582.928 B cumulativi, 274 rilasci e 33.576.352 B di copie esplicite del messaggio. Tutte le crescite avvengono sul posto.

| Risposte piene per braccio | Temporaneo già tutto residente all’allocazione | Copie dati con 29 / 1 / 0 minflt | Aumento totale pagine residenti durante la copia | Minflt nella copia della coda |
|---|---:|---:|---:|---:|
| Software | 127/136 | 7 / 2 / 127 | 205 | 0 |
| AF_ALG | 78/136 | 56 / 2 / 78 | 1.626 | 3 |

Le sorgenti di tutte le risposte piene risultano interamente residenti al campionamento. Dopo la copia anche i 272 temporanei risultano interamente residenti. Il loro aumento di residenza fra la fine del corpo da 16 B e la fine della copia dati coincide con i fault del tratto in 272 casi su 272, inclusi 67 con aumento positivo. La stessa uguaglianza vale per entrambe le code. Non identifica la singola istruzione o pagina del fault.

Su 136 transizioni per braccio la base del temporaneo iniziale coincide con quella finale precedente 118 volte in software e 72 con AF_ALG. La sorgente ripete la base solo due volte in ciascun braccio. Si contano rispettivamente 16 e 50 offset di pagina distinti del temporaneo iniziale, 111 e 65 della sorgente. Limitando il conteggio alle transizioni verso risposte piene con la stessa base del temporaneo si osservano zero fault nella copia in tutti i 117 e 72 casi. Nei GET cadenzati si osservano invece 27 fault in ciascuna delle 28 transizioni per braccio, pur con la stessa base.

Questo confronto documenta la dipendenza dal carico. Cambiano insieme numero di comandi, cadenza, concorrenza dei READ, NFS e uso del relay. È disponibile un solo GET continuo per profilo con la sonda dei siti attiva, senza controllo spento nello stesso lotto. Non si può attribuire lo scarto a un singolo fattore né trasferire il conteggio del thread all'intero worker nelle finestre da 48 MiB.

### Riuso effettivamente disponibile per P1

Il [codice GnuTLS](https://github.com/gnutls/gnutls/blob/3.8.13/lib/crypto-api.c#L1603-L1710) inizializza due store locali vuoti e ne libera i buffer su uscita. Nessun oggetto sopravvive per contratto alla chiamata. La [replica gather](tools/smb-datapath/tx-buffers/tx.c) conserva le tre richieste all'allocatore e i due rilasci. Il suo filtro classifica inoltre come small i messaggi fino a 131.072 B e li delega alla versione originale. Lo stesso vale per il cursore software a vettori. Il temporaneo staged delle [coppie sintetiche](tools/smb-datapath/tx-pairs/README.md) è allocato dal test. Non implementa la gestione fra richieste di Samba.

Il [backend AF_ALG](../../../cesa/smb-ccm-transform-lab/prepare.py) protegge con lock e pulisce le proprie aree statiche nel tratto interno. La memoria di raccolta ha un proprietario e una durata diversi e deve già esistere prima che il provider ottenga quel lock. L'ulteriore scratch in caso di contesa appartiene al percorso RX. Nessuna delle varianti verificate offre un temporaneo TX riusabile fra richieste con pulizia e rilascio dimostrati.

Le osservazioni localizzano una parte del costo ma non qualificano una modifica P1. Un buffer persistente da 122.976 B per worker potrebbe evitare il ripopolamento a 120 KiB solo se le pagine rimanessero residenti. Il riuso da solo conserverebbe entrambe le copie. Occorre isolare la proprietà fra chiamate sovrapposte, definire il comportamento su errore, annullamento, fork e uscita, cancellare i dati senza ottimizzazione della pulizia e misurare il relativo costo, la memoria trattenuta e il reclaim a più worker. P1 rimane differito. Le misure a 8 MiB del cursore software restano un confronto separato.
