# GROW-PHY-01 · Lettura sequenziale sulla 1.91 RC2

**E256-M16 promossa e installata.** Il client NFS ordinario passa da 58,39 a 77,65 MiB/s (+33,0%). G512 rimane disponibile per il ritorno.

[Indice](index.md) · [G512](grow512-191.md) · [Osservazione](../flows/grow512.md)

La decisione riguarda E256-M16 rispetto a G512 sul NAS Kirkwood H3. Stabile 1.90 esclusa. Base della candidata `48dbb568`, metodo su main `0be6f890`. Nel simulatore `3263b295` contiene E256.patch, SHA-256 `8613ab9758b9ad1a82442fd40146c19b71ecc2bf10493716c92e4bbd4ccf6d1c`. La scelta di M16 sostituisce la preferenza sperimentale per M2.

| Proprietà | G512 | E256-M16 |
|---|---|---|
| Finestra ampia | 512 KiB | 512 KiB |
| Coda asincrona al rinnovo | 128 KiB | 256 KiB |
| Consumo fra rinnovi | 384 KiB | 256 KiB |
| Credito iniziale | 16 MiB | 16 MiB |
| zImage | `2443398e` | `f03074de` |
| Indice kernel e RootFS1 | `7d079896` | `ef6e09db` |

Il primo supplemento parte 32 pagine oltre il marcatore e i successivi 64 pagine oltre. La coda asincrona delle finestre larghe E256 è di 64 pagine. Ai rinnovi larghi la finalista anticipa il punto di richiesta per sovrapporre un tratto maggiore del trasferimento al consumo. Il vantaggio atteso riguarda i lettori con poche letture pendenti. In caso di interruzione può rimanere più lavoro inutilizzato. Nessun recupero R. Le difese di pressione, topologia, scrittura, advice, errori, troncamento e fine file rimangono invariate.

La ricompilazione indipendente coincide con l'oggetto e la zImage di laboratorio. Configurazione, simboli, 50 moduli, DTB SATA, RootFS1 e p1 RC2 restano comuni. L'indice inverso riproduce G512. Firma Ed25519 della coppia verificata fuori dal NAS. Il passaggio mediante QNAP comporta una riscrittura intermedia di RootFS1 anche quando i byte finali sono identici.

## Interpretazione

P2 è il lettore ordinario NFSv3 TCP, rsize 256 KiB, BDI 128 KiB, chiamate buffered 128 KiB, due worker NFSD, RAID1 MD128. Il confronto principale usa il file da 5 GiB a offset 1 GiB e dosi di 264 MiB. La profondità apparente è il tempo cumulativo di risposta delle READ diviso per la durata osservata. Il tempo del secondo file è misurato dal suo avvio. Il saldo fra settori e byte utili dipende anche dalla residenza e dalle altre attività.

Criterio fissato prima del confronto. In entrambi gli ordini P2 deve migliorare oltre l'escursione A/A e la risoluzione sulla banda dopo 32 MiB o sul p99 degli intervalli dal secondo MiB. Confrontare anche il divario con P4 e P5 e controllare i costi per i lettori efficienti, il concorrente e il NAS. Il modello prevede +7,9% e +8,4% a 128 KiB con una e due richieste pendenti e sostanziale parità a 256 KiB con due richieste pendenti. Le pause restano nel totale.

La prima serie G512 coincide con un'archiviazione sul PC. È conservata separatamente per evitare di attribuire al kernel un eventuale effetto del carico client.

## Risultati fisici

Le medie sono aritmetiche per apertura, con identico peso per prova. Il p99 è la media dei p99 per apertura, dal secondo MiB, con rango superiore. Le percentuali confrontano le medie, G512 a sinistra ed E256-M16 a destra. Le aperture singole descrivono una misura senza stima della ripetibilità. P1, P6, P9 e P10 hanno come riferimento la prima serie G512, con carico concorrente sul PC. P1 misura direttamente il NAS. Gli altri riferimenti provengono dalla serie a PC libero. Ogni apertura e le sue pause sono conservate negli allegati.

| Profilo | n G/E | MiB/s totali | MiB/s dopo 32 MiB | p99 ms |
|---|---|---|---|---|
| P1 | 2/2 | 97,84 → 91,36 (-6,6%) | 98,30 → 98,46 (+0,2%) | 22,48 → 19,70 (-12,4%) |
| P2 | 2/2 | 58,39 → 77,65 (+33,0%) | 56,38 → 78,70 (+39,6%) | 45,94 → 25,45 (-44,6%) |
| P3 | 1/3 | 51,82 → 49,64 (-4,2%) | 51,98 → 51,88 (-0,2%) | 26,21 → 61,00 (+132,7%) |
| P4 | 2/2 | 77,19 → 90,13 (+16,8%) | 77,27 → 93,96 (+21,6%) | 26,24 → 23,51 (-10,4%) |
| P5 | 2/2 | 95,26 → 91,76 (-3,7%) | 95,93 → 100,04 (+4,3%) | 20,38 → 17,05 (-16,3%) |
| P6 | 1/1 | 80,28 → 82,53 (+2,8%) | 99,67 → 94,17 (-5,5%) | 61,03 → 26,60 (-56,4%) |
| P7 | 1/1 | 74,09 → 77,66 (+4,8%) | 73,77 → 77,60 (+5,2%) | 21,11 → 24,06 (+14,0%) |
| P8 | 1/1 | 73,15 → 79,33 (+8,4%) | 72,73 → 79,28 (+9,0%) | 22,30 → 23,25 (+4,3%) |
| P9 | 1/1 | 67,02 → 68,46 (+2,2%) | 75,88 → 77,79 (+2,5%) | 24,29 → 26,48 (+9,0%) |
| P10 | 1/2 | 76,88 → 72,02 (-6,3%) | 74,79 → 69,72 (-6,8%) | 24,39 → 34,58 (+41,8%) |

