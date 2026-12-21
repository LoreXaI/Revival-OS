# ETH-06 F0 · Verificare se la sorveglianza altera la misura

[Quiete dei servizi r5 in QEMU e riproduzione dei conteggi](idle/README.md)

La fase di un controllo può spostare la pausa nel guest. La sola fase, negli scenari considerati alla cadenza storica, non riproduce congiuntamente le due letture della coppia 05. Il verdetto sulle patch resta sospeso. I bracci C locale e C con decisione esterna hanno superato controlli su dati sintetici. Nessuno dei due è qualificato per sostituire i controlli fisici.

## Provenienza e rischio per il verdetto

| Serie e strumento | Sorveglianza sulla macchina | Impiego dei dati e sensibilità |
|---|---|---|
| r4 C0, C1, C2 e confronti TCP | Due shell su SSH, IRQ 1 s e salute 4 s nominali, dashboard ogni 3 s. Una richiesta per canale alla volta. | Alta per CPU globale, throughput e pause. 5+6+6 finestre MAC fredde alimentano 54 riferimenti aggregati. TCP resta validazione. |
| ETH-H e RC-INT, successivi al piano MEM-01 | Canali riaperti per caso, stessa cadenza. Su 15+15 finestre RXFUNC e F1 unione mediana delle richieste pendenti 5,964 e 9,580 s. | Alta per prestazioni. Bassa per integrità e funzionamento. Nessun costo attribuito a MEM-T0. |
| SIM-05 e K5 | Riutilizzano le osservazioni precedenti. Supervisione delle prove GnuTLS, MD e uso quotidiano non ricostruibile integralmente. | Alta per il riferimento fisico condizionato alle trame. Costi di evento sintetici separati. Esempio fisico distinto, CPU thread GnuTLS da 1.064.351.600 ns per 8 MiB nel profilo non nullo. K5 verifica 17 posizioni, otto inversioni di direzione IRQ. |
| BUS-01 | RAM con controlli al bordo. SSH e dischi con giro locale fino a 18 volte, attesa di 1 s più lavoro. | Bassa esposizione diretta della CPU di processo. Alta per carico globale e interferenza. Banda logica su lettura, copia e scrittura. Nessun aggiornamento del profilo DDR. |
| MEM-02 | 598 casi CPU e 35 NET agli estremi. Nel GET di diagnosi 43 IRQ e 11 salute sull'intera sessione. | Bassa diretta per CPU di processo, maggiore per tempo trascorso. Costi per geometria e replica, confronto locale. Il nuovo scenario riusa separatamente TX stock. |
| MEM-03 XOR | In soccorso RAM, controlli per lotto ed estremi per richiesta. Verifica RAID5 con pausa nominale di 20 ms. Poi lettore e produttore locali. | Bassa per conteggi di percorso. Media per progresso applicativo. Su 18 e 8 finestre, mediane della durata delle letture pre+post 0,616 e 0,617 ms. Nessuna evidenza delle guardie SSH periodiche di Samba in queste finestre. |
| MEM-03 Samba e ETH-06 F0 | Due canali, campioni worker storici ogni 2 s poi misuratori persistenti. Dashboard assente, o 1 Hz dalla chiusura MEM-03 dove prevista. | Alta per pausa, CPU, ripetibilità e temporizzazione TCP. 31 GET in cinque serie distinte. Contabilità solo dove disponibile. Nessun addestramento. |
| ETH-06 F1, F3 e F5 | Controlli PC ai soli estremi per i due PC. Su GE0 controlli NAS di IRQ e salute, profilo SMART secondo lotto. In SEG anche verifica di ripristino. | Alta per throughput, CPU e ACK, bassa per verifica del digest. R1 è validazione già consumata. R2 si ferma prima dei dati. Nessuna prestazione sostituita da zero. |

Fonti e script in [storia Ethernet](history/README.md), [RC-INT e XOR](history/xor.md), [calibrazione e BUS](calibration/README.md) e [ricostruzione delle 31 letture](samba/README.md). Le impronte verificano gli estratti. Alcuni passaggi dal grezzo richiedono gli archivi privati. I sottogruppi ETH-H e RC-INT si sovrappongono.

