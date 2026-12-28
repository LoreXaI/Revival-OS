# Il progresso del NAS anticipa un rallentamento?

Su 16 flussi TCP in RAM del TS-419P+ il solo ritmo di completamento avverte di **16 nuovi rallentamenti su 30**, con **79 falsi allarmi**. Questo criterio è troppo sensibile all'avvio e al verso per attivare da solo una limitazione del servizio. Non prova saturazione del core né maggiore capacità ottenibile riducendo la domanda.

Da `tools/kirkwood-sim` eseguire `python3 -B -m sim07b.signals` e `python3 -B -m unittest sim07b.test_signals`. Il replay verifica le impronte dei quattro estratti pubblici e riusa i controlli [84](../qk01/eth06/sustained/review84.py). Nessuna nuova lettura dal NAS. I verdetti sono retrospettivi, senza taratura o nuova validazione indipendente.

## Che cosa era disponibile prima della decisione?

Nei [turni 84 e 84a](../../../wiki/docs/testing/evidence/eth06/turn84-v1/) il clock locale del NAS parte dalla prima operazione dati riuscita. Ogni MiB fornisce un istante cumulativo. In TX si misura l'accettazione locale dei dati da parte del socket, in RX la lettura. Il tempo di consegna al client e l'istante sul filo rimangono distinti.

Per ogni flusso la base è il tempo per byte dei primi 8 MiB. Dopo altri 4 MiB e a ogni successivo confine di 4 MiB si segnala un aumento di almeno il 10% sull'ultimo intervallo. L'esito riguarda esclusivamente i **successivi** 4 MiB, con aumento di almeno il 25% sulla base. Questo equivale a una perdita del 20% di velocità. Le due soglie sono ipotesi di lavoro. Nessun dato futuro entra nel calcolo dell'allarme. Il test sugli inizi esclude i casi in cui il tratto precedente raggiungeva già il 25%. Ogni tratto può essere esito di una decisione e ingresso della successiva. Le porte simultanee condividono la CPU. Le 592 decisioni descrivono questi flussi e non sono repliche indipendenti.

| Profilo, per flusso | Decisioni | Rallentamenti previsti / presenti | Nuovi previsti / presenti | Falsi allarmi sugli inizi |
|---|---:|---:|---:|---:|
| 64 MiB doppio TX 8 MiB/s | 26 | 0/0 | 0/0 | 0 |
| 64 MiB doppio RX 8 MiB/s | 26 | 0/0 | 0/0 | 0 |
| 64 MiB doppio TX libero | 26 | 0/2 | 0/2 | 3 |
| 64 MiB doppio RX libero | 26 | 0/0 | 0/0 | 0 |
| 256 MiB doppio TX libero | 122 | 23/25 | 4/6 | 7 |
| 256 MiB doppio RX libero | 122 | 6/9 | 4/7 | 5 |
| 256 MiB singolo TX libero | 122 | 9/11 | 8/10 | 63 |
| 256 MiB singolo RX libero | 122 | 10/15 | 0/5 | 1 |

La persistenza del superamento del 25% coglie 32 dei 62 tratti lenti con 32 falsi allarmi. La soglia anticipata coglie 48/62 con 111 falsi allarmi. L'assenza di allarme ne perde 62. Dei 95 allarmi emessi prima di un possibile nuovo ingresso solo 16 colgono il passaggio. Per questi 16 il blocco futuro termina dopo 38,8–160,8 ms, mediana inferiore 47,2 ms. Sono tempi fino alla conferma del rallentamento. Il calo può iniziare già al confine della decisione.

Spostando la base ai MiB 9–16 cambiano sia i bersagli sia il numero di decisioni. Su 560 restano 4/25 nuovi ingressi intercettati e 41 falsi allarmi sugli inizi. Riempimento iniziale dei buffer TX e variazione della concorrenza quando termina l'altro flusso sono spiegazioni compatibili. Il singolo flusso non consente di separarle.

## Che cosa può usare SCHED-01?

I [22 flussi 83](../../../wiki/docs/testing/evidence/eth06/flows83-v1/flows.csv) forniscono totali e massimi. Negli [88 flussi ammessi in 48 finestre 94](../../../wiki/docs/testing/evidence/eth06/char-94-v1/flows.json) la durata della guardia è 4,756–6,189 volte la durata del flusso NAS più lungo della finestra. I delta conclusivi CPU, IRQ, softirq e TCP non possono predire un episodio interno allo stesso intervallo. Ciò riguarda questi estratti, non l'intero archivio 94.

- Il progresso già disponibile nel servizio si confronta con costo costante per traguardo e memoria costante per flusso. Se mancano traguardi, una lettura a intervalli di byte non rileva da sola uno stallo completo.
- Su H3, `/proc/stat` espone l'occupazione globale e la quota softirq, già compresa nella CPU attiva. Le viste simultanee delle due porte condividono quei tick. Con 100 Hz un tick equivale a 10 ms, rilevante su pochi blocchi. `/proc/net/dev` misura il traffico di ciascuna porta inclusi altri servizi. Riutilizzare solo campioni già raccolti prima della decisione, esplicitandone età, intervallo e costo. I pseudo-file richiedono lettura e parsing. PSI e SCHEDSTATS sono disabilitati nella configurazione H3 esaminata.
- Sul socket di proprietà del servizio, `getsockopt(TCP_INFO)` costa una chiamata per istante e connessione. Distinguere il verso locale del mittente, stato di congestione e delta di ritrasmissioni. La disponibilità dipende dall'ABI. Nessun costo di lettura sul percorso ordinario è stato misurato qui.

La verifica locale delle primitive deriva da `rc191-r5/kernel/H3/.config` (SHA-256 `e6f1dd0846f208efe38330dc95c6bc0ce3b46c450e68a847b108ae424d547d06`) ed `eth-06/b/network-multi/endpoint.c` (`0fed0319a092afb8363fc8a1c56ff4f3ef9f2001ca59294e0c71ec9a56b47e28`) dell'archivio privato. Vedi anche [riduzione CPU](../qk01/eth06/f5_84/core.py). Prima di adottare una politica servono finestre indipendenti con campioni simultanei preesistenti di pressione globale, domanda concorrente e progresso utile, più una verifica del beneficio e del danno ai concorrenti. Nessuna sonda installata.