| Profilo | n G/E | Letture fisiche | CPU NAS ms/MiB | Primo MiB ms |
|---|---|---|---|---|
| P1 | 2/2 | 628,00 → 627,00 (-0,2%) | 7,63 → 8,07 (+5,7%) | 19,09 → 221,19 (+1058,7%) |
| P2 | 2/2 | 1075,00 → 747,00 (-30,5%) | 15,97 → 10,95 (-31,4%) | 27,12 → 16,26 (-40,1%) |
| P3 | 1/3 | 627,00 → 627,00 (+0,0%) | 10,53 → 11,67 (+10,8%) | 32,16 → 27,31 (-15,1%) |
| P4 | 2/2 | 803,00 → 747,00 (-7,0%) | 9,28 → 10,45 (+12,7%) | 33,72 → 51,85 (+53,8%) |
| P5 | 2/2 | 725,50 → 726,50 (+0,1%) | 9,17 → 9,43 (+2,9%) | 26,50 → 231,56 (+773,8%) |
| P6 | 1/1 | 628,00 → 627,00 (-0,2%) | 11,74 → 11,82 (+0,6%) | 60,07 → 14,08 (-76,6%) |
| P7 | 1/1 | 630,00 → 727,00 (+15,4%) | 10,08 → 11,13 (+10,5%) | 36,20 → 18,21 (-49,7%) |
| P8 | 1/1 | 727,00 → 727,00 (+0,0%) | 10,49 → 11,02 (+5,0%) | 35,72 → 16,76 (-53,1%) |
| P9 | 1/1 | 988,00 → 919,00 (-7,0%) | 10,91 → 11,02 (+1,0%) | 15,70 → 15,82 (+0,8%) |
| P10 | 1/2 | 1048,00 → 1467,00 (+40,0%) | 15,53 → 20,45 (+31,7%) | 13,01 → 13,37 (+2,8%) |

La CPU globale copre il tratto fra i due campioni del NAS, inclusi i servizi concorrenti. P7 e P8 includono entrambi i file. Il tempo CPU locale del solo lettore è separato. Per P10 il tratto include la preparazione della cache. Il saldo fra settori e byte consegnati è un indicatore indiretto dell'anticipo, influenzato dalla cache e dai metadati.

## Cosa cambia per il client

- **P2 ordinario.** Le due aperture G512 danno 60,11 e 56,67 MiB/s. E256 raggiunge 77,92 e 77,38. Dopo 32 MiB, il valore più basso di E256 (78,52) supera quello più alto di G512 (58,54) di 19,98 MiB/s contro un'escursione A/A di 4,32. Il beneficio supera il criterio in entrambi gli ordini. La media del p99 migliora, con dispersione A/A di 19,73 ms. La decisione poggia sulla banda. Le 2.112 RPC da 128 KiB restano invariate. Il vantaggio osservato supera la previsione del modello. Due repliche su un dispositivo consentono di stabilire il segno del confronto in questa prova, senza stimare un guadagno universale.
- **P4 e P5 efficienti.** P4 chiede 256 KiB e conta 1.056 READ. G512 ha una pausa di 418 ms al MiB 140 nel secondo ordine. P5 chiede 128 KiB con SEQUENTIAL, con RPC prossime a 256 KiB. E256 perde sul totale di P5 con una pausa iniziale di 446 ms, ma migliora a regime. La distanza fra le medie a regime dei profili P2, P4 e P5 passa da 39,55 a 21,34 MiB/s. Anche escludendo dal giudizio la media molto dispersa di P4, il divario P2–P5 diminuisce.
- **P1 locale.** Il primo trasferimento E256 include una pausa iniziale di 434 ms. Il costo resta nel totale. La banda a regime si mantiene sopra 97 MiB/s nelle due aperture. Le operazioni fisiche passano da 628 a 627 per 264 MiB.
- **P6 HTTP.** Trasferimento parziale HTTP 206 da disco, contenuto verificato. Il primo tentativo E256 si è fermato prima dell'avvio del servizio per un controllo storage. Escluso dai tempi, conservato nel deposito. In P6 si osservano 49 refault di file e quattro major fault.
- **P7 e P8 concorrenti.** Il lettore indipendente da 1 MiB avviato a 480 ms passa da 17,50 a 17,93 ms. A 500 ms passa da 18,29 a 15,98 ms. Nessun peggioramento concorde, ma il p99 del primario sale in entrambe le configurazioni e va considerato insieme alla banda. La residenza del secondo file sul NAS è ignota. Una singola sovrapposizione per sfasamento non caratterizza un flusso concorrente continuo.

## Cosa rappresenta il profilo a bassa profondità?

P3 approssima un lettore che aspetta i dati di ogni richiesta con poca possibilità di sovrapposizione. Per esempio, un'applicazione che ha chiesto al client Linux di limitare l'anticipo per accessi sparsi e poi legge un tratto contiguo. Il test continua a leggere in ordine crescente, con una sola chiamata bloccante `preadv` da 128 KiB per volta. Sul descrittore appena aperto il client riceve `POSIX_FADV_RANDOM`. Il percorso P2 usa le stesse chiamate senza questo suggerimento. Il client può quindi sovrapporre parte delle richieste. A parità di BDI e rsize, in P3 si osservano 2.112 RPC e profondità media apparente circa 0,95, contro circa 1,8–1,9 in P2. La profondità è stimata dal tempo cumulativo di risposta delle READ diviso per la durata del lettore. Non è un limite rigido imposto al protocollo.

Il p99 misura la consegna di un MiB completo, otto chiamate consecutive. Manca una distribuzione dei tempi delle singole RPC. Un picco di 250 ms indica che l'applicazione ha atteso quel tempo per il MiB successivo. Può essere visibile a un consumatore sincrono senza riserva. Un player con dati già disponibili può assorbirlo. Non è stata misurata la riserva reale di un player. Il credito di 16 MiB mantiene la logica iniziale di G512. Una pausa al MiB 3 precede la maturazione, quelle al MiB 127 e 128 la seguono. La posizione da sola non identifica la causa.

