# ALIGN-01 · Quale configurazione conviene per la 1.91?

[ALIGN-01B](align-01b.md) approfondisce le zero crescite da 128 KiB. Prima di qualsiasi confronto sul kernel privilegiare il solo controllo di ordine sulla candidata invariata descritto in ALIGN-01B.

**Conservare H3 GROW512, MD128, NFSD N256 con due worker e il trasporto attuale.** Per un lettore Linux controllabile, la prima opzione è chiedere 256 KiB alla volta. Il riscontro più solido è il dimezzamento delle RPC. Non c'è ancora una modifica generalista del NAS con guadagno dimostrato e continuità verificata. Per il kernel tenere come prima controprova W256, che cambia due costanti. Il solo p99 simulato non autorizza alcuna promozione.

Laboratorio del 2 gennaio 2027, [candidata documentata a 48dbb568](https://github.com/LoreXaI/Revival-OS/blob/48dbb568ffedd322ef8634f4c25f8de92a6c4c49/wiki/docs/testing/grow512-191.md), p1 RC2 67d1d758, Linux 6.12.119. [PIPELINE-01](pipeline-01.md) al 2603869b, [strumenti e protocollo](https://github.com/LoreXaI/Revival-OS/tree/9dcf5a44b5010cf8470ce6d1ddbf00554ff9dc71/tools/kirkwood-sim/align01). Feroceon per i dati storici, ARM926 per la semantica, PC per la ricerca. Nessun contatto con il NAS o modifica alla candidata.

## Quali conclusioni hanno già riscontro?

| Ambito e scelta | Riscontro fisico già disponibile | Verifica riprodotta e limite | Decisione |
|---|---|---|---|
| NAS ordinario, due worker, N256 | Locale 98–100 MiB/s sostenuti, NFS su RAM 108,85–110,99 | A profondità due, 3 o 4 worker lasciano invariati i vettori del modello. Uno penalizza la mediana. Mancano confronti fisici isolati del numero di worker | Mantenere due. Non modificare la configurazione globale |
| Client Linux, READ 256 KiB | L256 92,70 MiB/s, 1.056 RPC contro 2.112. Con BDI 256 e chiamate da 128, dimezzamento in due ordini, a caldo 111,35 contro 106,79 e 6,63 contro 7,69 ms globali/MiB | Conteggi esatti per taglia uniforme. SEQUENTIAL dà 1.057 contro 1.056 ideali. L256 è una sola osservazione. Il secondo SEQUENTIAL perde sul totale | Preferire il lotto locale a un cambio globale del BDI. Consiglio per apertura come controllo |
| W256, kernel | Nessuna misura della variante | ARM verifica finestre più brevi. Il guadagno simulato richiede crescita effettiva, con più richieste e rischio al secondo utente | Solo finalista condizionale |
| E384, kernel | Nessuna misura della variante | ARM identifica una discontinuità al veto e verifica il riallineamento sul caso iniettato. Coda maggiore | Conservare come confronto, escludere la prima patch |
| Samba e smbclient 4.23.6 | 17 attese ogni 16 MiB per GET firmato e cifrato senza letture disco né ritrasmissioni NAS | Geometria ETH-06 e SIM-07B riprodotta. Profondità reale della RC2 e origine delle pause aperte | Nessun nuovo limite Samba |
| HTTPS | A caldo ChaCha20-Poly1305 24,27 contro AES-256-GCM 8,38 MiB/s, CPU 41,86 contro 120,04 ms/MiB | Serve il costo della cifratura per spiegare il tetto. Istanza statica distinta dalla dashboard mTLS | Preferenza ChaCha20 già presente, mantenere verifica del client e suite compatibili |
| Trasporto, MD e SCHED-01 | ETH-06 raggiunge 152,898 MiB/s TX aggregati in un’altra condizione | Il replay verifica carichi e invarianti, non il raggiungimento simultaneo con dischi e servizi | Nessun cambio di selettore, pacing, IRQ o ammissione permanente |

Lettore da 128 KiB e BDI client 128 KiB sono due leve diverse. Sul NAS [revival-nfs-read-only](https://github.com/LoreXaI/Revival-OS/blob/48dbb568/buildroot/full-system/revival-nfs-read-only#L275-L291) fissa 262.144 B e due worker. Con due posti occupabili dal client il terzo worker non crea una terza richiesta. Un'applicazione che consuma lo stesso file più profondamente cambia invece sia la domanda sia la possibilità di sovrapporre acquisizione e consegna. Aumentare il massimo lato server non forza il client ad aggregare.

## Quanto sbaglia il p99?

**Il calendario medio sottostima tutte le 15 dosi.** Anche concedendo a ciascuna la migliore delle quattro fasi, l'errore assoluto mediano è **11,97 ms**, quello relativo mediano **44,57%**. Le medie sono 25,99 ms e 47,44%. I due valori massimi riguardano indicatori diversi. HTTPS AES perde 137,95 ms, NFS singolo 1 perde l'83,67%. Il segno in tabella è simulato meno fisico. Lo scarto usa il bordo più vicino della fascia, diviso per l'osservazione per la percentuale. Si tratta di limiti inferiori sull'errore. Il [ricalcolo](evidence/align-01/v1/tails.json) conserva anche l'altro estremo, i cinque intervalli più lenti e la loro posizione.

| Dose fisica | p99 ms | Modello ms | Scarto ms | Scarto % | p99 dopo 16 MiB, ms |
|---|---:|---:|---:|---:|---:|
| 01-ref | 54,84 | 14,89 | −39,96 | −72,86 | 54,84 |
| 02-l256 | 20,20 | 10,51–14,69 | −5,51 | −27,29 | 18,11 |
| 03-l1024 | 24,42 | 10,51–14,69 | −9,73 | −39,83 | 24,42 |
| 04-seq128 | 22,76 | 10,51–14,69 | −8,07 | −35,44 | 22,29 |
| 05-ref | 26,85 | 14,89 | −11,97 | −44,57 | 26,85 |
| 06-seq128 | 27,70 | 10,51–14,69 | −13,01 | −46,96 | 21,89 |
| 07-ref | 25,00 | 14,89 | −10,12 | −40,46 | 22,45 |
| http-cold | 22,75 | 10,51 | −12,24 | −53,81 | 22,75 |
| https-aes-cold | 256,98 | 119,04 | −137,95 | −53,68 | 256,98 |
| long-a | 15,65 | 10,51 | −5,14 | −32,87 | 15,65 |
| nfs-1 | 91,13 | 14,89 | −76,25 | −83,67 | 91,13 |
| nfs-2 | 22,45 | 14,89 | −7,56 | −33,68 | 22,45 |
| nfs-3 | 21,46 | 14,89 | −6,58 | −30,64 | 21,46 |
| nfs-4 | 47,21 | 14,89 | −32,32 | −68,47 | 47,21 |
| nfs-5 | 28,30 | 14,89 | −13,42 | −47,41 | 26,26 |

### Si confrontano gli stessi intervalli?

Sì per quantità di dati e statistica. Per ciascuna dose di 264 MiB si usa il 261º intervallo ordinato su 263, il terzo più lento. Il primo MiB, il digest e l'eventuale chiusura sono separati. Il ricalcolo dai traguardi originali coincide per tutte le dosi. Anche interpolando linearmente il percentile, tutte le osservazioni restano sopra il modello medio.

I punti di osservazione differiscono. In locale si cronometra la lettura sul NAS. Su NFS si vede il ritorno delle chiamate buffered del client dopo ogni MiB. Su HTTP e TLS si misura il corpo ricevuto e copiato nel buffer del PC, con blocchi fino a 64 KiB e connessione già instaurata. Il calendario avanza all'uscita della cella sul filo ideale, oppure alla disponibilità locale con consegna trascurabile. La conferma limita il credito, senza essere il traguardo della misura. Restano fuori l'effettivo risveglio del lettore, la consegna a raffiche, il dettaglio di code e ritardi variabili sul core e le singole transizioni dei membri. Il p99 qui non descrive una RPC, una BIO o un ACK.

**Componente comune.** Il rapporto p99/intervallo medio fisico va da 1,53 a 4,91, mediana 1,98. Il massimo teorico nelle quattro fasi qui confrontate, dividendo anche il p99 più alto per la media più bassa, è 1,44. Una correzione della sola velocità media non può risolvere questa differenza di forma. Per la banda dopo il primo MiB l'errore minimo mediano è 4,76% e il peggiore 37,24%, con 4 dosi dentro la fascia. Per la banda integrale sono 6,22% e 37,75%, ancora 4 su 15. Il numero di letture rientra in 3 fasce su 15. Il modello idealizza ciascuna concessione come una richiesta distinta.

* **Protocollo e granularità.** Sulle 12 dosi NFS l'errore assoluto mediano è 11,04 ms. Nei sette casi NFS-READ-01 a cache fredda è 11,97 ms con RPC 128, 8,90 ms con RPC circa 256. L256, L1024 e SEQUENTIAL restano indistinguibili per il modello alla stessa taglia RPC. Le 264 chiamate da 1 MiB di L1024 e le 1.056 da 256 KiB di L256 occupano il lettore diversamente. HTTP e AES da disco hanno 627 e 629 letture e scarti relativi simili, 53,81% e 53,68%, su scale temporali molto diverse.
* **Cache.** Le quattro dosi BDI sono esterne al gruppo delle 15. A caldo, zero settori, p99 di 16,98 e 10,96 ms a 128 e 256. Con 25,98 e 57,46 MiB letti da disco sono 30,65 e 25,82 ms. Le rispettive 212 e 533 letture non permettono di separare le lacune in cache dal rinnovo. Anche le due letture locali A e B da 627 operazioni hanno p99 diversi, 15,65 e 22,39 ms. B entra nella scala del modello.
* **Storage e contemporaneità.** Fra le NFS con letture su entrambi i membri lo scarto mediano è 13,01 ms su cinque casi contro 10,12 su sette a un membro. Nei vecchi singoli è 54,28 ms e nei tandem 7,07. I contatori comprendono anche il secondo lettore, otto RPC nelle due dosi tandem. Il calendario dei 15 confronta il principale. Non dedurre causalità dall'ordine o dai totali.
* **Intermittenza.** Quattro NFS hanno intervalli successivi oltre 350 ms, scarto mediano 22,87 ms contro 8,90 nelle altre otto. Omettendo soltanto questi intervalli per sensibilità, la sottostima persiste in tutte le dosi. In SEQ inversa il p99 scende da 27,70 a 21,89 ms. Le due pause ai MiB 3 e 5 occupano i primi due ranghi e portano il MiB 229 al terzo. La penalità resta nel verdetto integrale. I cicli delle testine non identificano la causa delle singole pause.
* **Ordinamento contro precisione.** Sostituire ai tempi costanti le sequenze locali e calde già registrate, ruotate su 263 fasi, porta l'errore minimo mediano del p99 a 2,81 ms e 11,52% su 14 trasferimenti di rete. Restano 11 sottostime, una sovrastima (tandem 3) e due valori inclusi. L'inviluppo si allarga. È una sensibilità a tempi reali, senza ricalibrazione. Le fasce NFS ora si intersecano e non predicono un segno certo.

### Il modello sa almeno scegliere?

Confronti del dossier NFS-READ-01, ogni alternativa meno la REF di chiusura del proprio ordine. La fascia prevista per il cambiamento di p99 col calendario medio è sempre da −4,38 a −0,19 ms. Per la banda totale il modello prevede sempre aumento.

| Alternativa e REF | Δ p99 fisico ms | Δ p99 fisico dopo 16 MiB ms | Δ banda totale MiB/s | Segno sui due indicatori |
|---|---:|---:|---:|---|
| L256 contro 05 | −6,65 | −8,74 | +18,97 | Concorde |
| L1024 contro 05 | −2,44 | −2,44 | +7,04 | Concorde |
| SEQUENTIAL 04 contro 05 | −4,10 | −4,56 | +20,21 | Concorde |
| SEQUENTIAL 06 contro 07 | +2,70 | −0,56 | −1,32 | Opposto |

I tre successi condividono la stessa REF. Per l'unica alternativa ripetuta il segno coincide **una volta su due**. Nel confronto inverso soltanto dopo 16 MiB la banda risale a 89,92 contro 71,33 MiB/s. Le 12 combinazioni possibili fra le tre REF e le quattro letture a RPC grandi concordano in 10 casi e riutilizzano le stesse sette dosi. Non misurano probabilità di successo. Il modello distingue le classi di domanda in condizioni favorevoli. Non ordina le tre modalità a RPC grandi, le repliche della stessa modalità o le cinque condizioni services-v1 con RPC da 128 KiB. Nessuna classifica fisica di W256 ed E384 può derivare da questi confronti.

## Dove si trova la frontiera?

Il calendario C coincide in 192/192 casi con [PIPELINE-01](pipeline-01.md) a pari condizioni. Questa prova verifica l'implementazione. La ricerca ha coperto **4.946.944 trasferimenti modellati** da 264 MiB, senza contare due volte il passaggio per il costo CPU. Le matrici di servizi e le controprove sulla latenza sono separate.

* 1.244.160 confronti fattoriali incrociano 135 geometrie di rinnovo con RPC 64–512 KiB, profondità 1–8, worker 1–4, quattro fasi, credito 64–1.024 KiB e ritardo di conferma 0,2–2 ms. Il residuo al rinnovo è il tratto della finestra che il lettore deve ancora consumare.
* 224 scelte in 512, 2.048 e 4.096 ambienti appaiati aggiungono velocità disco 40–112 MiB/s, costo per richiesta, carico sul core, collocazione del lavoro CPU, pressione, attese client, bus e disturbi fino a 400 ms. Si massimizzano mediana e p10 della banda. Si minimizzano p90 dei p99, peggior intervallo, CPU, esposizione, operazioni, coda e numero di controlli modificati. La frontiera globale passa da 69 a 84 a 71 voci. Non è stabile voce per voce. La decisione lato NAS a domanda bloccata resta la stessa.
* Altri 2.211.840 trasferimenti su 4.096 ambienti separati riaprono le 135 geometrie in quattro condizioni di domanda. Le due metà danno gli stessi vincitori di banda media. Senza limiti vince 1.024/1.024, ipotesi estrema di rinnovo immediato. A larghezza più residuo entro 640 KiB vincono 320/320 e 384/256 a profondità due, 448/192 e 576/64 a quattro, nell'ordine RPC 128 e 256. Sono limiti del modello, senza garanzia di marcatore, fusione o costo. Conservando larghezza 512 e quel limite, 512/128 attuale prevale su 512/64 in tutte e quattro le geometrie. Con distanza fissa di 128 KiB vince W256 a profondità due, ma non a quattro. Queste inversioni spiegano perché non si sceglie una costante dal solo massimo.

### Beneficio marginale e combinato

Rispetto a G512, READ 128, profondità due e due worker. Δ mediana delle differenze appaiate nei 4.096 ambienti, in MiB/s. La CPU globale in ms/MiB include una componente di scenario. L'esposizione massima in KiB è un intervallo logico tra celle non confermate e fine dei dati richiesti. Le pagine condivise si contano una volta. Mancano residenza precedente, strutture TCP e copie private. Le operazioni sono concessioni mediane prima delle fusioni. Nessun valore della tabella è una previsione puntuale del NAS.

| Intervento | Δ mediano | CPU | Esposizione | Operazioni | Limite principale |
|---|---:|---:|---:|---:|---|
| G512 attuale | 0 | 9,08 | 1.216 | 627 | Dipende dalla fase |
| Quattro worker, domanda invariata | 0 | 9,08 | 1.216 | 627 | Due richieste pendenti |
| Client 256 | +2,54 | 8,02 | 1.472 | 627 | Beneficio negativo nel 6,3% degli scenari oltre 0,01 MiB/s |
| Client 128, profondità quattro | +4,82 | 9,08 | 1.472 | 627 | Il client deve produrre questa domanda |
| W256 | +9,69 | 9,22 | 960 | 1.123 | Più richieste, rischi sotto concorrenza |
| E384 | +10,75 | 9,08 | 1.472 | 628 | Più anticipo, rientro più complesso |
| W256 e client 256 | +13,18 | 8,15 | 1.216 | 1.123 | Combinazione ancora teorica |
| E384 e client 256 | +14,15 | 8,02 | 1.728 | 628 | Perdita di causalità se si cambiano entrambi |

Il guadagno del client 256 scende da +2,95 a +2,44 e +2,54 nelle tre risoluzioni. W256 passa da +8,91 a +9,06 e +9,69. E384 da +9,85 a +9,89 e +10,75. L'interazione mediana con 256 vale −0,65 per W e −0,69 per E, calcolata prima delle mediane. Il segno cambia fra ambienti. La configurazione 1.024/128 perde 4,71 MiB/s mediani. Allargare senza anticipare il marcatore può aggravare il disallineamento.

A domanda libera G512 con profondità quattro e quattro worker domina E384 a 128 e due posti nel confronto aggregato. Bloccando il client la dominanza sparisce. Per questo [la sintesi](evidence/align-01/v1/summary.json) ricalcola il fronte per ciascun ambito. Con due richieste il solo assetto di worker non dominato per GROW512 resta due, sia a 128 sia a 256. Questa conclusione non riguarda più utenti simultanei.

### Cosa limita il margine hardware?

A condizioni centrali, RPC 128 e due in corso, il modello produce circa 68,17 MiB/s con G512, 96,45 con W256 e 97,26 con E384. Con RPC 256 lo stesso G512 va da 69,00 a 97,27 al solo cambiare della fase. Il guadagno ideale residuo sul singolo disco è allora dell'ordine di 1 MiB/s. A caldo 111,35 lascia meno di 1 MiB/s rispetto al riferimento di linea di 112 del modello. Queste capacità non si sommano. A 98 MiB/s il budget di un core è 10,20 ms/MiB. Rispetto alle due scale NFS calde restano 2,51 o 3,58 ms/MiB se i costi si trasferiscono. A 152,898 aggregati il budget scende a 6,54, già inferiore a 6,63 della migliore dose NFS calda. Né due Ethernet né due dischi garantiscono il risultato aggregato con questo servizio.

* **Due utenti.** Nel confronto [di concorrenza](evidence/align-01/v1/mixed.json) con due porte e 128 KiB di credito di consegna per lettore, i due file danno 113,43 contro 152,43 MiB/s sintetici con W. A 320 KiB il divario scende sotto 0,1. A 100/40 MiB/s, 128 KiB, il valore W è 79,14. Con CPU 8 ms/MiB, disturbo 10% e bus 256 scende da 152,43 a 112,20. Con un solo file e lo stesso intervallo si assume riuso delle pagine, senza eliminare il lavoro di consegna. A 12 ms fra le aperture senza credito, W perde fino al 37,47%. La mediana di +11,02% su 60 scenari nasconde questo caso.
* **Ritiro e servizio interattivo.** Nei tagli ogni 64 KiB fra 16 e 64 MiB i valori medi di coda B/W/E sono 351/224/604 KiB, massimi 576/320/832. Il taglio esatto a 16 MiB dà 128 per tutte e tre, quello a +192 dà 192. Il massimo ritardo aggiunto al secondo utente da 1 MiB arriva a 82,09 ms con W e 92,09 con E per partenze a 472 e 496 ms. Il ritiro per pressione è un veto a nuove concessioni. Non misura reclaim o allocstall. Con check MD resta il percorso nativo. Il controllo fisico isolato LDMIA-U costa 12,852 ms/MiB logico, senza misura congiunta affidabile di GET durante check.
* **Intermittenza.** Aggiungere 400 ms alla prima acquisizione costa 400 ms sul totale. Ai MiB 27, 95 o 178 il calendario centrale G512 li conserva integralmente su NFS e HTTP. Nella stessa sensibilità AES ne assorbe circa 63 e ChaCha20 circa 19 perché la consegna più lenta lascia lavoro pronto. Nessuna ipotesi obbligatoria sul parcheggio e nessun mantenimento in attività dei dischi.
* **Trasporto.** Con ACK sintetico a 2 ms e fase favorevole, limitare le celle accettate fino alla conferma a 128/256/512 KiB dà 48,57/96,72/98,26 MiB/s. Lo scarto fra 256 e 512 sparisce a celle più fini. Non regolare SO_SNDBUF su questi valori. Nel replay SIM-09 la guardia elimina 28–52 letture ipotetiche in 640 segmenti senza cambiare rilascio o IRQ, con ordinamento ancora aperto. TX64 cambia da −81 a +4 IRQ. Restano valide le esclusioni di [TCP-CREDIT-02B](tcp-credit-02b.md) e [03](tcp-credit-03.md). Per riaprire servono risposte pronte, credito esaurito e conferme tardive coincidenti. Per [SCHED-00](sched00.md) e futuro SCHED-01 limitare solo il lavoro facoltativo non ancora emesso. Nessuna attesa introdotta nel worker.
* **SMB.** La finestra da 16 MiB di smbclient non è una READ. Con MaxRead 8 MiB e crediti sufficienti, 264 MiB comportano 33 READ e picco due. Con `iosize 65536` il picco scende a uno con le stesse 33 READ. Con soli 16 crediti rinnovati possono servire 264 READ per 33 consegne. Il replay ricostruisce 12 GET fisici ETH-06 e 10 guest SIM-07B per geometria. Le 17 pause osservate nella pipe sulla RC2 restano prive di attribuzione univoca. Un lotto da 1 MiB nel modello riduce il massimo ma manca il confronto sul trasporto reale. Il Manager scopre il servizio e non esegue GET SMB. Linux CIFS e client generico hanno modelli separati, senza stime certificate per Windows e macOS. Su ReadyMedia catalogo e listener non dimostrano un Range riuscito.

## Cosa ha verificato ARM?

Nove avvii ARM926 isolati e 74 dosi sintetiche, con guest da 256 MiB e immagine RC2 in sola lettura. Le prove seguono la finestra 15,5–19 MiB su file da 40 MiB, con letture da 20 MiB, offset 0 e 128 KiB dove applicabile. Si verificano i byte e le transizioni osservate. Nessuna misura di tempi Feroceon, DMA o MAC.

| Oggetto Kirkwood mm/readahead.o | Testo B | Diramazioni condizionali statiche | Dati / BSS in B |
|---|---:|---:|---:|
| G512 e W256 | 3.420 | 84 | 44 / 0 |
| E384 iniziale | 3.456 | 85 | 44 / 0 |
| E384 riallineata | 3.520 | 88 | 44 / 0 |

W256 usa 64 pagine invece di 128 e conserva il residuo di 32. Nessun campo o processo aggiunto. E384 anticipa il rinnovo a 96 pagine, mantiene il primo ingresso a 32 e limita l'ammissione in prossimità di EOF. La revisione del rientro ha trovato un errore nella prima variante. Con veto imposto a pagina 4.192 il kernel riparte su pagine già residenti, attende a 4.288 e ritrova il marcatore a 4.304. La versione riallineata ripristina il marcatore a 4.288 in locale 128 e nei quattro casi di consegna sintetica. Non si estende il risultato alle gare NFSD, ai cambi di advice o agli errori concorrenti.

La controprova più importante riguarda l'applicabilità. In due avvii senza veto E384 corretta mostra zero crescite nei tratti NFS da 128 KiB, 161 READ per dose. A 256 compaiono sette e sei crescite con 81 READ. Nel controllo di cache, con 384 pagine residenti dal MiB 17, cambiare la distribuzione porta da sette rinnovi a tre. Dal MiB 16 con 512 pagine precaricate i rinnovi spariscono. Sono cause possibili di divergenza dal calendario. Nessuna prova che le dosi fisiche abbiano seguito questi stessi percorsi.

## Scheda operativa per A e B

1. **Prima scelta, nessuna modifica NAS.** Se il lettore Linux è controllabile, stesso mount NFSv3 TCP `rsize=262144`, BDI iniziale 128 KiB, file di prova e digest identici. Confrontare `preadv` da 128 e 256 KiB a offset 1 GiB per 264 MiB in entrambi gli ordini. Se la taglia è vincolata, tenere 128 e provare `POSIX_FADV_SEQUENTIAL` su una sola nuova apertura. Chiudere il descrittore per il rientro. Non cambiare BDI condiviso. Il Manager potrà farlo solo su un proprio lettore. Tenere separati freddo, parziale e caldo, carico concorrente e prima apertura.
2. **Criterio.** Usare i delta READ, byte utili, ritrasmissioni, settori e CPU già disponibili con i 264 traguardi. Richiedere digest e conteggio corretti, nessuna perdita di protezioni, circa 1.056 READ per il lotto uniforme e nessun aumento sistematico di lavoro o risvegli. Confrontare l'intera dose e il secondo utente. Accettare riduzione CPU, migliore continuità o banda solo se concordi nei due ordini oltre la dispersione A/A alla stessa geometria e senza regressioni sistematiche negli altri indicatori. Se manca il riferimento per un indicatore sospenderne il giudizio. Il singolo p99 non è un veto universale. Il segno inverso SEQUENTIAL impedisce oggi di promettere continuità.
3. **Solo se serve ancora un intervento NAS.** Prima verificare se i contatori e i traguardi già disponibili indicano finestre larghe. Una finestra aggregata anomala non identifica il marcatore. Se resta dubbio serve il minimo riscontro per dose delle concessioni GROW. Senza crescita effettiva rinviare la patch. A può riesaminare `mm/readahead.c::page_cache_async_ra` dopo [GROW512](https://github.com/LoreXaI/Revival-OS/blob/48dbb568/kernel/grow512-191/grow512.patch). Prima di un'eventuale immagine indipendente ripetere sul delta ammesso i controlli di EIO, retry, BBL, degrado, reclaim, troncamento e rientro. B confronterebbe solo W256 contro G512 a domanda invariata, inclusi stop intermedi e utente breve. Fermarsi se le maggiori richieste consumano il margine o il secondo lettore peggiora oltre la ripetibilità. Nessun writer o firmware consegnato.
4. **SMB solo se cambia la decisione.** In una successiva osservazione già autorizzata distinguere tempi READ, crediti e uscita della pipe prima di cambiare il limite globale in `buildroot/full-system/smb-read-only.conf`. Per isolare la profondità sono sufficienti due sessioni smbclient con `iosize 0` e `iosize 65536` se si conferma MaxRead 8 MiB. Ripristino alla chiusura. Non abbassare firma, cifratura o autenticazione. Nessuna prova fisica richiesta in questo turno.

## Riproduzione e fonti

Dal ramo experimental/kirkwood-sim, in `tools/kirkwood-sim`, eseguire `sh align01/replay.sh` e `python3 -B -m unittest discover`. Per il solo riesame p99 usare `python3 -B -m align01.tails ../../wiki/docs/testing/evidence/align-01/v1`. La compilazione ARM e i boot usano gli ingressi privati di laboratorio indicati nel [README](https://github.com/LoreXaI/Revival-OS/blob/9dcf5a44b5010cf8470ce6d1ddbf00554ff9dc71/tools/kirkwood-sim/align01/README.md). Le patch autonome sono nel campo `patch` degli oggetti. Tornare a 2603869b per il simulatore precedente. Ad A la riconciliazione con main in caso di consolidamento.

* [Validazione](evidence/align-01/v1/validation.json) · [Griglia](evidence/align-01/v1/grid.json) · [Stabilità](evidence/align-01/v1/robust.json) · [Tempi misurati e sensibilità](evidence/align-01/v1/challenge.json)
* [Concorrenza](evidence/align-01/v1/paired.json) · [Sfasamenti](evidence/align-01/v1/offsets.json) · [Servizi e MD](evidence/align-01/v1/mixed.json) · [Rete](evidence/align-01/v1/network.json) · [SMB](evidence/align-01/v1/smb.json) · [Client nativi](evidence/align-01/v1/clients.json)
* [W256](evidence/align-01/v1/object.json) · [E384 iniziale](evidence/align-01/v1/object-early.json) · [E384 riallineata](evidence/align-01/v1/object-fixed.json)
* [Guest W](evidence/align-01/v1/guest.json) · [Guest E](evidence/align-01/v1/guest-early.json) · [Veto](evidence/align-01/v1/guest-veto.json) · [Riallineamento](evidence/align-01/v1/guest-fixed.json) · [Guest finale](evidence/align-01/v1/guest-clean.json) · [Cache](evidence/align-01/v1/cache.json)
* [Manifesto](evidence/align-01/v1/manifest.json) · [Impronte](evidence/align-01/v1/SHA256SUMS.txt)
