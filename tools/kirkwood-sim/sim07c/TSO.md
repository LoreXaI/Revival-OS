# SIM-07C · Cosa contano 15 e 16 MSS?

## Criteri della riduzione retrospettiva

Controllo diagnostico di archivi già aperti. Le prime letture mostrano passi ACK da 15 e 16 MSS, mentre le sonde T0 danno totali per porta. Verificare su quali livelli i numeri siano identificabili. I conteggi sul Ryzen e quelli sul NAS appartengono a prove distinte. Nessun nuovo avvio, nessuna ripetizione della validazione 85 o 89/91, nessuna stima per il GET da 526.

- Usare solo le finestre complete con banca T0 TX verificabile su GE0. Confrontare impronte della pagina e del flusso, contatori di segmento, mapping, descrittori e rilasci. Trattare a parte gli istogrammi di occupazione a ogni invio e i soli poll campionati. Confrontare le versioni del driver e i parametri della build. Se manca la lunghezza di ogni SKB, delimitare la massa possibile sopra 16 e cercare più scomposizioni degli stessi totali. Le soluzioni aritmetiche non ricostruiscono una storia di esecuzione.
- Nel GET fisico 94 con osservatore igb, usare entrambi i SYN come origine. Distribuire tutti gli avanzamenti ACK fra le 49 risposte cifrate e il resto. Per assegnare un passo positivo a una READ esigere copertura integrale nella risposta, incluso l'involucro. Contare a parte ACK senza avanzamento e FIN. Separare READ 47 e i 48 controlli della medesima connessione. Distinguere il campo GSO all'ingresso del PC, il credito e gli avanzamenti cumulativi.
- Il turno 85 in verso RX espone anche dati per poll sul NAS. Separare questa distribuzione dal numero di segmenti prodotti da un invio TSO. Controllare se il limite 16 della callback del driver imponga la stessa dimensione al lavoro del mittente.

## Risultato sul GET SMB fisico

**I due passi compaiono in tutte le 49 READ.** Nella prova [94 con osservatore igb](../../../wiki/docs/testing/evidence/eth06/physical-94-v1/igb.json), H3/P4 e Ryzen con GRO attivo, l'avanzamento cumulativo si misura al PC sul ritorno verso il NAS. Ogni intervallo positivo appartiene a una READ solo se entrambi gli estremi sono nei limiti del suo intervallo TCP. Si recuperano esattamente 1.048.712 B per ciascuna risposta. La procedura considera anche ACK con dati di ritorno.

| Risposte | Passi positivi | 15 MSS, 21.720 B | 16 MSS, 23.168 B | Altri passi positivi |
|---|---:|---:|---:|---:|
| READ 47 con buchi | 43 | 7 | 20 | 16 |
| Altre 48 READ dello stesso GET | 2.361 | 474 | 1.437 | 450 |
| Tutte le READ | 2.404 | 481 | 1.457 | 466 |

Completano i 2.626 delta osservati 27 passi positivi fuori dalle READ, 194 senza avanzamento e uno per FIN. I passi da 15 MSS vanno da 5 a 16 per READ nelle altre 48 risposte, quelli da 16 MSS da 20 a 32. Nella READ 47 appaiono anche salti da 55.024, 123.080 e 66.968 B. Un ACK cumulativo può liberare dati già arrivati oltre il vuoto. L'ampiezza del passo non misura i byte appena transitati.

Prima di GRO la sonda del PC osserva 35.553 ingressi con payload, tutti con campo gso_segs nullo, inclusi 35.475 da 1.448 B e 49 da 360 B. Questo campo descrive il punto di osservazione sul ricevitore. Il mittente può aver segmentato prima dell'arrivo. La prova non ricostruisce le dimensioni originarie degli SKB del NAS. Le taglie 15 e 16 non bastano a riconoscere una risposta con buchi e il rapporto 525/35 di B2 rimane ambiguo.

## Cosa vincolano le banche del mittente?

[85](../../../wiki/docs/testing/evidence/eth06/t0-85-v1/observed.json) fornisce la finestra 2, singola TX. La doppia TX 15 resta esclusa. [La validazione 89/91 del turno 94](../../../wiki/docs/testing/evidence/eth06/val-94-v1/validation.json) offre anche TX singolo e in coppia. Sono carichi TCP di laboratorio a 4 MiB/s con dati e controllo sulla porta GE0. Le banche contano gli invii nello stack del NAS. Nessuna di queste tre banche proviene dal GET SMB precedente.

| Finestra | SKB TSO | Segmenti TSO | Segmenti per SKB TSO | Picco descrittori occupati | Massimo teorico per singolo SKB da quel picco | Minimo di SKB TSO oltre 16 segmenti |
|---|---:|---:|---:|---:|---:|---:|
| 85 singolo | 1.096 | 23.621 | 21,55 | 114 | 57 | 149 |
| 94 singolo | 1.034 | 23.562 | 22,79 | 93 | 46 | 237 |
| 94 coppia | 1.039 | 23.561 | 22,68 | 95 | 47 | 227 |

Un segmento TSO costa almeno due descrittori, uno per testa e almeno uno per i dati. Un taglio interno dei dati può aggiungerne altri. L'occupazione comprende anche i descrittori precedenti ancora da recuperare. La sonda registra il picco e la [classe di occupazione dopo ogni invio](../qk01/eth06/t0/t0-h3-v4.patch). I valori di classe nella tabella seguente coprono **tutti** gli invii riusciti, ordinari compresi. Non vi sono classi popolate da 148 in su.