**Uso nel codice.** Il riferimento MAC di `adapters/physical/calibrate.py` normalizza tre metriche per trame/s e ne conserva sei assolute, per due carichi e tre kernel. Il motore in `core/lab.py` usa il tempo GnuTLS isolato. K6 usa anche quello misto per gli scenari. `mem03/sweep.py` usa i tempi di `xor-v1/physical.json` come tabella locale di scenari tramite `mem02/dma/replay.py`. Il divieto di fit lascia possibili letture esplorative. I nove lotti K5 di MEM-03, il pilota, le 12 A/A, le 18 prove con lettore e il confronto nativo restano osservazioni separate. L'analisi non modifica alcun profilo o riserva.

**Sensibilità.** Per due mediane positive x e y, la variazione relativa simmetrica necessaria per raggiungere la parità è |x−y|/(x+y). Il caso peggiore muove le due mediane in direzioni opposte. Questo raggio non misura la distorsione effettiva. Per il throughput totale C1/C2 basta 0,162% con NFS limitato e 1,463% libero. Per IRQ per trama occorre 6,271% e 16,029%. In MEM-03 lo scarto di busy della 05 deve diminuire di almeno 883 ms per toccare il limite fisso. Solo lo stress al 25% della durata delle richieste di dashboard e salute arriva a 931 ms differenziali. Nessuno scenario additivo recupera tutte le coppie. Restano gli altri veti.

**Ordine delle eventuali repliche.** Prima la copertura e la quiete delle guardie, poi il GET S1 a domanda fissa. Riesaminare il throughput C1/C2 soltanto se influenza una scelta aperta e se la nuova misura mostra differenze compatibili. Tenere fermi i verdetti funzionali, XOR e i lotti di validazione. Ripetere una prova di progresso solo se la strumentazione pertinente può spostare quella decisione.

## Ipotesi congelate nel simulatore Kirkwood

`sweep.py` usa direttamente il calendario e il core singolo `core.clock.Clock` di SIM-05, con lavori task FIFO. Un solo flusso di sette READ, sei da 8 MiB e una da 1 MiB. Il calendario è in ns, la CPU si conserva anche ai bordi e la simulazione si arresta all'ultima consegna. L'input non apre la coppia 05, altri GET o misure QEMU.

- **Misurati separatamente.** In MEM-02 le sei repliche complete TX stock hanno mediana CPU thread 224,575 ms e tempo trascorso 496,814 ms a 8 MiB. Il residuo da 1 MiB è un solo punto da 28,757 e 63,593 ms. Nella quiete 02 risultano 156 e 8 tick a 100 Hz accreditati ai figli. Sono grandezze diverse.
- **Ipotizzati.** Si divide il credito della quiete per due periodi salute e otto IRQ. La normalizzazione da 780 e 10 ms può includere figli iniziati prima. Scala 50/100/150%. Il C usa il 10% e il 25% dei due costi shell. Il relay usa il 5% e il 25%. La differenza fra i due è un'ipotesi favorevole al relay. La verifica indipendente della disponibilità sul PC resta comune. Nessuna misura dei relativi risparmi fisici.
- Si assumono 80 ms ulteriori di worker, 100/200/300 ms di altro lavoro ogni 8 MiB, in proporzione ai byte. Il residuo fra tempo TX trascorso e CPU è trattato come attesa sovrapponibile. Può includere attività concorrenti. Quattro quote per risposta, consegna singola o a coppie e tempo di serializzazione minimo a 1 Gbit/s. Non c'è retroazione di credito, congestione TCP, memoria, ritrasmissioni o priorità reali di Linux. Il worker ha costo fisso, quindi una sua differenza di zero è imposta.
- La griglia incrocia anche salute a 2/4/8 s, otto fasi, impulso singolo o otto quote a intervalli obiettivo di 100 ms, dashboard da 0/50/100 ms al secondo. Otto secondi di preriscaldamento sintetico. IRQ a 1 s. Solo la salute a 4 s rappresenta il profilo nominale. Gli altri ritmi rimangono esclusivamente virtuali. Le code di fine prova sono censurate. L'assenza di ritardi nel modello non dimostra copertura sul NAS.
- Griglia uniforme, percentili per rango superiore. Per ogni combinazione si calcola lo scarto mediano assoluto (MAD) delle otto durate variando soltanto la fase. La mediana dei MAD e il MAD delle durate aggregate rispondono a domande diverse. Per la velocità appaiata si calcola il rapporto per ciascun punto prima di aggregare. Le bande descrivono gli scenari, senza interpretazione probabilistica.

