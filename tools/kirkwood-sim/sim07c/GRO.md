# G12 · Il picco a 16 eventi descrive l'intera READ?

## Attese prima dell'estensione

Rianalisi retrospettiva. È già noto il [prefisso di SIM-07B](../sim07b/episodes.py) da 640 a 704 KiB scelto dopo l'osservazione della READ 47. Riprodurre il picco di 100 µs e la mediana dei massimi intervalli. Distinguere acquisizione delle 49 READ dello stesso GET Direct120 e periodicità di un singolo flusso. Il punto di osservazione è l'ingresso in GRO software del PC.

1. Un solo picco oltre 16 nella READ completa esclude un tetto universale a 100 µs. Verificare anche la dipendenza dalla posizione fra i 16 intervalli di 64 KiB e da W. Contare estremi inclusi come nel prefisso. Confrontare 1–512 µs includendo 181,837 µs e i tempi nominali di 15 e 16 frame Ethernet pieni a 1 Gbit/s.
2. Ricostruire gruppi di eventi vicini senza imporne la lunghezza. Separare le scale degli intervalli con due centri sul logaritmo dei delta delle prime 24 READ, quindi tenere fissa la soglia sulle altre 25. Controllare anche soglie assolute fra 2 e 100 µs. Tenere separati i gruppi ai due bordi. Se il 16 dipende soltanto da W, non ci si aspetta una concentrazione persistente dei gruppi interni e dell'autocorrelazione degli intervalli a quel passo.
3. Cercare i passi fra 1 e 80 eventi, includendo i multipli. Confrontare il massimo intervallo, la durata fra inizi di gruppi e la distanza temporale fra eventi distanti 15 e 16 posti. Verificare la stabilità del passo in ogni READ. L'eventuale ripetizione del passo al ricevitore non dimostra l'origine sul mittente.
4. Per ogni buco della READ 47 confrontare l'evento che lo rivela e quelli che lo riempiono con i confini dei gruppi e con la durata dei silenzi. Verificare copertura integrale, tempi e offset sugli estratti pubblicati. Non identificare la prima emissione senza una misura indipendente.

## Risultati

**Il passo di 16 ricorre in tutte le READ, ma come limite a 100 µs fallisce in 29 su 49.** Sull'intera risposta il massimo raggiunge 30 nella READ 15 e 32 nella 45. La READ 47 raggiunge 18. Il prefisso storico riproduce 16 in 48 casi e 15 nella 47. La mediana dei massimi intervalli di quel prefisso è **181,837 µs sui 48 controlli**, 181,842 µs su tutte le 49 READ. Sulla risposta completa la mediana dei massimi sale a 191,992 µs.

Si tratta di un singolo GET fisico H3/P4 Direct120 da 49 MiB a QD1 sul Ryzen, distinto da B2. Si contano 35.526 eventi dati in ingresso a GRO software nelle 49 risposte cifrate e 27 eventi dati esterni ai loro intervalli TCP. La READ 1 contiene 726 eventi con due segmenti corti interni da 56 e 1.392 B. Le altre ne contengono 725 ciascuna. Si conservano solo gli intervalli fra eventi di una stessa risposta e le eccezioni necessarie a restituire l'ordine dei byte.

### Quanto dipende dal punto di misura?

Il massimo è valutato su **tutte** le finestre mobili chiuse di ampiezza W, senza griglia di fase. Le colonne centrali contano le READ con picco esattamente 16 su 49. Sull'intero flusso di frame pieni da 1.538 B sul mezzo a 1 Gbit/s l'intervallo nominale è 12,304 µs. A 100 µs entrerebbero al massimo nove eventi equidistanti. Le marche del PC aggregano temporalmente il lavoro già arrivato e non certificano la cadenza sul filo.

| W in µs | Prefisso 640–704 KiB | READ completa | Minimo e massimo dei picchi sulla READ completa |
|---:|---:|---:|---:|
| 10 | 2 | 7 | 13–16 |
| 12,304 | 33 | 46 | 16–19 |
| 20 | 48 | 40 | 16–23 |
| 50 | 48 | 33 | 16–27 |
| 100 | 48 | 20 | 16–32 |
| 181,837 | 48 | 15 | 16–32 |
| 184,560 | 47 | 9 | 16–32 |
| 196,864 | 0 | 0 | 24–32 |
| 200 | 0 | 0 | 28–32 |

Il profilo del prefisso rimane identico a tutte le ampiezze provate da 20 a 181,837 µs. A 100 µs il picco è 16 in 745 delle 784 porzioni di 64 KiB. La prima porzione da sola supera 16 in 25 READ. Come nel prefisso, gli offset sono relativi all'inizio della risposta cifrata. Ogni porzione include i segmenti intersecanti, dunque uno stesso segmento può partecipare a due porzioni. I 136 B oltre i primi 16 × 64 KiB sono inclusi nella scansione completa. Le porzioni non sono repliche indipendenti.

### Il ritmo rimane senza una finestra di 100 µs?

I due centri dei logaritmi degli intervalli partono dal minimo e dal massimo. Si ricalcolano le medie dei due insiemi separati dal punto medio fino a stabilità. La soglia di **12,057 µs** deriva dalle prime 24 READ, senza usare la dimensione dei gruppi. Un delta superiore apre un nuovo gruppo. Si scartano il primo e l'ultimo gruppo di ogni READ nella distribuzione interna. I picchi temporali includono i bordi.

