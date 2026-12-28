# Aumentare il budget del mittente evita lavoro?

**Sì, per chiamate e rientri del produttore nei guest. Il vantaggio sull'intero servizio va misurato a parte.** Analisi dei risultati di MEM-04. Il [percorso nel kernel](SOCKET.md), le [fotografie SKB](KERNEL.md), il [layout ARM](LAYOUT.md) e il [controllo Samba](SMB.md) hanno ambiti distinti. I casi noti di SIM-07C restano storici. Nessuna prova sulla candidata.

## Qual è il riferimento?

[QK-TCP](../qk01/eth06/qk_tcp/README.md), ARM926 256 MiB × due, 8139cp, ponte locale fra socket privati, serializzazione dati a 100 Mbit/s come obiettivo, orologi distinti. Nessun dispositivo del NAS o interfaccia dell'host. La prima serie modifica un solo estremo. Nelle altre cambia il mittente simulato, il ricevitore artificiale è una condizione di carico. Si controllano contenuto al ricevitore, MSS e progressione TCP sul ponte. Riferimenti esterni per condizione, metriche sulle quattro rotazioni interne salvo diversa indicazione. Le percentuali sono mediane dei cambiamenti per coppia. Le durate del lettore vanno dalla richiesta di dati all'ultimo blocco verificato. Il drenaggio del mittente arriva alla verifica di TIOCOUTQ vuota con possibile ritardo di campionamento. Non sottrarre timestamp fra macchine. Il p95 comprende l'avvio e per quattro consegne coincide col massimo.

I tick occupati del guest sommano user, nice, system, IRQ e softirq una volta. Si mantengono a parte il tempo di processo e quello trascorso. A 100 Hz e su finestre brevi si osservano anche stime globali inferiori al tempo di processo. Escludere pretese di risparmio sul core da questi conteggi quando i riferimenti divergono. I blocchi non sono repliche indipendenti di macchine diverse. L'host può svolgere altro lavoro, incluse altre attività del laboratorio. I valori assoluti del guest non predicono quelli di Kirkwood.

## Quale lavoro scompare se i dati sono residenti?

[PLAN](PLAN.md), 36 esposizioni da 4 MiB. Mediane a domanda libera.

| Metodo | Letture / invii | Processo TX ms | Processo RX ms | Lettore ms |
| --- | --- | --- | --- | --- |
| pread e send 4 KiB | 1.024 / 1.024 | 152,98 | 281,12 | 354,89 |
| pread e send 64 KiB | 64 / 64 | 72,15 | 271,77 | 355,00 |
| sendfile 64 KiB | 0 / 64 | 32,79 | 275,84 | 353,36 |
| 64 KiB, MSG_WAITALL sul ricevitore | 64 / 64 | 71,55 | 220,76 | 357,24 |

sendfile evita di riportare 4 MiB nello spazio utente per poi rientrare nel kernel. I cicli risparmiati sul processo possono essere utili a un concorrente. Nessun confronto supera la soglia di servizio. Con offerta 8 MiB/s i quattro tempi sono fra 499,96 e 501,95 ms. MSG_WAITALL è pertinente solo a un lettore locale con blocco completo già dovuto e gestione di EOF, parziali e cancellazione.

[PRODUCER](PRODUCER.md), 52 esposizioni, stesso socket automatico. Portare il lotto di pread da 64 a 256 KiB a invio fisso risparmia 48 pread, costa 192 KiB di area attiva per produttore, varia la CPU del processo di −4,15% e −0,41% con lettore pronto e intermittente. Banda −0,87% e −5,96%. Passando congiuntamente a 1 MiB di lettura e invio, l'area cresce di 960 KiB. CPU del processo −18,98% e −19,59%, stima globale −18,86% e +44,64%, banda −1,85% e −4,14%. Prima restituzione del lettore 1,94 → 7,44 ms e 1,01 → 5,01 ms. Le aree statiche vengono toccate solo fino alla taglia richiesta. Quando una chiamata supera più traguardi, la stessa fotografia del socket vale per tutti. Il file memfd preesiste e non rientra nel prezzo incrementale.

