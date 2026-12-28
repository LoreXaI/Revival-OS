# MEM-04B · Più memoria TCP lascia lavorare meglio gli altri servizi?

**28 dicembre 2026 · Solo QEMU ARM926, Linux 6.12.119.** Conservare l'autotuning Linux. Un budget effettivo di 2 MiB elimina molte riprese del produttore. Nella verifica finale con una copia locale, il risparmio di CPU del produttore equivale a circa **l'1% del tempo dei due lavori**. Samba cifrato, copia locale e richieste HTTP interattive non dimostrano un aumento ripetibile della capacità utile del NAS.

Il [replay TCP](tcp-replay.md) conserva la mappa predittiva e verifica la firma di chiusura anche sulle serie precedenti.

Questa estensione di [MEM-04](mem04.md) verifica tre domande sul ramo experimental/kirkwood-sim. Il [laboratorio](https://github.com/LoreXaI/Revival-OS/tree/1a569882593495831055e5cfd540d1eb132bf3c3/tools/kirkwood-sim/mem04b) usa la base 4470af4 e il Metodo 1.1 di main 6e61704. La candidata 96, i servizi reali, i client e la rete fisica restano invariati. I tempi appartengono al laboratorio. Non si presume che Samba raggiunga qui i 13 MiB/s dell'esempio di progetto.

## Chi guadagna sul singolo core?

A mantiene il budget automatico, B imposta SO_SNDBUF a 1 MiB richiesto, 2 MiB effettivi. Stesso massimo consentito nei due bracci. Si alterna l'ordine e si tengono separati i controlli esterni. Le variazioni sono mediane dei cambiamenti percentuali entro coppia. La verifica di capacità richiede almeno +5% di progresso del secondo lavoro a tempo comune, banda primaria almeno al 98% del riferimento, tenuta delle latenze, conclusione congiunta entro +2% e concordanza di almeno tre coppie su quattro. Le richieste periodiche hanno come obiettivo il ritardo. Il confronto include dati e lavoro residuo.

### Samba cifrato e verifica di un secondo file

[Primo lotto](evidence/mem04b/v1/smb.json) e [replica a ordine inverso](evidence/mem04b/v1/smb2.json). Venti avvii distinti, Samba 4.22.11, SMB 3.1.1 cifrato, RAID1 virtuale. Sei READ da 1 MiB e una terminale da 16 B per sessione. Un secondo processo calcola SHA-256 su 32 MiB sintetici in RAM. Contiamo i blocchi da 16 KiB finiti tra 150 e 550 ms dal suo avvio, verificando sovrapposizione, risposta completa e digest finale. Il test copre concorrenza per la CPU. Non esercita un secondo volume o una sessione NFS.

| Mediana sulle quattro coppie centrali | Primo ordine | Inverso |
| --- | ---: | ---: |
| Banda Samba | +1,28% | −0,25% |
| Progresso hash nei 400 ms comuni | −5,50% | −5,15% |
| Tempo fino al digest completo | +3,96% | +3,79% |
| CPU guest durante il servizio | −0,41% | +0,007% |
| Coppie con maggiore progresso e tenuta di banda | 1/4 | 0/4 |
| Blocchi nei due riferimenti automatici | 808 → 871 | 813 → 888 |

**Il controllo esterno di progresso fallisce in entrambi i lotti.** Deriva +7,80% e +9,23% contro il limite del 5%. L'entità del calo non è attribuibile con sicurezza al buffer. Anche la finestra conta. Spostando l'inizio a 250 ms il progresso diventa +2,21% e −1,06%. L'hash usa un'area di lavoro calda. Le prestazioni in emulazione dipendono anche dal costo dell'esecuzione delle istruzioni sul PC.

Durante la replica abbiamo corretto la verifica dei byte in ingresso. Il driver virtuale contabilizza 209 B dopo aver rimosso i 14 B Ethernet della trama da 223 B. Tutte le 20 sessioni verificano l'identità di sette richieste da 209 B e dei restanti pacchetti da 46 B. Il rapporto conserva l'esclusione iniziale del primo riferimento della replica. Il controllo di deriva resta fallito anche dopo questa correzione.

### Trasferimento ordinario e copia locale

Nel [secondo confronto](evidence/mem04b/v1/paired.json) il guest invia quattro messaggi da 1.048.712 B e contemporaneamente legge, scrive e ricontrolla 24 MiB su file residenti in memoria. Misuriamo il progresso in blocchi da 64 KiB entro 250 ms e il completamento di entrambi i lavori. Il profilo intermittente sospende il lettore 70 ms dopo ciascuno dei primi tre messaggi.

La prima serie includeva la preparazione dei file nel tempo di attesa del lettore. Nella seconda l'abbiamo spostata prima della connessione e invertito le coppie. Con lettore pronto falliscono i controlli esterni in entrambe. Con lettore intermittente il progresso migliora del 4,90% e del 9,55%. Solo la seconda serie supera il criterio. Abbiamo quindi riservato un terzo avvio senza altre acquisizioni simultanee e con otto coppie per profilo.

| Conferma indipendente | Pronto | Intermittente |
| --- | ---: | ---: |
| Banda al lettore | +0,01% | +1,59% |
| CPU del processo TX per la stessa dose | −31,48% | −27,50% |
| Tempo di processo TX risparmiato | 7,47 ms | 6,08 ms |
| CPU totale guest dei due lavori | −1,64% | 0,00% |
| Progresso copia a 150 / 250 / 350 ms | +7,29 / +4,994 / +3,38% | +0,59 / +1,09 / +1,12% |
| Tempo di completamento congiunto | −1,03% | −0,98% |
| p95 degli intervalli della copia | −0,19 ms | −0,20 ms |
| Massimo degli intervalli della copia | +1,73 ms | +4,08 ms |
| Coppie concordi | 6/8 | 5/8 |

Il profilo pronto sfiora il criterio senza raggiungerlo. Il vantaggio iniziale si riduce col tempo. Nel profilo intermittente i riferimenti esterni di progresso divergono oltre il 5% e manca la concordanza richiesta. Il risultato a dose completa suggerisce un guadagno piccolo. La variazione dei massimi merita attenzione anche quando il p95 migliora.

### Una richiesta interattiva sulla stessa porta

Un altro processo risponde a GET HTTP/1.1 da 1 KiB su una seconda connessione persistente. Il trasferimento principale conserva il profilo precedente. Si misura il tempo dalla scadenza programmata alla risposta verificata. Il lavoro è sintetico e non include TLS o il backend della dashboard.

Con periodo di 10 ms il tempo del singolo GET può superare il periodo. Il client attende la risposta precedente, quindi anche l'emissione successiva slitta. I controlli esterni falliscono sul tempo primario oppure sul p95. Per discriminare l'accumulo, un nuovo avvio usa 12 richieste ogni 20 ms anziché 24 ogni 10 ms, a parità di orizzonte. Confronti entro ogni profilo. Le emissioni già in ritardo di almeno un periodo scendono da 67/384 a 1/192 nelle coppie centrali.

Con 20 ms entrambi i controlli esterni tengono. Il p95, che qui coincide col massimo per sessione, peggiora di 7,05 ms con lettore pronto e migliora di 1,70 ms con lettore intermittente. Rispettivamente 1/4 e 2/4 coppie soddisfano insieme direzione favorevole e tenuta di banda. Il ritardo include client, scheduler e trasporto. Nessun vantaggio interattivo ripetibile.

## Il risparmio si trasferisce a HTTP?

[112 GET verificati](evidence/mem04b/v1/web.json) con due guest, file residente da 4 MiB e ponte virtuale a 100 Mbit/s. HTTP statico senza TLS, server di laboratorio. Nei primi 40 GET, le attese dopo EAGAIN scendono da 25,5 a 2 con pread e write e da 29,5 a 3 con sendfile in modalità non bloccante. La CPU del produttore varia rispettivamente di +9,69% e −21,70%. Con chiusura dopo drenaggio le variazioni sono +12,79% e −38,78%. I percorsi bloccanti conservano 64 chiamate sul corpo.

Il ritorno dell'ultimo invio anticipa del 26–34%, con più memoria ancora addebitata. Negli otto confronti di servizio la banda al client varia fra −0,40% e +0,86%. Almeno un controllo di CPU globale fallisce in ciascuno. Un trasferimento limitato dal ponte può nascondere risparmi nel produttore. Le variazioni di CPU locale dipendono anche dal percorso di copia.

### Una ritrasmissione può riguardare solo la chiusura?

Chiudendo subito, 36/40 GET mostrano una ritrasmissione e una Loss Probe con **zero byte di dati ripetuti**. Il lettore ottiene il contenuto in circa 359 ms e attende altri 224,5 ms mediani fino a EOF. Drenando prima di SHUT_WR, 0/40 e 5,97 ms aggiuntivi. Nei controlli con chiusura immediata la firma compare 14/16 volte con TSO attivo e 0/16 con TSO spento sulla 8139cp virtuale. Il costo CPU mediano del server in questo ultimo confronto sale da 145 a 310 ms disattivando TSO.

Il percorso di chiusura e aggregazione del guest può alterare i contatori. La prova non localizza dove venga perso o trattenuto il primo FIN. Tenere separati EOF, ultimo byte utile e controllo della sequenza. Nessuna deduzione su Marvell o sul [caso B2](sim07c.md) con 761.648 B ritrasmessi.

## Quando gli ACK cambiano il primo invio?

La [mappa statica](mem04-tcp.md) usa MSS, finestra, numero di SKB e budget. Per una chiamata lunga conta quando il mittente può elaborare il credito. La [sonda nel kernel](evidence/mem04b/v1/ack.json) conferma che il controllo di memoria precede quello del backlog. Il contatore sale per le nuove allocazioni del ciclo di copia. Le due teste da 5 MSS prodotte dalla suddivisione in trasmissione incidono sull'addebito e restano fuori da quel contatore.

| Budget effettivo | Prima sendmsg ordinaria | ACK ritardati di 12 ms sul ponte |
| --- | ---: | ---: |
| Automatico iniziale 44.800 B | 46.336 B | 46.336 B |
| 256 KiB | 269.328 B | 269.328 B |
| 512 KiB | 524.176 B | 524.176 B |
| 544 KiB | **584.992 B** | **556.032 B** |
| 2 MiB | 1.048.712 B | 1.048.712 B |

A 512 KiB, dopo 16 allocazioni, l'addebito di 538.000 B supera il budget. Il kernel si ferma prima di elaborare gli ACK pendenti. A 544 KiB supera la guardia, elabora 14.480 B confermati e la finestra massima cresce da 65.160 a 93.056 B. L'obiettivo del gruppo sale da 31.856 a 46.336 B. La coda già presente si estende di 14.480 B e poi entra un gruppo intero. I 28.960 B di differenza rispetto agli ACK ritardati dipendono anche dal cambiamento della geometria. Le espansioni del budget automatico osservate avvengono dopo la decisione.

- **Previsione prima della prova.** Nella prima serie 82/90 primi ritorni esatti. Corretto il conteggio delle allocazioni, 62/66 nella serie indipendente con due nuove combinazioni di MSS e finestra, contro 41/66 per la mappa statica. Sulle sole richieste da 1.048.712 B, 22/24 contro 13/24. I quattro errori si concentrano sul trattenimento intermedio di 1,2 ms. Il modello stima quando arriva credito in base al tempo di copia e al ponte. I tempi del NAS restano ignoti.
- **Ricostruzione condizionata.** Con gli avanzamenti di sequenza e finestra osservati ai riesami, il modello riproduce 30/30 decisioni diagnostiche assumendo da due a cinque SKB in volo. Ampliando la distribuzione rimane un caso ambiguo. Cinque casi forzano il riesame anticipato. Congelando la geometria si scende a 23/30. Mantenendo invariato l'addebito dei dati già confermati a parità di cronologia si ottengono 29/30. Il modello serve a spiegare una chiamata data la cronologia, senza predire tutte le chiamate successive.

## Decisione per Revival OS

Mantenere la gestione automatica. Per SCHED-01 osservare insieme il costo delle riprese, il tempo di completamento del concorrente, la sua scadenza peggiore e i byte ancora da drenare. Riaprire l'ipotesi solo per un servizio in cui il costo eliminabile sia una quota sostanziale del core e i controlli a configurazione invariata siano stabili. Nessuna prova fisica necessaria per lasciare invariata la candidata. I test su NFS reale concorrente o dashboard completa restano fuori dalla copertura di questa verifica.

## Come verificare?

[Rapporto completo](evidence/mem04b/v1/report.json) · [Manifesto, versioni e origini](evidence/mem04b/v1/manifest.json) · [SHA-256](evidence/mem04b/v1/SHA256SUMS.txt). Il rapporto conserva serie negative, sensibilità delle finestre e controlli. Da tools/kirkwood-sim, senza rete o nuovi avvii

```sh
python3 -B -m mem04b --verify
python3 -B -m unittest mem04b.test_paired mem04b.ack_test mem04b.smb_tests mem04b.web_tests
```

Per ricostruire gli estratti dai grezzi privati seguire il comando archive del manifesto. I log contengono le informazioni disponibili alle sonde del laboratorio. Nessuna PCAP integrale pubblicata. I replay precedenti rimangono separati.
