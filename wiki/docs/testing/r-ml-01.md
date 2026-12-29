# Quando è utile cedere il core dopo un drenaggio RAID1?

Prosecuzione sperimentale in [R-ML-02 · Riuso e continuità su C4 e LDMIA](r-ml-02.md).

**R-ML-01 · laboratorio ARM926, Linux 6.12.119.** Il punto di decisione è locale al produttore del check. Le misure riguardano il guest, senza interventi sulla candidata 96 o sul NAS. [Origine del problema](raid1-opt-01-drenaggi.md) · [Confronto delle copie](raid1-opt-01.md) · [Indice](index.md).

**Esito della selezione congelata.** R resta il riferimento manuale. La regola appresa a un solo segnale non generalizza abbastanza per sostituirlo. Nessuna politica di cessione supera ogni confronto a 512 MiB. La pista successiva a maggiore rendimento informativo è il riuso dei buffer a 64 KiB, conservando il confronto C4 e la riserva di progresso. Il miglioramento nel guest giustifica ulteriori verifiche, senza promozione sulla 96.

La serie primaria comprende 180 fasi. Gli studi della cronologia, delle alternative creative, delle dimensioni originarie, della memoria e dei limiti MD sono separati. Mantengono la selezione a 512 MiB come verifica consumata. I dati PHY-01 hanno funzione di confronto esterno descrittivo. Tutte le nuove esecuzioni riguardano il simulatore locale.

## Che cosa dice il vuoto fra due richieste?

La [serie RAMP](evidence/raid1-opt-01/v6/samples.json) distingue la fine software di un BIO dal ritorno della chiamata e dalla verifica applicativa. In **98 dei 103** drenaggi di C4 durante il lettore, l'azzeramento del pendente MD cade fra fine BIO e ritorno della lettura. Un thread eseguibile può ancora avere lavoro da svolgere anche quando le code del volume appaiono vuote.

Abbiamo riesaminato l'intervallo dall'inizio del drenaggio alla ripresa del produttore. Le due colonne contano le occasioni con almeno una consegna **fra azzeramento e chiamata MD successiva**, sul totale delle occasioni della riga. L'ultima coppia restringe il gruppo senza nuovi completamenti agli episodi fra endio e ritorno.

| Condizione osservata | C4 | C4 + R |
|---|---:|---:|
| Nessun nuovo completamento ordinario durante il drenaggio | 1/38 | 46/54 |
| Almeno un nuovo completamento | 11/65 | 21/62 |
| Nessun nuovo completamento e lettura ancora da restituire dopo endio | 1/33 | 44/49 |

In R i primi due gruppi corrispondono esattamente agli stati 0 e 1 osservati in 116/116 occasioni. Nella serie C4 originale manca la maschera, quindi si usa soltanto la cronologia dei completamenti. L'assenza di progresso è un indizio di domanda CPU **nel lettore sincrono continuo**. Può anche accompagnare fine carico, attesa esterna o intervallo volontario. Manca l'identificazione del consumatore. Le traiettorie dipendono dalle decisioni precedenti, perciò la differenza fra 1/38 e 46/54 non stima l'effetto causale della singola cessione.

Nel [misto v10](evidence/raid1-opt-01/v10/writers.json), diretto con fsync ogni otto al ritorno, READ porta il termine applicativo da 241,048 a 222,169 ms rispetto a R. Il rendimento sale dell'8,50% a **tre cessioni per entrambi**, ma i drenaggi passano da 19 a 23 e cambia l'ordine nella serie. Il dato storico non contiene la posizione dei tre eventi. Sul buffered con la stessa cadenza il filtro aveva invece perso il 9,38 e il 5,80% nei due ordini. Entrambi i segni sono conservati come precedenti.

## Come si distinguono barriera, domanda e costo del check?

La 0008 corregge la contabilità. La 0009 conserva la soglia 4 × 64 KiB, verificata a finestre di 128 KiB. La decisione sperimentale interviene soltanto **dopo** che MD ha riconosciuto contesa e atteso il drenaggio a zero. Si rileggono i contatori senza consumare i riferimenti della 0009. L'azione concede zero o una sola opportunità tramite `yield()`. Nessun ciclo di attesa, nessuna dipendenza dal destinatario o dal successo della cessione. Restano valide le [avvertenze dello scheduler](https://github.com/gregkh/linux/blob/v6.12.119/kernel/sched/syscalls.c#L1441-L1468). La [classe fair](https://github.com/gregkh/linux/blob/v6.12.119/kernel/sched/fair.c#L9103-L9140) può cambiare la scadenza virtuale del produttore. Il [precedente Netlink](https://github.com/gregkh/linux/blob/v6.12.119/net/netlink/af_netlink.c#L1549-L1553) illustra la cessione facoltativa dopo congestione.

Il guest sintetico UP usa due membri sani, RAID1 1.0, senza bitmap. La nuova decisione richiede ACTION_CHECK, livello 1, due dischi, volume presente e assenza di degrado o interruzione rilevata. Il ripristino del guest scarta tutti i dispositivi temporanei. Gli altri percorsi non usano la decisione. Il controllo finale comprende repair, riassemblaggio in sola lettura, impronta del contenuto di riferimento ed e2fsck. Il controllo con maschera nulla paga le osservazioni e omette sempre la cessione. Le [prove di mancata cessione v10](evidence/raid1-opt-01/v10/summary.json) restano separate. La variante strumentata di md.c non costituisce una patch pronta per H3.