P9 interrompe dopo 16 MiB, chiude, attende 500 ms e riapre. Legge il segmento da 32 a 48 MiB, recupera quello da 16 a 32 e conclude dal MiB 48. Il massimo incorpora la pausa deliberata. La prova verifica i salti, senza attribuire tutto il saldo delle letture a spreco da readahead.

P10 prepara 16 MiB in cache, 4.128 pagine residenti dopo il precarico. Le letture fisiche complessive passano da 1.048 a 1.860 e poi 1.074. Dal termine del precarico al drenaggio se ne contano 919, 1.731 e 945. Il p99 passa da 24,39 a 44,25 e poi 24,92 ms. La frammentazione è osservata una volta, senza nuova pressione di memoria nei tre intervalli. La variabilità resta un limite.

## Peso operativo della coda

P3 è la debolezza più chiara. Mediana 18,74 → 17,33 ms, p95 21,25 → 24,18 ms, p99 medio 26,21 → 61,00 ms. Il valore medio nasconde tre p99 di 41,83, 99,92 e 41,26 ms. Nelle due aperture senza scritture il costo aggiuntivo al p99 si ripete, circa 15–16 ms. Otto intervalli su 789 raggiungono 50 ms, quattro raggiungono 100 ms e uno raggiunge 350 ms. Cinque scritture per membro nella seconda apertura coincidono con la finestra peggiore, senza provarne la causa. Il massimo della terza apertura sul file rigenerato è 58,13 ms. L'unico riferimento G512 a PC libero ha 0 su 263 oltre 50 ms. Il precedente G512 con copie sul PC aveva raggiunto 426 ms e p99 38,33 ms. Manca una seconda osservazione omogenea per stimare A/A di P3.

Per 264 MiB il lettore poco profondo impiega in media 5,32 s invece di 5,09 s, circa 0,23 s in più. La banda integrale perde il 4,2%, quella dopo 32 MiB lo 0,2%. Il profilo ordinario risparmia invece 1,13 s, da 4,52 a 3,40 s, con zero intervalli da 50 ms su 526 contro sette. I due profili sono distinti e la frequenza relativa di utilizzo domestico non è stata misurata.

P2 richiede in media il 30,5% di letture fisiche in meno e il 31,4% di tempo CPU globale in meno per MiB. Il lettore locale consuma in media 4,38 → 4,51 ms CPU/MiB. Ci sono costi ulteriori fuori P2, specialmente P10 (+31,7% CPU globale con precarico incluso), P4 (+12,7%) e P7 (+10,5%). In P4 il costo per apertura varia da 9,20 a 11,70 ms/MiB con E256 e da 8,94 a 9,62 con G512. P7 e P8 registrano un avanzamento del flusso principale durante la lettura del secondo file. Sale il massimo intervallo a cavallo della sovrapposizione, 16,23 → 18,68 e 18,22 → 18,40 ms. Il secondo lettore resta sotto 18 ms nelle due prove E256. I casi a cache parziale e il primario concorrente meritano attenzione nell'uso quotidiano. Nessun incremento di allocstall normal o movable, scansioni dirette o di kswapd nei campioni disponibili.

## Come leggere P1 e P10

Il divario integrale fra le medie P2, P4 e P5 scende da 36,87 a 14,11 MiB/s (−61,7%). Dopo 32 MiB si riduce del 46,0%. La dispersione fra aperture è più alta in P4 rispetto a P5. L'ampiezza fra profili dipende anche dalle pause iniziali.

### P1 · Disco locale senza dati residenti

Il lettore locale parte da zero pagine residenti in tutti i casi e ne rileva 67.680 dopo la lettura, 96 oltre le 67.584 della dose. La copertura osservata è identica. G512 distribuisce le richieste su due membri (611 e 17), E256 legge da un solo membro (627). Le statistiche aggregate non dicono quando il selettore ha cambiato disco. La differenza A/A di banda dopo 32 MiB è 0,13 MiB/s su G512 e 2,51 su E256. I costi CPU del solo lettore E256 ricadono nell'intervallo G512. L'aggregazione rimane sostanzialmente identica. Il primo MiB lento pesa sull'esperienza iniziale e resta nel risultato ufficiale.

| Apertura | MiB/s totale | Dopo 1 MiB | Dopo 32 MiB | Settori | Letture | CPU lettore ms/MiB | CPU globale ms/MiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| G512 A | 97,84 | 98,53 | 98,37 | 541.440 | 628 | 4,03 | 6,63 |
| G512 B | 97,83 | 97,79 | 98,24 | 541.440 | 628 | 4,74 | 8,64 |
| E256 B | 85,69 | 99,37 | 99,71 | 541.440 | 627 | 4,38 | 7,88 |
| E256 A | 97,03 | 96,95 | 97,21 | 541.440 | 627 | 4,64 | 8,26 |

### P10 · Lettura dopo precarico

La cache client è vuota. Il precarico lato NAS da zero a 4.128 pagine richiede sempre 129 letture e 33.024 settori. La tabella separa il costo globale dal termine del precarico al drenaggio finale. La CPU include eventuali altri processi in quell'intervallo. Nell'ultima prova il precarico coincide con 18 scritture complessive dei due membri. Nessuna scrittura nei tre tratti successivi.

| Apertura | MiB/s totale | Dopo 32 MiB | Settori successivi | Letture successive | CPU ms/MiB successiva | CPU ms/MiB con precarico |
|---|---:|---:|---:|---:|---:|---:|
| G512 | 76,88 | 74,79 | 508.672 | 919 | 9,89 | 15,53 |
| E256 prima | 63,53 | 60,71 | 508.160 | 1.731 | 15,53 | 21,25 |
| E256 replica | 80,51 | 78,72 | 509.184 | 945 | 11,10 | 19,66 |