[REUSE](REUSE.md), altre 36 esposizioni con concorrente CPU a dose fissa. Quattro oggetti immutabili da 64 KiB su quattro posti evitano 60 letture su 64, cioè 3,75 MiB di copia verso l'applicazione. CPU di processo −49,20%, banda +0,72%. Con cinque oggetti la collisione fra 0 e 4 lascia 28 letture e −24,96% di CPU del processo. Un quinto posto da 64 KiB riporta le letture a cinque e il delta a −44,06%, con banda −1,27%. sendfile usa zero letture intermedie e circa 27 ms di processo contro 35–36 ms con la cache completa. Il figlio completa già tutte le 48 unità entro il traguardo di 200 ms nelle mediane. Il controllo CPU TX a quattro oggetti fallisce. In assenza di trasformazioni preferire il percorso nativo quando già consentito. Una replica privata richiede stabilità del contenuto e titolarità comprovata. Non riutilizzare ciphertext fra richieste, nonce, sessioni o utenti.

## LOWAT e la soglia di memoria sono distinguibili?

[CREDIT](CREDIT.md), 36 esposizioni. Con limite di 64 KiB, il massimo campionato dei dati non emessi passa da 407.916 a 121.272 B col lettore pronto e da 415.984 a 129.276 B con pause di 35 ms. I 256 KiB non dimezzano il massimo. [ASYNC](ASYNC.md) verifica la memoria addebitata in 20 trasferimenti non bloccanti con pause fino a 70 ms. Stesso suffisso mantenuto vivo e una lettura sola per blocco. Nessun recupero mediante rilettura o nuova cifratura.

| Lettore | WMEM_QUEUED massima campionata, B | Ritorni da poll | CPU processo TX | Tempo lettore | Fino al drenaggio |
| --- | --- | --- | --- | --- | --- |
| Pronto | 620.792 → 322.620 | 25,5 → 34,5 | +11,71% | −0,19% | +0,31% |
| Intermittente | 589.340 → 323.572 | 26 → 33 | +5,46% | +0,51% | +0,82% |

Tutte le otto coppie superano il 25% di riduzione dell'addebito. A fine drenaggio e 50 ms dopo, addebito nullo. La coda misurata è un sottoinsieme del costo per connessione. Un invio può superare la soglia. Deriva CPU globale oltre tolleranza. Il riferimento storico resta [ignoto sugli estremi fisici](RUNTIME.md). Le letture dirette della serie successiva danno 4.294.967.295 nel namespace dei guest. Il valore zero letto sul singolo socket rinvia al sysctl.

[BOUNDARY](BOUNDARY.md), 148 esposizioni. Il primo EAGAIN è a 46.336 B in 74/74 casi con MSS 1.448 e a 44.400 B in 74/74 con MSS 1.200. Fra le 120 esposizioni senza iniezione, 4.347 poll. Nei casi a soglia esplicita solo 3.314/3.777 campioni precedenti raggiungono il limite, tutti i 3.777 successivi sono sotto la metà. Gli ioctl ai bordi non misurano il momento della notifica. Il ritorno dal poll può essere immediato. I contatori non sono risvegli dello scheduler.

Con lettore pronto, 2.290/2.290 interruzioni interne su fine segmento pieno. A MSS 1.448 il numero mediano di segmenti corti cambia da 1,5 automatico a 7 con 32 KiB, 6,5 con 33.501 B, 2,5 con 64 KiB, 2 con 66.269 B, 1 con 128 e 1 con 256 KiB. Cambia la distribuzione, senza traslazione sistematica del resto al controllo disallineato. Su entrambi gli MSS e lettori, 59 dei 64 segmenti della misura del resto di 64 KiB terminano effettivamente sul confine della scrittura. Nessuno dei tre della misura del resto di 32 KiB termina alla metà. Geometria dell'applicazione e soglia di notifica possono interagire, senza equivalenza fra i due confini.