Ogni fase verifica 130.944 settori logici, cioè 1.023 blocchi da 64 KiB nella regione finale. Cambia la posizione iniziale tramite sync_min. La [barriera RAID1](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid1.c#L970-L1141) lascia passare le letture salvo freeze. Le scritture possono fermarsi e le richieste ordinarie possono a loro volta trattenere il produttore. Una soglia interna RESYNC_DEPTH raggiunta durante raise_barrier è distinta dal rilevatore 0009. Le attese sono tempi di parete, inclusa la ripresa del thread. Non vanno sommate alle latenze applicative.

FIEMAP verifica le posizioni sul volume prima e dopo l'inizializzazione. Su ARM32 l'[indice](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid1.h#L212-L217) usa i dieci bit alti del prodotto a 32 bit fra numero della regione da 64 MiB e 0x61C88647. La prima collisione fra regioni distinte è 6 e 616, indice 298. Nessuna collisione fra le prime otto. Le prove fino a 512 MiB non esercitano alias lontani. I conteggi di scrittura includono anche metadati e journal. I job sono su extent disgiunti dello stesso inode, con cache e journal condivisi.

## Come confrontiamo le politiche?

Il valore `bits` comprende progresso di settori sul volume (1), I/O pendente sul volume (2) e progresso su altre partizioni (4). Lo stato esteso x aggiunge un segnale di lettura corrente o nuova dall'ultimo campione (8) e scrittura in volo (16). Il controllo ZERO testa **(x & 7) == 0**. R cede se bits è diverso da 1. READ aggiunge a R il requisito di lettura. C4 prosegue sempre. I campioni non sono atomici fra contatori e non osservano direttamente pagine sporche ancora in RAM. La lettura di contatori e il percorso RCU sono comuni anche alle regole che potrebbero evitarli.

Le otto espressioni di [ricerca offline](evidence/r-ml-01/v1/choice.json) sono state definite prima della selezione. Si confrontano intere sessioni a ciclo chiuso. I due ordini invertono sia le politiche sia i carichi. Nessuna divisione casuale degli eventi. Si scartano le regole dominate in addestramento separatamente per manuali e automatiche. Si minimizza poi il rischio peggiore fra addestramento e selezione, penalizzando ogni segnale di 0,25 punti. Il rischio pesa per tre quarti il risultato medio e per un quarto il caso peggiore. I tempi fino all'ultimo job, tempi incluso check, tick occupati, p95 e massimo del primo lettore hanno pesi 30, 25, 15, 20 e 10%. La verifica finale include anche il secondo attore.

Il criterio per sostituire i riferimenti richiede in ciascun ordine almeno +5% di rendimento applicativo oppure −5% di p95, senza perdite superiori al 5% sulle altre grandezze e al 10% sui massimi. Si richiede almeno uno stato con azione diversa nel supporto osservato. Ogni job trasferisce 8 MiB in 64 operazioni da 128 KiB con verifica dei byte o fsync. Il p95 è il quarto valore più alto. Il tempo dei job comprende l'avvio, gli intervalli individuali partono dal ciclo di I/O. Il tempo totale include il controllo finale di idle, campionato a 10 ms. I tick occupati del guest comprendono tutti i lavori. Con due job, tick × 10 / 16 dà ms CPU globali per MiB applicativo, tick × 10 / 63,9375 per MiB logico verificato. Il denominatore va mantenuto costante. Nessuna somma fra byte MD e byte applicativi.



## Che cosa cambia quando si spostano i file?

Nelle 24 fasi del primo pannello a 256 MiB il check copre la quarta regione, indice 149. Con i job a 204 e 216 MiB si osservano **71 attese su 704 ingressi di scrittura** (136,542 ms sommati fra otto fasi). A 40 e 52 MiB, indice 0, si osservano **zero attese su 704**. Il lettore attraversa 228 volte un indice attivo nella prima configurazione senza attendere. Le scritture comprendono il journal. Sul lato del produttore, 27 dei 1.267 rallentamenti a indice coincidente incontrano richieste ordinarie pendenti, i rimanenti 1.240 la profondità interna. Le 1.094 attese lontane riguardano la profondità. Qui si spostano entrambi i job. Per isolare i due fattori servono le quattro combinazioni nel test.

Il malus **può apparire anche senza attese sulla barriera delle scritture**. Lontano, R contro C4 porta il tempo complessivo da 525,13 a 554,59 ms all'andata e da 543,14 a 543,03 ms al ritorno. Nella stessa regione passa da 530,63 a 546,77 ms e da 547,17 a 542,56 ms. Il segno cambia. Sul volume piccolo anche metadati e dati ricadono nell'unica regione. Il nuovo protocollo usa lo stesso inode, blocchi ext4 da 4 KiB, journal da 4 MiB e working set effettivo fino a 16 MiB. L'estensione del volume non aumenta automaticamente la pressione della page cache.

## Dove cade il prossimo drenaggio?

Un blocco ammesso vale 128 settori. Se non ci sono salti, dopo uno zero il pendente non può superare il nuovo lavoro ammesso. Con D4 il rilevatore lascia passare la prima finestra di **due** blocchi e può osservare contesa alla seconda soltanto se restano almeno 512 settori pendenti. A distanza di quattro blocchi esatti questa condizione implica che nessuno dei quattro sia ancora stato sottratto dal contatore in quel punto. Al successivo ritorno dal drenaggio, invece, l'intera dose è completata al livello logico. Né la finestra né la soglia determinano il numero di comandi o di IRQ.

Il [ricalcolo delle 48 fasi storiche](evidence/r-ml-01/v1/prior.json) considera due ritorni consecutivi da drenaggio entrambi nella finestra del lettore. Nel RAMP C4 nativo con D2 il primo controllo effettivo avviene a due blocchi in 110/110 intervalli, ma solo 40 finiscono a due. Con D4 il primo controllo è a quattro in 98/101, il drenaggio a quattro in 63/101. Con R a D4 si passa a 110/114 e 102/114. Delle 54 cessioni, 53 hanno successore interno, 46 trovano il BIO già completato alla ripresa e 40 includono ritorno dalla lettura, verifica e nuova presentazione prima del termine dell'azione. **39/40** di queste sequenze portano a un nuovo drenaggio a quattro blocchi, solo **16/40** a un'altra cessione. Questo confronto usa i tre bit storici.

Sui due ordini a 256 MiB, nello stato esteso x=0, **29/32** transizioni dopo cessione tornano al drenaggio dopo quattro blocchi contro **2/34** senza cessione. Otto casi terminali esclusi in ciascun gruppo. Dei 34 senza cessione, 25 arrivano al drenaggio dopo dieci blocchi. Con I/O in corso sono 198/202 a quattro blocchi, di cui 110/110 senza cessione e 88/92 con cessione. Nessuna transizione più corta. Il rapporto 15,4 fra le due proporzioni nel vuoto è descrittivo, condizionato all'esistenza di un successore e a politiche diverse. Il segnale esteso x=0 richiede anche assenza di lettura recente e di scrittura pendente. La regola ZERO ignora questi due segnali.

Le [tracce con cronologia](evidence/r-ml-01/v1/events.json) consentono di valutare l'ipotesi contraria. Con buffered, entrambi i job ancora attivi, x=0 e cessione, il lettore consegna entro due millisecondi in **12/13** ricontese a quattro blocchi e in **0/7** con distanza maggiore. Le deselezioni del produttore sono rispettivamente 13 e zero. A orizzonte di 10 ms la somma sulle finestre è 33 contro 8 consegne del lettore e 14 contro 7 dello scrittore. Le finestre possono sovrapporsi. Frenare automaticamente i ritorni brevi rischia di togliere servizio utile.

A numero di cessioni uguale, nello scenario diretto ZERO ne chiede cinque in ciascun ordine. La prima arriva a 111,87 e 21,94 ms, con cinque e tre deselezioni effettive complessive e termine dei due job a 259,00 e 229,26 ms. L'ultima cessione cade in entrambi i casi dopo il termine applicativo. L'ordine varia anche lo stato del sistema. [Confronti a conteggio fisso](evidence/r-ml-01/v1/timing.json) e cronologie non identificano l'effetto esclusivo dell'istante di cessione.

## La regola appresa supera R?

**No, sulla riserva a 512 MiB.** Conservare C4 come controllo senza cessioni e R come riferimento manuale, senza promozione generale. Il laboratorio ottiene una regola più corta, ma non una prestazione stabilmente migliore. Anche R può penalizzare un lettore intermittente. Con due lettori il servizio migliora in entrambe le direzioni, ma il check e il lavoro complessivo possono finire più tardi.

La scelta congelata prima delle prove a 512 MiB ha SHA-256 `521531648913d518fe73f46ecbf72325b027e8242c066e478a165c7e0f434bdc`. R minimizza il rischio manuale (0,75 contro 7,25 di C4, 5,94 di ZERO e 8,33 di READ). Fra le quattro alternative automatiche vince la maschera 0x55555555 con 6,48 contro 6,83 della seconda. La sua espressione è `!(x & 1u)`. Cede in assenza di progresso dei settori del volume dal riferimento della 0009 anche con I/O pendente. Cambia vincitore togliendo il misto della selezione. Tre alternative sono entro due punti. Nella verifica finale non si corregge la regola né si riapre la riserva.

| Confronto su 18 coppie | Superano tutti i criteri nella coppia | Servizio | p95 lettore | Massimo lettore | Fine complessiva | Tick |
|---|---:|---:|---:|---:|---:|---:|
| R rispetto a C4 | 7 | +5,06% | −7,51% | −5,79% | +1,67% | 0% |
| ZERO rispetto a C4 | 5 | +4,85% | −1,57% | −6,38% | +1,92% | 0% |
| READ rispetto a C4 | 5 | +3,60% | −4,92% | −6,73% | +1,10% | 0% |
| Appresa rispetto a C4 | 3 | +5,26% | +0,40% | −5,83% | +0,80% | +1,72% |
| Appresa rispetto a R | 2 | −0,32% | +3,94% | −1,04% | −0,26% | 0% |

Mediane delle variazioni appaiate, nove casi per due ordini. Ogni colonna ha la propria mediana. Solo 16/18 confronti fra appresa e R presentano una decisione diversa su almeno uno stato osservato. Nessuna alternativa supera contemporaneamente tutti i riferimenti in ogni caso. Il tempo del primo job è anche verificato a parte in `first_ms_pct` e `both_jobs_ok`. In ogni coppia il servizio confronta l'inverso del tempo dei job a dose costante. I due ordini sono controlli di sensibilità, non 18 repliche indipendenti dello stesso fenomeno.

Il lettore intermittente peggiora con R rispetto a C4 del 2,09 e 10,08% al p95. Con lo scrittore diretto vicino e il lettore lontano (40, 472), l'appresa rispetto a R cambia il p95 del −19,58% e +37,19%. Con buffered sugli stessi intervalli il p95 peggiora del 9,20 e 3,09%. Il segno del servizio passa da negativo in entrambe le direzioni per la scrittura diretta a −5,59% e +9,56% per buffered. Questo disegno mantiene fsync ogni otto richieste. Gli effetti di journal, worker e scritture ritardate non sono identificabili separatamente. La sovrapposizione con la barriera modifica le occasioni di attesa, ma non basta a predire il beneficio di una cessione. Non dedurre una politica diversa per il tipo di file a partire da questa inversione.

Le due esecuzioni preliminari a 256 MiB usano due impronte del worker, ammesse esplicitamente solo per la geometria esplorativa. Le coppie di apprendimento, selezione e riserva richiedono identità di binario entro ogni coppia. Due allestimenti falliti prima del carico per spazio insufficiente sul filesystem sintetico restano nel manifesto. A 512 MiB l'arena preallocata è stata ridotta da 490 a 482 MiB, lasciando invariati indirizzi FIEMAP, dose, piano e regole. Il controllo finale comprende 90 fasi valide.

## Una memoria del lavoro migliora il servizio?

L'[estensione a 64 MiB](evidence/r-ml-01/v1/distance.json) usa un kernel e una cronologia separati. Su 1.008 intervalli con successore, [881 hanno distanza di quattro blocchi](evidence/r-ml-01/v1/links.json). In tutti gli 881 il campione prima del nuovo drenaggio vale 512 settori pendenti. A distanza minima si osserva quindi il primo riempimento possibile della soglia. Con R le ricontese a quattro sono 237/260, senza cessione 194/240. La ricontesa non richiede una cessione.

- Sopprimere la cessione a distanza non superiore a quattro blocchi dalla precedente produce 249/277 intervalli a quattro. Nel misto buffered entrambi i job finiscono prima che con R (480 contro 499 ms, 450 contro 483 ms). Nel diretto peggiora il p95 in entrambe le direzioni (8,23 contro 6,66 ms e 9,18 contro 6,39 ms). Non basta il conteggio dei ritorni brevi.
- Rinviare la cessione di un blocco lascia il plug da zero a **due richieste in 52/52 casi**, con 128 settori logici attivi e senza callback. In 37 la CPU passa a un altro task. Il lavoro è già impegnato ma le due richieste sono ancora nel plug al momento della cessione. Mancano evidenze di un anticipo di servizio al disco in quel punto. I sonni nativi prima della barriera sono 30 per 462 ms cumulati nelle sei fasi, contro 21 per 361 ms con R. Il tempo totale del buffered sale da 672,84 a 685,47 e da 681,54 a 723,24 ms.
- I confronti riguardano lo stesso kernel con sonde. Il secondo binario non è un duplicato prestazionale del primo. Nessun vantaggio uniforme delle estensioni, nessuna giustificazione per un nuovo timer o per l'aggiunta di stato nella candidata.

## Dove si forma la richiesta finale?

Nel [bilancio per membro](evidence/r-ml-01/v1/aggregation.json) delle 180 fasi, 121.110 letture completate e 261.954 fusioni ricostruiscono 383.064 ingressi attesi, senza scarto in 360/360 membri-fase. Le letture dei job sono incluse nel controllo di dose. In 161 casi un membro legge esattamente i settori del check. In questi la media ponderata per richiesta è 222,36 KiB, con 21 medie di fase oltre 256 KiB. Al ritorno a 512 MiB con C4, buffered e fsync finale a 40 e 52 MiB, il membro C totalizza 199 letture e 824 fusioni, 329,005 KiB medi. I quattro blocchi di D4 non sono un tetto alle richieste. Fra R e C4 le mediane delle variazioni appaiate della dimensione finale sono −2,53% e −4,36% sui due membri (32 coppie ciascuno, incluse letture ordinarie). Fra C4 e REF sono +11,81% e +15,35%, solo due confronti fra avvii diversi.

Il [tentativo di fusione](https://github.com/gregkh/linux/blob/v6.12.119/block/blk-mq.c#L2959-L2978) può riuscire nel [plug](https://github.com/gregkh/linux/blob/v6.12.119/block/blk-merge.c#L1187) o nello scheduler prima di aggiungere una richiesta. [blk_add_rq_to_plug](https://github.com/gregkh/linux/blob/v6.12.119/block/blk-mq.c#L1375-L1400) verifica i 128 KiB della testa quando aggiunge una richiesta nuova. Con due code alternate, due richieste da 64 KiB possono crescere per fusione. Con una prima richiesta da 128 KiB la seconda coda può già provocare lo svuotamento. Contano anche limiti di segmento, sospensioni del produttore e vincoli delle code. Il plug di raid1d è separato. Il confronto delle copie precede la restituzione dei buffer e il rilascio delle barriere. La riduzione del costo può cambiare quando il produttore torna eseguibile e cosa riesce ad accodare. I soli contatori non localizzano il merge o il flush. Lo zero del campo in volo sul disco padre non dimostra lo zero sulla partizione.

## Quanto pesa la complessità delle regole?

Il [pannello supplementare a 192 MiB](evidence/r-ml-01/v1/creative.json) appartiene alla ricerca esplorativa. Rispetto a R, il solo progresso supera i criteri in 4/8 casi, il veto negli stati 11 e 27 in 1/8 e la richiesta di I/O pendente senza progresso in 0/8. Conservare i [risultati per carico](evidence/r-ml-01/v1/pilot.json). La [sintesi su traccia fissa](evidence/r-ml-01/v1/distill.json) non ricrea gli esiti di un cambio di decisione. Un diverso ordine di acquisizione potrebbe cambiare anche il valore dei segnali.

Il confronto simbolico e il controllo del codice ARM coprono i 32 stati per ciascuna delle otto regole, con 256 coppie fra maschera e stato per il selettore dinamico. Nel corpo compilato, escluso il ritorno, la regola sul solo progresso richiede due istruzioni, R e ZERO tre, READ cinque. Verificare il conteggio nel disassemblato allegato. Il caricamento dei contatori a monte ha un costo differente. Il confronto dei settori del volume con la baseline usa un riferimento già disponibile, I/O pendente richiede le statistiche del dispositivo e la verifica sulle altre partizioni attraversa i membri sotto RCU. I segnali aggiuntivi di lettura e scrittura richiedono altre letture e memoria del campione precedente. Uno stato esatto del consumatore o del writeback non è osservabile da questi soli ingressi. I rami che usano i contatori nativi ereditano i loro limiti di campionamento e riavvolgimento. Il confronto ARM verifica la funzione logica sul dato acquisito, non la coerenza di uno snapshot concorrente.

## Conviene aumentare il BIO originario di RAID1?

**Il bilancio isolato giustifica lo studio del costo per operazione. Aumentare una costante da sola altera la semantica dei mismatch.** I [dieci avvii di geometria](evidence/r-ml-01/v1/block_samples.json) coprono [46 fasi](evidence/r-ml-01/v1/blocks.json), ordini inversi e check a dose invariata. Il guest usa il controller SCSI emulato, 96 segmenti e 1.280 KiB di limite software, contro 128 segmenti sulla 96. Unità, profondità interna, numero di richieste finali e soglia del rilevatore sono grandezze distinte. Dati dei due ordini separati dalla barra.

| KiB × profondità interna | Riserva dati | BIO per membro | Letture sui membri | Fusioni | Tick occupati | Durata check isolato (ms) |
|---|---:|---:|---:|---:|---:|---:|
| 64 × 32 | 8 MiB | 1.023 | 742 / 638 | 1.304 / 1.408 | 42 / 39 | 469 / 416 |
| 128 × 16 | 8 MiB | 512 | 1.024 / 1.024 | 0 / 0 | 36 / 38 | 405 / 420 |
| 256 × 8 | 8 MiB | 256 | 512 / 512 | 0 / 0 | 27 / 21 | 348 / 343 |
| 128 × 32 | 16 MiB | 512 | 1.024 / 1.014 | 0 / 10 | 35 / 38 | 391 / 424 |
| 256 × 32 | 32 MiB | 256 | 512 / 512 | 0 / 0 | 31 / 29 | 346 / 354 |

A 128 × 16 si emettono meno BIO ma si completano più letture che a 64 × 32. Il caso è compatibile con lo svuotamento all'aggiunta della prima richiesta dell'altro membro. Le dieci fusioni a 128 × 32 al ritorno impediscono di affermare che le fusioni siano vietate. A 256 × 8 le letture finali hanno media di 255,75 KiB. La coda finale vale 192 KiB. In tutte le fasi la somma di letture e fusioni sui due membri concorda con il numero di BIO di sincronizzazione attesi più le 64 letture ordinarie quando presenti. Le scritture di metadati restano nei contatori. Il tempo dei controlli, del rilascio del pool e delle altre attività del guest contribuisce alla misura. I tick a 100 Hz sono una stima grossolana, specialmente per prove inferiori al secondo.

**La soglia 0009 resta 4 × 128 settori** a D4. Con pagine da 4 KiB la verifica ogni 256 settori in md_do_sync cade dopo due invii da 64 KiB o uno da 128 KiB. Un invio da 256 KiB la supera in un solo passo. Le varianti D8 e D16 conservano quattro unità piene da 128 e 256 KiB come soglia, rispettivamente 512 KiB e 1 MiB. Questo vincolo non fissa l'occupazione istantanea.

| Con lettore da 8 MiB | Distanze di 256 KiB fra drenaggi | p95 (ms) | Lettore terminato (ms) | Totale (ms) |
|---|---:|---:|---:|---:|
| 64 × 32 D4 C4 | 40 / 47 | 8,44 / 4,42 | 222 / 196 | 482 / 469 |
| 64 × 32 D4 R | 51 / 54 | 4,08 / 3,52 | 193 / 182 | 509 / 483 |
| 256 × 8 D4 C4 | 36 / 35 | 8,60 / 8,72 | 198 / 205 | 434 / 423 |
| 256 × 8 D4 R | 53 / 56 | 3,47 / 4,23 | 175 / 184 | 450 / 443 |
| 256 × 8 D16 R | 0 / 0 | 5,93 / 6,19 | 224 / 227 | 423 / 425 |

A 256 × 8 si completano **576 letture in ogni fase mista**, eppure il p95 cambia. Con R a D16 l'insieme termina prima che a D4 ma il lettore finisce dopo. A D4 con R il costo globale passa da 46 / 43 a 41 / 43 tick fra 64 × 32 e 256 × 8. Il risparmio CPU del 5% non si ripete in entrambi i versi.

### Quale granularità resta visibile al controllo?

Un solo byte diverso nell'ultimo settore dei primi 256 KiB dà **128, 256 o 512 settori** di mismatch nelle tre geometrie, sia in check sia in repair. All'ultimo byte del volume gli incrementi sono 128, 128 e 384. La prova storica con quattro differenze, una per intervallo da 64 KiB, restituisce 512 in tutti i casi. Avrebbe nascosto la regressione. Il contenuto divergente resta invariato dopo check e torna identico dopo repair. Le tre geometrie a finestra nominale costante hanno completato anche annullamento, nuovo check, rimozione del secondo membro, ricostruzione e rilettura dal solo sostituto. Il programma riassembla il volume e verifica il filesystem sintetico.

I [controlli e le impronte](evidence/r-ml-01/v1/controls.json) conservano due errori di lettura sintetici transitori su un membro per volta a 256 × 8. L'iniezione sul primo disco dà 512 settori di mismatch. Sul secondo con sync_min forzato ne dà 128. Segue un controllo pulito in entrambi. Nei rapporti statici GCC ARMv5TE a 64 KiB, process_checks è integrata in raid1d (240 byte). A 128 e 256 KiB il compilatore separa le funzioni, con 176 byte per raid1d e 208 poi 336 per process_checks. Questi valori non delimitano la profondità massima dello stack in errore o sotto interrupt. Il file incluso anche da RAID10 e il codice di RAID10 restano invariati. Il kernel sperimentale ammette D16 su RAID1. Non è una nuova qualifica delle altre personalità.


A 256 × 8 il controllo separato riconosce la bitmap interna. Sul volume con otto settori marcati da 136, il primo check dà 258 ingressi e zero mismatch. La marcatura sopravvive a due check. Si ricrea solo l'array sintetico prima della prova ext4. Con partenza a 130.944 settori, i primi due ingressi sono a 130.944 e 131.072, sugli indici 0 e 391. La ripresa dopo il limite di 131.584 porta a 257 ingressi complessivi, ultimo a 261.632. Sono verifiche circoscritte alla variante di geometria. Non coprono il riuso, il folio o il guasto permanente. Il manifesto distingue due tentativi esclusi, uno con argomenti della bitmap mal formati e uno che ha tentato senza successo la rimozione della marcatura tramite valore negativo. I due nuovi avvii usano fixture corrette e dischi effimeri.

## Un unico BIO può conservare il repair da 64 KiB?

**Sì come progetto, solo separando il trasporto dalla decisione per intervallo.** Un check su due membri legge due BIO da 256 KiB per avanzare di 256 KiB logici. Ognuno può descrivere 64 pagine da 4 KiB, anche discontinue. Quattro confronti logici su 16 pagine ciascuno possono usare C4 senza copiare i dati. Un risultato negativo in un quarto deve lasciare attiva la verifica degli altri tre. Una coda incompleta va conteggiata alla lunghezza effettiva.

Nel [percorso attuale](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid1.c#L2998-L3076) la stessa lunghezza alimenta vettori, contabilità e valore restituito a MD. [end_sync_read](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid1.c#L2038-L2054) riunisce i completamenti per membro. [process_checks](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid1.c#L2255-L2339) sceglie una sorgente leggibile, interrompe il confronto alla prima pagina diversa, addebita tutti i settori del r1bio per il secondario e usa bio_copy_data sull'intervallo. [sync_request_write](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid1.c#L2341-L2395) programma le scritture. Una differenza leggibile in check non richiede scrittura. Un errore di lettura può richiederla anche in check.

Tre soluzioni hanno garanzie e costi diversi.

1. Quattro BIO per membro e fusione nel block layer. È il controllo nativo. Ogni BIO conserva contesto di completamento, dimensione e stato. Un errore della richiesta può colpire più BIO. Restano preparazione e recupero dei quattro oggetti MD.
2. Una sola lettura grande per membro nel **check esplicito sano**, lasciando alla modalità repair e agli altri percorsi le unità originarie. Una barriera e un proprietario per lotto entro un unico indice, limite a fine volume, limite di sincronizzazione e primo cambio di validità. Per dati leggibili confrontare separatamente i quarti e contare i settori effettivi divergenti. Una maschera di quattro bit basta per i mismatch leggibili del singolo secondario. Non basta per gli errori. Un solo bi_status non localizza il danno. Con due errori su quarti diversi possono mancare due BIO completi pur esistendo una copia di ogni quarto. Servono risorse garantite e una risoluzione a 64 KiB prima di scegliere la sorgente o scrivere, compreso il caso senza copia valida. Una rilettura può incontrare uno stato diverso. Non dichiarare equivalenza sugli errori transitori.
3. Estendere anche il repair richiederebbe richieste di scrittura autonome sugli intervalli selezionati, riferimenti ai buffer fino all'ultimo completamento, gestione per membro di errori di scrittura, bad block, bitmap e sostituzione. Evitare di accodare quattro figli che acquisiscano ciascuno una barriera prima dell'invio del primo. Uno scrittore in attesa può trattenere la seconda acquisizione e dipendere dalla prima. Anche una barriera seguita da quattro put_buf ordinari sbilancerebbe i contatori. Usare un unico proprietario e un solo saldo del lavoro ammesso. [bio_chain](https://github.com/gregkh/linux/blob/v6.12.119/block/bio.c#L310-L341) richiede figli con callback e dati privati liberi e non ricostruisce quattro stati da uno.

L'[oracolo per due copie](evidence/r-ml-01/v1/pieces.json) enumera le decisioni per intervalli già risolti, incluse code da 1, 7, 8, 127 e 128 settori. Lo stato senza copia valida è un veto. L'oracolo descrive il risultato necessario e non esegue I/O. Non dimostra che Linux possa ricavare queste informazioni dal solo BIO aggregato. La soluzione 2 resta una proposta per un prototipo separato. I test sui blocchi grandi misurano il cambiamento meccanico senza attribuirgli questa semantica.

### Cosa riusiamo dal lavoro sui folio?

La [prima serie di Li Nan](https://lkml.iu.edu/hypermail/linux/kernel/2512.2/02309.html) e la [v3 dell'aprile 2026](https://lists.openwall.net/linux-kernel/2026/04/16/157) agiscono su un asse diverso. Il massimo logico resta di 64 KiB e il ripiego su un ordine inferiore può ridurre la lunghezza utile. Un folio può sostituire sedici pagine e la [modifica del confronto](https://lists.openwall.net/linux-kernel/2026/04/16/159) opera sulla lunghezza effettiva. Il 20% di riduzione del tempo riportato dall'autore riguarda resync e recovery su HDD. La variante richiede di verificare disponibilità di allocazioni di ordine 4, ripiego in frammentazione, mappatura diretta e supporto sync_folio_io assente nella nostra 6.12.119. Nessun vantaggio quantificato qui per check, C4 o Feroceon. Contare ordini ottenuti, tentativi falliti, costo di preparazione, chiamate e settori effettivi prima di confrontare le prestazioni.

## Quante allocazioni di pagina richiede C4 a blocchi da 64 KiB?

Il [pool RAID1](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid1.c#L145-L220) riserva 32 elementi. Ogni elemento prepara quattro slot inclusi i sostituti e, per il check richiesto, 16 pagine per slot. La [chiamata mempool_alloc](https://github.com/gregkh/linux/blob/v6.12.119/mm/mempool.c#L404-L470) tenta il costruttore prima della riserva. Alla restituzione una scorta già piena porta alla distruzione dell'oggetto. La riserva iniziale non è un limite alla memoria transitoria.

I [contatori del modulo C4](evidence/r-ml-01/v1/pool_samples.json) distinguono i due costi. Nelle sei fasi native ci sono 2.048 allocazioni iniziali di pagina e 65.472 durante il lavoro, esattamente **1.024 per MiB logico**. Il bilancio di chiusura include anche i put_page. Contiamo chiamate e riferimenti liberati. Non misuriamo direttamente gli accessi alla RAM né otteniamo la frequenza del Feroceon.

Il [confronto in ordini inversi](evidence/r-ml-01/v1/pool.json) aggiunge spazio una volta in init_resync tramite mempool_resize. Nei casi di riuso estrae con mempool_alloc_preallocated solo oltre i 32 originari. Altrimenti torna a mempool_alloc. È un esperimento con un solo prelevatore, un solo volume sintetico e nessun ridimensionamento concorrente. READ_ONCE seguito dal prelievo non costituisce una prenotazione atomica per più consumatori. Il ripiego nativo può ancora utilizzare la riserva in emergenza. Il rilascio, bio_reset, i puntatori privati, la proprietà, C4, le barriere e la geometria a 64 KiB restano quelli della versione strumentata di riferimento.

| Scorta oltre il minimo | Pagine iniziali | Riuso su 1.023 nel check isolato | Durata isolata (ms) | Tick isolati | Tempo totale con R (ms) | p95 con R (ms) |
|---|---:|---:|---:|---:|---:|---:|
| Nessuna | 2.048 | 0 / 0 | 304,53 / 301,94 | 29 / 29 | 421,78 / 383,38 | 4,31 / 3,02 |
| +32 senza riuso | 4.096 | 0 / 0 | 312,01 / 321,45 | 28 / 25 | 397,05 / 402,00 | 3,55 / 4,51 |
| +32 con riuso | 4.096 | 1.023 / 1.023 | 246,21 / 237,77 | 22 / 20 | 347,82 / 342,67 | 4,50 / 3,63 |
| +8 con riuso | 2.560 | 490 / 437 | 325,01 / 282,26 | 28 / 24 | 369,03 / 348,79 | 3,97 / 5,47 |

I 32 elementi aggiuntivi trattengono **8 MiB in più di pagine** fino alla chiusura, oltre a BIO e strutture. Con un massimo di 31 elementi attivi, il percorso nativo può arrivare a 63 elementi tra riserva e lavoro, quello con riuso completo a 64 complessivi. È una stima sulla capacità dei buffer osservata, senza misura del picco dell'intero sistema. I 2 MiB aggiuntivi per otto elementi non offrono lo stesso vantaggio ripetibile. La maggiore scorta da sola non spiega il miglioramento.

Con riuso completo e R il lettore termina in 173,01 / 166,22 ms contro 188,37 / 168,77, ma peggiora il p95. Senza R il p95 passa da 5,73 / 4,44 a 6,75 / 7,12 ms. Nel check isolato le letture finali salgono da 530 / 538 a 546 / 556. Il beneficio non richiede meno letture. È compatibile con minore lavoro amministrativo. La nuova disposizione delle pagine resta una variabile concomitante. Gli ordini della serie con blocchi maggiorati usano un altro kernel, moduli e sonde differenti. Non sottrarre direttamente i tick fra le due serie.

## La maggiore velocità spiega il costo per il lettore?

**Il malus sul p95 si attenua quando le velocità sono simili. Il rischio sulle pause massime rimane.** Nei [campioni delle otto nuove sessioni](evidence/r-ml-01/v1/matched_samples.json) la dose resta di 63,9375 MiB logici, il lettore diretto verifica 64 consegne da 128 KiB. Il [bilancio delle 104 fasi](evidence/r-ml-01/v1/matched.json) separa 48 fasi di allocazione, 28 con limite a 32 MiB/s, 16 a 16 MiB/s e 12 con meno contatori. A ciascun limite la scorta di 32 elementi oltre il minimo si confronta con il nativo nello stesso avvio. Il criterio di equivalenza richiede velocità effettive entro il 3% nei due ordini, a parità di carico e maschera. Per scegliere una variante servono anche almeno 5% di risparmio CPU, tempi e p95 entro +5% e massimo entro +10%. Nei dati `within3` e `passed` descrivono i due controlli separati.

La durata di ciascuna consegna va da subito prima della lettura alla fine della verifica dei byte. Il tempo del job parte prima dell'avvio di MD. La differenza fra job e somma delle consegne comprende avvio, 63 intervalli fra letture, controlli sysfs, deselezioni e, quando previste, pause. La precedente serie sul pool include invece questi tempi nel primo intervallo e fra le letture. Confrontare i p95 solo entro la stessa procedura.

### Che cosa succede a parità di limite?

A 32 MiB/s nominali le fasi continue raggiungono 44,38–48,86 MiB/s. La velocità effettiva comprende la partenza, le attese native quantizzate e la fine di un check breve. Nessun profilo entra nella fascia di equivalenza in entrambi gli ordini. La somma dei tempi delle letture continue cala in 6/6 confronti con il riuso, il p95 sale in 3/6. Al ritorno con R il job passa da 170,285 a 174,958 ms mentre le sole consegne scendono da 150,362 a 148,354. Il residuo cresce di 6,681 ms, con la regola appresa di 8,367 ms. Non si può attribuirlo tutto agli osservatori.

In ciascuna delle 12 fasi intermittenti con raffiche distanziate di 125 ms, le quattro consegne più lente cadono **tutte nelle prime 16 letture**. L'avanzamento medio del check non descrive l'esposizione effettiva del lettore. A distanza di 375 ms fra raffiche e limite di 16 MiB/s questo schema si indebolisce. Anche nelle fasi intermittenti tutte le consegne terminano mentre MD è ancora attivo.

### Che cosa resta a velocità effettiva comparabile?

A 16 MiB/s nominali le otto coppie rientrano nella fascia del 3%. Le sei con lettore coprono 18,81–19,39 MiB/s effettivi. La tabella riporta **nativo → riuso** nella stessa fase del disegno. La CPU è globale per MiB logico, le durate sono in ms. Le consegne escludono le pause.

| Decisione e ordine | CPU ms/MiB | Somma consegne | p95 | Massimo | Drenaggi |
|---|---:|---:|---:|---:|---:|
| C4 andata | 5,00 → 4,54 | 136,82 → 108,66 | 5,77 → 2,92 | 8,01 → 6,82 | 22 → 11 |
| C4 ritorno | 4,69 → 4,54 | 108,73 → 99,97 | 3,71 → 3,23 | 4,38 → 5,18 | 14 → 8 |
| R andata | 5,16 → 4,38 | 113,15 → 95,26 | 3,19 → 2,38 | 5,71 → 3,04 | 20 → 14 |
| R ritorno | 4,85 → 3,91 | 102,68 → 98,34 | 2,71 → 2,54 | 3,36 → 4,23 | 19 → 15 |
| Appresa andata | 5,47 → 3,91 | 111,04 → 104,45 | 2,85 → 3,16 | 8,38 → 3,75 | 16 → 14 |
| Appresa ritorno | 4,69 → 4,07 | 109,17 → 102,08 | 2,99 → 2,86 | 4,99 → 7,88 | 20 → 10 |

Il p95 migliora in 5/6 coppie, i drenaggi calano in 6/6. Con R si risparmiano 5 e 6 tick occupati, ma al ritorno il massimo sale di circa il 26%. I job durano fra 2,637 e 2,647 s, dominati dal ritmo imposto. In isolamento i tick passano da 25 a 20 e da 24 a 25. Nessuna combinazione supera l'intero criterio nei due ordini. Le differenze di periodo e di fase impediscono di attribuire il recupero del p95 al solo limite di velocità. Manca una prova continua lunga a parità di velocità e fase iniziale.

### Quanto dipende dai contatori?

Nel controllo libero senza i tre contatori per pagina restano le sonde per oggetto e quelle MD. Il riuso abbassa i tick e la durata complessiva in tutte le sei coppie. In isolamento il tempo scende da 309,81 a 271,31 ms e da 303,73 a 249,08. Con R al ritorno si passa da 417,55 a 333,43 ms, ma il lettore impiega 213,83 ms contro 166,59. Il p95 sale da 2,73 a 8,95 ms e il massimo da 3,63 a 9,14. Non basta eliminare gli incrementi per pagina per far sparire il vantaggio CPU o il rischio per la continuità. Non si ricava un costo per sonda sottraendo avvii diversi.

### Serve un folio per slot?

La variante locale cambia solo l'allocazione. Ogni slot tenta un folio di ordine 4 oppure usa sedici pagine indipendenti. Il trasporto resta di 64 KiB, C4 opera sulle pagine. La serie upstream riduce anche il lavoro sui vettori e può ridurre la dimensione utile in caso di ripiego. Qui si isola un sottoinsieme del meccanismo. Il guest non esercita memoria frammentata di lunga durata.

| Profilo isolato | Durata andata / ritorno (ms) | Tick | Folio riusciti per fase |
|---|---:|---:|---:|
| Pagine native | 293,82 / 318,06 | 24 / 27 | 0 |
| Scorta +4 con riuso | 297,14 / 322,24 | 25 / 27 | 0 |
| Scorta +32 con riuso | 298,41 / 263,88 | 20 / 20 | 0 |
| Folio | 311,25 / 283,06 | 30 / 26 | 4.220 |
| Folio e riuso +32 | 250,77 / 243,81 | 21 / 19 | 256 |
| Folio e riuso +32 con ripiego alterno | 271,17 / 265,53 | 23 / 22 | 128 |

La scorta +4 costa 1 MiB e serve 246 / 314 prelievi in isolamento. Con +32 i 1.023 prelievi provengono dalla scorta. Un prelievo può essere il primo uso di quell'oggetto. Il costruttore prepara 64 oggetti iniziali. Nel ripiego alterno 128 dei 256 slot vengono indirizzati di proposito verso le pagine singole. Non sono fallimenti spontanei. Il contatore di ripiego li include. Tutti i riferimenti tornano al rilascio. La richiesta non forza recupero diretto, ma può restare attivo il recupero in background. L'esito del ridimensionamento del pool è controllato anche dai conteggi iniziali e finali. Il numero di oggetti può essere insufficiente anche dopo il ritorno della chiamata.

**Decisione.** Il riuso con pagine ordinarie resta la prima ipotesi da qualificare per semplicità. Folio e riuso insieme migliorano il tempo isolato in questo pannello, ma nessuna variante dell'allocatore supera tutti i criteri con il lettore nei due ordini. Il guadagno isolato del 19–21% del primo lotto non è una costante. Nessuna prova del riuso sotto pressione, con annullamento, errore, sostituzione o coda parziale. Le prove funzionali sulla dimensione dei blocchi non coprono questi percorsi del nuovo allocatore.

## Quali verifiche restano sul Kirkwood?

1. Priorità ad A e B per le repliche già previste con configurazione, regione di progresso, scheduler, limiti effettivi e osservatori abbinati. Prevedere che più di una composizione possa superare 128 KiB per richiesta anche senza cessione. Separare pre-GET, trasferimento, fine servizio e fine manutenzione. Nessuna attribuzione per esclusione alla sola cache o all'assembly.
2. Una futura verifica del riuso richiede prima una qualifica indipendente del modulo, della pressione di memoria, degli errori, dell'annullamento e della restituzione. Il solo profilo ordinario non espone i contatori del costruttore. Prevedere, per 64 KiB pieni, che il riferimento possa raggiungere 1.024 chiamate per MiB e che una scorta sufficiente le riduca almeno del 90% a regime. Contare successo, rilasci e massimo attivo per finestra con un riepilogo alla fine. Evitare record per pagina. Misurare separatamente il costo delle sonde.
3. Per ipotizzare un nuovo vantaggio applicativo richiedere 5% di CPU globale per MiB in entrambi gli ordini, tempi e p95 entro +5% e massimo entro +10%, anche a velocità effettiva entro ±3%. Conservare la scorta a bilancio nel tempo oltre al picco. Verificare due lettori, writer sincrono e buffered e SMB da RAM con trasferimenti validi e contenuto controllato. In assenza di velocità equivalente non concludere sul trasferimento della capacità. Interruzione alle condizioni di guardia, degrado, mancato progresso, differenze o errori. Rientro e riscontro su immagine di riferimento a cura di B. Nessuna autorizzazione di prova implicita.

Per SCHED-01 trasferire la distinzione fra lavoro ammesso, progresso dei dati, ritorno applicativo e costo dell'allocatore. Confrontare prima una regola senza storia e lasciare separati i risultati per servizio. Non assumere che la stessa azione sia utile con una domanda generata da scrittura. La campagna non misura SMB o NFS reali sotto queste nuove politiche e non include un modello temporale calibrato del controller Marvell. Per l'eventuale consolidamento su main, la responsabilità del trasferimento rimane a C con il coordinamento del laboratorio. La fonte immutabile del codice e i riferimenti di origine sono nel manifesto del ramo.

## Quanto può trasferirsi al Feroceon?

Il [bilancio fisico separato](evidence/r-ml-01/v1/physical.json) riprende i totali iniziali isolati di A senza usarli nella selezione. REF copre 1.722,1875 MiB logici, C4 3.471,75 MiB. Intervalli del volume e finestre diversi. La velocità passa da 35,976 a 70,236 MiB/s. La CPU globale scende da 27,790 a 14,209 ms/MiB. Rispetto al risparmio di 9,421 ms/MiB osservato nel solo confronto RAM restano circa 4,16 ms/MiB da spiegare. Le condizioni di esecuzione dei due confronti sono diverse. La sottrazione è una sensibilità, senza identificazione causale.

| Grandezza sui membri | REF | C4 |
|---|---:|---:|
| Letture completate | 29.006 | 28.101 |
| Fusioni contabilizzate | 26.112 | 82.995 |
| Letture più fusioni per MiB logico | 32,005 | 32,000 |
| Letture al secondo | 605,93 | 568,50 |
| IRQ storage al secondo | 605,77 | 563,71 |
| IRQ storage per lettura | 0,9997 | 0,9916 |
| KiB medi per lettura sui due membri | 121,67 / 121,59 | 252,83 / 253,25 |

Aumentano le fusioni per unità utile. La domanda iniziale è compatibile con 16 blocchi da 64 KiB per membro e per MiB logico. A parità ipotetica del resto, ogni lettura evitata dovrebbe recuperare circa **476 µs netti** per spiegare tutto il residuo. Evitare di sommare lo stesso risparmio come comando, completamento e IRQ. Il rapporto fra IRQ aggregati e letture offre poca evidenza a favore di una variazione della sola coalescenza delle notifiche. Non dimostra come siano raggruppati gli interrupt.

A 32 MiB/s effettivi il modello lineare restituisce 88,93 e 45,47 punti CPU. Verificare su identica regione nei due ordini, con limite e velocità raggiunta distinti, tempi del trasferimento SMB, pausa massima, lavoro MD fino al drenaggio finale, tick, fusioni e settori per membro. Scartare l'ipotesi di trasferibilità lineare se il costo per MiB cambia con la diversa aggregazione. Il costo osservato è globale, non è una misura dei soli thread MD. Acquisizione ai bordi e stop secondo le guardie di A e B. Prima distinguere REF e C4. La coppia C4 con e senza cessione resta subordinata a qualifica del modulo MD comune e autorizzazione indipendente. Nessun aggiornamento automatico di SIM-08, del firmware o dello scheduler.

Controesempio indipendente dal cambio di codice. Prima del GET, nell'[allestimento REF](evidence/raid1-opt-01/v9/observed.json) la dose è 1.045,3125 MiB, con 9.884 letture, 23.566 fusioni e 9.883 IRQ storage. La media è già 216,59 KiB con confronto originale. L'allestimento cambia osservatori, carico e regione. La dimensione delle richieste non identifica da sola la variante di confronto. Per R-ML-01 si mantiene il precedente riferimento, senza adattamento ai nuovi risultati di A.


Il [successivo confronto fisico di A](https://github.com/LoreXaI/Revival-OS/blob/e8a3ef30a066e8f44a91442676f592956c0eee53/wiki/docs/testing/raid1-opt-01.md#L314-L339) riapre la scelta del confronto a basso livello. LDMIA raggiunge 78,037 MiB/s e 12,768 ms CPU/MiB. Le letture medie passano da 253,04 a 251,53 KiB, le profondità da 2,37 e 2,47 a 3,49 e 3,57. Nel tratto interno comune raggiunge 76,87 MiB/s, senza estremi identici. Dei 1,441 ms/MiB di differenza rispetto a C4, il microbenchmark RAM ne suggeriva 0,499. I restanti 0,942 non sono attribuibili per sottrazione a una causa specifica. Manca l'ordine inverso. La taglia media simile non assicura distribuzioni uguali. Nessun moltiplicatore del riuso guest va applicato a questo risultato.

## Come rifare i confronti?

[Inventario e ricalcolo delle serie v6 e v10](evidence/r-ml-01/v1/context.json) · [Campioni e impronte degli ingressi](evidence/r-ml-01/v1/samples.json) · [Addestramento e selezione](evidence/r-ml-01/v1/train.csv) · [Bilanci a ciclo chiuso](evidence/r-ml-01/v1/summary.json) · [A parità di conteggio e a traccia fissa](evidence/r-ml-01/v1/timing.json) · [Cronologie separate](evidence/r-ml-01/v1/trace.json) · [Azioni](evidence/r-ml-01/v1/events.json) · [Disassemblato](evidence/r-ml-01/v1/arm.json) · [Manifesto dei sorgenti e delle console private](evidence/r-ml-01/v1/manifest.json) · [Impronte](evidence/r-ml-01/v1/SHA256SUMS.txt)

Dalla radice del ramo `experimental/r-ml-01`, con Python 3.11 e pexpect, senza rete. Le console servono solo per ripetere l'estrazione dai grezzi. I tempi dipendono anche dall'host. La ricostruzione delle immagini richiede gli ingressi privati elencati in `tools/r-ml-01/README.md`.

```sh
set -eu
cd tools/r-ml-01
E=../../wiki/docs/testing/evidence/r-ml-01/v1
(cd "$E" && sha256sum --quiet -c SHA256SUMS.txt)
python3 -B score.py replay "$E"
python3 -B learn.py "$E/train.csv" | cmp - "$E/choice.json"
python3 -B timing.py "$E/samples.json" | cmp - "$E/timing.json"
python3 -B witness.py "$E" | cmp - "$E/events.json"
python3 -B creative.py "$E" | cmp - "$E/pilot.json"
python3 -B distill.py "$E/samples.json" | cmp - "$E/distill.json"
python3 -B distance.py "$E" | cmp - "$E/links.json"
python3 -B physical.py "$E/physical.json" | cmp - "$E/physical.json"
python3 -B aggregate.py "$E" | cmp - "$E/aggregation.json"
python3 -B block_report.py "$E" | cmp - "$E/blocks.json"
python3 -B pieces.py | cmp - "$E/pieces.json"
python3 -B pool_report.py "$E" | cmp - "$E/pool.json"
python3 -B matched_report.py "$E" | cmp - "$E/matched.json"
python3 -B -m unittest discover
```