La banda integrale E256 varia di 16,98 MiB/s fra le aperture. I settori rimangono entro ±0,11% dal riferimento, pur con molte più operazioni nella prima prova. La CPU successiva cresce del 57,1% e del 12,3%. È un costo osservato in entrambe le aperture, con un solo riferimento G512 e senza una stima A/A omogenea. L'aggregazione locale è preservata e P2 migliora. Non si può estendere la conclusione a ogni geometria di cache parziale.

Il confronto fra le medie P2 riguarda la stessa dose verificata, senza modifica della configurazione del PC. La media delle durate passa da 4,525 a 3,400 secondi. Il p99 migliora di 20,49 ms su P2. Per le aperture P3 senza scritture l'incremento è 15,62 ms e 15,05 ms. I due valori sono abbastanza vicini per trattare la coda come un costo credibile, anche senza una stima di significatività. La frequenza e la gravità delle pause maggiori variano fra aperture. Non risulta una perdita analoga sul secondo lettore, verificato con P2 come flusso principale, né una misura di underrun multimediale.

### Fasi e capacità del processore

In P1 le medie delle durate integrali sono 2.698,36 e 2.900,92 ms. Il delta di 202,56 ms comprende 202,10 ms di differenza sul primo MiB medio. Restano 0,46 ms sul resto dei 264 MiB. Questa scomposizione localizza il divario, senza identificare il meccanismo che ha rallentato l'avvio.

Per P10 la banda applicativa termina alla consegna e la misura CPU comprende anche il drenaggio. Il loro prodotto non è l'occupazione misurata. Sulla CPU del Feroceon fisico, fra fine precarico e fine drenaggio, i tick sono i seguenti.

| Finestra | Occupati | Idle | Iowait | Occupazione |
|---|---:|---:|---:|---:|
| G512 | 261 | 95 | 69 | 61,4% |
| E256 prima | 410 | 63 | 22 | 82,8% |
| E256 replica | 293 | 114 | 5 | 71,1% |

Sono frazioni globali di queste finestre. Nessuna riserva di CPU è garantita durante il singolo intervallo lento. L'efficienza computazionale dipende dal tempo CPU per MiB, la capacità per altri servizi va osservata durante un carico simultaneo.
## P10 · Le pause coincidono con i marcatori già residenti?

**Il precarico fisico e il caso del guest hanno geometrie diverse.** Nel guest le fasce calde interrompono una sequenza già matura. In P10 la lettura locale prepara proprio il tratto in cui il lettore NFS dovrebbe maturare il credito. Una seconda apertura con pagine condivise è il punto comune. Non abbiamo una traccia fisica del credito.

### Tre controlli ARM926

Gli indici sono relativi alla dose, con pagine da 4 KiB e intervalli chiusi a sinistra e aperti a destra.

- **GROW-FINAL-01**. Su 5.120 pagine, il caso `cache 32` ha 384 pagine residenti in dodici fasce `[4352+64k,4384+64k)` con k da 0 a 11. In KiB le fasce iniziano a 17.408 + 256k e durano 128 KiB. La prima concessione ordinata a pagina 4.128 emette da 4.160. G512 rinnova a 4.256 e trova libero il sito del marcatore a 4.384. Le otto concessioni sono a 4.128, 4.256, 4.384, 4.512, 4.640, 4.768, 4.896 e 5.024. E256-M16 rinnova a 4.224 e punta a 4.352, pagina già residente. Il rientro sincrono a 4.448 conserva la traccia dell'indice atteso 4.352. Due concessioni. Entrambe le varianti registrano 146 letture dei membri, con 38.400 settori G512 e 38.144 E256. Sono operazioni del guest.
- **PIPELINE-01**. G512 osservata fra le pagine 3.968 e 4.864 mostra sei concessioni per le fasce precedenti e due per le tre fasce `[4352+256k,4480+256k)` di 512 KiB. Nella seconda forma è già residente 4.384. Stesse 384 pagine residenti e stesso istogramma ext4 in questa finestra. I conteggi su una finestra ridotta vanno tenuti distinti dalle otto concessioni sull'intera dose.
- **ALIGN-01B**. Una seconda apertura prima della richiesta 79 legge senza anticipo le 32 pagine da 2.560. Segue ripartenza sincrona a 2.592, perdita di 2.528 pagine di credito e zero concessioni. Con lettura lontana a 7.168 rimangono otto concessioni G512. Questo controllo isola una collisione prima della maturazione.

### Posizione dei ritardi fisici

Il lettore locale parte da 1 GiB (pagina assoluta 262.144) e richiede il prefisso continuo `[0,4096)` con letture da 128 KiB. Il passaggio da 0 a 4.128 pagine residenti è un conteggio `mincore` sull'intero file. Il lettore conserva il totale, senza bitmap. Se le 32 pagine aggiuntive sono contigue, la residenza termina a 16 MiB + 128 KiB esclusi, 224 pagine prima del sito 4.352. Il descrittore NFS è distinto. L'ingresso ordinato a pagina 4.128 del guest freddo non è garantito in presenza del prefisso caldo.

| P10 | MiB 17, confine presunto | MiB 18, siti 4.352 e 4.448 | Intervalli ≥40 ms, MiB (ms) | Massimo dopo il primo |
|---|---:|---:|---|---|
| G512 | 10,41 ms | 10,37 ms | Nessuno | 257 (28,92 ms) |
| E256 prima | 10,93 ms | 10,69 ms | 100 (128,74), 102 (44,25), 209 (65,05) | 100 (128,74 ms) |
| E256 replica | 10,98 ms | 10,78 ms | Nessuno | 243 (27,78 ms) |

Il MiB numerato n copre gli offset relativi `[n−1,n)` in MiB. Gli intervalli lenti della prima E256 iniziano quindi a 99, 101 e 208 MiB dal principio della dose. La soglia descrittiva di 40 ms include il p99 più alto. Non si osserva una pausa locale al bordo iniziale. La diversa aggregazione successiva può avere cause anteriori, inclusi mancata maturazione e perdita del segnale. La replica con lo stesso precarico e con molte meno operazioni non isola una penalità inevitabile del rinnovo.