| READ | Gruppi interni | 14 eventi | 15 eventi | 16 eventi | Più di 16 | Mediana fra inizi in µs |
|---|---:|---:|---:|---:|---:|---:|
| 1–24 | 1.168 | 107 | 260 | 705 | 5 | 191,997 |
| 25–49 | 1.190 | 115 | 244 | 762 | 3 | 191,932 |
| Tutte | 2.358 | 222 | 504 | 1.467 | 8 | 191,967 |

A soglia 8, 16 e 32 µs i gruppi interni da 16 sono rispettivamente 1.461/2.365, 1.467/2.357 e 1.467/2.355. Il gruppo interno più lungo alla soglia calcolata contiene 27 eventi nella READ 45. Il picco a 100 µs include anche cinque eventi del gruppo successivo. Nella 15 accade lo stesso con 23 + 7. Le due nozioni di gruppo e picco misurano fenomeni distinti.

Per ogni READ il massimo dell'autocorrelazione dei delta fra i passi 1–80 è al passo 16, mediana 0,606. Si sottrae la media della singola READ e si divide ciascuna somma dei prodotti per l'energia centrata dell'intera serie. Fra i massimi successivi della curva mediana compaiono 47 e 31. Il passo preferito ammette variazioni nella lunghezza dei gruppi. La distanza temporale mediana fra eventi a 15 e 16 posti di distanza è rispettivamente 191,492 e 192,452 µs.

**L'intervallo fra inizi distingue le interpretazioni.** La mediana del silenzio dopo un gruppo è 179,967 µs. Nei gruppi da 16 eventi la mediana fra primo e ultimo evento è 12,450 µs, il silenzio successivo 179,922 µs e il passo fra inizi 192,592 µs. Sono mediane separate. Il massimo silenzio nel prefisso e la durata sul filo di 15 frame, 184,560 µs, hanno significati diversi.

Come controllo esplorativo successivo, fra i 2.358 passi interni se ne trovano 2.129 entro ±2 µs da 192 µs, 6 vicino a 184,560 µs e 20 vicino a 196,864 µs. Un periodo di 192 µs a linea piena corrisponde a circa 15,60 frame. È compatibile con gruppi spesso da 15–16. Servirebbero timestamp indipendenti del filo e dei cicli IRQ/poll per distinguere emissione, accumulo, moderazione del ricevitore e drenaggio. Il solo punto pre-GRO non identifica la causa né la dimensione dei gruppi TSO.

### Dove si osservano i buchi della READ 47?

La posizione indica il primo evento che salta oltre il vuoto, nell'ordine osservato, partendo da 1. Il tempo di riempimento decorre da quell'evento. La coda della risposta arriva prima del completamento dei tre buchi.

| Offset B | MSS mancanti | Evento | Posizione nel gruppo | Intervallo precedente µs | Primo riempimento µs | Chiusura µs |
|---:|---:|---:|---:|---:|---:|---:|
| 784.816 | 9 | 543 | 12/12 | 0,690 | 2.294,825 | 2.300,375 |
| 839.840 | 9 | 572 | 3/10 | 0,770 | 1.740,689 | 1.921,621 |
| 970.160 | 12 | 653 | 2/11 | 0,810 | 771,648 | 963,220 |

Nessuna discontinuità si rivela all'apertura di un gruppo. I primi due riempimenti iniziano nello stesso gruppo da 16. Il secondo attraversa anche il gruppo successivo. La posizione dei byte al ricevitore lascia aperta l'identità di originale o copia. Un silenzio prima del pacchetto rivelatore sarebbe un criterio inefficace per individuare questi tre salti.

### Riproduzione

[gro.py](gro.py) controlla le durate, la copertura esatta di ogni risposta e i buchi rispetto al [turno 94](../../../wiki/docs/testing/evidence/eth06/physical-94-v1/igb.json), oltre ai 49 [prefissi originali](../../../wiki/docs/testing/evidence/sim07/v2/witness.json). Il digest del piano copre il prefisso precedente la sezione Risultati. I test sintetici usano passi da 3 a 27 e controllano bordi, ordine e copertura.

Dalla directory tools/kirkwood-sim eseguire `python3 -B -m unittest sim07c.test_gro`. Per la verifica privata, ARCHIVE indica la directory lab-results. Il replay confronta l'estratto ridotto con la cattura chiusa senza avviare sonde.

```sh
PYTHONPATH=qk01 python3 -B - "$ARCHIVE" <<'PY'
import json, sys
from pathlib import Path
from sim07c import gro
archive = Path(sys.argv[1])
data = json.loads((archive / "sim-07c/gro.json").read_bytes())
assert gro.extract(archive) == data
print(json.dumps(gro.report(data), sort_keys=True))
PY
```

In gro.json ogni READ contiene dt in ns fra eventi successivi e changes con indice da zero, offset relativo e lunghezza in byte quando si devia dall'emissione contigua a MSS pieno. Nel report le terne di localizzazione dei gruppi danno primo indice da uno, dimensione e posizione da uno. by_size_ns contiene nell'ordine le mediane di passo fra inizi, silenzio seguente e durata interna. I 27 eventi fuori dalle risposte restano esclusi. Nessun indirizzo, payload o timestamp assoluto.
