# Quanto spazio resta ai servizi durante il check RAID1?

**SCHED-00 · 1.91 standalone · 30 dicembre 2026.** Il sistema valuta il carico per decidere quando iniziare. Un GET da RAM arrivato in seguito condivide il core con il check senza attivare necessariamente il rilevatore di domanda sul volume.

[Composizione SATA](sata-01-r.md) · [LDMIA-U](raid1-191.md) · [Samba CTR](opt-01.md)

**Decisione.** Conservare il regolatore nativo, la soglia 4 della 0009 e i limiti di sistema 1.000 e 200.000 KiB/s. La sufficienza per i servizi resta aperta. Dei tre turni fisici, due hanno misurato un check in avanzamento e uno si è fermato prima dell'avvio. Nessuno ha prodotto una READ SMB valida durante il check. Le due misure di banda in allegato sono i controlli isolati di OPT-01.

La scelta più economica sul firmware è mantenere l'assetto corrente. Il riporto frazionario opera solo quando interviene il limite, la cessione R penalizza alcuni scrittori e manca una prova che giustifichi un nuovo coordinatore. La correzione della cadenza IRQ ha superato il replay offline. Per riesaminare questa decisione occorre verificarla sul NAS e ottenere una finestra di lavoro simultaneo valida. Il confronto a velocità equivalente resta separato.

## Quando decide il sistema?

