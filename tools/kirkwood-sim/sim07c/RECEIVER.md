# SIM-07C · Perché ricompare la coda in RX?

## Attese prima dei nuovi calcoli

Riferimento [c18f8df](../../../wiki/docs/testing/ritrasmissioni.md), ramo di ricerca. Il 189, le prove precedenti e i segni sui singoli casi sono già noti. Le seguenti attese guidano un confronto retrospettivo e sintetico, senza pretesa di validazione indipendente. Nessun avvio, nuovo campione o accesso al banco.

1. Sul clock NAS la chiusura del poll precede la maggior parte dell'attesa nei 15 casi lenti. Confrontare il 189 con gli altri blocchi per avanzamento finale a parità di numero di poll. Verificare anche la durata della raffica già osservata alla coda e il tempo residuo del poll. Se i due valori del 189 hanno precedenti uguali o superiori senza duplicati, nessuno dei due massimi identifica da solo il caso.
2. Sulla GE1 diretta del portatile mi aspetto ancora repliche con DSACK e resti di 376 B a ritmo imposto. Tenere separati 83, 84, 84a e la caratterizzazione 94. A domanda libera distinguere una media di 376 B dalla possibilità aritmetica di una miscela di 376 e 1.448 B. Conservare sia GE0 sia GE1, prove simultanee e singole. Non attribuire una relazione causale a porte che cambiano anche mittente e percorso.
3. Nelle prove senza duplicazione introdotta, isolare i casi con prefisso 5.792 B e senza ritardo artificiale dal singolo segmento residuo. Mi aspetto che il lettore immediato accorci la mediana dell'attesa coda → ACK sia tra due guest sia da Ryzen verso guest. Verificare anche i confronti individuali, i casi senza replica, i cambi degli ACK intermedi e le differenze di timer. La sequenza copia → ACK con DSACK sostiene la reazione del ricevitore. Non dimostra che l'ACK fosse altrimenti lontano.
4. Nel modello a eventi fissare la coda nel tempo locale sintetico, rappresentare separatamente consegna dopo GRO, possesso del socket, smaltimento del backlog, lettura, decisione ACK, scadenza del mittente e riscontro del duplicato. Variare una sola attesa per volta. Il lettore pronto dovrebbe aiutare solo dove la lettura anticipa effettivamente l'ACK. Un ACK intermedio tempestivo fino a 65.160 B dovrebbe impedire la sonda breve anche con lettura tardiva. Stesso ordine osservato con risposta naturale già imminente e con risposta sollecitata indica che quel solo ordine non discrimina la causa.
5. Confrontare l'iniezione di un duplicato con il trattenimento dell'ACK e con la perdita effettiva di una trama nel ponte virtuale. L'intervallo ripetuto può coincidere a cause diverse. I contatori da soli non dovrebbero separare sistematicamente l'ordine degli eventi. Nessuna politica di produzione o soglia di SCHED-01.

## Cosa si localizza sul NAS?

Nella [finestra 7](../../../wiki/docs/testing/evidence/eth06/f6-86-v1/block189.json) l'intervallo osservabile fra fine del poll della coda e ingresso del primo ACK cumulativo nel driver dura **3.941,340 µs**, di cui 3.896,235 precedono il secondo ingresso dei 376 B e 45,105 lo seguono. La fine del poll è un marcatore del driver. Mancano il timestamp preciso di consegna sopra GRO, l'istante di accettazione in TCP, possesso e rilascio del socket, fine del backlog, lettura, decisione ACK e scadenza del mittente.

Il [testimone a 512 blocchi](../../../wiki/docs/testing/evidence/sim07/v2/rx-clock.json) comprende 75 controlli con lo stesso avanzamento finale di 59.744 B e tre poll dei dati originali. In 20 la durata primo dato → coda raggiunge o supera quella del 189, in 5 lo fa il tempo dalla coda a fine poll, in 3 entrambi. Nessuno ha una copia e il massimo post-poll fra questi controlli è 2.773,245 µs. Questo riduce la forza esplicativa dei due tempi isolati. L'avanzamento finale è noto solo dopo l'ACK. La selezione serve alla diagnosi.