Nessuna Loss Probe coi 60 lettori pronti. Con pause, 492 probe in 60 flussi, 7–10 per flusso e una sola replica con DSACK. I [due percorsi di tcp_send_loss_probe](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp_output.c) ammettono sia dati nuovi sia ripetizione. Il duplicato da 328 B termina a 1.800.208 B nel blocco 28, dopo 21 MSS da inizio blocco. Il limite è 33.501 B, con MSS 1.448. Il duplicato è interno fra due arresti, senza tracciamento del singolo timer. Nell'iniezione separata l'ACK finale è trattenuto per 60 ms richiesti. In 24/28 casi si ripete proprio l'ultimo segmento con DSACK e una probe, negli altri quattro nessuna probe. Non attribuire a LOWAT lo storico dei 376 B o B2.

## A quale budget il produttore smette di interrompersi?

[BUDGET](BUDGET.md) usa 27 sonde corte e 76 connessioni con quattro messaggi da 1.048.712 B. Il prefisso da 136 B è geometrico. Richiesta sintetica con due vettori, sendmsg non bloccante, integrità su tutti i byte, nessuna cifratura simulata. L'offerta utile vale 4 MiB per connessione, più 544 B di intestazioni. Il lettore intermittente si ferma 70 ms fra messaggi. A pari massimi nel namespace temporaneo del solo guest mittente, wmem_max originario 180.224 B elevato a 1 MiB e massimo tcp_wmem 1.990.528 → 2.097.152. Il riferimento mantiene il valore iniziale 16.384 e la crescita automatica. Sul primo socket lo stack lo porta a 44.800. I riferimenti servono a isolare l'effetto del vincolo sul socket. Il massimo comune non è rimasto al valore di fabbrica. L'iniziale 256 KiB può crescere ancora. L'iniziale 2 MiB arriva già al massimo comune, anche senza il vincolo esplicito. Le richieste SO_SNDBUF sono metà degli obiettivi contabili, senza forzature privilegiate. L'impostazione esplicita vincola il socket per tutta la connessione. Il riavvio del guest ripristina gli originali.

| Budget effettivo | Primo messaggio intero, pronto / intermittente su 4 | Parziali positivi, pronto / intermittente | Poll, pronto / intermittente | Picco campionato B, pronto / intermittente |
| --- | --- | --- | --- | --- |
| Auto | 0 / 0 | 32 / 33,5 | 26 / 28 | 638.036 / 660.816 |
| 64 KiB | 0 / 0 | 57,5 / 43,5 | 50 / 34 | 192.068 / 273.104 |
| 128 KiB | 0 / 0 | 43 / 49 | 35 / 35 | 279.136 / 273.048 |
| 256 KiB | 0 / 0 | 35 / 31,5 | 27,5 / 26,5 | 321.340 / 323.596 |
| 512 KiB | 0 / 0 | 23,5 / 21 | 16 / 16 | 586.036 / 585.940 |
| 1 MiB | 2 / 4 | 9,5 / 9,5 | 8 / 8 | 1.100.176 / 1.102.556 |
| 2 MiB | 4 / 4 | 4,5 / 4,5 | 3 / 3 | 2.151.448 / 2.154.236 |
| Iniziale 256 KiB | 0 / 0 | 26 / 23 | 22 / 20 | 657.384 / 670.612 |
| Iniziale 2 MiB | 4 / 4 | 4 / 4,5 | 3 / 3 | 2.147.664 / 2.141.940 |

Un massimo campionato può superare il budget perché il controllo avviene per l'ammissione del lavoro successivo. Lo spazio privato di una risposta preparata può coesistere con l'addebito del socket. L'aumento mediano osservato intorno a 1,5 MB per connessione richiederebbe circa 23 MiB per 16 produttori con quei picchi simultanei, oltre ai rispettivi buffer privati. È una sensibilità a simultaneità ipotetica. Non si può moltiplicare il limite teorico e identificarlo con pagine residenti. Addebito nullo al controllo finale dei casi grandi.