| Finestra | 1–15 occupati | 16–63 | 64–147 | Mapping dati TSO oltre uno per segmento | Descrittori ordinari | Totale immessi e recuperati |
|---|---:|---:|---:|---:|---:|---:|
| 85 singolo | 180 | 713 | 409 | 516 | 322 | 48.080 |
| 94 singolo | 140 | 5 | 1.021 | 512 | 194 | 47.830 |
| 94 coppia | 157 | 12 | 1.019 | 512 | 215 | 47.849 |

Per il limite inferiore assegnare agli SKB TSO le classi di occupazione maggiori. Per ogni classe dividere per due il minore fra picco e limite superiore della classe, arrotondando in basso. Si ottiene un tetto ottimistico per ogni invio. Limitare inizialmente tutti i tetti a 16. Liberare un tetto alla volta, prima quello più grande, fino a poter contenere il totale osservato. Meno invii sopra 16 renderebbero insufficiente perfino questa capacità. Nelle due banche del 94, inoltre, almeno otto invii TSO ricadono nella classe fino a 15 descrittori e possono coprire al massimo sette segmenti ciascuno.

L'istogramma delle **lunghezze** dei singoli SKB manca. Il riduttore costruisce tre partizioni aritmetiche per banca con lo stesso numero di SKB e segmenti, spazio per i mapping aggiuntivi e i medesimi tetti. Per esempio in 85 sono compatibili 491 gruppi da 21 e 605 da 22, oppure 35 da 15, 246 da 21 e 815 da 22, oppure 35 da 16, 281 da 21 e 780 da 22. Non si impongono l'ordine temporale, i confini di socket o scritture, né il livello istantaneo di occupazione residua. Sono controesempi all'unicità della sola contabilità. Nessun gruppo è assegnato a B2 e un segmento TSO può essere corto.

## A quale operazione appartiene il limite 16?

La configurazione H3 verificata nelle impronte 85 e 91 R4 abilita MV643XX_ETH, MAX_SKB_FRAGS pari a 17, PREEMPT_NONE, 100 Hz e CUBIC predefinito. Il confronto dei sorgenti 85, 89, 90 e 91 R4 conferma anello TX predefinito di 512 descrittori e massimo TSO di 100 segmenti. Il [driver 6.12.119](https://github.com/gregkh/linux/blob/v6.12.119/drivers/net/ethernet/marvell/mv643xx_eth.c#L818-L888) prepara la segmentazione software, con [prenotazione prudenziale](https://github.com/gregkh/linux/blob/v6.12.119/include/net/tso.h#L20-L24) di due descrittori per segmento più il numero di frammenti. Il [limite di 16 unità](https://github.com/gregkh/linux/blob/v6.12.119/drivers/net/ethernet/marvell/mv643xx_eth.c#L2278-L2298) opera su una chiamata di recupero, ricezione o refill dentro il ciclo di poll. Un poll può effettuare più giri. Nei campioni a passo 97 il recupero raggiunge 64 descrittori in quattro poll del 94 singolo e tre del 94 in coppia. Quattro poll del 94 in coppia restituiscono 15 descrittori. Questi 15 descrittori non quantificano altrettanti MSS.

In senso opposto la [banca F2.5 RX del turno 85](../../../wiki/docs/testing/evidence/eth06/t0-85-v1/poll.json) conta 279 poll con 15 pacchetti del flusso e 149 con 16 su 1.547 poll con dati. Anche qui vi sono classi superiori, fino a 38. Sul mittente [tcp_tso_autosize](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp_output.c#L2020-L2051) varia il numero obiettivo con pacing, RTT minimo e limiti del socket. [La disponibilità di finestra e congestione](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp_output.c#L2245-L2273) interviene nella scelta di inviare subito. Le fonti conservate non datano queste scelte per gli SKB del GET SMB.

La misura discriminante sarebbe la sequenza relativa di ogni SKB TX, insieme a gso_size, gso_segs e descrittori prodotti per invio, poi le sequenze al ricevitore prima di GRO e gli ACK di ritorno sullo stesso flusso. Il rapporto 18 segmenti per invio usato nelle simulazioni 89 deriva da un rapporto arrotondato con xmit, inclusi gli invii ordinari. Rimane distinto dalla media condizionata ai soli invii TSO.

## Riproduzione

Dalla radice del simulatore, con TSO_JSON che indica l'estratto pubblico, il replay non usa gli archivi privati.

```sh
python3 -B -m unittest sim07c.test_tso
python3 -B - "$TSO_JSON" <<'PY'
import json, sys
from pathlib import Path
from sim07c.tso import report
print(json.dumps(report(json.loads(Path(sys.argv[1]).read_bytes())), indent=2))
PY
```

L'estratto `tso.json` ha SHA-256 `3435bbe50fd2928ae052005184f5e3e7de2a751817a48b82bf442d9b8f992d0a`. La trasformazione `extract(root)` richiede la radice privata `eth-06` e `PYTHONPATH=qk01`. Serializzazione JSON a chiavi ordinate, separatori compatti e LF finale. Le banche provengono da `b/vendor85` e `a/f6-94/joint`, la traccia al ricevitore da `b/f6-p4-peer-diagnostic`. Il campo sources e le impronte di pagina e flusso per banca identificano gli ingressi. I delta pubblici sono ricavati dagli ACK relativi conservati senza dati del flusso o indirizzi. Il campo all_B include gli zeri e il FIN, by_group_B espone le partizioni e per_read riporta i conteggi individuali.