Nel kernel della famiglia 6.12.119, verificare insieme [scelta e rinvio al backlog](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp_input.c#L5810-L5845), [rilascio del socket](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp_output.c#L1142-L1174) e [pulizia del buffer di ricezione](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp.c#L1459-L1509). La lettura può anticipare l'ACK quando lo stato della connessione lo consente. Mancano il ramo effettivo e la sequenza interna sul 189.

## Il percorso diretto conserva il fenomeno?

Sì, per la famiglia RX. GE1 collega direttamente l'i3 al NAS. GE0 arriva al Ryzen sulla LAN. La comparsa su GE1 esclude la necessità del percorso LAN verso Ryzen per questa famiglia. Gli estremi, la porta e il percorso variano insieme.

| Serie | MiB RX GE0 / GE1 | Repliche RX GE0 / GE1 |
|---|---:|---:|
| [83](../../../wiki/docs/testing/evidence/eth06/flows83-v1/flows.csv), 2 e 4 MiB/s | 96 / 112 | 22 / 24 |
| [84](../../../wiki/docs/testing/evidence/eth06/turn84-v1/ladder-84.json), 8 MiB/s | 64 / 64 | 2 / 5 |
| 84 libero | 64 / 64 | 82 / 81 |
| [84a libero](../../../wiki/docs/testing/evidence/eth06/turn84-v1/plateau-84a.json), doppio | 256 / 256 | 313 / 303 |
| 84a libero, singoli | 256 / 256 | 28 / 53 |
| [94](../../../wiki/docs/testing/evidence/eth06/char-94-v1/flows.json), costo, 27 posizioni ammesse | — / 432 | — / 148 |
| 94, sonde spente, posizioni 30–48 | 160 / 160 | 51 / 48 |
| 94, riscontri di percorso 51 e 52 | 16 / 16 | 2 / 5 |

In ogni gruppo i DSACK coincidono numericamente con le repliche, RTO zero. Nessuna replica TX in questi flussi. Non sommare ai censimenti precedenti. Nel 94 le posizioni 7, 28, 49 e 50 rimangono escluse. Le righe di costo comprendono più configurazioni. I riscontri di percorso restano distinti, pur con sonde spente. Nei dati 84, 84a e 94 la differenza S fra segmenti dati emessi ed entrati è zero. Il CSV 83 manca del secondo estremo necessario per questo calcolo.

Ogni flusso RX cadenzato ammette una spiegazione con sole code di 376 B. Dei sei flussi liberi, cinque falliscono anche ammettendo la miscela di 376 e 1.448 B. L'unico compatibile è GE1 singola in 84a. Si controllano segno, divisibilità per 1.072 e numero massimo delle code. Nessun conteggio di host diventa un'etichetta per pacchetto.

## Il duplicato provoca l'ACK?

Per entrambi i mittenti il ricevitore è ARM926. Con prefisso 5.792 B, senza trattenimento artificiale, la mediana dal primo passaggio della coda al primo ACK cumulativo sul collegamento virtuale cambia con la lettura del suffisso. Il lettore immediato chiama recv senza attendere il segnale di sblocco, il differito attende il segnale dopo il riscontro.

| Mittente | Casi per modalità | Mediana immediato / differito, ms | Repliche immediato / differito |
|---|---:|---:|---:|
| [ARM926](../../../wiki/docs/testing/evidence/eth06/f6-86-v1/native.json) | 2 | 1,095 / 28,322 | 0 / 1 |
| [Ryzen](../../../wiki/docs/testing/evidence/eth06/live-92-v1/audit.json) | 3 | 0,812 / 4,599 | 0 / 2 |

Il contrasto persiste nei cinque abbinamenti per stato della sonda e fase. Cambiano anche SRTT, ACK intermedi e programmazione del mittente. Nel caso 5 ARM il lettore differito ha atteso 43,602 ms dal passaggio della coda, senza copia, dopo un ACK fino a 65.160 B. Nel caso 5 Ryzen l'assenza di ACK intermedi accompagna lo scatto e il primo riscontro incorpora il DSACK. Nel controllo 7 Ryzen, con un solo segmento pendente, il timer è armato a 202 tick. Con prefisso 65.160 B il caso 3 ARM ha persino un ACK più rapido del 4 a lettura immediata. Evitare una regola universale sul lettore.

**Intervento sul duplicato.** Nelle sei [iniezioni anticipate ammesse](../../../wiki/docs/testing/evidence/eth06/f6-86-v1/guest.json) il contatore TCPDSACKOldSent cresce sempre di uno. In quattro casi la copia precede il primo ACK cumulativo che già contiene il DSACK esatto. In due l'ACK è già passato. Nel primo gruppo il ricevitore ha elaborato la copia prima di costruire l'opzione. Manca l'ora a cui sarebbe uscito l'ACK naturale senza la copia. L'effetto temporale resta da attribuire.

**Controllo con perdita.** Nel [ponte QK-TCP](../../../wiki/docs/testing/evidence/eth06/qk-tcp-v1/condition01.json), sulle due direzioni con blocchi da 64 KiB, lo scarto effettivo di una trama produce la ripetizione [261.768, 262.144) senza DSACK. Trattenendo l'ACK già osservato invece si ripete lo stesso intervallo con DSACK e Loss Probe in entrambi i versi. Entrambi i riferimenti senza intervento sono puliti. Questo controllo riguarda la perdita virtuale deterministica di una trama dati.

## Quanto può cambiare la lettura nel modello?

Estensione di [SIM-07B](../sim07b/tcp.py), con la distinzione tra ACK naturale e sollecitato di [F6](../qk01/eth06/f6_ack.py). Tempi in µs da una partenza sintetica della coda. Restano 42 segmenti pendenti. All'andata 100, ritardo dopo ingresso fino alla consegna sopra GRO 50, ritorno e applicazione al mittente 200. TCP accetta i dati dopo il più tardivo fra consegna e rilascio del socket, più il lavoro sul backlog. L'ACK naturale attende la lettura e altri 50 µs oppure scatta dopo 40 ms dall'accettazione. Ipotesi di ramo, senza implementazione dello stack nel modello.

SRTT sintetico di 1 ms e fase zero, scadenza a 4 ms come in SIM-07B. Si conta una replica se l'ACK non è ancora applicato e non ci sono nuovi dati fino al rilascio a 15.625 µs. Un riscontro parziale fino a 65.160 B applicato prima della scadenza e prima del riscontro finale sposta l'orizzonte oltre la raffica per il segmento residuo. Si assume un limite di 200 ms, senza predire il timer effettivo. Il confronto finisce al rilascio successivo. Oltre quel limite i tempi sono valori ipotetici a raffica isolata. La copia arriva dopo 100 µs dalla scadenza e può produrre il riscontro 50 µs dopo che anche i dati originari sono stati accettati. Si assume che il ricevitore consegni in ordine le due copie.

- Con disponibilità del lettore a 950 µs il primo ACK arriva al mittente a 1.200 µs. A 3.900 µs parte a 3.950 ma arriva dopo la scadenza, quindi può esserci ripetizione anche con l'ACK già partito.
- A 4.080 µs la copia entra prima dell'ACK, che rimane naturale. A 4.100 i due meccanismi pareggiano a 4.150 µs. A 6.000 il primo ACK resta a 4.150 ma la copia lo anticipa di 1.900 µs. L'ordine da solo lascia aperti entrambi i meccanismi.
- Anticipare la lettura evita la replica nel profilo limitato dal lettore. Non basta nei quattro controlli con ritardo concentrato a monte della consegna, nel possesso del socket, nel backlog o sul ritorno. Il parziale a 100 µs raggiunge il mittente in tempo, quello a 3.900 arriva tardi.

Questi confronti definiscono condizioni sufficienti. Non stimano la frequenza sul Kirkwood. Prima di proporre interventi sul lettore servono, sulla stessa connessione, l'istante in cui il ricevitore accetta la coda, il ramo ACK, la ripresa del lettore, i timer del mittente e il risultato del controllo con perdita. Senza questi riscontri non cambiare timer o politiche di rilascio. Per replicare dalla radice del simulatore eseguire `python3 -B -m unittest sim07c.test_receiver`. La funzione `sim07c.receiver.report()` usa solo gli allegati del ramo.