### Cosa discrimina uno spostamento di 128 KiB?

Con lo stesso inizio NFS, spostare soltanto la lettura locale a 1.073.872.896 byte produce la richiesta `[32,4128)`. Con la medesima coda contigua presunta la residenza sarebbe `[32,4160)`, includendo 4.128 e lasciando libera 4.352. Cambiano anche le prime 32 pagine. Questa prova valuta la sensibilità alla posizione del prefisso. Per replicare invece la collisione a 4.352 occorrerebbero le dodici fasce del guest e la loro traslazione di 32 pagine. Un intervallo misurato ogni MiB non localizza da solo uno spostamento di un ottavo di MiB. I siti a 16,125 e 16,250 MiB appartengono entrambi al MiB 17.

Fonti versionate su `experimental/kirkwood-sim`, commit `c49149dca44d045139b0e56aae1422a9b59db891`. Controlli SHA-256 verificati nei tre allegati sotto `wiki/docs/testing/evidence/`. Vedere `grow-final-01/v1/{guest,matrix}.json` (manifesto `4d147834`), `align-01b/v1/{analysis,capture}.json` (`870b7930`), `pipeline-01/v1/guest-cache.json` (`c290ac40`) e `tools/kirkwood-sim/growfinal/{md,threshold_replay}.py`. Le coordinate fisiche sono ricalcolabili con le differenze successive di `delivery_ns` nei record P10.

### Controprova fisica sullo stesso avvio E256

Serie supplementare, esclusa dalle medie originarie. Nuovo file da 5 GiB, dose a 1 GiB su NFS con buffer da 128 KiB, 2.112 RPC per i singoli. Solo il precarico locale si sposta. La residenza passa da zero a 4.128 pagine in ciascuna prova. Il tratto dopo il precarico comprende il drenaggio. Nessuna scrittura dei membri in questi intervalli.

| Precarico | MiB/s | Dopo 32 MiB | MiB 17 / 18 ms | p99 ms | Massimo ms (MiB) | Letture | Settori | CPU ms/MiB |
|---|---:|---:|---|---:|---|---:|---:|---:|
| Originale | 71,60 | 69,30 | 10,23 / 10,55 | 19,98 | 409,34 (249) | 595 | 509.184 | 10,30 |
| Spostato di 128 KiB | 72,85 | 70,88 | 10,23 / 10,24 | 22,12 | 407,92 (249) | 961 | 508.160 | 10,83 |
| Originale con secondo lettore | 86,85 | 85,80 | 10,67 / 10,93 | 20,37 | 24,79 (249) | 1.388 | 508.160 | 10,87 |

Lo spostamento coincide con il 61,5% di operazioni in più, a settori pressoché invariati. In entrambe le letture singole rd0 registra 507.904 settori, esattamente 248 MiB incluso il precarico, e rd1 legge il resto. L'intervallo lento cade in entrambi i casi a offset relativo 248–249 MiB. Nessuna delle due pause segue lo spostamento a risoluzione di MiB. L'ordine delle operazioni dei membri resta sconosciuto. La dispersione a precarico identico e la diversa distribuzione del lavoro fra i membri impediscono di attribuire il delta di operazioni alla sola posizione della fascia.

Nel terzo caso solo rd0 registra letture. CPU calcolata sui 265 MiB totali. La consegna del secondo file da 1 MiB, prevista a 480 ms, dura 21,23 ms. Durante la sua esecuzione il primario supera due limiti di MiB, con massimo intervallo a cavallo di 15,95 ms. È progresso simultaneo dimostrato. Manca una prova G512 con identica cache e concorrenza per stimare il delta. Anche qui manca la residenza della mini sul NAS. Il tempo CPU su questo intervallo è 288 tick su 389. Molte operazioni non implicano necessariamente un trasferimento più lento. Il costo intrinseco del rinnovo e il costo delle collisioni dei marcatori non sono separabili da questi contatori.

### Il MiB 249 coincide con il primo accesso a rd1?

La prima lettura del secondo membro ricade fra il termine del precarico e il campione dopo il drenaggio in entrambe le prove singole. I contatori di rd1 restano identici durante i due precarichi da 1,99 s. Fra il drenaggio della prima e la fine del secondo precarico passano 4,70 s senza nuove letture o scritture di rd1 e senza operazioni in corso ai bordi. Quella durata è un limite inferiore osservato. Nel tratto successivo rd1 registra 34 e 108 letture, 905 e 923 ms cumulativi di lettura e in entrambi i casi 490 ms di attività. I tempi delle richieste sovrapposte possono sommarsi. Il client osserva la pausa fra 3,083 e 3,492 s e fra 2,990 e 3,398 s dal proprio avvio. Il MiB 249 inizia a 1.272 MiB dall'inizio del file. La ripartizione è compatibile con una prima richiesta a rd1 in prossimità di questo passaggio, anche anticipata dalla lettura speculativa. I campioni non datano la singola operazione. Nessuna osservazione diretta del parcheggio delle testine. Conservare la sensibilità alla disposizione delle pagine come opportunità futura senza cambiare timer o politiche dei dischi.

## Continuità e distribuzione delle pause

Le colonne affiancano G512 ed E256-M16. Primo MiB, mediana, p95 e p99 sono medie delle statistiche per singola apertura. Il massimo è il peggiore fra tutte le aperture del profilo dal secondo MiB. A/A è l'escursione dei p99 G512 confrontabili. Un trattino indica un solo riferimento. Le frequenze cumulative contano gli intervalli dal secondo MiB sulle N osservazioni. La pausa volontaria di P9 resta inclusa. La soglia descrittiva di 50 ms permette di vedere anche gli scatti più brevi. Il criterio storico per le pause lunghe è 350 ms. Le percentuali di variazione sono calcolate sui valori senza arrotondamento.

