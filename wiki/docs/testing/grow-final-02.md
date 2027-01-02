# GROW-FINAL-02 · Serve ancora il credito da 16 MiB?

**[GROW-PHY-01 · E256-M16 installata e consolidata nella candidata](grow-threshold-01.md#grow-phy-01)** · Misure fisiche H3, confronto con G512 e limiti del simulatore.

**Per la qualifica fisica raccomandiamo solo E256 con il credito originale.** Linux riconosce già il marcatore sequenziale. Quel segnale non distingue un'anteprima da una lettura che continuerà. Anticipare da subito costa fino a 384 KiB in più già alla prima concessione. In compenso, dopo una perturbazione il credito attuale può dimezzare l'efficienza di aggregazione. Il compromesso è concreto. Il valore esatto di 16 MiB resta una scelta di politica.

GROW-NATIVE-01 su `experimental/kirkwood-sim`, Linux 6.12.119 H3, pagine da 4 KiB, ext4 md0 RAID1, MD128. Base [GROW512 della 1.91](https://github.com/LoreXaI/Revival-OS/blob/48dbb568ffedd322ef8634f4c25f8de92a6c4c49/kernel/grow512-191/grow512.patch), RC2 p1 `67d1d758`. Metodo 1.1 main `0be6f890`. Esperimento offline. All’epoca della simulazione la candidata conservava G512. Nessuna nuova misura sul NAS.

## Perché proprio 16 MiB?

1. Il [protocollo READ-01](https://github.com/LoreXaI/Revival-OS/blob/88ac6c93b94515082d8214d193e15dbd98edf6ff/tools/kirkwood-sim/raid1read/evidence/protocol.md) fissava **256 letture da 64 KiB** e chiusura. Si voleva misurare il prezzo di un abbandono. Nei due ordini in [ARM926](raid1-read-01.md) MD512 globale leggeva 768–773 KiB in più di MD128. Settori comprensivi di metadati.
2. Il [piano READ-02](https://github.com/LoreXaI/Revival-OS/blob/0f941429c4636fd0c11ec1c071917b06cac20f10/tools/kirkwood-sim/raid1read02/PLAN.md) chiedeva almeno il 75% del risparmio di operazioni e al massimo 16 KiB oltre REF nei primi 16 MiB. In [READ-02](raid1-read-02.md) agli arresti da 1 e 16 MiB risultano 129 KiB extra con REF e crescita ritardata, 897 con MD512 globale, 1.921 con MD1024 globale. Una storia di pagine già calde poteva appartenere a un altro lettore. Da qui l'interesse per l'apertura individuale.
3. Il 30 dicembre 2026 la [patch diagnostica delle 13:12](https://github.com/LoreXaI/Revival-OS/blob/6ade8eef07c2b1a1a574615a1a8935b2a467af2a/tools/kirkwood-sim/diagv3/ra/ra.patch) verificava già la distanza di 4.096 pagine. Il [dossier fisico delle 14:44](https://github.com/LoreXaI/Revival-OS/blob/1fb35a120c25b855d1a21fdc19e540585aff7cc5/wiki/docs/testing/raid1-read-phy.md#L215-L230) pubblica in entrambi gli ordini 192, 960 e 1.984 KiB oltre la dose rispettivamente con MD128, MD512 e MD1024. La differenza a 512 è +768 KiB per 36 letture invece di 130, margine di misura 2 KiB. Le ore sono dei commit, non attestano l'istante di acquisizione.
4. La [motivazione esplicita](https://github.com/LoreXaI/Revival-OS/blob/2e8c41db4bd40368562fef93c2fcc72ac8a8beeb/wiki/docs/testing/raid1-read-phy.md#L285-L303) conserva la prova breve e lascia 248 MiB su 264 da accelerare. A finestre fisse, dopo 16 MiB restavano 435/731 ms di margine contro 252 ms di scarto A/A. Dopo 32 MiB rimanevano 259/630 ms. La [derivata GROW512](https://github.com/LoreXaI/Revival-OS/commit/d82542876d38933ece1bf59fc2f411d71fc6ca55) eredita il criterio.

Quindi la cautela era motivata da letture superflue osservate. Nessuna di queste prove isolava il costo di togliere il credito a parità di residuo. Nemmeno [NATIVE512 di READ-03B](https://github.com/LoreXaI/Revival-OS/blob/6b7ffb755453a87fcba8f433d2cdf6e2d044fb03/wiki/docs/testing/raid1-read-03.md#L100) lo isolava. Conservava `seq_pages`, `RR_READY=4160` e un bit di proprietà, con finestra interamente asincrona. A 17 MiB lasciava 704 contro 192 KiB, a 16 MiB + 192 KiB tutti lasciavano 128.

## Basta la geometria di Linux?

Il [ramo asincrono](https://github.com/gregkh/linux/blob/v6.12.119/mm/readahead.c#L611-L652) usa la posizione prevista e conserva il massimo fra vecchia dimensione e successiva. `get_next_ra_size()` non basta per ritirare una finestra di 128 pagine. Per NG e NE usiamo la prima finestra 32/32 a marcatore atteso di ordine zero, poi `start` reale, `size=128` e `async_size=32` o 64. Conserviamo il controllo della distanza da `prev_pos` perché un seek può raggiungere il marcatore. Restano le protezioni su identità, advice, scrittori, EOF, pressione e RAID. Nessun recupero R. Le varianti rimuovono campo, reset e accumulo nella build degli oggetti. Le sonde guest conservano per compatibilità il campo inutilizzato.

**Controesempio alla sola geometria.** Una richiesta buffered da 512 KiB può generare naturalmente 128/64 con `ra_pages=32`. Al marcatore restano 64 pagine richieste. NE nega correttamente la crescita ma tratta la finestra come propria al rientro. Il passo successivo diventa 32/32 invece di 128/128. In quattro letture da 512 KiB su ARM926, zero concessioni in tutti i casi, NE passa da 5 a 7 BIO ext4 e da 6 a 8 letture dei membri. Il controllo scalare trova tre divergenze su 17 per NE, zero nelle altre tre versioni. Conservare sempre il massimo fallirebbe invece il ritiro. [Casi e veti](evidence/grow-final-02/v1/alias.json).

Un contatore per apertura risponde anche a una domanda distinta. Qualunque soglia che consenta un primo invio da 512 invece di 128 prima del termine del tratto protetto ammette un arresto subito dopo quel marcatore, con 384 KiB ulteriori a freddo e lontano da EOF. Per proteggere ogni prefisso serve ricordare una distanza o un'informazione equivalente. Sul percorso regolare da pagina 32 i 128 incrementi danno il primo ingresso a 4.128, cioè 16 MiB + 128 KiB. Con il primo marcatore alla stessa posizione basterebbero 127 intervalli per arrivare al bordo assoluto 4.096. Il criterio storico misura la distanza dal primo marcatore, anche a offset arbitrario. Non è un minimo universale. Bastano otto bit logici per distinguere i 129 livelli e il rinnovo, ma accorciare l'intero nel padding ARM non recupera RAM.

## Che cosa cambia sui dati?

12 nuovi boot ARM926. Cinque serie di 52 dosi, cinque di altre cinque e due campagne MD con guasti. Lettura verificata contro pattern ripetuto a 8 MiB, con limiti di identificazione degli spostamenti di interi periodi. NFSv3 TCP loopback, due worker, client e server condividono 256 MiB. NG e NE sono NATIVE-G512 e NATIVE-E256. M1 mantiene il meccanismo E256 riducendo la soglia al primo MiB, il taglio inferiore storico. Tutte le geometrie usano la stessa domanda applicativa per riga.

| [Guest](evidence/grow-final-02/v1/brief.json) | G512 | E256 | NG | NE | M1 |
|---|---:|---:|---:|---:|---:|
| Stop 128 KiB, extra KiB | 128 | 128 | 128 | 128 | 128 |
| Stop 132 KiB, extra KiB | 252 | 252 | 636 | 636 | 252 |
| Stop 256 KiB, extra KiB | 128 | 128 | 512 | 512 | 128 |
| Stop 1 MiB, extra KiB | 128 | 128 | 256 | 256 | 128 |
| Stop 16 MiB, extra KiB | 128 | 128 | 256 | 256 | 256 |
| Stop 16 MiB, letture membri | 129 | 129 | 49 | 49 | 53 |
| NFS 20 MiB, inversione 79/80, letture | 162 | 162 | 59 | 57 | 63 |
| NFS 20 MiB, doppia inversione, letture | 164 | 164 | 58 | 56 | 63 |
| Locale 20 MiB a 256 KiB, letture | 81 | 81 | 81 | 81 | 81 |
| Splice queue 128 KiB, letture | 138 | 138 | 51 | 50 | 55 |
| Cache parziale 32, concessioni | 8 | 2 | 40 | 34 | 32 |
| Ripresa dopo veto, pagina | 8.384 | 8.384 | 192 | 192 | 704 |

Code da settori oltre la dose, inclusi metadati. Nei sedici accessi da 256 KiB con riaperture o salti permutati, le versioni senza credito aggiungono 384 KiB nell'intera serie, con una sola concessione. Evitare di moltiplicare il costo della prima anteprima per tutte le aperture. M1 conserva l'anteprima, risparmia 76 letture al taglio di 16 MiB, ma aggiunge 128 KiB contro i 16 tollerati dal piano READ-02. Non c'è una distribuzione fisica degli abbandoni per giustificare la rinuncia al criterio. Nel modello, equiponderando gli arresti ogni 4 KiB fino a 16 MiB, il costo medio rispetto al ritardo è 186–192 KiB con NG e 310–316 con NE secondo la fase del primo marcatore.

## Le concessioni mancanti corrispondono ad attese?

Il [replay delle tracce precedenti](evidence/grow-final-02/v1/episodes.json) spiega 38 interruzioni a credito maturo su dodici letture NFS. Tutte passano al ramo sincrono sullo stesso worker con posizione precedente allineata. 37 precedono il prossimo marcatore, 17 nel residuo precedente e 21 nella finestra appena emessa considerando tutte e 38. Dopo il MiB 117 si perdono anche crediti parziali, in totale 250 reset sincroni e 20 marcatori inattesi. Nessun veto esplicito U/M/L. Nella prova ordinata da 128 KiB la copertura nominale larga sui 147 MiB finali era 14,75/9,25/7,50/0 MiB con G512/G512-R/E256/E256-R. Il recupero R agisce sulle inversioni in maturazione. Non rimedia a un ingresso sincrono dopo la crescita.

Le [nuove sonde](evidence/grow-final-02/v1/use.json) misurano il primo incontro e l'ultimo BIO ext4 osservato. Nel controllo caldo tutte le 5.120 pagine erano pronte, senza concessioni, attese o letture dei membri. Nella dose fredda da 264 MiB con richieste da 128 KiB, la tabella riguarda le **37.632 pagine finali**. Solo le ultime due colonne includono l'intera dose.

| Versione | Pronte da BIO ordinari | Pronte da BIO larghi | In corso / mancanti / non classificate | Chiamate di attesa / ms cumulati | BIO ordinari / larghi | Letture membri totali | CPU guest tick |
|---|---:|---:|---:|---:|---:|---:|---:|
| G512 | 34.773 | 2.814 | 10 / 35 / 0 | 36 / 9,77 | 1.127 / 23 | 1.520 | 630 |
| E256 | 34.815 | 2.776 | 10 / 31 / 0 | 32 / 18,72 | 1.126 / 23 | 1.526 | 643 |
| NG | 1.474 | 36.110 | 17 / 27 / 4 | 27 / 19,17 | 66 / 298 | 622 | 607 |
| NE | 1.407 | 36.182 | 13 / 27 / 3 | 28 / 26,51 | 57 / 299 | 619 | 622 |
| M1 | 7.755 | 29.830 | 12 / 30 / 5 | 29 / 10,36 | 253 / 249 | 772 | 603 |

Con E256 il 99,89% era pronto. Nel tratto si contano 20 mancate allocazioni di folio, 531 pagine già presenti durante la preallocazione, di cui 18 sul punto da marcare. Nessuna seconda emissione sulle stesse pagine rilevata. Questi contatori non sono perdite indipendenti da sommare. Rilasciando la sola cache del client ogni 8 MiB, i BIO ordinari/larghi passano a 130/266 e le letture complessive a 872. Cambia anche il ritmo. Il controllo sul client è diagnostico e non entra nella proposta.

Con domanda da 256 KiB le letture complessive sono 1.606/1.583/610/589/756 nel medesimo ordine della tabella. NG registra 126 chiamate di attesa per 67,16 ms dopo il taglio. La riduzione delle operazioni non garantisce continuità. Le READ reali sono 2.118–2.121 e 1.056–1.060 per le due geometrie fredde. Le attese sommano permanenze in `folio_put_wait_locked` e possono sovrapporsi. Un solo passaggio strumentato per caso, HZ100, tick globali incluso client. Non si può attribuire a un reset specifico una durata recuperabile né convertire i tempi in p99 Feroceon.

## Matrice conclusiva

| Obiettivo | G512 | E256 | Scelta finale | Evidenza | Limite residuo |
|---|---|---|---|---|---|
| Stabilità | Minimo mediano 53,74 | 61,54 MiB/s | E256, parziale | [Calendario](evidence/grow-final-02/v1/goals.json) | Ingresso imposto |
| Indipendenza dal client | Divario mediano 9,05 | 7,37 MiB/s | E256, parziale | 4.096 ambienti × 4 client | Divario maggiore in 855 ambienti |
| Continuità utile | 35 mancanze | 31 mancanze | E256, parziale | Tratto finale NFS 128 | Perdita del credito persistente |
| Aggregazione | 627 operazioni | 627 operazioni | E256, raggiunta nel modello | [ALIGN](align-01.md) | Con pressione condivisa il guest supera 1.500 |
| CPU | 182 posizioni al rinnovo | 193 | E256, costo locale superiore | [Percorsi ARM](evidence/grow-final-02/v1/native_cost.json) | Cicli e CPU di servizio da misurare |
| RAM | 32 B per f_ra | 32 B | E256, stato invariato | 769 interruzioni modellate | +126,5 KiB medi oltre 16 MiB |
| Concorrenza | 25,65 ms | 82,46 ms | E256 solo in qualifica | Secondo lettore a 480 ms, modello | Forte dipendenza dalla fase |
| Semplicità | 4.288 B | 4.388 B | E256 senza R | Testo ARM di due oggetti | +100 B rispetto a G512 |
| Correttezza | Riferimento | Riscontri conservati | E256, raggiunta nel perimetro | [Guasti GROW-FINAL-01](grow-final-01.md) | Nessun guasto durante la BIO speculativa |

NG e NE tolgono due file dal delta su Linux e lasciano invariata la dimensione di `file_ra_state`. [Oggetti e patch di laboratorio](evidence/grow-final-02/v1/arm.json) e [controllo M1](evidence/grow-final-02/v1/m1.json). Totali readahead.o e fadvise.o rispettivamente 4.316 e 4.304 B con 96 salti condizionali statici contro 97 per G512 e 101 per E256. In una sequenza ideale da 264 MiB il conteggio A32 modellato scende da 114.860 per E256 a 103.116/102.583 per NG/NE perché si incontrano meno marcatori. Sul singolo rinnovo servono 195/194 posizioni. Nessun risparmio di memoria per apertura. Nessun thread, timer o parametro client aggiunto.

[Guasti dei due prototipi](evidence/grow-final-02/v1/md.json) su Virtio-SCSI, retry O_DIRECT, BBL, sostituzione, ricostruzione, digest, riassemblaggio in sola lettura ed e2fsck. Sette concessioni a volume sano e ripristinato, zero durante check, degrado e recupero. Trenta omissioni di testimoni rifiutate. I casi brevi comprendono anche advice, seek, riapertura, pressione, scrittore, mapping scrivibile, troncamento e lettore concorrente. M1 non è stato sottoposto al lotto guasti separato.

## Cosa passa ad A e B?

**Unicamente [E256 semplice](https://github.com/LoreXaI/Revival-OS/blob/3263b2957362411da149776d043202ad5465bbdb/tools/kirkwood-sim/growfinal/patches/E256.patch)**. [Build e rollback](https://github.com/LoreXaI/Revival-OS/blob/3263b2957362411da149776d043202ad5465bbdb/tools/kirkwood-sim/growfinal/README.md) e [scheda minima sul Feroceon](grow-final-01.md#scheda-minima-per-a-e-b) invariati. Confrontare con G512 a domanda invariata NFS N256, lettore da 128 KiB, 264 MiB, da solo e con secondo lettore a 480/500 ms. Conservare G512 se l'effetto non supera la dispersione A/A o peggiora ripetutamente il secondo lettore, la CPU, l'aggregazione o la banda integrale. Errore di integrità, RAID o servizio impone arresto e ritorno alla coppia nota.

La stima di +6,4549 MiB/s vale per 128 KiB, profondità due, crescita presente. A 256 KiB è zero in mediana. Sul client già più lento +6,64 MiB/s, sul più veloce zero in mediana e nessun calo oltre 0,01 nelle 16.384 celle a lettore unico. W256 ha 5.112 perdite, E384 ne ha 59 lievi e raddoppia il sovrappiù medio di coda di E256. Resta il limite strutturale illustrato da [PIPELINE-01](pipeline-01.md) e [ALIGN-01B](align-01b.md). Il NAS non sceglie la profondità del client, il riuso della cache o i crediti del protocollo. HTTP e ReadyMedia possono incontrare gli stessi marcatori tramite splice e sendfile. SMB, HTTPS e SFTP possono essere limitati dalla CPU e dalla cifratura. Nessuna previsione quantitativa per questi servizi da un test di sola page cache.

[Replay e definizioni](https://github.com/LoreXaI/Revival-OS/blob/8e90e8c14e45d26b4ad4ac59c4675b1441eae4ee/tools/kirkwood-sim/growfinal/NATIVE.md) · [Manifesto](evidence/grow-final-02/v1/manifest.json) · [Impronte](evidence/grow-final-02/v1/SHA256SUMS.txt). Grezzi, binari e immagini nel laboratorio privato. A cura di A il trasferimento a main delle conclusioni durevoli alla decisione sulla 1.91.