Il [pianificatore della 1.91](https://github.com/LoreXaI/Revival-OS/blob/4734d020ddaf403c74d56a5a42178eb82eaf291a/buildroot/full-system/storage-maintenance/revival-storage-maintenance) esamina ogni volume all'avvio e ogni cinque minuti a partire dal minuto 1. I tre lavori sono disabilitati nella configurazione di fabbrica verificata. Se abilitati, gli orari proposti sono sabato alle 02 UTC per SMART breve, primo del mese alle 03 per l'esteso e giorno 15 alle 03 per il check. RAID0 ammette solo SMART.

| Momento | Comportamento |
| --- | --- |
| Scadenza | Dopo la stabilizzazione dell'orologio il registro persistente accorpa gli arretrati conservando la prima scadenza. A parità di data precedono breve, esteso e infine RAID. Un rinvio lascia spazio al lavoro successivo. Prenotazioni per disco impediscono sovrapposizioni fra volumi. |
| Ammissione | Due esiti favorevoli distanti almeno 300 s, stesso avvio, scadenza e generazione. Verifica topologia, impostazioni, protezioni, conflitti, rotazione e SMART con controllo standby. Il campione di 2 s rilascia i lock di avvio e volume. Seguono nuove verifiche prima del comando. |
| Prima ora | Dischi padre senza richieste in volo ai bordi e senza avanzamento dei settori letti o scritti. Il contatore del padre non garantisce zero richieste sulle partizioni. Per esteso e RAID valgono anche CPU sotto 60% (iowait compreso) e traffico RX + TX aggregato sotto 2 MiB/s, ai valori di fabbrica. |
| Rinvio | Dopo la prima ora occorrono meno di 1.000 ms occupati e 2.000 ms pesati per disco. Dopo 48 ore per il breve o sette giorni per gli altri cadono i limiti di carico. Restano i controlli di stallo, identità, contatori, protezione e standby. |
| SMART attivo | Confronto dei registri per membro, nuova ammissione per il seguente. Lo standby rinvia la verifica. Segnalazione di test lento dopo 45 minuti o 48 ore. Due tentativi inconcludenti richiedono attenzione. |
| Check attivo | Il percorso richiede ext4 scrivibile e intervallo intero. Un errore di lettura può causare una riscrittura. La comparsa di un servizio non riapre il campione di ammissione. Mancano classificazione per servizio e variazioni dinamiche di nice, ionice o limiti MD. La pubblicazione di workload è descrittiva. |
| Interruzione | L'[osservatore](https://github.com/LoreXaI/Revival-OS/blob/4734d020ddaf403c74d56a5a42178eb82eaf291a/buildroot/full-system/storage-maintenance/observe-md.c) attende notifiche o FIFO con timeout di 30 s. Stop e veto di protezione possono annullare solo il proprio lavoro. Solo il checkpoint testimoniato esattamente può essere azzerato. Un residuo ambiguo blocca una nuova partenza. |
| Ripresa | Dopo interruzione o esito incerto, nuova ammissione da zero dopo 30 minuti. Dal secondo insuccesso sullo stesso avvio si passa al ritentativo giornaliero. Verifica completa, mismatch, esito incerto e annullamento hanno significati distinti. |

### Che cosa fa il kernel con un servizio tardivo?

La [0009](https://github.com/LoreXaI/Revival-OS/blob/4734d020ddaf403c74d56a5a42178eb82eaf291a/buildroot/board/ts419/patches/linux/0009-md-check-depth-4.patch) riguarda il check esplicito su ARM. Sopra il minimo, entro il massimo, da **512 settori attivi su RAID1** verifica avanzamento o richieste ordinarie pendenti su MD e progressi esterni alle partizioni membro. Se rileva domanda drena il lavoro attivo. La soglia equivale a quattro unità da 64 KiB. La profondità interna RAID1 e la taglia delle richieste dopo fusione sono distinte. Oltre il massimo MD attende 500 ms e rivaluta. Repair, recovery e rebuild mantengono il comportamento originario.

Un GET da RAM può occupare CPU, CESA ed Ethernet senza attività ordinaria sul volume. Nella [controprova BusyBox](https://github.com/LoreXaI/Revival-OS/tree/c64f2d405ec5fd43658ccd2adc510344a11899db/tools/sched00) la domanda tardiva produce **zero** nuove finestre di carico e zero chiamate SMART dello scheduler. Le quattro interrogazioni simulate alla prima quiete e le sei alla partenza comprendono controlli dopo cambiamenti di stato. Toglierle senza preservare le riconferme esporrebbe a decisioni su informazioni scadute. Il test di annullamento rifiuta il proprietario estraneo. Il test SMART aggiornato cambia la prova di protezione prima del comando e verifica il rinvio. Sono verifiche funzionali su host.

## Quali interventi sono ancora giustificati?

Il [check isolato](raid1-191.md) passa da 34,77 a 76,58 MiB/s e da 28,77 a 12,85 ms CPU/MiB. Anche LDMIA-U può saturare il core. I 4.862 tick occupati della replica U-02 rappresentano il 98,44% dei 4.939 tick contabilizzati oppure il 98,42% dei 49,40 s trascorsi. Lo scarto è un tick nel denominatore.

Il costo complessivo include già il confronto in RAM, misurato separatamente a circa 6,39 µs per pagina da 4 KiB. Il riuso può aggiungere 8 MiB di pagine per questo array, oltre ai metadati. Da LDMIA a LDMIA-U la lettura media passa da 272,48 a 217,04 KiB. Con U si osservano 31,987 letture più fusioni e 9,327 IRQ storage per MiB logico sui due membri. A parità di costo per MiB, 32 MiB/s richiederebbero il 41,13% di CPU. Questa sensibilità lineare non garantisce né il ritmo né il margine per i servizi.

- **Ritmo e raffiche.** In [quattro avvii ARM926 e 30 fasi](https://github.com/LoreXaI/Revival-OS/blob/8e61ed1618b9891e8da4d6809d1475f5d3bf1a5e/wiki/docs/testing/sched00.md), con limite nominale 32 MiB/s il check breve intero raggiunge 36,18–36,82 MiB/s. Spostando l'arrivo del lettore da 650 a 20 ms, il p95 passa da 1,74/1,65 a 5,17/5,66 ms. Durante la lettura il lavoro equivalente sui membri passa da zero a 21,94/20,19 MiB. La media del check nasconde questa differenza.
- **Regolatore.** Il limite ordinario di 200.000 KiB/s supera la capacità misurata. In SIM-08 a questo limite il riporto frazionario non interviene. Il confronto a velocità controllata richiede velocità effettive appaiate. A 32 MiB/s nominali il riporto porta il picco simulato in 100 ms da 7,69 a 3,25 MiB, aumentando le attese da 1,14 a 10 al secondo. Le attese del modello non misurano i risvegli sul NAS. Nel guest a 32 MiB/s si consumano 36 e 38 tick per la dose che ne richiedeva 40 a velocità libera. Un limite permanente penalizzerebbe anche il NAS libero.
- **Contesa.** In SIM-08 altri task risultavano eseguibili già nel 98,4–98,7% dei controlli fuori GET. In 110 casi su 131 era riconoscibile solo il worker RAID oltre al produttore. Anche tre task non separano sistematicamente lavoro interno, completamenti, softirq e applicazioni.
- **Cessione R.** Nel [confronto con riuso invariato](https://github.com/LoreXaI/Revival-OS/blob/c64f2d405ec5fd43658ccd2adc510344a11899db/wiki/docs/testing/sched00.md) migliora il p95 del primo di due lettori, ma con scrittore buffered e fsync ogni otto il p95 dello scrittore sale in entrambi gli ordini e il lavoro congiunto dura di più. Nessuna promozione generale.
- **Diagnostica.** Il kit S5/S7 conserva RAID1 REF. Servirebbe ricostruirlo con LDMIA-U e misurare il costo delle sonde prima di attribuire i drenaggi a questa candidata. Conservare il replay esistente. Nessuna nuova immagine necessaria per il confronto esterno.

### Perché il primo tentativo è escluso?

Il **turno 01** si è fermato mentre il client aspettava il worker. Il custode ha indicato `identity-generation` 79,049 s dopo READY. Restavano 28,82 s di margine applicativo. I primi errori di proxy e client seguono il veto di 26,60 e 52,37 ms sullo stesso orologio PC. Il controllo successivo del RAID è avvenuto quando era già iniziato l'annullamento.

| Evidenza | Esito del turno 01 |
| --- | --- |
| Integrità | Nessuna READ registrata. Mancano byte da confrontare. |
| Misura | Nessun tempo di GET. Tra il primo e l'ultimo dei 13 punti MD avanzano 3.909.312 KiB in 71,46 s, **53,42 MiB/s** durante la preparazione, con osservatori attivi. |
| Telemetria | Il censimento con client connesso dura 7,417 s, di cui 2,306 s fra i marcatori di `smbstatus`. La lettura dello stato attivo dura 5,554 s. Il CSV del client contiene solo l'intestazione. |
| Ripristino | Annullamento verificato e due controlli inattivi. Il canale del listener si è chiuso con EOF e codice 1. Il percorso di recupero ha verificato uscita del processo, ritiro dell'autenticazione e assenza di residui. GVFS ripreso e autorizzazione temporanea del PC revocata. |

**Difetto riprodotto nell'acquisitore.** La shell BusyBox ash rende visibili alle funzioni chiamate le variabili locali della chiamante. Dopo un cambio di pubblicazione ammesso, il custode usava `expected` per il token storage. Il confronto della topologia leggeva così quel token al posto della firma del volume. La correzione riserva `passive_successor` al token. Il controllo di continuità, la firma attesa, il numero di riletture e i veti restano invariati. La modifica riguarda solo il laboratorio.

Il vecchio marcatore è comune al primo confronto e alla riconferma. Mancano la sede del veto e i campi della firma al momento dell'errore. Anche una lettura mancante del WWID può alterare la firma. La riproduzione dimostra il difetto, senza identificare retrospettivamente la causa dell'evento. Per verificare la visibilità delle variabili e i due rifiuti indipendenti eseguire `busybox ash scope.ash.txt` sul [caso minimo sintetico](evidence/sched-00/v1/scope.ash.txt).

La prova ARM in emulazione utente usa la BusyBox della candidata e quattro funzioni estratte dal programma del turno, ricostruito e confrontato con il digest iniziale. Dati di volume e pubblicazioni sono sintetici. Nelle due fasi di assestamento e controllo attivo passano **28 esiti attesi**. Per fase, due casi sul programma originario riproducono il comportamento stabile e il falso veto. I dodici sul derivato ammettono la stabilità e un singolo rinnovo coerente. Fermano cambio di topologia, volume non ammesso, calendario o intento discordanti, bit attivato, variazione della cronologia, regressione di revisione o tempo, overflow e secondo rimpiazzo.

### Le protezioni hanno permesso la prima replica?

Il **turno 02** ha trovato il lock del pianificatore occupato prima di avviare MD. Nessun ACK, nessun GET. Il rifiuto cade circa due secondi dopo il minuto 21 sull'orologio NAS, compatibile con il calendario. L'identità di chi deteneva il lock rimane ignota. La chiusura generica è rimasta `unverified`. La verifica separata ha trovato il RAID inattivo, i limiti di sistema intatti, i lock disponibili e la preparazione non consumata. B ha ritirato solo le risorse del turno, dopo riscontro di inode e digest. L'estratto `prestart` conserva separatamente i due esiti. Il calendario si valuta sul NAS, evitando di dedurlo dall'ora del PC.

### Cosa ha dimostrato il turno 03?

Un rilievo di ammissione si è chiuso con codice 26. Il successivo ha superato i controlli. La prova ha usato il medesimo profilo e un'autorizzazione distinta. Il custode ha completato **due riacquisizioni passive** sul NAS, una in assestamento e una durante il check. È rimasto attivo fino allo STOP del controllore.

Il supervisore IRQ ha invece impedito il lancio del client. Il primo scambio richiede 1.754 ms. La richiesta successiva parte solo 0,239 ms dopo la ricezione del primo risultato. Entrambe le letture indicano uptime 61.927,17 s. Il contatore passa da 1.794.857 a 1.794.860. Con denominatore zero il tasso resta indeterminato e si applica il veto `nonadvancing-uptime`. I 50,36 ms fra le risposte misurati sul PC includono il trasporto. Usarli per stimare il tasso sul NAS invaliderebbe il controllo. Il canale salute aveva una richiesta in corso al momento dell'interruzione.

- **Integrità e misura.** Nessun GET partito. Nessuna stima di banda, latenza del servizio sotto check o equità.
- **Telemetria.** Fra gli estremi dei marcatori il check avanza di 5.663.296 KiB in 96,19 s, circa **57,50 MiB/s**. Nella finestra interna di 74,825 s i due rilievi attivi mostrano il 99,93% di CPU occupata, 23.785 interrupt storage e zero incremento CESA. Ogni disco completa 11.910 letture e 56.454 fusioni, senza scritture o flush in questo intervallo. Il dato comprende osservatori, allestimento e chiusura del listener. Confrontarlo con i 76,58 MiB/s isolati non misura il costo di Samba.
- **Rientro.** STOP, annullamento, rilascio nativo e due riscontri inattivi con minimo zero. Come nel turno 01, il canale si è chiuso fuori dalla sequenza ordinaria. Il recupero ha verificato il ritiro del listener e l'assenza di residui. La sessione dell'operatore si è interrotta. Il programma autonomo ha completato la chiusura. Alla scadenza la ricevuta locale attesta la ripresa di GVFS, con il solo automount sul PC.

### Come evitare due campioni IRQ nello stesso centesimo?

Il supervisore calcola la scadenza seguente dall'invio. Nel turno 03 alla prima risposta la scadenza era già trascorsa da 754,167 ms. Il prototipo del laboratorio imposta soltanto dopo quella risposta IRQ valida il maggiore fra la scadenza esistente e la ricezione più un intervallo di controllo (50 ms). Sulla stessa traccia la seconda richiesta partirebbe almeno 49,761 ms più tardi. Il calcolo è nel campo `irq_startup` del replay.

Il controllo di integrazione verifica la classe effettivamente caricata e le scadenze invariate di 49 e 57 s. Il supervisore e il decodificatore originali con interlocutori simulati superano 12 regressioni e otto verifiche specifiche del confronto. La traccia a riposo rimane identica. Una prima risposta ritardata riproduce il rifiuto originario. Nel caso sintetico con orologio che riprende ad avanzare il prototipo permette la seconda lettura. Con orologio ancora fermo mantiene il veto. I due casi di silenzio, il termine assoluto e l'annullamento durante l'attesa conservano le protezioni.

Il [manifesto](evidence/sched-00/v1/manifest.json) riporta i risultati e le impronte del collaudo privato. Il replay pubblico ricalcola l'intervallo dai tempi acquisiti. Manca una prova sul NAS del prototipo. Il difetto osservato riguarda la disponibilità del campione. Non dimostra uno stallo del timer del kernel.

## Cosa misura la prova fisica?

Si osserva un servizio che arriva **dopo** l'avvio di un check RAID1 sano. Il custode applica il protocollo di laboratorio al percorso nativo. Il turno non simula l'attesa della scadenza del calendario. La sola applicazione di prova usa un listener Samba isolato, CTR, Direct120, SMB 3.1.1 cifrato, sorgente sintetica di 49 MiB in RAM. QD1 indica una READ in volo alla volta. Il limite è 8 MiB, con sei blocchi interi e la coda da 1 MiB. Restano distinti i carichi a profondità ordinaria o su disco.

Le [previsioni di C](https://github.com/LoreXaI/Revival-OS/blob/8e61ed1618b9891e8da4d6809d1475f5d3bf1a5e/tools/kirkwood-sim/sched00/FORECAST.md) precedono la misura. Il criterio esplorativo richiede almeno 9,95 MiB/s utili, pausa massima entro 960 ms e almeno 32 MiB/s di avanzamento MD nella medesima finestra. Per il recupero si cerca uno scarto entro il 10% fra intervalli prima e dopo con lo stesso carico osservativo. I valori derivano dai due controlli di [OPT-01](opt-01.md) su un avvio diverso con lo stesso codice CTR. Il controllo più lento aveva 452 ritrasmissioni lato NAS, l'altro zero. Non costituiscono un accordo di servizio.

### Quali precauzioni proteggono la prova?

- Identità del boot e dei due moduli, volume, generazione, protezioni, servizi e assenza di connessioni estranee. La prima lettura è stata scartata con codice 17 prima del carico. Gli attributi termici erano vecchi. Le letture di preparazione sono singoli accessi di 4 KiB a dischi già in rotazione. Due controlli positivi distano almeno 300 s. Il turno 03 usa il primo controllo del turno 02 e un secondo successivo al ritiro del turno 02, che non aveva avviato il check.
- Il controllo della cronologia confronta i tempi monotoni all'interno dello stesso avvio. Il collaudo ha separato la ricevuta di chiusura storica dal riferimento temporale del PC corrente, conservando la verifica di entrambe. Il test usa un primo rilievo effettivo e un secondo sintetico oltre 300 s, ancora precedente all'istante numerico del vecchio PC.
- Il programma attende READY dopo almeno 35 s dall'ACK. Il censimento del worker e il rilievo MD con client connesso condividono un canale SSH per ciascun bordo. Il secondo comando segue la verifica del primo. Le precedenti scadenze di trasporto restano evidenze diagnostiche. Una rilettura passiva per pubblicazione concorrente richiede continuità dimostrata delle protezioni. I veti restano tali. Nessuna ripetizione automatica di comandi di modifica.
- Il check viene interrotto dal proprietario. La verifica del ritorno include minimo di sincronizzazione, stato dei due membri, errori, rilascio del listener, ritiro delle risorse e ripresa del client. Lo zero mismatch al ritorno riguarda il tratto percorso. Una finestra breve non certifica l'intera superficie.

### Come leggere i numeri?

Per i soli riferimenti storici CTR l'intervallo applicativo va dall'inizio alla fine del GET. La prima attesa arriva alla consegna del primo blocco. Le successive sono differenze fra consegne. Su sette intervalli p95 e p99 al rango superiore coincidono con il massimo. Il tick del worker vale 10 ms. I contatori CPU globali coprono bordi più larghi e includono gli osservatori. Il tempo occupato esclude idle e iowait. La CPU del worker è già compresa nel totale.

Nei dati, `turns` contiene 01 e 03 in ordine e `prestart` conserva 02. Il campo `progress_cs_KiB` associa il tempo di lettura in centesimi di secondo al progresso in KiB. Per i rilievi attivi MD si divide il progresso di mdstat in KiB per 1.024 e per il tempo fra i punti medi delle letture. I settori di ogni membro valgono 512 byte. Le medie fra i rilievi esterni comprendono avvio o ritiro degli osservatori. Attribuirle integralmente al GET introdurrebbe una precisione artificiale.

## Come ripetere l'analisi?

Dalla cartella degli allegati, con Python 3.11 o successivo, eseguire

```sh
sha256sum -c SHA256SUMS.txt
python3 -B replay.py.txt | cmp - results.json
```

Per le prove del pianificatore dalla radice della candidata usare BusyBox e Python con `env -i PATH=/usr/bin:/bin python3 -B buildroot/full-system/storage-maintenance/test-observation.py` e lo stesso comando con `test-scheduler.py`. I [replay di C](https://github.com/LoreXaI/Revival-OS/tree/8e61ed1618b9891e8da4d6809d1475f5d3bf1a5e/tools/kirkwood-sim/sched00) verificano separatamente identità, sensibilità del regolatore e fasi del guest. La ricostruzione delle tracce cifrate, della custodia e del payload richiede il deposito privato.

[Campioni](evidence/sched-00/v1/samples.json) · [Risultati](evidence/sched-00/v1/results.json) · [Riduzione](evidence/sched-00/v1/replay.py.txt) · [Manifesto](evidence/sched-00/v1/manifest.json) · [Impronte](evidence/sched-00/v1/SHA256SUMS.txt)
