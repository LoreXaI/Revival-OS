# C5 e C6 sulla C2 · Contabilità BQL e batching TX

**Decisione di laboratorio.** Prima di introdurre Byte Queue Limits (BQL), verificare il saldo per coda in una replica offline del percorso TX. Prima di raggruppare le scritture di avvio, misurare quante chiamate consecutive allo stesso anello lo permettono. La C2 rimane invariata. Questo studio statico non misura né la profondità reale delle code né il risparmio sul dispositivo.

## Sorgenti e configurazione

Riferimento Linux 6.12.119. Le righe C2 riportate qui si riferiscono a `drivers/net/ethernet/marvell/mv643xx_eth.c` dopo C1 e C2 e prima del generatore C0, SHA-256 `7473c97b7e578c6c7984bc3245a78ee8523ba1e3ef6a15e0a601081cf55be08d`. Il confronto usa [mvneta.c](https://github.com/gregkh/linux/blob/v6.12.119/drivers/net/ethernet/marvell/mvneta.c), SHA-256 `590d61e8dda1b344835a7932b934ae368be932f878454bdbe3f6678af79c52ea`. La configurazione C2 LCD archiviata abilita BQL e DQL, con `CONFIG_MAX_SKB_FRAGS=17`. Manca nel driver C2 la segnalazione dei byte alle API BQL. Le 64 unità di credito TX di C2 sono descrittori recuperabili per callback.

## C5 · Saldo per coda e per ciclo di vita

Usare la stessa `netdev_queue` sia all'accettazione sia alla restituzione. C2 sceglie la coda da `skb_get_queue_mapping` in trasmissione e usa `txq->index` nel recupero. Contare una volta la lunghezza della SKB accettata, conservandola fino alla rimozione dalla FIFO. Le intestazioni replicate da TSO, i frame MAC, i byte TCP e i dati utili SMB hanno denominatori distinti. [mvneta](https://github.com/gregkh/linux/blob/v6.12.119/drivers/net/ethernet/marvell/mvneta.c#L2974-L2999) registra i byte sul successo e li [somma prima di liberare le SKB](https://github.com/gregkh/linux/blob/v6.12.119/drivers/net/ethernet/marvell/mvneta.c#L1867-L1930).

| Punto C2 | Controllo da dimostrare prima di una patch |
| --- | --- |
| 993–1027, ingresso TX | Un fallimento di linearizzazione restituisce BUSY e lascia la SKB al chiamante. Un errore di submit incrementa gli scarti, libera la SKB e restituisce OK. In entrambi i casi nessun addebito. Il solo codice di ritorno esterno non basta. |
| 818–889 e 929–990, submit | Individuare il punto senza più uscite di errore, dopo preparazione e prima della pubblicazione al DMA. Addebitare una volta con `netdev_tx_sent_queue`. Mantenere lock e barriere. Evitare accessi alla SKB dopo il passaggio di proprietà. I due percorsi oggi chiamano `txq_enable` prima di restituire successo. |
| 727–770, 891–927, 960–966, 1057–1125, recupero | Il marcatore di fine SKB è `TX_ENABLE_INTERRUPT`. `TX_LAST_DESC` può invece ricorrere alla fine di ogni segmento TCP nel TSO software. Al dequeue acquisire lunghezza e unità prima di `dev_consume_skb_any`. Non saldare una frazione intermedia. Registrare separatamente errori, recuperi forzati e coda priva della SKB attesa. |
| 2257–2340, NAPI | Accumulare per coda attraverso i turni da 16. Chiamare `netdev_tx_completed_queue` al massimo una volta per coda e ciclo di completamento. Chiudere prima di ogni ritorno, incluso il ripoll anticipato a riga 2295, e prima di `napi_complete_done`. Un evento link nel mezzo deve chiudere il saldo già accumulato prima di un eventuale reset. |
| 493–503, 1020–1021, 2044–2055 | Mantenere stop e risveglio a descrittori. Con 100 segmenti TSO e 17 frammenti la riserva è 217 descrittori. Con la taglia predefinita di 512 si ferma a 295 occupati e si risveglia a 147 o meno. Verificare la taglia effettiva, soggetta a override. Lo stop del driver e lo stop dello stack BQL sono indipendenti. |

In ogni intervallo fra inizializzazione e dismissione della coda deve valere l'uguaglianza

```text
byte accettati = byte restituiti ordinariamente + byte rimossi forzatamente + byte ancora in carico
```

Per l'audit, distinguere anche i byte già liberati ma in attesa di notifica nel poll. Il saldo DQL scende solo alla notifica. Il conteggio della rimozione riguarda l'uscita dalla coda. La consegna corretta sulla rete richiede riscontri separati. Esempio sintetico con una SKB da 60.000 B articolata in 80 descrittori e una da 1.500 B in un descrittore, tutti recuperabili in ordine. Il primo poll recupera 64 descrittori e restituisce zero byte. Il secondo recupera i restanti 17 e restituisce 61.500 B in una sola notifica. Se interviene una dismissione forzata fra i poll restano in carico entrambe le SKB.

I contratti [di accodamento](https://github.com/gregkh/linux/blob/v6.12.119/include/linux/netdevice.h#L3528-L3565) e [di completamento e reset](https://github.com/gregkh/linux/blob/v6.12.119/include/linux/netdevice.h#L3611-L3665) richiedono simmetria. DQL [controlla che il completato non superi il pendente](https://github.com/gregkh/linux/blob/v6.12.119/lib/dynamic_queue_limits.c#L83-L104). Azzerare solo con coda quiescente, dopo avere chiuso tutte le notifiche della generazione precedente. Provare anche il riavvolgimento dei contatori a 32 bit separatamente dal giro degli indici del ring.

### Errori e riavvio

- C2 2549–2577 e 2122–2142. Lo stop disabilita NAPI, resetta la porta e dismette le code TX con recupero forzato. Esigere FIFO vuota, saldo nullo e nessuna notifica tardiva prima della riapertura. Includere il rollback di apertura parziale a 2494–2498.
- C2 2206–2231. Alla perdita del link il driver può forzare il recupero e riscrivere il puntatore. Il percorso passa nel poll ma è esterno al credito TX. Verificare la ripartenza con entrambe le cause di stop presenti e senza un nuovo completamento che possa risvegliare la coda.
- C2 2619–2639, 2523–2547 e 2385–2392. Il timeout ferma le code, esegue reset e start della porta e le risveglia. Lo start riposiziona il puntatore sul produttore. Questa sequenza non contiene lo svuotamento esplicito di `txq_deinit`. Prima di introdurre BQL dimostrare chi conserva o ritira ogni SKB pendente, con produttore, NAPI e DMA coordinati. Un azzeramento indiscriminato potrebbe essere seguito da restituzioni della generazione precedente.
- C2 753–758, 859–888, 923–925 e 970–971. Nel percorso TSO l'uscita anticipata ha un TODO sul rilascio, mentre le chiamate di mapping ordinario mostrate qui non riportano un errore al chiamante. La qualifica del rollback, degli indici e della proprietà dei buffer precede qualsiasi esperimento fisico su questi errori. Tenere eventuali interventi DMA in una serie autonoma.

## C6 · Raggruppare le sole scritture di avvio

[mvneta](https://github.com/gregkh/linux/blob/v6.12.119/drivers/net/ethernet/marvell/mvneta.c#L960-L978) pubblica un numero di descrittori con incrementi al massimo di 255. In C2, righe 477–481, la scrittura in `TXQ_COMMAND` abilita una coda tramite bit. Il DMA può essere già attivo e raggiungere descrittori già pubblicati. Il limite di 255 del controller di riferimento non si trasferisce a C2. Tenere intatti la pubblicazione del primo descrittore, le due barriere, il trattamento di TX_END e la marcatura per SKB. Sopprimere il bit di interrupt dell'ultima parte cambierebbe anche il dequeue.

Una replica deve rappresentare per coda la richiesta di avvio ancora da emettere. Provare un rinvio solo mentre `netdev_xmit_more()` indica altra offerta, la coda può proseguire e il limite locale è rispettato. Scaricare la richiesta alla fine della lista, allo stop del driver o dello stack, al limite e su ogni uscita di errore o BUSY che interrompe un gruppo già accettato. Durante stop o reset si deve invece riconciliare il lavoro senza riattivare una coda disabilitata. Verificare `txq_kick` a 1032–1055 con DMA attivo, inattivo e TX_END concorrente. Nessuna dipendenza da un nuovo pacchetto per avviare l'ultimo.

Il [core TX](https://github.com/gregkh/linux/blob/v6.12.119/net/core/dev.c#L3723-L3749) ricava il suggerimento dalla presenza di un altro elemento nella lista. Il [percorso veloce della qdisc](https://github.com/gregkh/linux/blob/v6.12.119/net/sched/sch_generic.c#L213-L237) calcola il limite da [DQL](https://github.com/gregkh/linux/blob/v6.12.119/include/net/sch_generic.h#L237-L245) per le code con `TCQ_F_ONETXQUEUE`. Su un driver senza contabilità BQL la disponibilità iniziale può essere nulla. Esistono anche altri percorsi di formazione delle liste. Contare quindi le sequenze reali di `xmit_more` sia sulla C2 sia dopo un'eventuale C5. La profondità di una singola SKB TSO non dice quanto spesso arrivino due SKB aggregabili.

## Criteri per procedere

1. Prima della patch, misurare per coda SKB, byte in carico e tempo di permanenza, descrittori occupati, stop e ripartenze per causa, scritture di avvio ordinarie e di recupero, lunghezza delle serie `xmit_more`, errori e tempi di attesa. C0 e T0 da soli non forniscono questi dati. C5 richiede pressione persistente associata alle pause. C6 richiede gruppi abbastanza frequenti da superare il costo di gestione aggiuntivo. Su gruppi di lunghezza L la riduzione massima teorica è L−1 avvii, prima degli scarichi anticipati.
2. Replicare prima il codice estratto su ring lineari, frammentati e TSO, tagli prima e dopo il descrittore finale, budget 0, 16, 63, 64 e 65, wrap del ring, più code, errore sull'ultimo elemento, perdita link, timeout e stop con riapertura. Richiedere simmetria, rilascio una volta sola, progresso fino allo svuotamento, assenza di risvegli persi e nessuna scrittura tardiva. Con C5 l'ordine MMIO del driver deve restare invariato a parità di eventi. Per C6 documentare ogni avvio eliminato.
3. Solo dopo tale verifica, proporre confronti separati C2 contro C2+C5 e C2 contro C2+C6 a carico, cache, crediti e coalescenza costanti. Un confronto combinato richiede prima i due effetti singoli. Usare controlli intercalati, guardia identica, digest, pause applicative, dashboard, ritrasmissioni e CPU/MiB su estremi comuni. Richiedere beneficio replicato oltre la deriva dei controlli, senza regressioni di integrità o progresso. La matrice corrente resta invariata.

C3 riguarda il recupero del deficit RX. C4 resta subordinata alle evidenze temporali del simulatore. C7 Page Pool e le modifiche DMA richiedono verifiche autonome di proprietà, sincronizzazione e durata. Nessuna delle tre variabili appartiene al confronto C5 o C6.
