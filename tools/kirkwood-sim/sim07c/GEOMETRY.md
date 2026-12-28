# SIM-07C · Quando si riconosce l'ultima coda?

## Attese fissate prima del nuovo confronto

Base c18f8df, ramo experimental/kirkwood-sim. Il [dossier](../../../wiki/docs/testing/ritrasmissioni.md) e i dati QK-W02–W04 sono già noti, comprese le 15 coppie discordanti. Questa prova è una retrospettiva. Nessun avvio, nessuna taratura sul NAS. Il primo taglio è prevedibile nelle 108 READ, ma le code seguono il solo frame in 12 e quel primo taglio in 34. Gli ultimi due conteggi sono controlli da riprodurre.

1. W02 e W03, otto connessioni, servono allo sviluppo. W04, quattro connessioni con altre finestre, serve a controllare il trasferimento. Le READ 2–10 restano raggruppate per avvio. Escluse la prima e la finale corta. Lo storico era già aperto per altre domande, quindi una nuova conferma indipendente rimane necessaria.
2. Fermarsi al primo TX che raggiunge o supera 64, 96 e 112 KiB. Punto primario 96 KiB, altri due per sensibilità. Dalla richiesta si conosce la dimensione attesa, con 136 B di involucro. Il prefisso contiene solo le trame già comparse. Prevedere l'ultima lunghezza esatta continuando dall'ultimo taglio corto osservato. Confrontare con il resto del frame e con il primo taglio previsto.
3. Provare due ulteriori regole. Dopo l'ultimo taglio, ipotizzare un taglio ulteriore al bordo W più il prefisso TX seguito dal gruppo RX più recente oppure da quello precedente, se interno e ancora futuro. Altrimenti proseguire senza altri tagli. I gruppi RX sono una stima del progresso ACK sul collegamento virtuale. Confrontare anche la scelta fra i due bordi secondo il tempo dall'ultimo RX. Sotto la mediana dei ritardi nello sviluppo assumere il bordo precedente. Scegliere la migliore fra le tre regole ACK sullo sviluppo, in parità dare precedenza al bordo recente, poi al precedente.
4. Mi aspetto che osservare più tagli migliori la previsione rispetto al primo e che la storia ACK aggiunga informazioni. Considero trasferibile il vantaggio degli ACK solo se la regola scelta batte la continuazione dall'ultimo taglio sia in sviluppo sia su W04, con saldo positivo su almeno tre delle quattro connessioni W04. Contare esatti, errori assoluti in byte e margine temporale virtuale. Non modificare la regola dopo il confronto.
5. Confrontare le quattro coppie di payload identico per avvio. Cercare dopo il primo taglio la prima differenza nell'ordine TX/RX o nella lunghezza e il primo TX di lunghezza diversa. Verificare anche le coppie con coda identica. Una differenza di ritmo è attesa anche nei controlli. Stabilire se un cambio del gruppo RX visibile precede sistematicamente il bivio nella segmentazione. Non assegnare al mittente la conoscenza dell'ACK sul collegamento.

## Risultati del replay

Al primo TX che raggiunge 96 KiB la continuazione dall'ultimo taglio corto osservato dà 68/72 esatti su W02 e W03 e 22/36 su W04. La regola selezionata sullo sviluppo considera l'ultimo bordo RX visibile. Ottiene 70/72 e **32/36**. Il criterio primario fallisce, perché migliorano solo due connessioni W04 su quattro, con saldi +4, +6, 0 e 0. Su W04 restano almeno 21.448 B del frame. L'anticipo minimo, mediano e massimo rispetto alla trama finale è 128, 586,5 e 1.003 µs virtuali. Si prevede una taglia sul collegamento virtuale, senza misurare il rischio di replica.

| Prefisso KiB | Sviluppo, ultimo taglio → bordo recente | W04, ultimo taglio → bordo recente | W04, bordo precedente | W04, scelta per età | Connessioni W04 migliorate |
|---|---:|---:|---:|---:|---:|
| 64 | 21 → 58 | 4 → 19 | 4 | 19 | 3/4 |
| 96 | 68 → 70 | 22 → 32 | 20 | 30 | 2/4 |
| 112 | 68 → 71 | 29 → 29 | 35 | 35 | 0/4 |

