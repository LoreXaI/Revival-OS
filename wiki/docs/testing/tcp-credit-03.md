# TCP-CREDIT-03 · Si può intervenire prima del lavoro costoso?

**Mantenere REF sulla 1.91.** NFS, HTTP e Samba condividono punti di passaggio nel kernel. Nessuno riconosce insieme una richiesta, il suo costo futuro e il diritto di rinviarla prima del lavoro di protocollo. Per SCHED-01 conservare la possibilità di frazionare solo lavoro locale facoltativo quando il produttore possiede già la coda. Non installare un regolatore globale.

Studio offline H3, Linux 6.12.119. [Sorgenti e prove](https://github.com/LoreXaI/Revival-OS/tree/a484a4d0ab26b33f9c5cce8d128e2b81f3dc1b89/tools/kirkwood-sim/tcpcredit/admission) su experimental/kirkwood-sim. [TCP-CREDIT-02B](tcp-credit-02b.md) a `bfe455c3` resta il riferimento. La [candidata esaminata](https://github.com/LoreXaI/Revival-OS/blob/bbe81fd2526184ee6e5b05e430fc798c3a402d41/wiki/docs/testing/h3-191.md) comprende i servizi di combined-8 `464d73db`, poi RC2 `67d1d758`. Le catture storiche precedono questi aggiornamenti. I costi [OPT-03/04](opt-04.md) e la [quiete RC2](sim09.md#h3-rc2) non forniscono una durata continua di blocco del core. Nessuna nuova prova sul NAS, ricompilazione o variazione a RAID1-READ.

## Serve una patch per servizio?

Per osservare l'arrivo di byte o intervenire sulla formazione della domanda storage esistono punti comuni. Per distinguere l'operazione occorre una decisione dove il protocollo è già stato interpretato. La [mappa verificata](https://github.com/LoreXaI/Revival-OS/blob/a484a4d0ab26b33f9c5cce8d128e2b81f3dc1b89/tools/kirkwood-sim/tcpcredit/admission/PATHS.md) riporta i chiamanti e le eccezioni.

| Ingresso Linux 6.12.119 | Informazione utilizzabile | Limite |
| --- | --- | --- |
| `net/ipv4/tcp_input.c:5277` · tcp_data_ready | Byte TCP disponibili secondo la soglia oppure fine socket, prima del normale risveglio | Ricezione e stack già impegnati. Una notifica può coprire più richieste o una frazione. SUNRPC usa svc_data_ready e accoda il trasporto. Nessuna attesa in questo contesto. |
| `kernel/sched/core.c:4155` · try_to_wake_up | Task della connessione eventualmente risvegliabile | Un worker già attivo può proseguire senza un altro risveglio. Il PID non rivela il lavoro. |
| `fs/read_write.c:448` · rw_verify_area | File, verso, quantità e posizione se disponibile prima di molte operazioni read, write, iter, sendfile e NFSD splice | Verifica di accesso, senza classificazione applicativa. Non copre mmap e può intervenire a decifratura già eseguita. Non trattenere qui worker, lock o I/O dovuto. |
| `mm/filemap.c:2536` · filemap_get_pages | Pagine presenti, mancanti e marcatori sul percorso ext4 buffered e splice | Utile per il solo anticipo supplementare. Restano fuori DIO puro, tmpfs con percorso proprio, scritture e richieste senza accesso a file. |

La H3 ha HZ100, PREEMPT_NONE e tick periodico. Mancano BPF_SYSCALL, KPROBES, FANOTIFY, SECURITY, CGROUPS, NET_SCHED e timer ad alta risoluzione. La disponibilità del BPF classico non rende installabile un classificatore applicativo eBPF. Anche con un nuovo hook, una connessione persistente non coincide con una richiesta.

* **NFSv3 TCP.** Dopo il record RPC, nfs3proc dispone di handle, offset e quantità. Una WRITE ha già impegnato la ricezione del payload. Due worker, 256 KiB massimi. Una sospensione può sottrarre metà del servizio. Preservare COMMIT e avanzamento.
* **HTTP.** ReadyMedia conosce l'intervallo prima di send_file. Lighttpd statico può invocare di nuovo sendfile nello stesso turno. HTTPS richiede anche il percorso TLS. Una connessione aperta da sola non distingue elenco e trasferimento massivo.
* **Samba.** Per SMB cifrato la lettura diventa riconoscibile dopo decifratura. Il ponte S1 di risposta vede una READ idonea prima di cifrarla, a dati già recuperati. Intervenire sull'invio può lasciare intatto quasi tutto il lavoro precedente.
* **Decisione comune più piccola.** Il kernel chiama già cond_resched prima dei lotti buffered e splice. Non garantisce il turno a un particolare lettore. A un marcatore si potrebbe rinunciare solo a un supplemento ancora da emettere, per la singola decisione e con ritorno nativo al campione successivo. Nessuna scansione degli inode. [03B](raid1-read-03b.md) e [03C](https://github.com/LoreXaI/Revival-OS/blob/6b7ffb755453a87fcba8f433d2cdf6e2d044fb03/wiki/docs/testing/raid1-read-03.md) mostrano il costo dei marcatori e delle rinunce all'allocazione. Non rimuovere anticipo necessario o già concesso.

## Nelle pause fisiche si ferma anche RX?

[GE0, scheduler e limiti del ring](evidence/tcp-credit-03/v1/physical.json). Due COPY OBS da 256 MiB GE0 in DIAG v2, H3 RX128/TX512, moderazione 250/0 µs, sonda 704 ABI 2 senza eventi persi. Fra primo e ultimo completamento da 64 KiB sul tempo monotono del NAS, 4.095 intervalli ciascuna. COPY misura l'avanzamento senza confrontare ogni byte.

| Indicatore | COPY 1 | COPY 2 |
| --- | ---: | ---: |
| Bordi in ns | 1394610575055–1396910627860 | 1407527717045–1410479257300 |
| NET_RX | 12.673 | 12.625 |
| Massimo NET_RX in µs | 332,970 | 338,090 |
| Intervalli applicativi da 1,6 a meno di 2 ms / almeno 2 ms | 3 / 10 | 4 / 73 |
| Attese pronte preliminari nelle stesse classi | 0 / 18 | 2 / 70 |
| Attese pronte corrette | 0 / 10 | 2 / 70 |
| Attesa pronta massima in ms | 10,099 | 20,115 |
| Da uscita a nuovo ingresso NET_RX nelle stesse classi | 0 / 3 | 7 / 85 |

Il controllo iniziale contava otto risvegli del lettore **mentre era ancora in esecuzione**. Nei presunti intervalli d'attesa il lettore completa 68 blocchi. La ricostruzione verifica identità ai marcatori, switch, stato e wake. Lo stato 0 rende il task pronto dall'uscita, lo stato 1 richiede il risveglio. Nessun flag di preemption negli switch interessati. Il sonno massimo è 207,170 e 318,750 µs.

Restano 90 intervalli applicativi lunghi e **82 vere attese pronte lunghe** distribuite in altrettanti intervalli distinti. Tutte le 82 contengono ingressi NET_RX. Per le due da 1.841,020 e 1.828,190 µs si contano sei ingressi ciascuna e 631,300 e 703,015 µs inclusivi. Il silenzio più lungo è inferiore a 491 µs in entrambe. In 64 delle 82 attese ci sono anche tratti senza NET_RX da almeno 1,6 ms. Non conosciamo gli arrivi in quei tratti. Gli incrementi di discard, overrun, errori RX, drop softnet e squeeze nelle due dosi sono nulli.

Nel solo pilota separato S9 da 16 MiB, escluso dalla graduatoria per stderr nel preambolo, **250 delle 801 azioni NET_RX non trattano descrittori RX**. Tra i marcatori si contano 844 poll, 11.514 RX e altrettanti reintegri. Il massimo IRQ → poll su 588 coppie selezionate nell'intera cattura è 85,490 µs. ETH-06 F2.5 su P4 a 4,008 MiB/s dà 3.376 poll, mediana 42,340 µs, p99 211,035 e massimo 284,270. Nessuna trasposizione delle due catture alle COPY lunghe.

Con una trama ogni 12,304 µs la capacità da vuoto senza drenaggio è 1,575 ms. In 1,8 ms da vuoto il calcolo discreto dà 18–19 scarti senza servizio, zero con otto reintegri ogni 250 µs. Con 64 descrittori già indisponibili e lo stesso servizio ne dà 30–31. Partendo da 112, con 32 per turno, ritardare il refill di un turno porta da 4–5 a 24–25. Sono ipotesi, la moderazione non garantisce il periodo. Il blocco totale periodico rimane uno stress sintetico.

## Quale tempo di recupero è trasferibile?

[Eventi, direzioni e fonti](evidence/tcp-credit-03/v1/prior.json). Nella READ 47 il NAS trasmette. Sul Ryzen i buchi da 9, 9 e 12 MSS precedono il primo riempimento di 2,294825 ms dal primo salto. Primo SACK a 6,570 µs, ultimo riempimento a 2,681479 ms. Dopo la coda restano esposti 387,464 µs. Il picco di 15 eventi in 100 µs del prefisso è eguagliato o superato in tutte le altre 48 READ.

Nella direzione inversa il blocco 189 ha già ricevuto l'originale. I 376 B tornano dopo 3,947170 ms e il driver vede l'ACK cumulativo 45,105 µs più tardi. In GE1 su dodici dosi si contano 279 repliche e 279 DSACK socket, 311 sonde globali e zero RTO. La differenza fra contatori non identifica sonde con dati nuovi. Restano distinti i 30 errori RX storici e B2 con 526 repliche e un RTO. [SIM-07C](sim07c-meccanismi.md) distingue riordino, copia superflua e perdita. [MEM-04](mem04.md) ricorda il costo del drenaggio. Nessun episodio fornisce un timer universale di perdita reale in RX. Non si combinano gli orologi del Ryzen e del NAS.

## Quanto anticipo cambia davvero gli arrivi?

[Confronti appaiati per fase](evidence/tcp-credit-03/v1/doses.csv) e [sintesi](evidence/tcp-credit-03/v1/summary.json). Ripresa del mittente guidato dagli ACK di 02B con riscontri aggregati, SACK completo, margine di riordino, cwnd semplificata, sonda di coda e timeout. Mancano il motore completo dei timer Linux, PRR e la dinamica CUBIC. Verificata uguaglianza di tutti i campi originari di REF, ideal e gate sul blocco totale. I controlli fissi da 1, 5 e 20 ms conservano la sensibilità iniziale.

Il [piano](https://github.com/LoreXaI/Revival-OS/blob/67bc836f/tools/kirkwood-sim/tcpcredit/admission/PLAN.md) separa giudizio ordinario di 02B, protezione da scarti e giudizio di ammissione. Si usano 8 MiB complessivi, traguardi da 64 KiB, 144 richieste concorrenti da 25 µs ogni 400 µs, una trama da 12,304 µs per slot e 120 µs per tratta. Prima domanda di fondo a 20 ms più la fase, poi ogni 8 ms fino a 55 ms. Fasi 0, 193, 1.600 µs. A fase fissa gli eventi esterni non cambiano. Il credito modifica gli invii attraverso gli ACK e il bordo già concesso resta valido.

### Prima raffica

Nel caso estremo di 1.800 µs senza drenaggio, REF con ACK normali scarta 35, 29 e 29 trame nel primo periodo. **1,25 ms è il minimo preavviso C2 riuscito sulla griglia** in tutti e tre i casi. Con 1 ms restano scarti. Non interpolare la soglia. Il rilascio del lavoro locale garantisce soltanto 0 ms e la fine del primo poll pieno arriva successivamente.

A fase zero il primo scarto REF è a 21,458176 ms. In ogni confronto sotto, al momento della decisione risultano ancora 11 trame sul percorso verso il NAS. Tempi in ms sullo stesso asse sintetico.

| Azione | Decisione | Prima offerta diversa | ACK al peer | Primo invio diverso | Primo arrivo diverso | Scarti |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Gate | 22,196416 | 22,196416 | 22,319456 | 22,504016 | 22,639360 | 35 |
| C2 al rilascio | 20,000000 | 22,196416 | 22,319456 | 22,504016 | 22,639360 | 35 |
| C2 con 1 ms | 19,000000 | 19,095808 | 19,218848 | 21,396656 | 21,532000 | 6 |
| C2 con 1,25 ms | 18,750000 | 18,788208 | 18,911248 | 21,113664 | 21,249008 | 0 |

Il mittente può continuare a spendere credito già ottenuto anche dopo il riscontro. Il caso senza scarti peggiora il p99 del lettore da 2,830 a 2,978 ms. A fase zero vince per protezione solo il punto con 750 µs di anticipo, a 193 µs nessun punto. Quella di ideal è una politica specifica, senza valore di ottimo globale.

### Perdite successive

Nel controllo favorevole con ACK trattenuti da 20 a 32 ms, fase zero, la seconda raffica inizia a 37,391856 ms. Gate modifica gli arrivi da 32,691728 ms e lascia 35 scarti anziché 70. Il [supplemento sul bordo temporale](https://github.com/LoreXaI/Revival-OS/blob/91f71e66/tools/kirkwood-sim/tcpcredit/admission/REVIEW.md) estende il controllo perché il punto a +3 ms funzionava ancora. Pubblicando C2 a 34 ms il primo arrivo diverso è a 37,071952 ms. A 35 ms è a 37,908624 ms e tutti i 70 scarti rimangono. Su sei condizioni con attesa ACK la decisione più tardiva provata che azzera gli scarti successivi cade 13–14 ms dopo il primo rilascio. La spaziatura di quattro slot fra ACK può conservare il calo degli scarti ma cambiare il segno del beneficio di servizio. Il NAS non sa se i riscontri futuri saranno trattenuti.

Sul medesimo stress il [controllo tardivo dei lotti](evidence/tcp-credit-03/v1/late.json) cambia soltanto la prima attività modificabile. Per prevenire la prima raffica occorre dividere il primo lotto prima di impegnare il core. Per la seconda, nei sei casi con ACK trattenuti basta ancora il terzo lotto a +16 ms. Il quarto a +24 ms arriva tardi. Il solo rinvio di 400 µs non azzera la seconda raffica in alcuna delle sei condizioni. È una verifica esplicativa posteriore alla riserva.

## Lavoro equivalente e servizio dell'utente

A fase zero il solo arresto del lettore per 10 ms lascia 11 poll, 236 trame servite nella pausa e zero scarti. Impedendo a RX i primi 900 µs si hanno 8 poll, 235 trame e zero scarti. Con i primi 1.800 µs impediti si hanno 6 poll, 235 trame e 35 scarti. Le tre pause massime fra traguardi sono uguali (10,397 ms). Isolamento dei meccanismi, a domanda CPU diversa.

Per giudicare l'efficienza si ripristinano invece **gli stessi cinque lavori da 1,8 ms**. Esempio di produttore facoltativo è una verifica locale già accodata, prima di acquisire risorse per il prossimo blocco. Nella candidata rTorrent la coda HashCheckQueue arriva al digest dopo l'acquisizione del chunk. Non aspettare con il chunk o il motore già impegnati, non saltare la conferma software o alterare l'esito. Le durate sono sintetiche, non misure di rTorrent. Si distinguono blocco completo, possibilità di servire RX a metà, e normale precedenza ai poll pronti. In quest'ultimo caso il lavoro locale richiede più tempo di parete. Con ACK normali la sola precedenza intermedia o normale azzera gli scarti nelle tre fasi.

Il confronto concede un solo rinvio di 400 µs se la coda contiene dati, oppure lo applica incondizionatamente. Le due scelte coincidono in tutta la riserva. Un'altra variante divide il lavoro in parti da 300 µs, dando fra le parti una possibilità a una richiesta interattiva e a una copia già pronte. Questo arbitraggio è ottimistico fra processi separati. Alla fine si richiedono tutti i byte letti e confermati, tutte le risposte interattive e tutto il fondo completati. Nessun vantaggio viene assegnato alla sola riduzione della coda a 55 ms.

Per l'ammissione servono un miglioramento oltre due slot nel p99 o massimo di almeno un servizio in primo piano e nessuno scarto aggiuntivo. Si proteggono durata complessiva, prima copia, primo traguardo, fine, p99 e massimo di ciascun lettore e prima risposta, fine, p99 e massimo del concorrente, con tolleranza 24,608 µs. Ogni lotto deve concludersi entro un periodo dall'arrivo. La revisione indipendente prima della riserva ha aggiunto la verifica per singolo lettore e la fine del concorrente. Tutti i campi di prestazione già confrontati sono rimasti identici.

| Scenario, servizio RX normale | Vittorie ammissione su 3 a costo nullo | Δ p99 lettore | Δ p99 interattivo | Δ fine complessiva |
| --- | ---: | ---: | ---: | ---: |
| 1.800 µs ogni 8 ms, un lettore | 1 | −824 µs | −880 µs | +24,608 µs |
| Riserva 1.350 µs ogni 6 ms, uno | 0 | −185 µs | −542 µs | +36,912 µs |
| Stesso carico, due | 2 | −12 µs | −466 µs | +12,304 µs |
| Riserva 2.100 µs ogni 11 ms, uno | 0 | −861 µs | −1.200 µs | +49,216 µs |
| Stesso carico, due | 1 | −861 µs | −727 µs | +36,912 µs |

Mediane dei delta entro fase per il frazionamento, peggiore p99 fra lettori. L'escursione REF nelle tre fasi ordinarie è 24,608 µs sulla fine, 49,216 sul p99 del lettore e 111,216 su quello interattivo. La variazione di fase è una sensibilità deterministica, non una replica fisica indipendente. A fase zero l'ultima risposta interattiva slitta di 159,952 µs pur migliorando il suo p99. Il giudizio ordinario storico sulla coppia 0/193 premia il frazionamento ideale, ma l'ammissione più completa lo respinge in entrambe le fasi.

La [riserva congelata](https://github.com/LoreXaI/Revival-OS/tree/2acd435e/tools/kirkwood-sim/tcpcredit/admission) usa fasi 313, 981 e 2.053 µs. Con due lettori aggiunge 3.000 ns/KiB di pressione di copia durante il carico. Zero scarti già in REF. Il frazionamento a costo nullo passa 3/12 coppie, con 5 µs ipotetici per decisione **0/12**. Il massimo tempo di risposta del fondo passa da 3,785 a 5,323 e 5,508 ms, sempre entro il periodo. Il solo rinvio condizionato passa 2/12 a costo nullo. Non resta una giustificazione per combinare TCP e ammissione, apprendere una soglia o introdurre polling. Con stato ignoto o lavoro obbligatorio mantenere sempre l'esecuzione nativa.

## Decisioni e riproduzione

* **TCP e guardia globale** · Archiviare. Manca preavviso dimostrato e la prima raffica del modello non è attestata sul NAS. Una futura osservazione minima, solo se motivata da scarti reali, sarebbe una cattura breve sullo stesso asse con domanda attestata, rilascio del lotto, lettore, S1/S9 e disponibilità DMA o delta degli scarti ai bordi. Deve mostrare margine prima degli scarti, oppure una seconda raffica dopo il tempo di attuazione.
* **SCHED-01** · Conservare come ipotesi il frazionamento alla fonte senza modifica TCP. Il punto utile è prima del prossimo lotto. Il produttore paga più latenza e passaggi. Richiedere coda già divisibile e progresso protetto. Se il vantaggio scompare con il costo di cessione o peggiora la fine del servizio, conservare REF.
* **Nella 1.91** · Usare le verifiche di ingresso già presenti, senza tempi d'attesa aggiunti. Revival Media controlla protezioni e carico prima di USR2 e può abbassare la priorità dello scanner prima di SQLite. Un veto termina la richiesta di lavoro e lascia la rivalutazione al tick ordinario. La manutenzione dispone di admission_reason e ready_after_quiet. La coda host vuota non esclude un autotest SMART interno. Nessun rinvio di termica, protezioni, recupero o sincronizzazione dovuta.

[Manifesto](evidence/tcp-credit-03/v1/manifest.json) e [impronte](evidence/tcp-credit-03/v1/SHA256SUMS.txt). Sono 441 dosi lead, 147 work e 84 reserve, oltre a 108 posizioni del controllo tardivo con estremi già noti. Nella tabella, arm numerico è l'anticipo C2 in µs rispetto al primo rilascio, negativo se successivo. first conta scarti del primo periodo, later quelli successivi fino a drenaggio. I tempi di segnale e catena sono in ns, flying conta trame inviate prima e non ancora arrivate, peak_queue è in byte. readers_ns riporta per flusso prima copia, primo traguardo, fine, p99 e massimo. remaining_55ms separa residuo in byte, richieste dovute e future e tempo CPU locale residuo. I suffissi 0 e 5 indicano i µs per decisione. Campi vuoti per eventi assenti.

Da tools/kirkwood-sim con gli oggetti Git delle revisioni indicate e CAND sul checkout 1.91 a `bbe81fd2` o ingressi identici. La replica pubblica coincide con quella dai grezzi privati HR e F2.5. Vedere [controllo dei grezzi](https://github.com/LoreXaI/Revival-OS/blob/a484a4d0/tools/kirkwood-sim/tcpcredit/admission/PHYSICAL.md) per gli archivi necessari. I rapporti si rigenerano senza rete.

```sh
d=$(mktemp -d)
e=../../wiki/docs/testing/evidence/tcp-credit-03/v1
python3 -B -m tcpcredit.admission.physical "$CAND" > "$d/physical.json"
python3 -B -m tcpcredit.admission.prior > "$d/prior.json"
for k in lead work reserve
do
    python3 -B -m tcpcredit.admission "$k" "$d/$k"
done
python3 -B -m tcpcredit.admission.extract "$d" "$d"
python3 -B -m tcpcredit.admission.late "$d" "$d/late.json"
for k in summary.json doses.csv physical.json prior.json late.json
do
    cmp "$d/$k" "$e/$k"
done
(cd "$e" && sha256sum -c SHA256SUMS.txt)
python3 -B -m unittest discover
python3 -B runner.py validate examples/sample
```
