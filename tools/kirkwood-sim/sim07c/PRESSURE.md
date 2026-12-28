# G8 · Quando diventa necessaria una copia?

## Attese fissate prima del riscontro

Metodo 1.1, simulatore 9267d3d, [G](PLAN.md) e [G2](DELIVERY.md). Due guest ARM926 Linux 6.12.119, socketpair senza rete del PC, MSS 1.448 B, una connessione per condizione e verso, ordine inverso nel ritorno. Una coppia di avvii. Stesso ponte a 100 Mbit/s e 12 scritture a 4 MiB/s nominali. Per distinguere la perdita di una coda piena da quella breve uso 65.160 B (45 MSS) e un controllo da 65.536 B. Aggiungo il conteggio reord_seen del mittente a G2. L'intervento riguarda la quarta scrittura. Pausa aggiuntiva del produttore di 450 ms dopo il quarto rilascio, salvo controllo esplicito senza pausa, per lasciare tempo a un RTO prima di offrire altri dati. La pausa imposta limita ogni inferenza sui tempi applicativi.

1. Riferimenti iniziali e finali senza intervento. Ritardo selettivo del quinto MSS con 1, 4, 8 sorpassi o 30 ms di attesa. Ci aspettiamo almeno un originale che riempie il buco senza replica e uno con replica seguita da DSACK. Aspettiamo la copia prima dell'originale a 30 ms. Lo scarto esplicito del solo originale dovrebbe richiedere la copia, senza DSACK. Una FIFO unica in ordine può ritardare o scartare. Per il sorpasso serve l'intervento distinto sul singolo segmento.
2. A partire dal quinto MSS, 16 trame concorrenti con priorità ai pareggi. A capacità 24 e 17 attendiamo ritardo senza perdita. A 16, 12, 8 e 4 attendiamo rispettivamente 1, 5, 9 e 13 scarti di dati se l'ingresso rimane continuo. A capacità 8 estendiamo la pressione a 24, 32, 40 e 41 trame, con 17, 25, 33 e 34 scarti attesi a parità di ipotesi. La coda include il servizio. Il contendente occupa tempo virtuale. Eventuali interruzioni della raffica o nuovi invii possono cambiare la previsione. Conservare scostamenti. Con aperture interne attendiamo SACK e recuperi senza DSACK, con coda terminale assente attendiamo aumento del tempo alla consegna e cerchiamo RTO.
3. Due impulsi nella stessa FIFO, 16 trame all'inizio già usato e altre 10 a distanza di 31 tempi trama. Cerchiamo sia arrivi fuori ordine sia un recupero lento sulla coda. Confrontare anche senza la pausa del produttore. L'esito dipende dai tempi delle nuove emissioni.
4. Controlli positivi separati. Scartare l'ultimo segmento una volta, poi anche la prima copia, anche su coda breve. Nel caso misto scartare anche il quinto originale. Ci aspettiamo almeno un RTO quando manca pure la prima copia. L'obiettivo è cercare insieme RTO singolo, DSACK e reord_seen nulli, fuori ordine positivo, tutti i byte ripetuti in MSS interi, come nel B2. Separare i conteggi esatti di 526 e 35 dal soddisfacimento di questi soli vincoli. Nessun adattamento della pressione a quei conteggi. Un caso imposto che li avvicina non prova un'origine fisica.
5. Confrontare TCP_INFO, byte emessi e ricevuti al ponte, DSACK, maschera degli scarti, letture complete e integre. Un errore RX, scarto fuori piano, mancato svuotamento o mancata quadratura impediscono l'attribuzione pulita. Distinguere il timer RTO del singolo socket dal contatore globale delle sonde, i clock dell'host dai tempi del lettore e una copia che arriva per prima da una indispensabile per mancanza dell'originale. Nessuna prova SMB o NAS.

## G8b · Attese dopo il primo lotto e prima del secondo avvio

Nel primo lotto l'RTO con fuori ordine compare solo nello scarto misto imposto. La pressione fino a 41 tempi trama non basta. Una seconda e ultima coppia di guest mantiene la stessa immagine ed elimina in tutte le connessioni la pausa del produttore. Si cerca l'effetto di una pressione che si estende alle prime copie. Nessuno scarto imposto.

