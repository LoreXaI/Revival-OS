# MEM-01 · contesa tra RX, cache, produttore e manutenzione

**Studio sintetico separato.** L'esperimento valuta quali richieste possono coesistere nelle stesse pagine e il prezzo della contesa. Non misura la memoria disponibile sul NAS. Nessuna osservazione del worker di B entra nel modello. Fault in spazio utente, durata dei buffer RX e durata dei riferimenti TX restano grandezze distinte.

[Protocollo](PLAN.md) · [Storico](replay.py) · [Modello](pressure.py) · [Estensione](falsify.py) · [Test](test_pressure.py)

## Verifica storica

Il riproduttore verifica gli oggetti Git del [ramo SATA a 610c292](https://github.com/LoreXaI/Revival-OS/tree/610c292ea8ada622f184970c5bdf1729f4715460/docs/evidence/v1.91-rc1/sata-mv/k6/ml03) prima di importarli nella directory temporanea. Otteniamo gli stessi 512 record di prova aggregati in 128 gruppi, digest del JSONL `05f56e3977bfcce5495a355f822f29d1264bc410cd6c4a1cd128a92cbcbd5ce1`. Il prestito domina la copia in 64 gruppi e aumenta il picco di memoria vincolata in 32. Questa griglia storica non è una riserva.

Il nuovo modello usa solo il 7042 PCIe a 0/0 µs con due porte attive per check e una LAN GE0. Il controller integrato non produce I/O, IRQ o DMA. La sua qualifica con SATA-01, GE1 e MPP20–23 resta indipendente. Nessuna ipotesi sulle prese eSATA. Si confrontano letture di dati immutabili in chiaro e un produttore con accesso alla cache. Il prestito presuppone che il dispositivo e il servizio possano conservare i riferimenti senza modificare i dati. Non si applica automaticamente a SMB cifrato.

## Domanda e risorse

Otto periodi da 2 ms, otto invii per periodo da 16 KiB, totale 1 MiB. Prima tranche a +40 µs e successive ogni 250 µs. Alternanza di quattro pagine da 4 KiB intere e otto pagine utilizzate a metà. Tre alternative.

- **Copia**. Prendere i riferimenti alle pagine sorgenti e riservare quattro pagine di staging. Leggere e scrivere il payload per un totale di 32 KiB di bus per invio. Rilasciare le sorgenti alla preparazione di GE0. Conservare il buffer di uscita fino allo scadere dei riferimenti dopo il completamento.
- **Prestito**. Vincolare le sole pagine sorgenti per l'intera durata. Nessuna copia intermedia. Le tranche parziali raddoppiano il numero di pagine da mappare a parità di quantità inviata.
- **Selettivo**. Prestare quando bastano quattro pagine intere. Copiare negli altri casi. In questo esperimento il numero di byte di staging risparmiati sul bus per MiB inviato è 1 MiB, contro 2 MiB per il prestito integrale.

Nel check ciascun membro fornisce 128 KiB per periodo, in un'unica coppia o in quattro coppie da 32 KiB. Totale fisico 2 MiB. I due membri operano in parallelo ma ogni disco serializza i propri comandi. Servizio ipotetico di 40 µs più byte divisi per 100 MiB/s. La geometria è un controfattuale di memoria e non una patch al controllo MD. Entrambi i buffer di una coppia restano vivi fino al confronto completato dalla CPU, anche quando il DMA dell'uno è terminato. Nessuna irrealistica restituzione al completamento del primo membro.

Un solo core serializza preparazione, costo delle sincronizzazioni e confronto. La copia trattiene il core durante la prenotazione FIFO di lettura e scrittura e per altri 6 µs. Per il prestito si usano 1 µs più 0,5 µs per pagina. La conclusione TX costa 1 µs. Preparazione e confronto storage costano 2 µs ciascuno, più l'attesa di lettura sul bus nel confronto. Per ogni pagina mappata si aggiungono 0,1 o 2 µs all'inizio e alla fine. I costi non sono calibrati né stimati dalle durate Python. I servizi sul bus da 1.152 o 4.608 ns per 4 KiB includono l'attesa di memoria. La coda DMA autonoma aggiunge 2 µs per GE0 e 20 µs per ciascuna porta SATA. Mancano IRQ reali, interruzioni del produttore, scheduling Linux, ritrasmissioni, frammentazione fisica e feedback TCP. Le attese sincrone pessimistiche sono già nella CPU. Non si aggiungono un'altra volta.

### Invarianti e voci contabili

- Il budget è **marginale**. Rimangono 144 pagine dopo C2 e servizi residenti. Il worker Samba ipotetico sottrae solo crescita privata aggiuntiva di 0 o 32 pagine. Le 0, 32, 64 o 96 pagine RX sono differenze rispetto a C2, ferme per l'intera prova, mai valori del parametro pool_size. FIFO all'ammissione. Si conta la coda di domande, che non possiede ancora pagine. Una singola richiesta troppo grande esclude l'intera prova. Un'ammissione possibile può produrre comunque attesa dietro una richiesta più grande.
- Le pagine sorgenti in cache diventano vincolate all'ammissione. Erano recuperabili e non sono già sottratte dal budget di 144. Le 32 pagine calde che si vuole conservare sono altre pagine indipendenti. La voce cache_displaced vale max(0, 32 + picco vincolato − budget residuo). Include l'eventuale pressione del solo worker o di RX prima degli invii. È una soglia di capienza, non una previsione diretta di fault, espulsioni o letture fisiche. Il modello non misura il costo dell'eventuale ricostruzione della cache.
- Le identità sono coppie di numero di richiesta e ruolo. Ogni gruppo di pagine è disgiunto e possiede al massimo un mapping per pagina. Il picco mapped è un sottoinsieme del picco di memoria, mai un termine da sommare. mapped_ns misura l'integrale delle pagine nel tratto operativo DMA, dopo il costo iniziale e prima del costo finale di sincronizzazione. page_ns estende l'integrale alla vita completa delle pagine. Le unità sono pagine × ns. Le pagine TX possono restare vincolate per 50 µs o 3,2 ms dopo il lavoro CPU di completamento. Il bilancio prosegue oltre i 16 ms fino al drenaggio finale. La voce tail_pages usa intervalli chiusi a sinistra e aperti a destra.
- Il p99 corrisponde al massimo su 64 richieste TX per prova, dalla domanda al completamento CPU. La voce raid_last_ns è il massimo su otto periodi del ritardo fra inizio del periodo e ultimo confronto della relativa coppia o delle quattro sottocoppie. La soglia è 2 ms. Una prova in ritardo può essere interamente drenata. Il tempo di propagazione e la memoria restano grandezze distinte.

## Prima griglia

[576 esecuzioni](pressure.json) su 64 condizioni incrociate con tre geometrie storage e tre modalità di invio. Si ripetono due volte per verifica, senza raddoppiare i casi. Le stesse ipotesi sono condivise tra molte prove. Nessuna percentuale ha validità statistica per il NAS.

| Confronto | Coppie complete | Dominanze | Picco RAM più alto | p99 GE0 più alto | Ultimo confronto RAID più tardi |
|---|---:|---:|---:|---:|---:|
| Prestito integrale contro copia | 168 | 81 | 39 | 56 | 31 |
| Selettivo contro copia | 168 | 168 | 0 | 0 | 0 |
| Check 32 contro 128 KiB per membro | 120 | 40 | 0 | 0 | 54 |

Per ammettere almeno una coppia da 128 KiB per membro servono 64 pagine, per 32 KiB ne bastano 16. Queste soglie di ammissione non garantiscono la puntualità. Con 32 pagine private aggiuntive, il massimo incremento RX compatibile con le due geometrie è rispettivamente 48 e 96 pagine. Con una riserva separata di 32 pagine calde i massimi scendono a 16 e 64 pagine. Sommare anche un invio sovrapposto richiede ulteriore spazio. Il check grande esclude 72 dei 192 casi. I blocchi piccoli rendono ammissibili questi 72 casi e alleviano la pressione sulla cache in 78 delle 120 coppie complete. Compaiono tuttavia confronti oltre i 2 ms in 122 casi su 192 con blocchi piccoli e in 72 su 120 ammessi con blocchi grandi. Una riduzione uniforme della granularità non protegge tutti i servizi.

Un esempio con bus veloce, sincronizzazione da 100 ns, worker invariato, incremento RX 64 pagine, copia e check grande mostra la differenza tra capienza e ritardo. Portando la vita aggiuntiva dei riferimenti da 50 µs a 3,2 ms il picco sale da 76 a 80 pagine, il limite disponibile. Il p99 GE0 cresce da 90,952 µs a 20,147 ms, il confronto RAID più lento da 1,475 ms a 20,839 ms. È un effetto della FIFO con risorsa satura, non una pausa misurata sul QNAP.

## Verifica e riproduzione

[Revisione del bilancio RX](REVIEW.md). Dalla directory di questa nota, con Python 3.11+ standard e il commit 610c292 disponibile negli oggetti Git locali. Serve anche il modello A2 in ../model. La destinazione deve essere nuova e privata.

```bash
out=$(mktemp -d)
bash verify.sh "$out/run" "$(git rev-parse --show-toplevel)"
```

La verifica ricostruisce le prove precedenti e genera due repliche con semi hash 201 e 202. I dati non dipendono dal caso. La directory 201 contiene pressure.csv con tutte le prove primarie, extension.jsonl con i tentativi di falsificazione e i tre riassunti. Uno stato not_admissible indica rifiuto prima della prova, con metriche assenti. Il CSV originario deve mantenere il digest congelato prima di estendere il modello. Nessun accesso al banco.

## Tentativo di falsificazione

L'[estensione](extension.json) conserva il digest del CSV primario. Su 336 gruppi e 1.008 esecuzioni aggiunge una fase alternativa, inverte l'ordine del layout e varia durata dei riferimenti e costo del vincolo. Otto test superati e due repliche identiche. Il vantaggio del prestito selettivo è condizionato dal costo di presa dei riferimenti.

| Costo per pagina | Dominanze su 112 | CPU minore | Ritardo GE0 maggiore | Ultimo confronto RAID più tardi |
|---|---:|---:|---:|---:|
| 0,5 µs | 112 | 112 | 0 | 0 |
| 8 µs | 51 | 56 | 41 | 33 |
| 16 µs | 12 | 22 | 86 | 79 |

Su bus veloce senza attese, il pareggio per una tranche piena si ha a (5.000 + 8 × 1.152) / 4 = 3.554 ns per pagina. Sul bus lento diventa 10.466 ns. Il test copre anche 1 ns sopra e sotto ciascuna soglia. Con check concorrente, fase 40 µs, rilascio dopo 100 µs, 144 pagine disponibili e costo del vincolo di 8 µs sul profilo veloce, la CPU sale da 1.813.248 a 2.382.336 ns. Nello stesso profilo con vincolo da 0,5 µs il prestito integrale risparmia quattro pagine di picco al rilascio dopo 100 µs e ne vincola quattro in più al rilascio dopo 1 ms. I due campioni non stabiliscono una soglia monotona. Prima di considerare un prototipo servono i costi per segmento, i riferimenti effettivi e la distribuzione dei rilasci.

## Margine per un check durante RX

Il [controllo A2](margins.json) confronta la memoria logica a istanti uguali contro R0. Ring 128, mapping persistente, un lotto da 64 frame, ultimo rilascio dopo 5 ms, nessun clone. Ogni differenza è arrotondata per eccesso alla pagina successiva. Le colonne indicano le pagine **aggiuntive** incluse le stime dei metadati. I campioni a riposo includono le pagine riutilizzabili ancora residenti. Il massimo budget privato compatibile con una singola coppia da 128 KiB per membro è 80 meno il numero riportato, prima di altre prenotazioni. Un risultato negativo indica impossibilità entro questa ipotesi di memoria.

| Capacità ptr_ring | Primo riempimento | R2 dopo il lotto | R2 a riposo | R3 su frame da 64 B dopo il lotto | R3 su frame da 64 B a riposo |
|---|---:|---:|---:|---:|---:|
| 8 | 59 | 91 | 59 | 43 | 51 |
| 32 | 59 | 91 | 83 | 43 | 51 |
| 128 | 59 | 91 | 115 | 43 | 51 |
| 512 | 60 | 92 | 116 | 44 | 52 |

Per frame da 1.500 B R3 coincide con R2. Una crescita del delta a riposo può derivare anche dal rilascio dei blocchi frammentati di R0. Il risultato non indica una crescita spontanea del pool. Nell'esempio con 32 pagine private aggiuntive, per lasciare spazio a una coppia grande il delta deve restare entro 48 pagine. R3 sui piccoli frame soddisfa questa condizione dopo il lotto ma non al primo riempimento né a riposo. Non dimensionare la coda da un solo istante. Nessuna conclusione sulla capienza reale del NAS.