| Profilo | MiB/s | Primo ms | Mediana ms | p95 ms | p99 ms | Max ms | Δ p99 ms | A/A ms | N | ≥50 ms | ≥100 ms | ≥350 ms |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| P1 | 97,84 / 91,36 | 19,09 / 221,19 | 10,24 / 10,39 | 10,75 / 10,74 | 22,48 / 19,70 | 27,87 / 22,92 | -2,78 (-12,4%) | 0,73 | 526 / 526 | 0 / 0 | 0 / 0 | 0 / 0 |
| P2 | 58,39 / 77,65 | 27,12 / 16,26 | 13,54 / 12,54 | 32,66 / 15,18 | 45,94 / 25,45 | 201,54 / 41,43 | -20,49 (-44,6%) | 19,73 | 526 / 526 | 7 / 0 | 1 / 0 | 0 / 0 |
| P3 | 51,82 / 49,64 | 32,16 / 27,31 | 18,74 / 17,33 | 21,25 / 24,18 | 26,21 / 61,00 | 31,47 / 420,33 | +34,79 (+132,7%) | — | 263 / 789 | 0 / 8 | 0 / 4 | 0 / 1 |
| P4 | 77,19 / 90,13 | 33,72 / 51,85 | 11,91 / 9,89 | 16,76 / 16,05 | 26,24 / 23,51 | 418,31 / 35,45 | -2,74 (-10,4%) | 16,14 | 526 / 526 | 2 / 0 | 2 / 0 | 1 / 0 |
| P5 | 95,26 / 91,76 | 26,50 / 231,56 | 9,76 / 9,65 | 13,58 / 12,29 | 20,38 / 17,05 | 32,59 / 25,80 | -3,33 (-16,3%) | 3,49 | 526 / 526 | 0 / 0 | 0 / 0 | 0 / 0 |
| P6 | 80,28 / 82,53 | 60,07 / 14,08 | 9,90 / 10,24 | 10,70 / 14,16 | 61,03 / 26,60 | 441,27 / 411,64 | -34,43 (-56,4%) | — | 263 / 263 | 4 / 1 | 1 / 1 | 1 / 1 |
| P7 | 74,09 / 77,66 | 36,20 / 18,21 | 13,27 / 12,62 | 14,27 / 15,60 | 21,11 / 24,06 | 27,50 / 28,07 | +2,95 (+14,0%) | — | 263 / 263 | 0 / 0 | 0 / 0 | 0 / 0 |
| P8 | 73,15 / 79,33 | 35,72 / 16,76 | 13,56 / 12,44 | 15,48 / 14,36 | 22,30 / 23,25 | 25,94 / 25,70 | +0,96 (+4,3%) | — | 263 / 263 | 0 / 0 | 0 / 0 | 0 / 0 |
| P9 | 67,02 / 68,46 | 15,70 / 15,82 | 13,25 / 12,57 | 14,66 / 17,72 | 24,29 / 26,48 | 525,79 / 521,40 | +2,19 (+9,0%) | — | 263 / 263 | 1 / 1 | 1 / 1 | 1 / 1 |
| P10 | 76,88 / 72,02 | 13,01 / 13,37 | 13,27 / 12,65 | 17,77 / 20,91 | 24,39 / 34,58 | 28,92 / 128,74 | +10,20 (+41,8%) | — | 263 / 526 | 0 / 2 | 0 / 1 | 0 / 0 |

### Aperture individuali

G512-1 indica il primo lotto, G512-2 quello a PC libero. L'ultima colonna riporta MiB di consegna e durata in ms per ogni intervallo da almeno 50 ms dopo il primo. Per P9 conta l'ordine di consegna dopo i salti. Gli intervalli consecutivi non sono indipendenti. Il p99 su 263 intervalli corrisponde al terzo valore più lento. Una differenza osservata su poche aperture non dimostra significatività statistica.