**Separazione della verifica.** Piano e codice della griglia fissati prima dell'esecuzione, poi output integrale identificato da SHA e previsione congelata. Solo `check05.py` apre la serie A/A storica, già nota e quindi inadatta come riserva cieca. Ogni confronto tiene tutto fisso tranne la fase e usa entrambe le direzioni. Tolleranze esplorative prestabilite nel piano. La coppia richiede livelli entro il 10% e scarti entro il maggiore tra 100 ms e il 20% dello scarto osservato, per durata, pausa, busy e worker. Il trasferimento completo contiene 49 MiB, quindi la durata determina già il throughput.

## Che cosa misura QEMU

`guest_probe.py` usa il guest QK-01 ARM926 con rete utente ristretta a loopback, root verificata e scritture transitorie. Una piccola immagine aggiuntiva porta smbd S1, tx.so e gli eseguibili delle prove. I digest S1 e GnuTLS sono controllati. Il kernel virtuale ha 8139cp e manca il provider AES Marvell. La cifratura SMB 3.1.1 avviene nel percorso software. Non si trasferiscono al Kirkwood tempi, coefficienti o rapporti QEMU.

Nella prima prova in guest si confrontano tre **frammenti** sullo stesso input statico. La shell esegue undici letture, una ricerca di socket su 16 link e un controllo con awk. Un processo C persistente legge gli stessi dati e decide in locale. Il terzo trasmette i campi al PC, che li confronta. Tutti e tre rifiutano una discordanza prima del GET. La seriale è unica. Mancano le due sessioni SSH, l'intera identità dei servizi e il controllo dinamico di dischi e sensori. Per la guardia completa servono anche le verifiche di [salute](health/README.md), [descrittori](fd/README.md), IRQ, [tempi di attesa](account/README.md) e [indipendenza dei due canali](protocol/README.md).

I tempi delle READ sono monotoni sul PC dall'invio al thread client fino al ritorno di ciascuna lettura verificata dal protocollo. Le richieste del guest sono seriali. Non equiparare le consegne alla pipeline di MEM-03. Un filtro separato controlla il contenuto e la protezione di ogni risposta. Le prove dalla 05 alla 08 ammettono solo una risposta dati cifrata di lunghezza attesa, preceduta al massimo da un messaggio cifrato di 125 B. La sola lunghezza non ne identifica lo stato. I tentativi non vengono aggregati fra loro.

| Tentativo locale | Scopo e limite |
|---|---|
| 01 | Interrotto in preparazione per seme della fixture assente. |
| 02 | Pilota ridotto con sei richieste da 128 KiB e una da 16 KiB, sei GET. |
| 03 | Interrotto al controllo di un unico messaggio per READ da 8 MiB. |
| 04 | Diagnosi aperta degli intermedi cifrati sotto 256 B, sei GET. |
| 05 | Sei GET interi, ordine shell, C, relay e inverso. Il primo campione include salute, poi un controllo al secondo con salute ogni quarto giro. |
| 06 | Dodici GET. Un solo controllo salute dopo READ 1 o READ 4 e controllo IRQ ogni secondo. Ordine invertito, due repliche per cella. Scelta diagnostica successiva a 05. |
| 07, 08 | Replica di 05 e 06 con elenco esplicito degli undici campi. Confronto di riferimento per i frammenti. |

La prima shell ridotta, conservata in `sample-v1.sh`, usava un glob. L'assenza del primo file è sfuggita alla shell in una prova negativa separata. Il comando storico usava nomi espliciti. In `sample.sh` gli undici input sono indicati uno per uno. Il controllo `fragment_check.py` verifica due casi positivi e 26 negativi sui tre frammenti. Le risposte sul vettore di prova concordano. Si confrontano risultati di lettura e associazione su record statici. Un solo vettore di errore alla volta, nessuna garanzia di equivalenza operativa.

