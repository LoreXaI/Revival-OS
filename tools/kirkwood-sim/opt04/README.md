# OPT-04 · Tempo dei rami termici su S7

La priorità locale è separare il costo di avvio della sonda energetica dalla lettura del dispositivo. Su quattro processi compatibili con questa sonda, almeno 169 ms di tempo schedulato residuo precedono l'unica sospensione osservata in stato 2. La traccia non identifica la chiamata che ha causato la sospensione. L'altro intervento di maggior peso è la convalida condivisa delle due policy.

## Riproduzione

Dalla radice del simulatore, con Python 3.12+ e gli oggetti Git locali della candidata indicati in `extract.json`.

```sh
cd tools/kirkwood-sim
nice -n 19 python3 -IB opt04/replay.py --verify
nice -n 19 python3 -B -m unittest opt04.test_replay
```

Senza opzioni il replay produce il JSON su stdout. Estrae in una directory temporanea il codice di riduzione e le evidenze pubbliche da `0e5b5064`, controlla i digest e riproduce prima l'intera riduzione termica OPT-03. Senza gli oggetti della candidata la sola regressione di ricostruzione si dichiara saltata. Il comando esplicito di verifica richiede tutti gli ingressi. Nessun accesso al banco.

## Cosa misura S7

Due acquisizioni DIAG v2, H3, p1 N256, maschera 64 a riposo e finestre distinte GE0 OBS 704. I ruoli della radice termica provengono dalla mappa storica, senza nuova verifica a ciascun bordo. `cadence01` manca del ruolo. Il replay ricostruisce i creatori, il tempo fra due cambi di contesto e le uscite. S7 registra la nascita di task, senza nome del programma, argv, exec, esito o comandi ATA. I ruoli qui sotto sono ipotesi vincolate alla forma e all'ordine dei sottoalberi già riconosciuti da OPT-03.

Il residuo sottrae gli intervalli softirq osservati e, solo per 704, l'unione con i tick. Restano altre interruzioni e il costo delle sonde. I tempi in JSON sono in ns. Per un singolo task la durata dalla creazione all'ultima uscita osservata si scompone in latenza prima dell'esecuzione, tempo corrente, attesa fino al risveglio, e tempo eseguibile fuori CPU. Per le sospensioni senza risveglio univoco l'intero intervallo resta ambiguo. Una coda aperta non viene estrapolata. I tempi di attesa dei genitori possono comprendere interamente il lavoro dei figli.

| Ipotesi a riposo | Nascite | Residuo medio ms | Sensibilità in punti al 50% netto |
|---|---:|---:|---:|
| Due principali compatibili con timeout → smartctl | 2 | 344,504 | 0,528 |
| Policy completa | 46 | 293,737 | 0,450 |
| Di cui doppio `revival-state require` | 30 | 199,780 | 0,306 |
| Due identità SHA-256 | 2 | 11,179 | 0,017 |
| Cache, sole sei nascite candidate su dieci | 6 | 31,942 | 0,160–0,319 |

La sensibilità è la frazione netta ipotizzata del residuo divisa per il periodo, espressa in punti percentuali di un core. Il periodo dei due inizi asincroni è 32,639 s. Per la cache si considerano separatamente 5 e 10 s, senza inferire la frequenza su H3. Il codice attende almeno cinque secondi di uptime intero e verifica anche la salute del RAID. Il 100% rappresenta il lavoro osservato nelle sole nascite interessate, con sostituzione a costo nullo. Non è una previsione. Il lavoro può trasferirsi alla radice o aumentare. Nessuna somma fra policy e sottoalberi, fra watchdog e attesa, o con le mediane indipendenti di fork/exec del microbenchmark.

### Policy e cache

La forma delle 46 nascite coincide con una shell di policy, due script di stato con 14 figli ciascuno, quattro sostituzioni di comando (lettura, selezione sorgente, pipeline con cut, lettura avviso) e undici altri task compatibili con comandi o stadi di pipeline. Le foglie possono includere builtin e applet BusyBox. Il tempo della sola shell principale è 18,16–18,64 ms residui su 299,18–357,74 ms trascorsi. Il ramo intero comprende il suo tempo. In assenza di entrambi i file `load_policy` ritorna subito. Le due invocazioni di sha256sum richiedono WWID distinti e presenti.

Nelle cinque coppie cache a riposo la proposta elimina le quattro sostituzioni per `fan_cached_temp` e `fan_disk_path` e due confronti tramite readlink. Si conserva il costo dei due cat dello stato e dei due readlink del blocco. Vanno riprovati validità, identità, temperatura e protezione dopo lo spostamento del lavoro nella shell chiamante.

### Sonda energetica

I rami da tre task seguono la policy e sono compatibili con `health.c`, funzione `probe`, e il timeout BusyBox che conserva il PID principale all'exec. I principali chiusi mostrano 171,552–172,721 ms residui ciascuno. I due rami completi del primo campione raggiungono 173,865 e 173,444 ms con helper e watchdog. Nel secondo campione entrambi i watchdog attraversano il bordo. L'attesa di circa un secondo del watchdog non è costo CPU. Lo stato 2 dei quattro principali dura da 59,135 a 60,750 µs prima del wake. Il residuo è 169,064–170,233 ms fino a quel cambio e 2,484–2,555 ms dopo. Rimane possibile lavoro attivo in kernel o durante I/O.

Per discriminare offline conviene confrontare lo stesso binario e comando sullo stesso dispositivo sintetico con risposte controllate, separando avvio, caricamento della banca dati se presente, prima richiesta al dispositivo e uscita. Conservare il limite di tempo, gli esiti 90/91 e l'assenza di doppie richieste. `sample` può evitare la sonda per sospensione host o riuso entro 15 s. `account` espone già i delta cumulati di `power_probe_ticks`, `smart_acquisition_ticks` e `cache_and_policy_ticks` a 100 Hz, con figli attesi. In un confronto successivo usare due pubblicazioni ordinarie coerenti e il numero di sonde effettive, senza provocarne altre.

In `event01` la ricezione GE0 COPY era eseguibile per 303,480 ms residui della policy e 11,705 ms delle identità. Il primo tridente è troncato e si sovrappone per soli 21,643 ms residui, il secondo è inosservato. Queste intersezioni rientrano nei 357,285 ms asincroni. Non dimostrano una causa delle pause.

## Trasferibilità

Il replay confronta i corpi pertinenti tra `dc4bdf7b` e `0e5b5064` e il digest atteso dello script generato. La continuità del sorgente non attesta i processi storici. Restano separati i controlli BBL, il nuovo supervisore, l'effetto delle altre attività e il profilo di osservazione. In particolare il riferimento H3 `bfbc1f3f`, dashboard chiusa e standby, indica 692/12.045 tick occupati (5,745122%) con 1.099 nascite. I quattro intervalli di circa 30 s spaziano dal 2,49% all'8,20%. Non si sottraggono le sensibilità da quel campione, che non contiene S7. Una decisione richiede confronto a parità di profilo con costo globale, permanenza in standby e controlli funzionali invariati.