| Serie | Prova | MiB/s | Primo ms | Mediana ms | p95 ms | p99 ms | Max ms | MiB (ms) |
|---|---|---|---|---|---|---|---|---|
| G512-1 | long-a-reader | 97,84 | 29,03 | 10,34 | 10,70 | 22,12 | 27,87 | — |
| G512-1 | P2-01 | 60,38 | 428,43 | 13,51 | 17,18 | 26,73 | 423,79 | 258 (423.79) |
| G512-1 | P3-01 | 43,36 | 444,52 | 18,47 | 21,60 | 38,33 | 426,02 | 152 (258.55), 258 (426.02) |
| G512-1 | P4-01 | 76,70 | 53,10 | 10,12 | 18,26 | 47,11 | 179,88 | 54 (61.27), 69 (179.88) |
| G512-1 | P5-01 | 90,12 | 30,34 | 9,78 | 19,30 | 24,90 | 34,98 | — |
| G512-1 | P6-01 | 80,28 | 60,07 | 9,90 | 10,70 | 61,03 | 441,27 | 2 (59.75), 3 (61.34), 4 (61.03), 5 (441.27) |
| G512-1 | P7-01 | 75,39 | 15,64 | 13,28 | 17,47 | 23,60 | 27,89 | — |
| G512-1 | P8-01 | 73,80 | 16,39 | 13,27 | 17,68 | 30,17 | 35,43 | — |
| G512-1 | P9-01 | 67,02 | 15,70 | 13,25 | 14,66 | 24,29 | 525,79 | 17 (525.79) |
| G512-1 | P10-01 | 76,88 | 13,01 | 13,27 | 17,77 | 24,39 | 28,92 | — |
| G512-1 | P5-02 | 85,26 | 16,53 | 9,73 | 12,98 | 20,12 | 431,71 | 5 (431.71) |
| G512-1 | P4-02 | 60,92 | 16,82 | 10,57 | 31,58 | 39,95 | 411,90 | 42 (52.15), 107 (411.90) |
| G512-1 | P2-02 | 73,39 | 16,74 | 13,63 | 16,21 | 24,32 | 25,73 | — |
| G512-1 | long-b-reader | 97,83 | 9,15 | 10,13 | 10,80 | 22,84 | 24,06 | — |
| G512-2 | P2-01 | 60,11 | 36,17 | 13,29 | 27,75 | 36,07 | 201,54 | 79 (61.88), 99 (201.54) |
| G512-2 | P4-01 | 92,26 | 49,79 | 9,90 | 15,23 | 18,17 | 29,18 | — |
| G512-2 | P5-01 | 94,58 | 36,63 | 9,75 | 13,63 | 18,64 | 20,38 | — |
| G512-2 | P3-01 | 51,82 | 32,16 | 18,74 | 21,25 | 26,21 | 31,47 | — |
| G512-2 | P7-01 | 74,09 | 36,20 | 13,27 | 14,27 | 21,11 | 27,50 | — |
| G512-2 | P8-01 | 73,15 | 35,72 | 13,56 | 15,48 | 22,30 | 25,94 | — |
| G512-2 | P5-02 | 95,95 | 16,37 | 9,77 | 13,53 | 22,13 | 32,59 | — |
| G512-2 | P4-02 | 62,11 | 17,65 | 13,92 | 18,30 | 34,31 | 418,31 | 140 (418.31), 258 (118.14) |
| G512-2 | P2-02 | 56,67 | 18,07 | 13,78 | 37,58 | 55,80 | 71,63 | 172 (54.57), 186 (50.19), 187 (59.01), 189 (71.63), 192 (55.80) |
| E256 | long-b-reader | 85,69 | 434,21 | 10,39 | 10,75 | 17,00 | 22,92 | — |
| E256 | P5-01 | 86,32 | 446,17 | 9,53 | 11,83 | 15,78 | 17,13 | — |
| E256 | P4-01 | 93,12 | 48,03 | 9,95 | 14,67 | 19,22 | 27,41 | — |
| E256 | P2-01 | 77,92 | 15,79 | 12,56 | 14,59 | 25,20 | 31,87 | — |
| E256 | P10-01 | 63,53 | 12,77 | 12,79 | 26,59 | 44,25 | 128,74 | 100 (128.74), 209 (65.05) |
| E256 | P9-01 | 68,46 | 15,82 | 12,57 | 17,72 | 26,48 | 521,40 | 17 (521.40) |
| E256 | P8-01 | 79,33 | 16,76 | 12,44 | 14,36 | 23,25 | 25,70 | — |
| E256 | P7-01 | 77,66 | 18,21 | 12,62 | 15,60 | 24,06 | 28,07 | — |
| E256 | P6-01 | 82,53 | 14,08 | 10,24 | 14,16 | 26,60 | 411,64 | 3 (411.64) |
| E256 | P3-01 | 49,96 | 20,69 | 17,54 | 21,05 | 41,83 | 251,65 | 127 (251.65), 128 (251.04) |
| E256 | P2-02 | 77,38 | 16,72 | 12,51 | 15,78 | 25,70 | 41,43 | — |
| E256 | P4-02 | 87,13 | 55,68 | 9,83 | 17,43 | 27,79 | 35,45 | — |
| E256 | P5-02 | 97,19 | 16,95 | 9,77 | 12,76 | 18,32 | 25,80 | — |
| E256 | long-a-reader | 97,03 | 8,18 | 10,39 | 10,74 | 22,40 | 22,82 | — |
| E256 | P3-02 | 47,83 | 20,50 | 17,25 | 19,80 | 99,92 | 420,33 | 3 (420.33), 163 (60.83), 198 (99.92), 199 (62.79), 203 (260.92) |
| E256 | P10-02 | 80,51 | 13,98 | 12,51 | 15,23 | 24,92 | 27,78 | — |
| E256 | P3-03 | 51,14 | 40,74 | 17,20 | 31,68 | 41,26 | 58,13 | 30 (58.13) |

## Decisione per la candidata