- Due impulsi come in G8a con il secondo da 10, 32, 64, 128, 256, 512 o 1.024 trame. Attesa di almeno un caso con un RTO, fuori ordine presente, nessun DSACK né reord_seen, sole copie piene. Allungare la pressione potrà impedire il recupero anche delle prime copie. Il contatore delle ritrasmissioni può quindi superare il numero di originali mancanti. Verificare anche la consegna locale e il numero di copie effettivamente perse.
- Controlli senza pressione a inizio e fine. Impulso singolo continuo a uguale volume totale per le seconde durate 64, 256 e 1.024. Senza intervallo la sequenza potrebbe rimanere priva di arrivi fuori ordine. Variante delle due pressioni da 16 e 256 con la scrittura da 65.536 B per controllare se le code corte partecipano alle copie. I limiti dei contatori e i criteri di integrità restano quelli del primo lotto.

## Quale meccanismo riproduce G8?

**La sola sovrapposizione di due ingressi nella FIFO simulata basta, in alcune esposizioni, a far comparire sul TCP reale dei guest un RTO, fuori ordine, copie tutte da 1.448 B, nessun DSACK né reord_seen.** Nel secondo lotto 15 delle 22 esposizioni con concorrente soddisfano insieme questi vincoli. Nessuna raggiunge 526 ritrasmissioni e 35 fuori ordine. Mancano Samba, il percorso fisico e una misura del traffico estraneo in B2.

Nei due lotti 46 e 26 connessioni, 552 e 312 blocchi verificati dal lettore. Nessun errore RX segnalato, perdita non prevista dal meccanismo, incompleto o intervallo fra completamenti di almeno 500 ms. Ogni condizione compare una volta per verso. Le due serie usano la stessa immagine ma due coppie di avvii. Per ogni coppia il primo valore nelle tabelle indica il mittente 0, il secondo il mittente 1. Le frequenze descrivono questa griglia di interventi, senza significato di rischio sul NAS.

### Prima serie · Quando è necessaria la ritrasmissione?

| Intervento G8a | Repliche | DSACK | Fuori ordine | RTO | Intervallo 3→4 al lettore in ms |
|---|---:|---:|---:|---:|---:|
| Un sorpasso | 0 / 0 | 0 / 0 | 1 / 1 | 0 / 0 | 19,967 / 19,991 |
| Quattro sorpassi | 1 / 1 | 1 / 1 | 4 / 4 | 0 / 0 | 20,174 / 20,182 |
| Otto sorpassi | 1 / 1 | 1 / 1 | 8 / 8 | 0 / 0 | 20,277 / 20,070 |
| Originale trattenuto per 30 ms | 1 / 1 | 1 / 1 | 28 / 18 | 0 / 0 | 21,473 / 20,325 |
| Stesso originale scartato | 1 / 1 | 0 / 0 | 27 / 33 | 0 / 0 | 21,116 / 20,918 |
| Ultimo MSS scartato | 1 / 1 | 0 / 0 | 0 / 0 | 0 / 0 | 235,503 / 235,279 |
| Scartata anche la prima copia | 2 / 2 | 0 / 0 | 0 / 0 | 1 / 1 | 454,854 / 455,581 |
| Aggiunta perdita del quinto originale | 3 / 3 | 0 / 0 | 32 / 34 | 1 / 1 | 455,442 / 445,360 |
| Coda breve e prima copia scartate | 2 / 2 | 0 / 0 | 0 / 0 | 1 / 1 | 305,423 / 296,103 |

Nei tre sorpassi il primo riempimento è l'originale. A 30 ms arriva prima la copia, ma l'originale sarebbe stato consegnato dal ponte. Scartando l'originale, una copia diviene indispensabile. L'assenza del solo segmento terminale non apre un buco visibile al ricevitore prima della riparazione. L'intervallo supera 235 ms anche con **zero RTO** e incremento di una sonda globale. Non si può classificare il timer dalla sola durata. Gli RTO sono conteggi cumulativi per socket. Il ponte non registra il ramo di codice che ha emesso ciascuna copia. Per la strumentazione distinta vedere [G7](TIMERS.md).

