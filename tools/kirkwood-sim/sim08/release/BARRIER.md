# RAID1 · La posizione del regolatore cambia la latenza delle scritture?

## Previsioni congelate prima del calcolo

SIM-08, Metodo 1.1 di main `6e61704`, base simulatore `ad5be86`. Modello isolato, RAID1 ARM32 sano Linux 6.12.119, check esplicito, primo tratto da 32 MiB interamente nella regione zero di un volume da 64 GiB. La reale candidata rimane invariata. Il limite di 32 MiB/s è ipotetico. Si confrontano la stessa offerta di 64 scritture ordinarie da 4 KiB, una ogni 15.625 µs, e lo stesso check, fino al drenaggio. Tempi dal check, inclusi gli scrittori tardivi. Il riferimento senza ritardo mantiene la stessa dose ma può completare prima.

- Con due membri da 96 MiB/s e regolazione ideale a finestre di 128 KiB, attendo che l'ammissione prima di `sync_request` riduca la media della durata delle barriere individuali e il massimo della latenza delle scritture nella stessa regione rispetto alla regolazione dei due membri dopo `raise_barrier`. Verifico l'effetto con quattro fasi, 0, 1.000, 2.000 e 3.000 µs, e limite di quattro richieste attive. Richiedo entrambe le riduzioni di almeno 25% in tre fasi su quattro e velocità del check entro ±5% rispetto al controllo sui membri. Criterio di interesse del meccanismo, senza significatività statistica.
- Lo stesso bucket per settori lontani deve riprodurre le attese per barriera. In un altro bucket la loro componente diretta deve essere zero anche se resta latenza sulle code fisiche. Con lo stesso calendario e membri identici l'aggiunta di un terzo membro identico non dovrebbe cambiare le attese in assenza di costo CPU incrementale.
- Mi attendo un effetto attenuato o assente se il membro più lento non raggiunge il tetto, oppure se cresce il lotto di credito. A profondità elevata il drenaggio di quanto già ammesso può allungare la coda delle latenze. Valuto anche il caso con singolo membro regolato e il caso con molti scrittori.
- Controlli di correttezza su dose logica, progressione di ogni concorrente, uguaglianza di costo per coppia confrontata, svuotamento di pending, waiting e barriere. Nessuna inferenza di assenza di starvation su flussi infiniti dalla sola terminazione di un insieme finito.

Le prime dieci righe di questo file precedono il primo calcolo. SHA-256 `3fab71ac6e7926849574cb90aa15cacf9f71ffee32c0931a12ea85c5b086d7a1`.

## Quale meccanismo si sta verificando?

**Ritardare le letture del check sui membri può mantenere alzata una barriera mentre il dispositivo è libero.** Nel modello, a parità di calendario e quantità di lavoro, la posizione del limite basta per modificare l'attesa delle scritture. L'effetto osservabile dipende anche dalla fase. Queste simulazioni non attivano blkcg. La configurazione R4 ha `CONFIG_CGROUPS` disabilitato. La prova del guest e la [regolazione a tick](PLAN.md) hanno percorsi e timer distinti.

