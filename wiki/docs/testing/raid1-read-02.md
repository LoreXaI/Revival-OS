# RAID1-READ-02 · Come anticipare solo dove serve?

**Laboratorio offline per Revival OS 1.91.** Prima scelta per B, confrontare sul volume 128, 512 e 1.024 KiB con selezione MD originale, senza variazioni di worker, pipe o parametri dei membri. Il controllo della singola apertura può aiutare i produttori che ne hanno l'uso esclusivo. Per NFSD occorre dimostrare la continuità del flusso prima di aumentare la domanda condivisa. Nessuna modifica alla candidata o alla stabile.

## Quali costi stiamo decidendo?

[RAID1-READ-01](raid1-read-01.md) misura nel guest 2.179/2.189 letture dei membri a 128 KiB, 609/643 a 512 e 339/385 a 1.024 sul file da 264 MiB. Il punto intermedio conserva l'85,33–85,70% della riduzione delle letture. La differenza CPU globale tra i due estremi è molto più piccola, da 25,34/25,57 a 23,83/24,17 ms/MiB. Quei numeri comprendono lettore, verifica e server. Il confronto attuale cambia il pattern di verifica per distinguere anche scambi fra regioni distanti. I confronti temporali vanno fatti entro serie.

Sul Feroceon [OPT-02-PHY](opt02phy.md) aveva già mostrato il beneficio locale di aggregare sul volume. La configurazione QTS ricostruita richiedeva 1 MiB sul volume e 4 MiB sui membri. Il secondo intervento isolato non ha dato un vantaggio trasferibile. [MEM-04C](mem04c.md) impone di distinguere file condivisi e disgiunti, verifiche e consumo, residenza e riletture. La lezione di [SCHED-00](sched00.md) e [ASYM-01](asym01-selezione.md) è controllare anche il progresso degli altri utenti. Nessun vantaggio energetico o di durata degli HDD è ricavabile da questi contatori.

## Come decide Linux?

Su Linux 6.12.119 il limite è inizializzato dal BDI all'apertura. La logica di crescita ordinaria si trova in [page_cache_sync_ra e page_cache_async_ra](https://github.com/gregkh/linux/blob/v6.12.119/mm/readahead.c), senza una funzione unica chiamata `ondemand_readahead` in questo percorso. Una richiesta più grande del limite può usare `io_pages`. Una finestra più ampia può diventare più BIO. `page_cache_ra_unbounded` distingue pagine già presenti e pagine da inserire. L'argomento richiesto, il segnalino asincrono, il numero di settori e i byte consegnati sono grandezze diverse.