Il 2 gennaio 2027 E256-M16 diventa il profilo ordinario H3 della 1.91. Il codice è in [525409f2](https://github.com/LoreXaI/Revival-OS/commit/525409f2193589d8c03b05f03f9f53f520c4fd98). La [ricetta di build e confezionamento](https://github.com/LoreXaI/Revival-OS/tree/525409f2193589d8c03b05f03f9f53f520c4fd98/tools/grow512-191/build) applica G512 e poi il solo delta E256 originale. Verifica le impronte del sorgente prima e dopo ogni passaggio. Per ricostruire il riferimento selezionare `GROW_PROFILE=G512`. Il confezionamento dalla ricetta consolidata riproduce byte per byte il kit usato al banco. Il controllo ARM926 distingue il limite di 192 pagine dal precedente limite di 160. Il NAS resta sul kernel promosso, senza un passaggio aggiuntivo in NOR.

Il beneficio decisivo è quello del client ordinario, circa 1,1 s risparmiati per 264 MiB, con meno lavoro per MiB. La distanza fra le medie integrali di P2, P4 e P5 scende da 36,87 a 14,11 MiB/s (−61,7%). P4 guadagna il 16,8% medio con elevata dispersione. L'aggregazione locale è conservata. Il budget CPU residuo varia col carico. Il secondo lettore progredisce insieme al principale in tutte le prove dedicate.

Accettiamo la coda di latenza di P3 e il costo di P10. In P10 il confronto integrale delle due aperture E256 include la preparazione e costa in media 20,45 contro 15,53 ms CPU/MiB. Il confronto della sola lettura nella replica è 11,10 contro 9,89 ms/MiB. Le pause rimangono nei risultati. Non risulta una perdita sistematica di reattività del concorrente misurato. Rimane possibile un impatto su flussi seriali con poco buffer o altre distribuzioni della cache. Nessuna correzione di timer, dischi o client. GROW si chiude qui per la 1.91.


## Servizi, integrità e stato finale

| Percorso | Riscontro sul NAS | Limite |
|---|---|---|
| HTTP e HTTPS | P6 da disco. TLS 1.3 AES-256-GCM, 264 MiB a 8,39 MiB/s, Range da 16 MiB, interruzione a 2 MiB e ripresa dei 6 MiB rimanenti | Contenuti sintetici verificati. Il listener di prova usa AES-256-GCM. La dashboard [preferisce ChaCha20](grow512-191.md) |
| SMB 3.1.1 | 264 MiB con firma AES-128-CMAC a 11,61 MiB/s e con cifratura AES-128-CCM a 6,07 MiB/s | Samba isolata, senza la variabile ordinaria `REVIVAL_CCM_LAB=afalg`. Nessun confronto di velocità con il percorso accelerato |
| CIFS Linux | 264 MiB verificati, 3.1.1 con `seal`, 6,47 MiB/s | Mount privato in sola lettura, poi smontato |
| ReadyMedia | Catalogo e listener confinati, servizio ordinario lasciato spento | Risposta 206 non attestata, limite già presente su G512. Riproduzione e seek non qualificati |
| Dashboard | Disponibilità nativa e servizi confermati | Nessuna sessione autenticata del File Manager né misura di latenza dell'interfaccia |

I confronti di contenuto sono riusciti. A fine turno la stessa installazione conserva p1 RC2, p2, GPT, RAID1 pulito, MD128 e servizi protetti. Controlli di avvio positivi per BBL e SMART esteso 2/2. Nessun guasto deliberato sui membri. Il controllo delle protezioni riusa il delta circoscritto, le prove precedenti e lo stato operativo. Nessuna regressione funzionale attribuita a E256 nei percorsi verificati.

Rimossi i dati sintetici, le istanze temporanee e le identità di prova. Il registro account ha esaurito i 32 slot, di cui quattro pubblicati. L'utente persistente richiesto non è stato creato. Rimane una prenotazione GID inattiva del primo tentativo. Ripristinati mount e automount NFS del PC. Le ricevute selezionate e le relative impronte sono in [services.json](evidence/grow-phy-01/v1/services.json).


## Riproduzione e custodia

Gli allegati anonimizzati permettono di rigenerare le tabelle con Python 3.10 o successivo. Scaricare i file nella stessa cartella, verificare gli hash e lanciare i due riepiloghi.

```sh
sha256sum -c SHA256SUMS.txt
python3 -B matrix.py
python3 -B latency.py
```

I JSON contengono l'ordine delle aperture, i tempi cumulativi di consegna in ns, la provenienza dei fotogrammi e delle singole prove per SHA-256, le unità nei nomi delle colonne, le differenze dei contatori disponibili e le impronte delle trasformazioni. Per ogni membro la sequenza indica letture, settori letti, scritture, settori scritti. Settore da 512 B e contatori CPU a 100 Hz. La ripetizione del primo passaggio di riduzione richiede il deposito privato GROW-PHY-01, con i file delle singole aperture e gli originali dei fotogrammi. La serie E256 include la replica P3-03 sul file ricreato. Non unire il riferimento con archiviazione concorrente alla serie a PC libero.

```sh
python3 -B series.py "$LAB/grow-phy-01/b/G512" G512-rsync
python3 -B series.py "$LAB/grow-phy-01/b/G512-clean" G512-clean
python3 -B series.py "$LAB/grow-phy-01/b/E256" E256
python3 -B series.py "$LAB/grow-phy-01/b/E256-P10" E256-P10
```

Il primo verbale di preparazione E256 conserva un riferimento storico G512. L'identità rilevata è quella di E256, con note kernel `bafc57c3`, p1 `67d1d758` e DTB `5864b79f`. Il primo accesso alla console QTS si è chiuso prima del comando di scrittura. La sessione seguente ha verificato lo stesso avvio e le stesse due letture. Unica scrittura di andata, due riletture conformi al modello, ritiro TFTP, avvio di soccorso senza supporti e poi avvio ordinario. La prima richiesta di soccorso, anticipata rispetto al riavvio, non aveva raggiunto il NAS. Riferimenti privati della coppia e delle ricevute, distinti dai file di aggiornamento.

| Oggetto | SHA-256 |
|---|---|
| Manifesto di build | `2430a74632c1b7a882bb3254cd158b81a78af5036f895c8b77b94889a868d418` |
| Manifesto firmato | `230cfc181fff6f3afb14cec17c861e46eba81927f0760cf9cb16ec79b50f28d3` |
| Indice E256-M16 | `ef6e09dbb3b29cce387e32a03f68394adc29eb3290e19f9a4250f12d8c3941d6` |
| Indice G512 | `7d0798961ef60eef2809c83e2f5da3de33c33df3ba0daf69d0bdebbe886a92e6` |
| Avvio operativo E256 | `a3c03879658d780f770715359b58ef3843f9266fef7a9a66226aba91f9fc46f0` |

La procedura inversa richiede presidio, alimentazione stabile, arresto ordinato e rimozione a freddo di USB e vassoi. La coppia inversa G512 è verificata separatamente prima dell'uso. Ricostruire il modello sul contenuto effettivo della NOR prima di scrivere. Attestare le due riletture, ritirare TFTP e verificare il soccorso prima del reinserimento a freddo. La sola p1 non cambia il kernel in NOR. Immagini del dispositivo, identità private, chiavi e credenziali rimangono nel laboratorio.


[E256-P10.json](evidence/grow-phy-01/v1/E256-P10.json) · [E256.json](evidence/grow-phy-01/v1/E256.json) · [G512-clean.json](evidence/grow-phy-01/v1/G512-clean.json) · [G512-rsync.json](evidence/grow-phy-01/v1/G512-rsync.json) · [SHA256SUMS.txt](evidence/grow-phy-01/v1/SHA256SUMS.txt) · [compare.py](evidence/grow-phy-01/v1/compare.py) · [latency.py](evidence/grow-phy-01/v1/latency.py) · [matrix.py](evidence/grow-phy-01/v1/matrix.py) · [reduce.py](evidence/grow-phy-01/v1/reduce.py) · [series.py](evidence/grow-phy-01/v1/series.py) · [services.json](evidence/grow-phy-01/v1/services.json)