Denominatori 72 e 36. A 64 KiB il confronto di sensibilità supera il criterio, con 19/36 esatti. A 112 KiB la migliore alternativa a posteriori cambia. Non si scelgono nuovi parametri sugli errori W04. L'errore assoluto cumulato primario sul trasferimento scende da 2.984 a 1.704 B. La mediana di sviluppo per l'età dell'ultimo RX è 426,5 µs. Non ha un valore di soglia per SCHED-01.

### Quale differenza compare per prima?

Quattro coppie per connessione, READ 2/9, 3/8, 4/7 e 5/6. Dopo il primo taglio si confrontano separatamente l'ordine degli eventi con le loro lunghezze e i soli TX. Si ignorano le differenze di tempo nella definizione del bivio, registrando comunque i tempi virtuali dai rispettivi primi TX. Nella tabella JSON delle 15 coppie discordanti, offset_B indica il numero di byte già emessi prima della differenza. Lunghezza zero identifica un evento RX.

- In 8/15 coppie cambia prima l'alternanza fra ricezione e trasmissione. In W02b per esempio a 95.488 B una sequenza riceve, l'altra invia ancora 1.448 B. A 96.936 B si separano le lunghezze dei TX, 1.448 e 1.368 B. Nelle altre 7/15 la prima differenza è già una lunghezza TX. In W02c, READ 2 e 9, a 97.016 B risultano 1.448 e 376 B.
- Anche in 6/33 coppie a coda uguale cambia l'alternanza dopo il primo taglio. Nessuna delle 33 cambia le lunghezze TX. Un anticipo del gruppo RX visibile non basta a spiegare una coda differente.
- Controllo retrospettivo ulteriore. Fra i 15 bivi TX, a 64, 96 e 112 KiB rispettivamente 15, 4 e 1 devono ancora avvenire. Per tutte queste coppie il modello del bordo recente assegna la stessa coda ai due membri. Il guadagno medio non dimostra che si possa riconoscere prima del bivio quale delle due code prevarrà.

### Cosa vede il modello?

Ogni previsione riceve solo W, la lunghezza richiesta più 136 B e un iteratore limitato al prefisso. I dati grezzi completi servono separatamente per il controllo di copertura, per individuare le coppie a posteriori e per il punteggio. Il test di prefisso arresta la lettura se il modello chiede una sola trama in più. Il piano iniziale è verificato da SHA-256 prima della sezione dei risultati. Le impronte delle tre catture ridotte sono fissate nel codice, con controllo di unicità dei PCAP originali.

I gruppi RX da 60 B tra TX sul tratto del proxy usernet sono osservabili. Per ogni gruppo si ipotizza che l'ultimo riscontro copra il prefisso emesso fino a quel punto. Si verifica ai segmenti corti che il bordo calcolato riproduca lo spazio residuo della traccia. Le serie RX non identificano l'istante di avanzamento effettivo di snd_una. Le alternative usano il resto positivo modulo 1.448 dal bordo stimato alla fine del frame, con MSS pieno in caso di divisibilità. Se il bordo è già superato o oltre il frame, continuano dall'ultimo taglio osservato o dall'inizio se assente.

[Samba](https://github.com/samba-team/samba/blob/samba-4.22.11/source3/smbd/smb2_server.c#L4790-L4955) può avanzare parzialmente nei vettori dopo sendmsg e attendere la scrivibilità. In Linux 6.12.119 il [raggruppamento](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp.c#L911-L936) limita l'obiettivo in funzione della finestra. [Autocorking](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp.c#L706-L751), [TSQ](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp_output.c#L2621-L2667), [pacing, credito e decisione TSO](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp_output.c#L2775-L2846) possono modificare la successione degli invii. La geometria QK-W non conserva ritorni di sendmsg, memoria addebitata al socket, completamenti, valori effettivi delle regolazioni e stato della coda a ciascun invio. La prima misura discriminante sarebbe sovrapporre queste decisioni agli intervalli già individuati a parità di READ e finestra. Nessuna deduzione su una specifica impostazione attiva, sulla NIC fisica o sulle 526 repliche di B2.

Da tools/kirkwood-sim eseguire `python3 -B -m unittest sim07c.test_geometry`. La funzione `sim07c.geometry.report()` usa solo gli allegati versionati. Il ritorno alla valutazione precedente è il [replay SIM-07B](../sim07b/retrans.py). Nessuna impostazione di produzione viene modificata.