L'[oracolo shell](oracle/README.md) separato conserva la struttura storica dei controlli su dati fittizi. `oracle/count.py` conta i processi creati e `oracle/conformance.py` confronta la propagazione degli errori. Con QEMU user-mode l'interprete ash è quello della p1, le utility esterne sono quelle del PC. Escludere i thread di emulazione. Non assegnare alle 528 creazioni storiche un numero di descrittori sconosciuto. La risposta ordinaria con eseguibile o socket discordante nella fixture richiede una correzione prima di una nuova misura. Nessuna discordanza reale è stata osservata.

## Replay senza banco

Dalla directory qk01, Python 3.12 o successivo, su Linux. Le impronte dei dati d'ingresso e le versioni sono nei manifesti. Il replay integrale del guest richiede inoltre i file del laboratorio QK, la p1 attestata e il compilatore ARM. Per i conteggi servono BusyBox e strace.

```sh
set -eu
V=../../../wiki/docs/testing/evidence/eth06/observer-v1
python3 -B -m eth06.observer.sweep --plan | cmp - "$V/sweep-plan.json"
p=$(mktemp)
trap 'rm -f "$p"' EXIT
python3 -B -m eth06.observer.sweep >"$p"
python3 -B -m eth06.observer.forecast <"$p" | cmp - "$V/prediction.json"
python3 -B -m eth06.observer.check05 "$V/prediction.json" <"$p" | cmp - "$V/check05.json"
python3 -B -m eth06.observer.guest_check "$V" | cmp - "$V/guest-check.json"
python3 -B -m eth06.observer.guest_check "$V" --explicit | cmp - "$V/guest-explicit.json"
python3 -B -m eth06.observer.compare | cmp - "$V/order.json"
python3 -B -m eth06.observer_sensitivity | cmp - "$V/sensitivity.json"
python3 -B eth06/observer/oracle/conformance.py | cmp - "$V/health-check.json"
python3 -B eth06/observer/oracle/count.py | cmp - "$V/health-forks.json"
python3 -B -m unittest test_eth06_observer
```

Per una nuova replica guest con le variabili LAB, P1 e CC del laboratorio, usare il Python QK e due destinazioni private nuove in T. Il replay iniziale dei casi 01–04 è conservato nell'archivio privato. Il codice pubblicato usa il controllo stretto. Per le prove user-mode su ARM passare a `oracle/count.py` e `oracle/conformance.py` gli argomenti QEMU, -cpu arm926, -L, sysroot, BusyBox e ash. Per `fragment_check.py` aggiungere dopo `--` la sequenza QEMU, -cpu arm926 e il percorso di sample.c compilato staticamente come in guest_probe.py.

```sh
"$PY" -B eth06/observer/guest_probe.py "$T/guard" 8388608
"$PY" -B eth06/observer/phase_guest.py "$T/phase"
```

## Lettori persistenti e confronto con la shell rivista

La [qualifica offline](protocol/README.md) aggiunge un lettore salute con verifica dei due listener, il canale IRQ e test con il supervisore originale. Le nuove regole di arresto sono separate dal modello e dai replay precedenti. Il riferimento aggiornato richiede una nuova stima prima di inferenze quantitative sul confronto fisico.

## Decisione sul banco

Nessuna autorizzazione di esecuzione. Prima ricostruire il riferimento shell con propagazione esplicita, verificare ogni errore su dati di prova e perdere separatamente un canale senza compromettere l'altro. Una sentinella interna resta necessaria per il profilo esterno. Verificare anzitutto la quiete ordinaria senza GET, poi il costo a pari lavoro con le guardie. Non mescolare standby e dischi attivi. Servono un nuovo piano e una nuova previsione per ogni cambiamento materiale al riferimento.

`compare.py` propone 24 GET in otto triplette, con fase obiettivo speculare nelle due metà. Eseguire unicamente dopo equivalenza, con stessa H3/S1 stock, file RAM da 49 MiB, client, cifratura e ordine congelati. Un verificatore a monte deve attestare digest, profilo, clock, fase e copertura. Conservare richieste a cavallo dei bordi, costo di avvio e chiusura, CPU globale e dei due alberi, rete e pause. Misurare separatamente il rapporto delle velocità e la differenza di MAD della durata. Conservare tutti i casi interrotti. Le sei coppie A/A previste per la ripetibilità restano necessarie prima di direct, socket o combinazione. Il carico NFS richiede una sessione indipendente.
