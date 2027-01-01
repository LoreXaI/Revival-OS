# TCP-CREDIT-02B · Quando il credito protegge dal sovraccarico?

**Conservare REF sulla H3.** Limitare il nuovo credito RX a 128 KiB per flusso può evitare una seconda raffica di scarti. Nella simulazione con recupero guidato dagli ACK il vantaggio dipende da come si accumulano e si liberano i riscontri. La regola attivabile localmente non ottiene una vittoria sui 44 confronti riservati. In 17 supera almeno un limite di regressione.

Ricerca offline sulla 1.91, Linux 6.12.119. [TCP-CREDIT-01](tcp-credit-01.md) e [TCP-CREDIT-02](tcp-credit-02.md) restano invariati a `88cf9275`. Qui si separa la protezione del lettore sotto sovraccarico dall'obiettivo ordinario. Nessuna nuova misura sul silicio o in ARM926, modifica al firmware o richiesta di banco.

## Perché il miglioramento era neutro?

La [replica dell'allegato](evidence/tcp-credit-02b/v1/replica.txt) coincide byte per byte con l'esecuzione dello script ricevuto. Un secondo esecutore RX riusa la matematica di Flow e ricostruisce il ciclo degli eventi senza modificare il sorgente a runtime. Le prime due fasi coincidono sui sei indicatori e sul lavoro CPU con il replay storico `learning.json` di impronta `c39adb09c744035b6bf54df97e9c7c5a766398ec1014cc39eb854b17e68e66cb`.

| Fase | Scarti REF → C2 | Fine complessiva in ms | p99 lettore in ms | p99 concorrente in ms |
| --- | --- | --- | --- | --- |
| 0 µs | 72 → 35 | 108,189 → 95,442 | 16,561 → 3,396 | 2,522 → 2,473 |
| 193 µs | 71 → 29 | 108,275 → 95,491 | 16,721 → 3,445 | 2,599 → 2,379 |

Il criterio ordinario esige un miglioramento del p99 del **concorrente** oltre la dispersione A/A in entrambe le fasi. Il primo guadagno è 49,216 µs contro 76,760 µs richiesti. Lo zero rimane corretto. Il vantaggio sul lettore è ampio, ma il lavoro CPU simulato nella prima coppia scende solo da 82,774 a 82,736 ms. Gran parte del tempo recuperato riguarda l'attesa.

## Come confrontare le politiche?

Il [piano fissato prima delle prove](https://github.com/LoreXaI/Revival-OS/blob/3d749b6f374dfa4f2fb9ba57d9e846b8d1592770/tools/kirkwood-sim/tcpcredit/overload/PLAN.md) richiede meno scarti e un guadagno oltre due slot (24,608 µs) su durata complessiva o p99 del lettore. Nessun aumento degli scarti o peggioramento oltre due slot su durata, fine dell'ultimo lettore, peggiore p99 dei lettori, p99 e massimo del concorrente. Ogni violazione vale un veto. A parte si conta Pareto senza tolleranza sui sei indicatori, almeno uno migliore e nessuno peggiore. Un risultato robusto deve valere in tutte le fasi. Le fasi sono correlate.

* **REF** usa il credito nativo del modello. **Ideal** richiede C2 da 20 a 55 ms. Con fase positiva conosce in anticipo l'arrivo della pressione.
* **Gate** usa solo il completamento di un poll da 64 pacchetti. Richiede C2 per 16 ms rinnovabili. Basta una scadenza verificabile alla selezione della finestra. Nessuna conoscenza delle perdite o del periodo effettivo. Il costo aggiuntivo della decisione è assunto nullo, a favore della variante.
* Dose complessiva di 8 MiB su connessioni calde, spazio iniziale 512 KiB per flusso, limite 2 MiB, MSS 1.448 B, una trama ogni 12.304 ns sul collegamento comune, 120 µs per tratta, anello da 128. Letture fino a 16 KiB, p99 fra traguardi da 64 KiB. Il concorrente presenta 144 richieste da 25 µs ogni 400 µs. Blocchi CPU periodici fra 20 e 55 ms. La fase trasla sia il primo blocco sia le richieste, con controllo separato a richieste ferme.
* I prezzi di [sviluppo](evidence/tcp-credit-02b/v1/dev.json) sono quelli precedenti. Il lavoro CPU include i blocchi e il servizio della domanda. La conclusione richiede lettura, conferma integrale, fine del concorrente e drenaggio. Il tempo dall'ultimo invio è riportato a parte.

## Quanto conta il recupero?

Con riparazione fissa a 20 ms e periodo 8 ms, REF scarta in 0/6 fasi a 1.200 µs, 3/6 a 1.400 e 6/6 da 1.500. A 1.600, 1.800 e 2.000 µs ideal vince sempre. A 1.800 µs la mediana delle variazioni percentuali di durata è −11,75% con 20 ms, −3,91% con 5 ms e +0,01% con 1 ms. Gli scarti dipendono anche dal momento del reinvio. A 5 ms REF ne accumula più che a 20 ms.

| Blocco da 1.800 µs ogni 8 ms | Ideal vittorie / veti | Gate vittorie / veti | Pareto ideal / gate |
| --- | --- | --- | --- |
| Fisso 20 ms | 6 / 0 | 0 / 6 | 6 / 0 |
| Fisso 5 ms | 6 / 0 | 6 / 0 | 6 / 6 |
| Fisso 1 ms | 0 / 2 | 0 / 0 | 1 / 1 |
| Guidato dagli ACK | 1 / 4 | 0 / 3 | 1 / 0 |
| Guidato dagli ACK senza taglio cwnd | 1 / 4 | 0 / 3 | 1 / 0 |

Al variare del periodo fra 4, 8, 12 e 40 ms, ideal con 20 ms fissi vince in 6, 6, 6 e 1 fasi. Con gli ACK vince in 1, 1, 0 e 0. Gate con gli ACK non vince in alcuna delle 66 coppie di sviluppo, ha 11 veti e 12 miglioramenti di Pareto. Un miglioramento senza regressioni può essere piccolo o lasciare invariati gli scarti.

### Quali eventi distingue il nuovo mittente?

[SIM-07C, G7–G10](sim07c-meccanismi.md) distingue 64 eventi LOSS_PROBE, 45 copie con DSACK e 19 invii nuovi. Documenta anche il riordino e la perdita di una copia. [MEM-04B](mem04b.md) mostra a 544 KiB una prima sendmsg di 584.992 B contro 556.032 B con ACK ritardati di 12 ms. Queste prove motivano i controlli, senza assegnare alle perdite fisiche un costo costante.

Il [mittente semplificato](https://github.com/LoreXaI/Revival-OS/blob/901c9f937f86309479622d88bc4b693da7fddc23/tools/kirkwood-sim/tcpcredit/overload/recovery.py) ignora gli scarti fino al riscontro. Il ramo rack confronta tempi di invio con dati confermati più recenti, attende un margine di riordino di un quarto dell'RTT stimato, azzerabile dopo tre segmenti selettivi o durante recupero. Riduce cwnd a 717/1024 per episodio. TLP privilegia dati nuovi autorizzati e altrimenti tenta la coda. Il ritardo della sonda è due RTT più 2 ms arrotondato al tick, con margine di 200 ms per un solo segmento. Il timeout di ripiego è RTT più 200 ms.

I controlli in dev.json separano un buco e quattro buchi (una e quattro ritrasmissioni), riordino di 2 e 50 slot (zero perdite, zero e una copia superflua), ultimo ACK ritardato di 35 ms (una TLP duplicata senza perdita), ultima trama persa (un timeout), due trame finali perse (una TLP e un recupero da ACK) e perdita anche della sonda (due timeout). Le copie ripetute devono uguagliare scarti più duplicati a fine dose. Il test unitario controlla anche la sonda con dati nuovi.

Il confronto con tcp_recovery.c e tcp_output.c di Linux 6.12.119 è funzionale. Si usano riscontri aggregati, informazioni SACK complete, RTT stimato costante, valutazione del riordino agli ACK e crescita cwnd semplificata. Mancano la macchina completa dei timer RACK, PRR, CUBIC, DSACK e i costi reali del mittente. I duplicati sono contati all'arrivo. Nessuna stima della frequenza di questi casi sulla LAN.

## Quanto anticipo serve?

Nelle sei fasi da 1.800 µs, subito prima della prima perturbazione, profondità e picco dell'anello, poll eseguiti, richieste in attesa, poll pieni e byte accodati per flusso coincidono con REF senza blocchi. Questi segnali non distinguono il futuro sovraccarico. L'esaurimento del budget è osservabile solo dopo che il core è tornato disponibile.

A fase zero con recupero guidato dagli ACK il primo scarto cade a 21,458176 ms. Gate decide e modifica l'offerta a 22,196416 ms. Il mittente riceve l'ACK a 22,319456 ms. Il primo invio impedito e la prima divergenza da REF sono a 22,504016 ms, **307,600 µs dopo la decisione e 1.045,840 µs dopo il primo scarto**. Il limite riguarda il credito futuro. In tutte le fasi i 35, 29, 42, 29, 42 e 29 scarti di gate precedono il primo poll pieno completato. In tre fasi un'offerta diversa lascia identica la sequenza degli invii.

C'è anche un secondo percorso. Con periodo 8 ms, blocco da 1.500 µs, fase 193 µs e ritardo fisso di 20 ms, il limite impedisce un ACK di aggiornamento a 24,472656 ms. Gli invii divergono a 24,595696 ms senza alcuna offerta ridotta trasmessa. Il confronto include pertanto sia il credito annunciato sia l'assenza dell'aggiornamento.

I [controlli di sincronia](evidence/tcp-credit-02b/v1/checks.json) mostrano che facendo partire ideal insieme al primo blocco si perde anche l'unica vittoria su sei con gli ACK. A fase del concorrente fissa rimane una vittoria. Il tick da 1 ms non cambia il numero di vittorie. Con 1 MiB già concesso in apertura del tratto caldo le due varianti vincono quattro volte e hanno due veti ciascuna.

### L'eccezione degli ACK accumulati

Trattenendo i riscontri da 20 a 32 ms e rilasciandoli insieme, gate e ideal vincono 6/6, con 2/6 Pareto stretti ciascuno. Per gate il delta mediano è −35 scarti, −522,920 µs di p99 del lettore e **+12,304 µs** di durata, entro la tolleranza. A fase zero i primi 35 scarti precedono la decisione. REF ne accumula altri 35, gate nessun altro. I primi invii cambiano solo a 32,556384 ms.

Nel [controllo esplorativo successivo alla riserva](evidence/tcp-credit-02b/v1/ack.json), ogni cella indica vittorie su sei di ideal / gate. Il blocco CPU rimane da 1.800 µs ogni 8 ms.

| Trattenimento da 20 ms | Rilascio insieme | Distanza minima 4 slot fra ACK dal blocco in poi |
| --- | --- | --- |
| 4 ms | 6 / 6 | 5 / 6 |
| 8 ms | 0 / 0 | 0 / 0 |
| 10 ms | 3 / 3 | 2 / 3 |
| 12 ms | 6 / 6 | 1 / 5 |
| 14 ms | 6 / 6 | 0 / 4 |
| 16 ms | 3 / 3 | 0 / 1 |
| 20 ms | 4 / 0 | 0 / 0 |

Anche spostando solo l'inizio dell'attesa di 12 ms di +2 e +4 ms, gate con rilascio simultaneo scende a cinque e due vittorie. Il caso da 4 ms merita di essere conservato come esempio positivo. Nessuna di queste attese è un predittore disponibile al ricevitore prima della decisione. I quattro slot sono un'ipotesi di spaziatura da 49,216 µs. Non si può dedurre un limite ottimale in ms.

## Che cosa succede fuori dallo sviluppo?

La [riserva](evidence/tcp-credit-02b/v1/reserve.json) usa quattro fasi ulteriori (71, 617, 1.379, 2.671 µs) su undici geometrie. Il [codice della politica](https://github.com/LoreXaI/Revival-OS/tree/88c3016492a1a91248f967a80bb88afaad41c5e5/tools/kirkwood-sim/tcpcredit/overload) precede l'apertura della riserva. Nessuna taratura. Con recupero guidato dagli ACK, ideal ha una vittoria, 19 veti e quattro Pareto. Gate ha zero vittorie, 17 veti e due Pareto. Eliminare il taglio cwnd non cambia il numero di vittorie.

* Blocchi da 1.750 µs ogni 7 ms. A 420 µs per tratta, gate risparmia in mediana 80,5 scarti e 664,416 µs di p99 del lettore, ma il completamento peggiora di 1,2304 ms. Quattro veti. A 40 µs ci sono ancora quattro veti.
* Due flussi si dividono la dose e il collegamento. Gate ha due Pareto e due veti. A quattro flussi non cambia gli scarti. Imporre 128 KiB per socket non equivale a imporli all'intero NAS.
* Limite iniziale e massimo di 128 KiB, lettore con verifica integrale e due lettori lenti senza blocchi non danno vantaggi. Il massimo di 1 MiB con partenza a 512 KiB non cambia il giudizio rispetto al nominale. L'unica vittoria di ideal arriva con 6.000 ns/KiB di lavoro aggiuntivo. Nella combinazione di due flussi, 280 µs per tratta, 256 KiB e 4.000 ns/KiB con 1.900 µs ogni 11 ms, nessuna vittoria.
* In revisione si è anticipata l'applicazione del limite di memoria all'assegnazione, prima del controllo di emissione dell'ACK alla lettura. Una regressione copre il caso. Il replay completo restituisce identici risultati e impronte prima e dopo.

**Condizione di riapertura**. Servirebbe un segnale già noto prima del blocco, per esempio lavoro locale costoso già ammesso, oppure una traccia con seconde raffiche ripetute dopo il tempo di risposta effettivo del mittente. Richiedere conferma su casi nuovi con gli stessi controlli sul concorrente. Nessuna scelta di soglie a posteriori, classificatore aggiuntivo o raccomandazione di installazione.

## Come verificare?

[Codice riproducibile](https://github.com/LoreXaI/Revival-OS/tree/901c9f937f86309479622d88bc4b693da7fddc23/tools/kirkwood-sim/tcpcredit/overload) su experimental/kirkwood-sim. Dalla radice del ramo, senza rete, guest o NAS.

```sh
cd tools/kirkwood-sim
d=$(mktemp -d)
e=../../wiki/docs/testing/evidence/tcp-credit-02b/v1
python3 -B -m unittest tcpcredit.overload.test_overload
python3 -B -m tcpcredit.model.learning "$d/learning"
for k in dev checks reserve ack
do
    python3 -B -m tcpcredit.overload "$k" "$d/$k" --learning "$d/learning"
    cmp "$d/$k/report.json" "$e/$k.json"
done
cmp "$d/dev/replica.txt" "$e/replica.txt"
python3 -B -m tcpcredit.overload.extract "$d" > "$d/phases.csv"
cmp "$d/phases.csv" "$e/phases.csv"
(cd "$e" && sha256sum -c SHA256SUMS.txt)
```

[Tabella per dose](evidence/tcp-credit-02b/v1/phases.csv), [manifesto](evidence/tcp-credit-02b/v1/manifest.json) e [impronte](evidence/tcp-credit-02b/v1/SHA256SUMS.txt). Le 1.926 righe comprendono 990 dosi di sviluppo, 216 controlli di sincronia, 396 in riserva e 324 esplorative, inclusa la ripetizione del caso a 12 ms. Gli undici controlli elementari REF sono a parte. I rapporti fissano il digest di ogni runs.json rigenerabile. Gli originali restano nel deposito privato tcp-credit-02b con l'allegato di impronta indicata nel piano.

Nel CSV il prefisso dello scenario è il ritardo fisso in ms oppure rack o uncut. b indica durata e p periodo in µs. Nel supplemento ack la chiave è attesa in ms, spaziatura in slot, spostamento in ms. Le colonne temporali terminano in ns o us. peak_queue indica il massimo individuale in byte, ooo gli arrivi fuori ordine e drops gli scarti. first indica il primo evento fra i flussi, il campo vuoto un evento assente. I tre giudizi binari confrontano sempre con REF della stessa dose. Nelle mediane dei rapporti l'ordine degli indicatori è quello di metrics. Le percentuali della replica si calcolano per coppia prima della mediana.