Con 16 trame concorrenti e ingresso continuo, a capacità 24 e 17 il ritardo massimo di coda per i dati ammessi è di 1.968.640 ns, senza perdita né replica. A capacità 16, 12, 8, 4 le perdite rispettano le previsioni in entrambi i versi. Capacità 8 e 24 o 32 concorrenti danno 17 e 25 scarti. **Scostamenti** con 40 e 41 concorrenti. A fronte di 33 e 34 scarti attesi, si osservano 32/31 e 32/33. La sequenza in ingresso non mantiene la stessa cadenza. La ricostruzione indipendente sui tempi di ingresso effettivi riproduce tutti gli scarti e le uscite virtuali. Nessun RTO nelle FIFO del primo lotto. In G8a con due impulsi e pausa produttore le 19/14 perdite comprendono 0/5 copie, senza pausa 19/13 comprendono 0/4 copie. Perdere una prima copia non basta da solo a provocare RTO.

### Seconda serie · Che cosa cambia se la pressione dura più a lungo?

Nessuna pausa del produttore. Primo impulso da 16 trame, secondo a +31 tempi trama dall'inizio del primo. Ogni tempo trama vale 123.040 ns. La durata del secondo impulso da 128 trame è 15,749120 ms. In ogni cella con perdita il TCP riemette tanti segmenti quanti ne scarta la FIFO. La distinzione fra originali e copie perdute è quindi essenziale.

| Concorrenza G8b | Originali persi | Copie perse | Fuori ordine | RTO | Intervallo 3→4 in ms |
|---|---:|---:|---:|---:|---:|
| 16 + 10 | 19 / 16 | 0 / 3 | 15 / 27 | 0 / 0 | 15,286 / 33,927 |
| 16 + 32 | 19 / 15 | 5 / 9 | 23 / 15 | 0 / 1 | 41,004 / 242,862 |
| 16 + 64 | 18 / 23 | 9 / 9 | 16 / 15 | 0 / 1 | 45,477 / 242,977 |
| 16 + 128 | 21 / 23 | 9 / 9 | 15 / 15 | 1 / 1 | 253,775 / 241,428 |
| 16 + 256 | 23 / 16 | 9 / 8 | 15 / 14 | 1 / 1 | 241,489 / 244,760 |
| 16 + 512 | 24 / 21 | 9 / 9 | 15 / 15 | 1 / 1 | 242,517 / 241,808 |
| 16 + 1.024 | 23 / 23 | 9 / 9 | 15 / 15 | 1 / 1 | 251,336 / 240,805 |
| 80 continui | 33 / 33 | 0 / 0 | 1 / 2 | 0 / 0 | 49,117 / 59,289 |
| 272 continui | 34 / 23 | 0 / 0 | 2 / 2 | 1 / 1 | 255,104 / 255,275 |
| 1.040 continui | 34 / 34 | 0 / 0 | 2 / 2 | 1 / 1 | 265,004 / 270,343 |
| 16 + 256 e scritture da 64 KiB | 15 / 23 | 9 / 9 | 15 / 15 | 1 / 1 | 251,717 / 243,273 |

