# SCHED-01 · Coda vuota e attività del disco

Una coda vuota non dimostra l'inattività del disco. Su H3 `bfbc1f3f`, tre osservazioni già raccolte da B indicano SMART esteso in corso sul ruolo 0 e standby sul ruolo 1. In entrambi i casi gli indicatori di occupazione, coda e richieste in volo erano a zero nelle finestre del carico host. Nessuno dei due ruoli va considerato automaticamente disponibile per nuovo lavoro.

## Replay offline

Da `tools/kirkwood-sim`, con l'oggetto Git locale `57502cc2a34a9f1dad0ee3502554d20d5699aa83` di experimental/opt-04, eseguire i comandi seguenti.

```sh
nice -n 19 python3 -B -m opt04.sched
nice -n 19 python3 -B -m unittest opt04.test_sched opt04.test_replay
```

In alternativa passare a `opt04.sched --input` la copia pubblica di `wiki/docs/testing/evidence/opt-04/v1/long.json`, SHA-256 `a47614a20da132a3339d846db86b2b98f9cbe5ea9749c03f16e3f5776592657d`. Il JSON prodotto su stdout ha SHA-256 `ee26fec35da514248ace31652ec4f34795c19d568eae32595a58544eaa0713a6`. I test sull'archivio Git si dichiarano saltati se manca il relativo oggetto. Nessuna sonda, autorizzazione, manovra o modifica al firmware.

Il riduttore originario `tools/opt-04/long_test.py` verifica ricevute, stessa generazione e tentativo, identità dei membri, marcatori di SMART esteso in corso sul ruolo indicato, MD clean/idle e freschezza. Il replay qui vincola l'estratto pubblico tramite digest. Senza il deposito privato quei controlli iniziali non si possono rifare. `refresh=maintenance` da solo non identifica l'esecuzione di un test autonomo. La misura di temperatura memorizzata non attesta la temperatura corrente.

## Regola del modello

Per ogni membro si mantengono tre segnali indipendenti con valori vero, falso o ignoto. Lo stato principale segue l'ordine della tabella per evitare il doppio conteggio. Le attività concomitanti e le incertezze rimangono in `active` e `uncertain`. L'ordine serve alla presentazione, senza stabilire priorità dello scheduler.

| Stato | Significato |
|---|---|
| `raid` | Manutenzione MD attestata per il membro |
| `internal` | Manutenzione interna autonoma attestata dal lavoro in corso |
| `host` | Evidenza di attività di blocco host, eventualmente dovuta a MD |
| `unknown` | Nessuna attività positiva e informazioni mancanti o scadute |
| `standby` | Standby osservato, senza altra attività rilevata |
| `quiet` | Disco in rotazione e quiete osservata entro i segnali disponibili |

Un'indicazione di standby insieme ad attività positiva genera un'incertezza esplicita. Il modello non deduce risvegli. La quiete osservata richiede anche dati disponibili sulle attività interne e RAID. Non esclude attività del firmware invisibili all'host. La validità dei segnali è limitata a questo replay. Come limiti conservativi si usano 75 s per lo stato energetico e 360 s per il campione di carico. Il chiamante sintetico deve già aver validato freschezza, identità e ruolo dei lavori di manutenzione.

Ai tre bordi, le finestre host di 301, 300 e 300 s risalgono a 211,75, 219,15 e 225,88 s prima del relativo bordo. I singoli segnali energetici hanno età fra 11,15 e 26,75 s. Le due differenze dei contatori di blocco confermano zero attività registrata nei campi acquisiti. Le osservazioni non definiscono durate continue, simultaneità esatta o istanti di inizio e fine. Per questo `continuous_overlap_s` rimane nullo.

Solo per intervalli sintetici su un unico orologio `overlap` misura unione, coesistenza di almeno due segnali e coesistenza di tutti e tre. Gli intervalli sono semiaperti e si contano una volta per segnale anche se annidati. La regressione con host [0,10), attività interna [5,15) e RAID [8,12) misura 15 unità di unione, 7 con almeno due attività, di cui 2 con tutte e tre. I tempi interni non si sommano al totale.

## Contabilità Health

| Finestra | Uptime host, s | Health, s | Sonde energia | Tick energia | Tick del resto | CPU Health, s | CPU Health, % |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1 → 2 | 307,40 | 323 | 20 | 378 | 752 | 11,30 | 3,49845 |
| 2 → 3 | 306,73 | 292 | 18 | 339 | 683 | 10,22 | 3,50000 |
| Insieme | 614,13 | 615 | 38 | 717 | 1.435 | 21,52 | 3,49919 |

A 100 Hz la media ponderata è 188,684 ms CPU per sonda sui due membri. Non si può attribuirla individualmente. Il resto include cache, policy e gli altri costi contabilizzati dal campionatore. I tentativi e i tick SMART di Health sono zero, quindi il costo unitario è ignoto. Il test esteso è gestito separatamente. Le 7.956 nascite sono globali. Non si sommano tempi Health a CPU del sistema, percentuali del carico host o costi S7 storici. Non cambia la misura SIM09 a riposo.
