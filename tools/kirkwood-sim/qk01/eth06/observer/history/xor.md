# Audit offline · osservatore MEM-01 e XOR MEM-03

Il riepilogo contiene SHA-256 dei runner, dei manifest e degli ingressi X1D. audit.py verifica i file necessari rispetto alle rispettive distinte, senza importare codice di banco. In summary.json le triple sono minimo, mediana, massimo di finestre distinte. I dati aggregano profili diversi solo per descrivere l'osservazione. Nessuna correzione dei risultati o stima del guadagno netto.

## MEM-01

Il commit 29214f170259a58575da8ffac3a038b355db3cd1 conserva in tools/kirkwood-sim/mem01 il disegno offline. LAB.md (SHA-256 aef9cb3303cb8a5d09907980e9443ef152da690790af980ef35f02494a8a326a) richiede una misura del costo a riposo e descrive MEM-T0 opzionale. hardware.sh (69fda04c5af88ee166fb1279fadff819fc61c89f91b88b5334f9561aa4999714) verifica patch, layout e oggetti offline. Le osservazioni fisiche seguenti provengono dal successivo RC-INT-01, senza dedurre tempi o costo della sonda MEM-T0.

Il PC orchestra due canali SSH persistenti. Su Kirkwood la shell legge il vettore IRQ ogni secondo e il controllo salute ogni 4 s. Il PC cronometra richiesta e risposta con monotonic, controlla sequenza, silenzio e soglie. Riferimenti ethernet_guard.py:11–20,145–200, compare-mac.py:127–135, b0-f1-tcp-r2.py:92–94,188–211, b0-f1-ssh-r2.py:148–183,296–312. La Dashboard costituisce un terzo carico. f1_off.acquire esegue per ogni bordo una raccolta endpoints.sh seguita da una distinta raccolta Ethernet. SHA del trasferimento dopo il secondo punto. La CPU a 100 Hz è globale e include il lavoro concorrente nel suo intervallo, compresi servizio, SSH e osservatori.

| Mediane su 15 casi per gruppo | RXFUNC funzionale | F1 download-ack |
|---|---:|---:|
| Durata applicativa in s | 32,025 | 32,538 |
| Intervallo uptime dei contatori in s | 33,120 | 33,850 |
| Richieste salute e IRQ che intersecano il lavoro | 8 e 32 | 8 e 33 |
| Tempo con richiesta salute in volo in s | 5,425 | 8,901 |
| Tempo con richiesta IRQ in volo in s | 0,811 | 1,295 |
| Unione dei due intervalli in s | 5,964 | 9,580 |

Unione calcolata per singola prova dopo taglio su start_ns…end_ns applicativi. Si contano gli 11 avvii Dashboard nei primi 32 s in tutti i casi. Una richiesta in volo include trasporto, attesa, scheduling ed elaborazione. Può sovrapporsi al lavoro che si osserva. Questi secondi non sono CPU e non si possono sottrarre, neppure come percentuale di perdita. Manca una controprova omologa di contabilità per processo e figli. RXFUNC non diventa prestazionale.

## MEM-03, X0D

Nelle 36 misure isolate, esclusi i 12 piloti, x0/run.py:238–255 legge tramite BusyBox uptime/stat/interrupts/uptime prima e dopo il comando. Il modulo xor_lab_v3_count.c:412–416,514–553 usa ktime_get_ns e task_cputime_adjusted sul chiamante nel solo ciclo measure. L'uptime esterno ha passi da 10 ms. Manca il costo isolato delle letture. Nella serie compare anche writer_ns nullo, dato inadatto a quantificare il lavoro di controllo.

Nelle 18 finestre ready e 8 native il figlio C effettua gli stessi due snapshot locali dopo un ritardo nominale di 220 ms. Il padre copia e verifica continuamente richieste da 128 KiB. Fonti xor/reader.c:51–110,150–167 e native-turn/reader.c:59–119,159–175. La fase locale pre è issue meno sample_start. La post è sample_end meno stopped e comprende anche close. La lettura del verbale segue sample_end. La somma per finestra misura **tempo trascorso**, inclusa eventuale deschedulazione. I due tratti sono esterni a write e a measure, ma il lettore concorrente è già attivo.

| Serie | Pre + post in ms, min / mediana / max | write fuori da measure in ms, min / mediana / max |
|---|---|---|
| ready | 0,598 / 0,616 / 0,700 | 14,082 / 233,492 / 462,728 |
| native | 0,609 / 0,617 / 0,632 | 2,868 / 4,450 / 5,777 |

Il secondo campo include preparazione, verifica, rilasci e attese. In native setup e verifica esterna sono espliciti, mediane rispettive 2,990 e 0,905 ms. Il residuo per finestra ha mediana 0,553 ms e resta misto. Ripristino della parità e scansione integrale fanno parte di measure (xor_p_native.c:338–395,438–477,530–539). Submit→callback si sovrappone al lavoro del chiamante. Il numero di IRQ e le callback non misurano il loro costo unitario. La CPU del lettore è sull'intera corsa di circa 2,2 s, impossibile attribuirla proporzionalmente all'orizzonte di 500 ms. Nessuna intercambiabilità con le guardie SSH di RC-INT.

## MEM-03, X1D

Il controllo RAID5 su loop raccoglie contatori di driver, CPU, loop e IRQ ai bordi e interroga lo stato del check con pause richieste da 20 ms (xor-raid.c:338–348,390–445, x1/bridge.py:79–103). Ricevute OFF e ON retry in summary.json, prima ON abortita esclusa. Con diagnostica accesa 1024 invii DMA contro zero, 1024 operazioni deviate su CPU solo su ON, 7808 settori per loop in entrambi. L'osservazione idle avviene a 86,583 e 88,029 ms, con estremi esterni a 89,584 e 91,280 ms. Il polling e la granularità da 10 ms dei tick non consentono di assegnare la differenza al motore, al controllo o alla diagnostica. Un ordine su due boot, esclusivamente funzionale.

La rigenerazione richiede i grezzi privati. Il riepilogo pubblico conserva le impronte dei manifesti e dei programmi senza i percorsi.