- **Stessi conteggi, diversa consegna.** Con 16 + 32 si hanno 24 copie in entrambi i versi, con tempi 3→4 diversi di 201,858 ms. Il verso con RTO ha anche maggiore ritardo massimo di rilascio del processo host. Non è isolato il costo del singolo RTO. Con 16 + 64 si perdono nove copie in entrambi i versi e cambia ancora il conteggio degli RTO. Non emerge una soglia deterministica. I quattro riferimenti senza concorrente non hanno repliche.
- **Posizione.** Con 16 + 128, contando dal primo segmento della quarta scrittura come indice 0, la FIFO scarta gli originali 11–19 e 35–46/48, oltre alle prime copie 11–19. Due e quattro repliche riguardano quindi la scrittura successiva. Le 30 e 32 copie piene hanno deficit zero. In entrambi i versi la pausa massima è fra terza e quarta consegna.
- **Controllo a uguale volume.** Gli impulsi singoli producono sempre almeno un fuori ordine. La coda comune a impulso singolo può dare RTO senza perdere copie. Con 272 trame continue si perdono solo originali, con 16 + 256 anche copie. Restano compatibili entrambi i percorsi con i vincoli qualitativi di B2.
- **Scrittura da 65.536 B.** Nel verso 0 il segmento da +65.160 B comprende anche 1.072 B della quinta scrittura. Non esiste qui una coda separata da 376 B. Nel verso 1 la coda da 376 B è distinta, persa e ritrasmessa. I deficit sono 0 e 1.072 B. Questo secondo caso è l'unico fra i 16 RTO della serie a non soddisfare la combinazione completa. In entrambi i versi si osservano zero DSACK e zero reord_seen.
- **Precisione apparente.** Nel verso 0 di questo controllo il primo ACK cumulativo che copre la quarta scrittura entra al ponte 237,454286 ms dopo il primo dato della stessa. Il proxy SMB nel B2 aveva misurato 237,460 ms sulla READ 42. La somiglianza è emersa dopo aver osservato molte serie, con eventi iniziali e finali diversi. Non identifica né il meccanismo né la richiesta del recupero storico.

La pressione è una richiesta di servizio virtuale con priorità ai pareggi. Il processo QEMU riceve solo le trame del flusso di prova. Il ritardo massimo di rilascio sul processo host arriva a 1,099750 ms nella prima serie e 3,466594 ms nella seconda. L'arrivo al socket del peer non data la consegna nel kernel. I casi a due impulsi perdono anche copie durante il secondo impulso. Non è simulato il carico CPU di un secondo flusso sul ricevente. I risultati restano condizionati all'arbitraggio di G e G3, ai due stadi da 100 Mbit/s, alla capacità e alla fase scelte. Nessuna localizzazione nel percorso R8000 o in una porta fisica.

## Come verificare senza avviare guest?

Da tools/kirkwood-sim, indicando con PRESSURE il percorso di pressure.json.

```sh
python3 -B -m unittest sim07c.test_pressure
python3 -B - "$PRESSURE" <<'PY'
from pathlib import Path
import json, sys
from sim07c.pressure import report
print(json.dumps(report(json.loads(Path(sys.argv[1]).read_bytes())), indent=2))
PY
```

L'estratto pubblico conserva i dati delle scritture 4 e 5 includendo il segmento che oltrepassa il confine e gli ACK dal limite inferiore fino alla prima copertura del limite superiore. I campi in ns hanno origine relativa sul ponte. edge è il primo byte per i dati e l'avanzamento cumulativo per gli ACK. out_ns mancante identifica il mancato inoltro. I completamenti delle dodici letture e il primo ritorno positivo della quarta usano il solo clock del lettore. Il riduttore ricostruisce le unioni di byte prima e dopo il ponte, verifica i campioni contro TCP_INFO e riproduce il servizio della FIFO per ciascuna trama. clean riguarda integrità e diagnostica, lasciando gli RTO del mittente fra i risultati. La verifica del contenuto e degli eventi esterni all'estratto richiede il deposito privato.

Nel deposito sim-07c, g8/guest.jsonl e g8/b/guest.jsonl hanno rispettivamente SHA-256 `69f820e0ef9f748c41abbd42b526ab6887e6098fd0262285307a742e583e28bd` e `97d3229730638c6116f63fcefd3d56c8570b7a5a168f4ac7a3dd2e959acca869`. Le impronte di acquisition.py distinguono i due stadi dello script prima della riduzione e formattazione. I campi sources.plan identificano i prefissi di questa pagina prima delle sezioni G8b e Quale meccanismo, omettendo la riga vuota finale. Per riprodurre pressure.json, usare extract(Path(...)/"g8") e json.dumps con sort_keys=True, separators=(",",":") e LF finale. SHA-256 `5e63543017ff5aa1522d7c5bf496bf06aef4525ad095b32923641c4c7de158d7`. Nessun nuovo avvio è richiesto per la riduzione.
