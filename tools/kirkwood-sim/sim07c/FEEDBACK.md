# SIM-07C · Il recupero alimenta altre pause?

## Aspettative fissate prima del calcolo

Riferimento c18f8df, [dossier sui due versi](../../../wiki/docs/testing/ritrasmissioni.md) e [SIM-07B](../sim07b/TCP.md). Continuiamo il ramo TX del modello sintetico a domanda controllata. Nessuna osservazione sul NAS, regressione dei coefficienti, scelta di produzione o soglia SCHED-01.

1. Un impulso sul core, sulla coda intermedia o sul ricevitore esterno rallenta il lavoro locale. Se ogni stadio serve in ordine, il modello non deve generare recuperi. Il controllo senza impulso deve consegnare tutti i byte entro l'orizzonte.
2. Con la stessa perturbazione CPU e il sorpasso condizionale di SIM-07B, a domanda 99% il costo base dovrebbe aumentare gli eventi rispetto al costo nullo senza sostenere la crescita. Al 99,9% il moltiplicatore quattro dovrebbe invece far crescere la coda CPU negli ultimi otto passi. Verificare anche la risposta che riduce le ammissioni dopo un recupero, conservando il lavoro rinviato.
3. Il collo di bottiglia esterno può ritardare il TCP anche senza saturazione del core. A parità di arretrato esterno iniziale il costo CPU del recupero potrebbe non aumentare gli eventi quando il sorpasso dipende dalla sola coda esterna.
4. A 4 MiB/s offerti a Samba, READ da 1 MiB dovrebbero ridurre le pause di almeno mezzo secondo rispetto a 8 MiB. Il vantaggio può provenire interamente dalla granularità della consegna. Per separarlo dal tempo CPU, confrontare anche il progresso ogni MiB prima della pubblicazione e il drenaggio a pari volume.

I confronti cambiano una leva per volta. Contare separatamente eventi, byte utili, lavoro di fondo e arretrato. Un guadagno del solo concorrente o un recupero spostato dopo il termine non basta per suggerire una regolazione. Se il segno cambia coi costi ipotizzati, resta una sensibilità. Non si aggiungono repliche fisiche.

## Confronti e unità

[feedback.py](feedback.py) riusa il costo CPU di [SIM-07](../sim07/network.py) e il criterio condizionale di [SIM-07B](../sim07b/tcp.py). Il testo fino alla fine delle aspettative precede il riscontro, SHA-256 iniziale 72aa2a57b0dd392f428d7faf7a0e24a79affd45ffc348a11aa3c9d26723449c7. Il simulatore non legge i residui fisici o le 526 ritrasmissioni di B2.

* 256 passi di 15.625 µs coprono 4 s. TCP TX e SMB richiedono ciascuno 64 KiB per passo, 16 MiB in tutto per servizio. Il fondo costante porta la domanda nominale al 99% o 99,9% con SMB 1 MiB e resta identico a 8 MiB. Il lavoro SMB è ammortizzato per byte usando il costo della READ intera. Un impulso sul core aggiunge 3 ms di lavoro di fondo ai passi 8 e 9, contando da zero. La CPU soddisfa prima il recupero del passo precedente, poi le tre code in proporzione al lavoro pendente, incluso quello appena ammesso.
* Solo il flusso TCP in RAM attraversa le due FIFO in serie, coda intermedia e ricevitore esterno. Ciascuna accetta 80 KiB per passo, anche nello stesso passo della CPU. Nessun limite di memoria, perdita o latenza fissa. Nei due scenari esterni si sospende uno solo dei due server ai passi 8 e 9 al posto del costo aggiuntivo CPU. Uguale calendario delle perturbazioni, diversa intensità e natura.
* Il tempo di attesa stimato all'inizio del passo è il lavoro CPU residuo in µs oppure il tempo necessario allo stadio esterno perturbato per servire i byte in attesa alla velocità ordinaria. Il controllo FIFO uniforme conserva l'ordine. In alternativa, `selective` ipotizza su un segmento uno scarto temporale pari a metà dell'attesa. Il modello `tx_event` conta un buco sopra 200 µs e un recupero sopra 800 µs di scarto, al massimo uno per passo con nuovi dati ammessi. Sono indicatori ipotetici. Il modello fluido non ricostruisce sequenze TCP, attese per il riempimento del buco, scarti, cwnd o stack Linux. Il meccanismo selettivo è imposto, non emerge dalla FIFO.
* Ogni recupero accoda nel passo successivo un duplicato di 1.448 B, escluso dall'utile anche nel controllo a costo CPU zero. Il costo CPU di rete ipotizzato è 10,21 µs per duplicato, moltiplicato per 0, 1 o 4. Il ramo attenuato dopo l'evento moltiplica per 0,75 il tasso di ammissione fino al pavimento 0,5 e altrimenti recupera 1/16 per passo fino a 1,25. I byte rinviati restano da servire. Il massimo sopra uno consente di recuperare il ritardo. Nessun nuovo carico dopo 4 s. Il drenaggio include recuperi residui e arretrati, con arresto in errore oltre altri 64 passi.