Con lettore intermittente BUDGET registra 29 repliche con altrettanti DSACK. Di queste, 28 sono nei tre profili fissi fino a 256 KiB e una a 1 MiB. I profili piccoli mancano nella successiva serie senza sonde interne. Il confronto non localizza una causa fisica né misura la probabilità sugli utenti reali. Con lettore pronto zero repliche.

[STEP](STEP.md) rimuove le letture di stato per tentativo nei 36 trasferimenti grandi. Confronto 2 MiB espliciti contro automatico, per MiB utile. Mediane dei livelli, percentuali per coppia.

| Misura | Pronto | Intermittente |
| --- | --- | --- |
| Tentativi sendmsg inclusi EAGAIN / MiB | 14,75 → 2,75 | 15 → 2,75 |
| Ritorni da poll / MiB | 6,375 → 0,75 | 6,5 → 0,75 |
| CPU processo TX ms/MiB | 12,40 → 8,12 | 10,70 → 7,90 |
| CPU globale TX ms/MiB da tick | 38,75 → 35 | 36,25 → 42,50 |
| Banda al lettore | +0,89% | +5,07% |
| Dall'ultimo invio al drenaggio ms per trasferimento | 57,23 → 158,11 | 50,78 → 191,15 |
| Tempo totale di drenaggio dall'avvio | −2,61% | −4,77% |

CPU di processo inferiore in otto coppie su otto. La CPU globale del mittente non supera il controllo esterno in nessuno dei due blocchi. Sull'intermittente il segno è persino opposto. Ridurre i rientri del produttore può liberarlo prima ma sposta lavoro oltre l'ultima chiamata. Una sola risposta accettata in una volta non garantisce di accettare integralmente anche quella successiva. Le due repliche di STEP con DSACK compaiono sul lettore intermittente, una in auto e una a 1 MiB.

[LOOP](LOOP.md), 22 esposizioni ulteriori, altre 24 scadenze nello stesso ciclo. Mediana della chiamata più lunga 1,79 ms in auto, 4,23 a 1 MiB, 4,45 a 2 MiB e 1,96 a 2 MiB con invio limitato a 256 KiB per turno. Variazioni appaiate del p95 del servizio periodico rispetto ad auto +0,51, +2,47 e +1,84 ms. Il tetto per chiamata riduce il massimo senza rientrare nella guardia del servizio concorrente. Include gli effetti della granularità del timer del guest. Nessuna equiparazione del timer a tevent. Anche qui i controlli esterni di CPU non consentono una scelta. Per le misure sui worker veri usare [le due serie Samba](smb_results.md).

## Come si replica la mappa di ammissione?

[MAP](MAP.md) e [FLIGHT](FLIGHT.md) precedono le relative verifiche. La [wiki TCP](../../../wiki/docs/testing/mem04-tcp.md) riporta i risultati, compreso il fallimento della previsione a stato fermo. Da tools/kirkwood-sim questa interrogazione elenca ogni gradino fino al volume richiesto.

```sh
python3 -B - <<'PY'
from mem04.admission import stairs
for payload, charged, limit in stairs(1448, 65160, 1048712):
    print(payload, charged, limit)
PY
```

Per una chiamata successiva il test locale di disponibilità può essere rivalutato al confine di un nuovo SKB. Dato l'addebito Q, lo scatto minimo di budget esplicito con granularità di due byte è max(0, 2 × (floor(Q/2)+1) − S). Per l'isteresi di scrivibilità occorre almeno Q + floor(Q/2), arrotondato in eccesso al pari, e il contemporaneo consenso degli altri vincoli. Se il limite del non inviato, la pressione globale o un errore impediscono di proseguire, l'incremento di budget da solo non è sufficiente. Nessuna modifica dinamica ai socket della candidata.