Punti riletti nei sorgenti 6.12.119 del laboratorio, integrando [l'audit MD](../AUDIT.md).

1. `drivers/md/raid1.h`, `sector_to_idx`, e `include/linux/hash.h`. Il settore logico MD viene diviso per 2¹⁷, quindi una regione copre 64 MiB. Una pagina da 4 KiB contiene 1.024 atomici da 4 byte. Su ARM32 l'indice usa i dieci bit alti del prodotto modulo 2³² della regione con `0x61C88647`. Le regioni 0 e 987, distanti 61,6875 GiB, danno indice 0. La regione 1 dà 391. Il solo numero di settori di distanza può ingannare. Su un piccolo volume guest verificare direttamente quali regioni sono rappresentate.
2. `drivers/md/raid1.c`, `raise_barrier` e `_wait_barrier`. Un nuovo raise attende gli scrittori già in coda nello stesso bucket. Dopo l'incremento verifica le richieste ordinarie pendenti e il limite stretto `barrier < RESYNC_DEPTH`, con profondità 32. La 32ª prenotazione può quindi attendere con 31 attive. Se esiste già una prenotazione, una scrittura sopraggiunta può doverne attendere il completamento. Le scritture bloccate escono temporaneamente da pending, rimanendo in waiting. Una lettura ordinaria segue `wait_read_barrier`, che in assenza di congelamento evita questo controllo della barriera. Il confronto riguarda scritture bloccanti.
3. `raid1_sync_request` alza la barriera prima di allocare il buffer e chiamare `submit_bio_noacct` per ogni membro leggibile. In `block/blk-core.c` la chiamata a `blk_throtl_bio` precede l'invio effettivo. Un ritardo applicato alle richieste dei membri a questo punto ricade dentro l'intervallo protetto del check. Nel caso sano modellato, dopo le letture e il confronto, `put_sync_write_buf` passa per `put_buf` e `lower_barrier` prima di invocare `md_done_sync`. Errori e blocchi da correggere richiedono altre transizioni.
4. Per confrontare S5 con il modello occorrono settore logico, bucket, ora dell'incremento e del decremento e tempi d'ingresso, successo e uscita di ogni scrittura. Il ritorno da `raise_barrier` può essere successivo all'incremento. Una sonda che parte dal ritorno misura un intervallo più breve. Un identificatore dell'operazione distingue barriere sovrapposte. L'uscita dal controllo di barriera distingue l'attesa diretta dalla latenza residua verso i membri.

## Che cosa tiene fisso il calcolo?

[barrier.py](barrier.py) riusa le unità e l'aritmetica di [governor.py](../governor.py). Calendario ideale ogni `windows × 128 KiB / limit`, primo lotto a zero, date arrotondate per eccesso al µs. Ogni lotto offre due richieste da 64 KiB per finestra. Scadono i posti inutilizzati all'epoca successiva. Una prenotazione già effettuata può rimanere in attesa di scritture o profondità. I ritardi non applicano alcun limite alle scritture. Il controllo ipotetico posticipato isola la posizione del regolatore. Non riproduce le regole di attribuzione di un bio al cgroup, quote di altri utenti, slices, timer o l'accodamento effettivo di blk-throttle.

| Variante | Dove si applica il calendario |
|---|---|
| free | Nessun calendario. Riferimento di capacità, a dose costante |
| pre | Prima di tentare la prossima barriera RAID1 |
| post | Su tutti i membri dopo il successo di raise_barrier |
| last | Solo sull'ultimo membro dopo il successo di raise_barrier |

Le richieste di scrittura ricadono negli ultimi 16 MiB di una sola regione. Nella regione zero sono disgiunte dai 32 MiB del check. Si usa il settore iniziale a +48 MiB come rappresentante dell'intervallo. Tutti i settori di tale intervallo producono lo stesso indice. I membri lavorano in parallelo con singole code FIFO. L'ultimo completamento e 20 µs ipotetici su un comparatore seriale determinano il rilascio del blocco. In caso di simultaneità si ritirano i completamenti e si accodano le letture già autorizzate giunte al loro istante di rilascio. Si ammettono poi le scritture se possibile, quindi i nuovi tentativi MD. La fase zero include una scrittura già ammessa all'avvio. Nell'esempio base il costo del servizio per membro è sempre 512 × 652 + 64 × 41 = 336.448 µs, a cui si sovrappongono 10.240 µs di confronto totali. Le durate del servizio possono variare senza cambiare questi costi.

Il parametro `depth=4` pone un tetto sperimentale di quattro richieste già ammesse. La patch Revival 0009 usa quattro come **soglia per valutare la contesa**. Il modello isola le barriere escludendo il rilevatore, i drenaggi di contesa e il regolatore della velocità medio di MD. Il primo checkpoint dell'array ipotetico sarebbe oltre la dose. Con `depth=32` interviene il limite interno del bucket. FIFO, tempi e latenze non sono misure SATA. Sono esclusi congelamento, contesa del lock, annullamento, errori, riordino hardware, cache di scrittura e interferenza CPU sul risveglio degli scrittori. L'esperimento modifica la cronologia delle richieste di check, lasciando identici i tempi di offerta esterna delle scritture.

## Che cosa cambia nelle quattro fasi?

Per ciascuna delle otto condizioni regolate il check termina a 997.418 µs con 32,083 MiB/s. Il limite viene superato marginalmente grazie all'anticipo del primo lotto. Il riferimento libero varia da 95,469 a 95,475 MiB/s. In quel caso solo 21–22 scritture attendono direttamente poiché il check finisce prima di gran parte delle offerte. Riduzioni congiunte secondo il criterio predefinito **4/4**.

| Fase µs | Durata media della singola barriera pre / post µs | Scritture in attesa pre / post | Latenza massima pre / post µs | Latenza massima libera µs |
|---:|---:|---:|---:|---:|
| 0 | 1.003 / 6.637 | 0 / 63 | 41 / 5.272 | 2.605 |
| 1.000 | 998 / 5.969 | 64 / 64 | 365 / 7.526 | 2.613 |
| 2.000 | 998 / 6.621 | 0 / 64 | 41 / 7.178 | 2.645 |
| 3.000 | 998 / 6.621 | 0 / 64 | 41 / 6.178 | 2.633 |

A fase 1.000, la somma degli intervalli con almeno una barriera alzata è 338.944 contro 997.418 µs. Le barriere individuali si sovrappongono. La coda può scaricarsi e ricrescere nello stesso µs, lasciando passare le scritture fra due gruppi. Un'occupazione unitaria del bucket su tutta la durata del check è quindi compatibile con il progresso degli scrittori. Nel caso post 5.048 µs medi per richiesta ricadono fra l'ammissione e il rilascio al membro più tardivo.

### Controprove e limiti della generalizzazione

- Con periodo di 15.501 µs, fuori allineamento con le finestre, le quattro massime pre salgono a 1.303–1.357 µs e quelle post a 7.828–7.852. La sincronia spiega una parte del contrasto iniziale.
- A fase 1.000 la regione 987 replica l'intera cronologia della regione zero. Nella regione 1 la componente di attesa alla barriera è sempre nulla. La latenza massima pre e post resta 345 µs per le code dei membri e raggiunge 2.301 µs regolando il solo ultimo membro. Sullo stesso bucket basta invece un solo membro ritardato per riprodurre le 7.526 µs. Aggiungere un terzo membro identico mantiene i tempi ipotizzando costo di confronto invariato.
- Con un membro a 24 MiB/s, massima 10.570 µs sia pre sia post. A profondità uno, 385 µs in entrambi i casi. Con lotti da quattro finestre, la media delle barriere scende ma in tre fasi su quattro il massimo delle scritture rimane uguale. La durata delle barriere da sola non predice la latenza.
- La previsione di attenuazione con lotti crescenti è **smentita come regola generale**. Con venti finestre per lotto, 78,125 ms di calendario, la massima post sale a 46.544–49.544 µs contro 2.081–2.625 pre. L'esposizione rara alla pausa fra due lotti è determinante. A profondità di barriera 32 e lotto singolo il post raggiunge 62.213 µs. Questa geometria è una sensibilità ideale separata dalla prova a tick nel guest.
- Con 1.024 scritture ogni 40 µs, il singolo membro impiega 41 µs a scrittura. Il carico transitorio supera la capacità anche in assenza di check. La latenza massima diventa 8.108 contro 11.237 µs, il più lungo intervallo fra ammissioni MD 8.093 contro 15.521 µs. Il controllo di equità verifica che nessun nuovo incremento scavalchi una scrittura nello stesso bucket durante la sua attesa. Le richieste prenotate prima restano ammesse. Il completamento del lotto finito non offre una garanzia per flussi illimitati, ritardi senza scadenza, errori o mancanza di CPU.

## Riproduzione

Dalla directory `tools/kirkwood-sim` con Python 3.12.

```sh
head -n 10 sim08/release/BARRIER.md | sha256sum
python3 -B -m unittest sim08.release.test_barrier
python3 -B -c 'import json; from sim08.release.barrier import report; print(json.dumps(report(),sort_keys=True))'
```

Le 27 righe di `report()` comprendono 108 esecuzioni deterministiche, incluse condizioni condivise. `defaults` e `scenarios` descrivono gli ingressi. I tempi sono espressi in µs e i tassi in MiB/s. `simulate(mode="post", phase=1000)` restituisce `records` con incremento, successo dell'ammissione, ultimo rilascio al livello dei membri e abbassamento della barriera. `writes` contiene arrivo, superamento della barriera e completamento. Il p95 è il rango superiore su tutte le scritture offerte. Il campo `finish_us` comprende il drenaggio di entrambi i lavori.