Samba compete solo sulla CPU. `prepared` misura gli equivalenti del lavoro CPU servito. `smb` consegna solo risposte intere a fine passo. Non sono modellati lettura da disco, acceleratore CESA autonomo, coda TX di Samba, transito SMB e consumo sul client. Il primo progresso TCP è il primo passo con byte utili. Il primo progresso SMB coincide per costruzione con la prima risposta. La precisione non va oltre il passo. `native` conserva la geometria READ e include l'avvio. `prepared_MiB`, `delivered_MiB` e `tcp_MiB` registrano il superamento di ciascun MiB fino al termine del lavoro, anche con più soglie nello stesso passo. Le pause da 500 ms includono l'uguaglianza. Le velocità utili a 4 s e dopo il drenaggio includono solo byte TCP ricevuti e risposte SMB consegnate. Il fondo è in µs di CPU serviti. `unpaid_events` conserva la decisione dell'ultimo passo. La deriva finale è la variazione media dell'arretrato CPU negli ultimi otto passi della finestra.

## Risultati condizionali

Su 72 scenari tutti i riferimenti senza impulso consegnano 32 MiB in 4 s. Il controllo FIFO ordinato non genera recuperi. Il confronto con sorpasso e READ da 1 MiB dà questi risultati entro 4 s.

| Impulso | Domanda CPU | Recuperi con prezzo 0 / 1 / 4 | Deriva CPU finale in µs per passo a prezzo 4 |
|---|---:|---:|---:|
| CPU | 99% | 28 / 29 / 37 | 0 |
| CPU | 99,9% | 247 / 247 / 247 | +25,215 |
| Intermedio | 99% o 99,9% | 10 / 10 / 10 | 0 |
| Ricevitore | 99% o 99,9% | 10 / 10 / 10 | 0 |

Al 99,9% nel caso CPU, a prezzo zero la deriva è −15,625 µs per passo. Al prezzo unitario vale −5,415. Un conteggio invariato nasconde il cambio di segno a prezzo quattro. Un recupero a ogni passo impedisce di aumentare ulteriormente il conteggio. Le code esterne producono lo stesso andamento di byte al ricevitore e un massimo intervallo tra progressi di 46,875 ms sia nella FIFO ordinata sia col sorpasso ipotizzato. Per distinguere la posizione occorre osservare anche le due code.

**Smorzamento e servizio.** Al 99,9% nel caso CPU, prezzo quattro e READ da 1 MiB, l'attenuazione riduce le ripetizioni da 247 a 61. Al quarto secondo i byte TCP utili passano da 15,95126 a 15,26504 MiB. Per SMB il lavoro preparato sale da 15,95126 a 15,99760 MiB, ma entrambe le sessioni hanno consegnato 15 MiB. Il fondo progredisce di circa 9,49 ms CPU in più. Il drenaggio passa da uno a dieci passi. Su 32 MiB complessivi la velocità scende da 7,968872 a 7,699248 MiB/s. La [serie precedente](../../../wiki/docs/testing/evidence/sim07/v2/tcp.json) rimane separata. In 448 confronti di fase a offerta ridotta nessun guadagno aggregato, già impossibile in 320.

**Consegna e SCHED-01.** Il primo incremento SMB è a 250–265,625 ms con 1 MiB e a 2.000–2.015,625 ms con 8 MiB. In ogni coppia si passa da due pause ≥500 ms con 8 MiB a zero con 1 MiB, pur mantenendo lo stesso riepilogo del progresso preparato ogni MiB in 36 coppie su 36. La differenza fra risposte intere a 4 s è sensibile al bordo. Una consegna mancante di pochi byte al termine può pesare 8 MiB nell'indicatore. Conservare insieme domanda, ammissioni, avanzamento cumulativo, lavoro non pubblicato, coda CPU, code esterne e lavoro di fondo. I quattro campioni al secondo intero in `seconds` separano cumulativi e CPU del solo intervallo. I massimi sono diagnostici a posteriori. Nessun allarme anticipatore proposto. Anticipo, falsi positivi, eventi mancati e costo di osservazione sul sistema reale restano ignoti.

## Verifica offline

Da tools/kirkwood-sim eseguire `python3 -B -m unittest sim07c.test_feedback sim07b.test_tcp` e `python3 -B -c 'from sim07c.feedback import report; import json; print(json.dumps(report(),sort_keys=True,allow_nan=False))'`. I test controllano dose integrale, CPU, copie, intervalli ed equivalenza osservabile dei colli esterni. Per tornare al confronto originario eseguire `python3 -B -m sim07b --verify`. Non occorrono riavvii.