[generic_fadvise](https://github.com/gregkh/linux/blob/v6.12.119/mm/fadvise.c) applica SEQUENTIAL alla descrizione aperta, raddoppia il valore del BDI corrente e toglie RANDOM. NORMAL ripristina il valore corrente del BDI e cancella sia RANDOM sia NOREUSE. RANDOM influenza la lettura sincrona, NOREUSE segnala un uso senza riutilizzo e non espelle direttamente la cache. WILLNEED agisce sull'intervallo. In READ-01 il reintegro anticipato con WILLNEED aveva dato solo 1,11–1,24% di simultaneità attiva con RR. Non esiste un ripristino generico esatto del consiglio precedente mediante NORMAL.

## Quanto lavoro evita la crescita tardiva?

Riferimento c48b8be, main cde24dfb, candidata a6c926c, avanzata durante le prove a c40c4bb con strumenti e documentazione. Kernel H3/96, N256 e due worker invariati. Guest ARM926 UP da 256 MiB, NFSD integrato anziché modulare, Linux 6.12.119, RAID1 LDMIA-U metadata 1.0, due dischi sintetici, ext4, NFSv3 TCP su loopback. Il lettore verifica ogni parola con un indice assoluto. I profili ordinari mantengono disattivata la selezione sperimentale RR. Avvii diretto e inverso con sonde accese. Il file freddo da 264 MiB supera la RAM del guest. Nessuna misura nuova del NAS.

| Profilo volume o massimo selettivo | Letture membri | Quota della riduzione migliore globale | CPU guest globale ms/MiB |
|---|---:|---:|---:|
| 128 KiB | 2.185 / 2.197 | 0 / 0% | 26,29 / 25,76 |
| 512 KiB | 624 / 633 | 86,0 / 85,3% | 25,15 / 25,19 |
| 1 MiB | 370 / 364 | 100 / 100% | 24,85 / 24,92 |
| Dopo storia, 512 KiB | 809 / 828 | 75,8 / 74,7% | 26,02 / 24,89 |
| Dopo storia, 1 MiB | 541 / 506 | 90,6 / 92,3% | 25,57 / 25,49 |
| Dopo storia, 8 MiB | 368 / 450 | 100,1 / 95,3% | 25,57 / 25,87 |
| Dopo storia, 8 MiB e RR4 | 461 / 443 | 95,0 / 95,7% | 25,57 / 25,11 |

Il denominatore è la differenza di letture tra REF e la migliore delle due configurazioni globali nello stesso ordine. Il [piano iniziale](https://github.com/LoreXaI/Revival-OS/blob/0f941429c4636fd0c11ec1c071917b06cac20f10/tools/kirkwood-sim/raid1read02/PLAN.md) richiede il 75% in entrambi gli ordini e non oltre 16 KiB aggiuntivi sulla lettura breve rispetto a REF. La crescita a 512 manca di poco la prima soglia. **1 MiB selettivo passa lo screening, ma non dimostra un beneficio di servizio.** Ad esempio il p99 dei passi da 64 KiB del secondo lettore concorrente è 10,54/11,26 ms, contro 9,29/9,56 di REF. Tempi descrittivi del guest con verifica, non misure Feroceon. La stessa finestra temporale comprende il lavoro del client e del server. Non sommare CPU del processo e CPU globale.

Su lettura locale a passi da 64 KiB, interrompere a 1 o 16 MiB lascia 129 KiB di letture oltre il consumo con REF e crescita selettiva, 897 con 512 globale e 1.921 con 1 MiB globale. Inclusi i metadati. A 64 KiB tutti e tre i globali aggiungono 65 KiB. Nel test caldo nessun BIO e nessuna nuova finestra. Sul file completo i BIO osservati a livello MD con BDI 512 passano da 555/557 a 290/292 con SEQUENTIAL, oppure 307/308 applicandolo dopo 16 MiB. Il globale 1 MiB produce 294/298 BIO. Queste cifre non sono letture dei membri né interrupt.

### Quale segnale può ingannare la politica?

La prima versione cercava all'indice corrente 4.096 pagine di storia. Inclusa la pagina corrente, la distanza utile poteva fermarsi a 4.095. Nessuna promozione, 1.921 scansioni nel profilo NFS selettivo da 512. La variante corretta parte dalla pagina precedente con una posizione in più e limita i tentativi alla prima finestra nativa del MiB. Richiede un file ordinario di almeno 32 MiB, finestra satura, continuità apparente e una storia contigua di 16 MiB. L'esame della cache ha un costo anche quando il risultato è negativo. Il profilo NFS da 1 MiB ha effettuato 16/12 scansioni e 265/261 concessioni. Non è un conteggio di utenti.

Controesempio decisivo, un altro lettore ha scaldato i primi 16 MiB. Una nuova apertura legge solo 4 MiB dalla posizione seguente. Con crescita a 8 MiB ottiene quattro concessioni e 4.608 KiB oltre la dose. Con riferimento ordinario zero KiB extra. Il seek isolato a 128 MiB e le letture sparse non hanno ottenuto concessioni. **La storia condivisa non certifica la continuità del consumatore.** Non promuovere la scansione. Per ReadyMedia, dove il file è tipicamente dedicato alla risposta, verificare prima il costo del taglio della prima sendfile necessaria a osservare la soglia.

## Si può modulare un file già aperto?

Il [controllo PIDFD](https://github.com/LoreXaI/Revival-OS/blob/0f941429c4636fd0c11ec1c071917b06cac20f10/tools/kirkwood-sim/raid1read02/services/pidfd.md) verifica le syscall sugli ELF H3 e ARM926 e i simboli libc. Il guest usa unicamente un figlio cooperante, senza scansione di processi. [pidfd_getfd](https://man7.org/linux/man-pages/man2/pidfd_getfd.2.html) richiede il permesso di accesso previsto dal kernel. La copia condivide la descrizione aperta. Identità dispositivo e inode aiutano a respingere un numero di fd riutilizzato per un altro file, ma non provano che sia la stessa apertura dello stesso inode. Nessun accesso a servizi reali.

Dopo chiusura del duplicato esterno, il figlio osserva 512 → 1.024 KiB via dup e 512 con apertura indipendente. Dopo [NORMAL](https://man7.org/linux/man-pages/man2/posix_fadvise.2.html) il nominale torna a 512 ma la finestra raggiunge ancora 1.024. SEQUENTIAL sul mapping privato arriva a 1.024. Dopo cambio BDI a 128 e NORMAL su regione distante torna a 128. Sessantaquattro sequenze di duplicazione, fstat, consiglio e chiusura richiedono 5,151 ms CPU nel guest, esclusa la scoperta del flusso. Il metodo richiede cooperazione per preservare consigli individuali. L'apertura interna di NFSD non compare fra i descrittori del servizio utente. Nelle 14 dosi NFS si osserva una sola allocazione per dose. La condivisione fra richieste compatibili impedisce di identificare un flusso dalla sola apertura.

### Quale limite resta reversibile?

Il BDI corrente può essere letto in ractl_max_pages. Nel ramo asincrono atteso Linux conserva il massimo fra dimensione precedente e nuova crescita. Dopo una crescita a 8 MiB il solo ritorno al massimo ordinario lascia richieste fino a 8 MiB per i 32 MiB successivi. La contrazione esplicita sul marcatore atteso, solo order 0 e domanda compatibile, porta il massimo a 128 KiB. Non si ritirano richieste ammesse né si espellono pagine.

| Variazione durante la stessa apertura | Massimo osservato per fase in KiB |
|---|---|
| CAP, apertura a 1 MiB, BDI variabile | 128 → 1.024 → 256 → 1.024 → 4 → 1.024 |
| CAP, apertura a 128 KiB | 128 → 128 → 128 → 128 → 4 → 128 |
| LIVE, apertura a 128 KiB | 128 → 1.024 → 256 → 1.024 → 4 → 1.024 |
| Apertura con BDI zero | 4 → 4 → 4 → 4 → 4 → 4 |
| Tetto separato, BDI fisso 1 MiB, apertura già sotto limite | 128 → 1.024 → 256 → 1.024 → 4 → 1.024 |
| Tetto separato, due riduzioni individuali in fase 3 e 4 | 128 → 1.024 → 256 → 64 → 4 → 64 |

4 KiB è la pagina necessaria quando si sospende l'anticipo. Le due riduzioni richiamano [shrink_readahead_size_eio](https://github.com/gregkh/linux/blob/v6.12.119/mm/filemap.c#L2320) nel guest, senza errore fisico. Il percorso originale la usa in uno specifico caso di folio non aggiornato dopo l'attesa. LIVE può cancellarne l'effetto. Anche riconoscere una politica predefinita dalla sola uguaglianza fra nominale e BDI è ambiguo dopo un cambio del BDI o un errore. CAP protegge la riduzione ma non sa rialzare un file nato a limite basso. **Preferire per la ricerca il tetto separato, soltanto restrittivo**, con il BDI ordinario scelto indipendentemente.

Nel quarto kernel il BDI resta a 1 MiB. Tre fasi NFS da 88 MiB raggiungono 128 → 1.024 → 128 KiB, con nominale sempre a 1 MiB, 1.062 acquisizioni, 1.061 hit, un'allocazione e zero rilasci nel periodo osservato. Nel terzo kernel, al rientro senza contrazione esplicita il massimo NFS scendeva a 256 KiB e con contrazione a 128. I punti di misura sospendono la sonda e includono attese deliberate. Non confrontare i tempi dei tratti. Le RPC possono oltrepassare i bordi.

Con SEQUENTIAL il nominale di 2 MiB sopravvive al tetto temporaneo e torna disponibile al rilascio. RANDOM conserva richieste da 64 KiB. NOREUSE non disabilita l'anticipo. La domanda locale da 1 MiB può raggiungere 256 pagine anche sotto tetto nominale da 128 KiB grazie a io_pages pari a 320 pagine. L'eccezione protegge la domanda. WILLNEED, la formazione iniziale delle finestre mmap e i percorsi diretti richiedono valutazione separata. Questo intervento serve le letture buffered che passano dai punti modificati. Non impone una quota globale.

## Quando fermare l'anticipo?

H3 ha CONFIG_CGROUPS disabilitato. Lo stub blk_cgroup_congested restituisce falso. In [Linux 6.12.119](https://github.com/gregkh/linux/blob/v6.12.119/mm/readahead.c#L552) il ramo sincrono congestionato forza una sola pagina se esiste un file. Il ramo asincrono evita di toccare un folio in writeback perché il bit è condiviso con reclaim, poi cancella il marcatore e può rinunciare al rinnovo. Sono due momenti distinti. Il prototipo riproduce il freno nei rinnovi ordinari, senza attivare cgroup o PSI. RANDOM passa prima nel percorso forzato.

Il controllo di 2 MiB per fase sospende, libera e sospende ancora sullo stesso file. La prima fase richiede 512 emissioni da una pagina. Nella terza ne bastano 32 perché restano 480 pagine future. Nel profilo continuo, con 8 MiB per fase, la sospensione costa 1.568 chiamate, contro 10 nella fase precedente. **Usare prima la rinuncia a crescere, poi una contrazione moderata.** Riservare lo zero a una controprova di emergenza. Il codice non garantisce il recupero immediato di RAM.

Il [mask di allocazione](https://github.com/gregkh/linux/blob/v6.12.119/include/linux/pagemap.h#L680) aggiunge __GFP_NORETRY e __GFP_NOWARN. La sezione memalloc_nofs limita il rientro nel filesystem. Restano possibili recupero diretto, attese e interferenza del writeback. La pressione può interrompere un lotto prima di raggiungere la dimensione prevista. Il conteggio TRACE si trova prima delle allocazioni.

Il [lettore esistente della candidata](https://github.com/LoreXaI/Revival-OS/blob/c40c4bbd0f9ed6dc6d9bc0cddbd5d8b4e20d028a/buildroot/full-system/workload/observe.c) ha già MemAvailable, CPU, occupazione, tempi ponderati di coda, operazioni pendenti e manutenzione. Riutilizzare i campioni disponibili, senza invocare nuovamente il programma che aggiorna lo stato precedente. Non legge vmstat. Il [controllo dei segnali](https://github.com/LoreXaI/Revival-OS/blob/0f941429c4636fd0c11ec1c071917b06cac20f10/tools/kirkwood-sim/raid1read02/services/pressure.md) identifica nell'ELF H3 workingset_refault_file, pgscan_kswapd, pgscan_direct, pgsteal_direct, allocstall_normal e movable, nr_dirty e nr_writeback. Usare differenze per gli eventi e livelli per le ultime due quantità. La produzione di vmstat prepara una fotografia con allocazione e aggregazione. Il costo marginale richiede una coppia A/A, non si annulla filtrando l'output.

Nei 14 casi sintetici con CPU 96% e disco 95%, la coincidenza di poca memoria, refault e scansione di fondo può anticipare il recupero diretto di una finestra costruita di due secondi. Un altro servizio può produrre il medesimo allarme, e una crisi improvvisa può non dare preavviso. Senza domanda pendente e misura del progresso del secondo servizio, l'occupazione non distingue saturazione utile e contesa. Nessuna soglia predittiva qualificata.

### Quanto costa il controllo?

La compilazione ARM rigenera byte per byte l'oggetto originale H3, SHA-256 56139cce6517fdd6f5fd02f78ae05da04a8c3afb7ae0518223963d14cbe696d4. Il confronto isolato, diverso dal kernel strumentato, passa da 2.707 a 3.051 byte di testo e da 44 a 48 byte di dati. Nessuna crescita di file_ra_state. Il compilatore estrae ractl_max_pages in 196 byte e i due chiamanti effettuano una chiamata. Il delta di 344 byte di testo non è un tempo. Anche a controllo disabilitato resta lavoro. La frequenza è quella dei rinnovi, non dei pacchetti.

Un parametro separato evita di cambiare le aperture future. Il [prototipo di costo](https://github.com/LoreXaI/Revival-OS/blob/0f941429c4636fd0c11ec1c071917b06cac20f10/tools/kirkwood-sim/raid1read02/arm.py) legge una sola volta un intero con READ_ONCE, senza setter. Per un eventuale scrittore usare WRITE_ONCE e garantire identità e vita del volume. Le scritture BDI in [blk-sysfs](https://github.com/gregkh/linux/blob/v6.12.119/block/blk-sysfs.c#L87), backing-dev, ioctl e ricalcolo dei limiti non costituiscono già questo contratto. Nessuna prova concorrente sul silicio. Il guest usa md0 sintetico, UP e fasi comandate. Non generalizzare il numero di dispositivo come identità persistente.

## Quali configurazioni cambiano la decisione?

Il [modello temporale](https://github.com/LoreXaI/Revival-OS/blob/0f941429c4636fd0c11ec1c071917b06cac20f10/tools/kirkwood-sim/raid1read02/adapt/README.md) riproduce 344 confronti in 39 scenari. Con due HDD e due file, fissando ciascun file su una copia distinta invece di concentrarli entrambi sulla prima, a parità di due finestre da 512 KiB il primo passa da 52,25 a 78,47 MiB/s simulati. Su SSD il guadagno scompare. Verificare prima se il selettore nativo separa già i due file. Nel guest a flusso unico con crescita a 8 MiB la simultaneità attiva passa da 8,37/5,31% a 34,40/38,73% con RR4. Sul tempo dell'intera lettura pesa appena 0,78/0,81% con RR4. Differire la modifica MD.

La [mappa dei layout](https://github.com/LoreXaI/Revival-OS/blob/0f941429c4636fd0c11ec1c071917b06cac20f10/tools/kirkwood-sim/raid1read02/layout/README.md) riusa 12 configurazioni. Un solo disco e JBOD possono beneficiare di un limite per apertura. RAID0, 5 e 6 dispongono già dello striping. Su RAID10 contano le copie dell'intervallo, non il totale delle unità. Con chunk da 512 KiB il calcolo dei limiti può produrre già 2–4 MiB. Imporre 1 MiB indistintamente potrebbe ridurre l'anticipo. Non forzare risvegli né dedurre la presenza di una replica dalla velocità del lettore.

Per [SCHED-01](https://github.com/LoreXaI/Revival-OS/blob/0f941429c4636fd0c11ec1c071917b06cac20f10/tools/kirkwood-sim/raid1read02/SCHED.md) conservare quattro interi sperimentali, massimo per flusso, budget aggregato, permesso di cooperazione e grado di riduzione. Nel modello, passando da 8 MiB a 128 KiB servono 70,48 ms per rientrare nel credito e il massimo intervallo tra consegne sale da 13,92 a 20,01 ms. Passando a 1 MiB servono 62,52 ms e il massimo resta a 13,92. Sono tempi simulati di lavoro ammesso, non di memoria effettivamente recuperata. Nessun demone o nuova ABI.

## Come qualificare e tornare indietro?

La [scheda per A e B](https://github.com/LoreXaI/Revival-OS/blob/0f941429c4636fd0c11ec1c071917b06cac20f10/tools/kirkwood-sim/raid1read02/services/protocol.md) conserva previsioni, ordini e criteri. Verificare prima la configurazione reale. In una finestra dedicata confrontare REF e i due globali in entrambi gli ordini sullo stesso volume, distinguere cache, apertura nuova o riusata, letture interrotte, secondo servizio, scarti, ritrasmissioni e integrità. Conservare limiti, stato e filecache se osservabile. Ripristinare il parametro originale e verificare anche la cessazione delle aperture sperimentali. Nessun dato di questa prova assegna al NAS una velocità di 100–111 MiB/s. La [mappa dei servizi](https://github.com/LoreXaI/Revival-OS/blob/0f941429c4636fd0c11ec1c071917b06cac20f10/tools/kirkwood-sim/raid1read02/services/README.md) distingue NFSD, Lighttpd, ReadyMedia, Manager, Samba, rTorrent e aMule. La prima qualifica non richiede una nuova immagine.

## Come riprodurre?

[Kit e istruzioni](https://github.com/LoreXaI/Revival-OS/blob/0f941429c4636fd0c11ec1c071917b06cac20f10/tools/kirkwood-sim/raid1read02/README.md). Undici avvii accettati, 153 profili compresi i piloti. Esclusioni registrate separatamente, comprese interruzioni concordate e controlli dello strumento. Il replay pubblico usa estratti anonimizzati, i log completi e gli oggetti per una ricostruzione richiedono il deposito privato. Verificati 472 test del simulatore e lo scenario di esempio.

- [Estratti e impronte](evidence/raid1-read-02/v1/guest.json) e [riduzione](evidence/raid1-read-02/v1/report.json)
- [Controllo ELF](evidence/raid1-read-02/v1/elf.json) e [oggetti ARM](evidence/raid1-read-02/v1/arm.json)
- [Previsioni](evidence/raid1-read-02/v1/baseline.json) e [pressione sintetica](evidence/raid1-read-02/v1/pressure.json)
- [Modello temporale](evidence/raid1-read-02/v1/adapt.json) e [geometrie](evidence/raid1-read-02/v1/geometries.json)
- [Manifesto](evidence/raid1-read-02/v1/manifest.json) e [impronte](evidence/raid1-read-02/v1/SHA256SUMS.txt)

[Torna ai collaudi](index.md)
