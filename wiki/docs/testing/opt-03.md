# Quale lavoro si ripete quando i servizi sono già sani?

**Il monitor LCD spiega una parte delle pause a 310 ms.** La prova
temporanea su TS-419P+ ne sposta una parte a 510 ms e il controllo la
riporta a 310 ms. La variante a eventi riduce il lavoro a riposo.
Nel percorso sano il supervisore C porta da 70 a una le creazioni per giro.
La prova in RAM a riposo comprende il timer e il ripristino degli originali.

Entrambe le modifiche sono integrate nella candidata 1.91. La prova
fisica dei due componenti è avvenuta in RAM su [DIAG v2](hr-softirq-01.md).
La [composizione H3](h3-191.md) è avviata sul NAS. La qualifica a regime è affidata all’operatore.
La stabile 1.90 è invariata.
Il riferimento è H3 RX128/TX512, GE0, 100 Hz, regolazione originale
delle softirq, [NFS N256](opt-02-phy.md). Al termine di ciascun passaggio
B ha riattivato il monitor normale e verificato identità, seriale e
ritiro dei file temporanei. Nessun aggiornamento della root per queste prove.

La [verifica fisica LCD-EVENT](h3-191.md#lcd-event) sulla p1 `2dbe2c52` conferma anche la reattività percepita durante la perdita e il ripristino della rete.

## Che cosa cambia se spostiamo la scadenza?

Il confronto usa il medesimo processo di custodia, con tre prestiti
indipendenti. Il primo cambia un solo byte del binario originale,
l'immediato del periodo da 300 a 500 ms. Il secondo riapre il monitor
a 300 ms. Il terzo prova LCD-EVENT B2. Le tre sequenze COPY usano
256 MiB per passaggio, consegne da 64 KiB, controllo del ricevitore
ogni 16 blocchi e sonde spente, accese e spente. La verifica FULL è
separata come nel [lotto precedente](hr-softirq-01.md).

| Monitor, passaggio con sonde | Intervalli lunghi con LCD / totale | Coppie a 310 ms | Coppie a 510 ms |
|---|---:|---:|---:|
| 500 ms | 6 / 31 | 0 su 4 | 3 su 6 |
| 300 ms riaperto | 10 / 23 | 7 su 7 | 0 su 0 |
| Eventi, solo diagnostica | 8 / 112 | 0 su 32 | 0 su 31 |

Contiamo intervalli oltre 2 ms con il monitor in esecuzione. Per ogni
distanza fra inizi con tolleranza ±1 ms il numeratore richiede l'LCD
in entrambi gli intervalli. I risvegli mostrano tre distanze di 51 tick
a 500 e sette di 31 tick al ritorno a 300. Anche durante queste
esecuzioni il ricevitore è pronto. Rimangono altre cause di ritardo.
Con molte pause basta la densità della serie per produrre numerose coppie.

| Monitor | MiB/s OFF, ON, OFF | p99 in ms OFF, ON, OFF | Ritrasmissioni nei tre passaggi | DSACK |
|---|---|---|---|---|
| 500 ms | 81,79 · 101,48 · 103,71 | 10,37 · 1,18 · 1,01 | 12 · 5 · 6 | 12 · 5 · 5 |
| 300 ms | 92,03 · 105,35 · 80,17 | 7,77 · 1,01 · 10,37 | 10 · 2 · 18 | 10 · 2 · 18 |
| Eventi | 104,64 · 77,03 · 105,24 | 1,51 · 10,48 · 1,23 | 2 · 27 · 1 | 2 · 27 · 1 |

La finestra ON a eventi dura 877 ms più della più lenta delle due OFF.
Il limite fissato prima della prova era 122 ms per questa coppia.
Conserviamo il contenuto della traccia, senza attribuzione quantitativa
del vantaggio sulla rete. L'intero giro del supervisore cade in questa
finestra. Nessun nuovo errore MAC o overrun nelle nove ricezioni.
Due incrementi di rx_discard nella prima OFF a 500 ms. Gli intervalli
di una stessa dose non sono repliche indipendenti.

## Quanto risparmia il monitor?

| Due finestre di circa 8 s, prima e dopo GE0 | Cambi volontari | Tick propri | Tick dei figli |
|---|---:|---:|---:|
| 500 ms | 22 · 24 | 3 · 2 | 2 · 2 |
| 300 ms riaperto | 34 · 34 | 4 · 5 | 2 · 2 |
| Eventi | 15 · 18 | 2 · 1 | 1 · 2 |

Da 68 a 33 cambi volontari e da 13 a 6 tick complessivi, con
granularità di 10 ms. I cambi di contesto includono anche attese diverse
dalla cadenza. La misura S7 dei risvegli periodici è riportata più avanti. Il timeout effettivo del pannello è di 300 s,
oltre la durata del prestito. Lo stato luminoso non si deduce dalla
sola durata. Nessuna attribuzione alle condizioni di display spento
in assenza di una verifica specifica.

B2 mantiene l'esclusiva della UART. Usa notifiche inotify e la prossima
scadenza di secondo per validità e riconciliazione. Confronta il contenuto
prima di riutilizzare i campi già interpretati, ricalcola età e allarmi.
Perdita, saturazione o transizione di alimentazione riportano il monitor
alla cadenza originale. In laboratorio host e ARM hanno concordato su
28.566 valori ciascuno. La prova su pseudoterminale copre anche tasti,
banner e conferme di arresto. Esclude il tempo fisico della seriale.

## Quali discendenti del supervisore occupano il core?

Il giro effettua i controlli e poi attende 15 s. La discendenza ricostruita
con S7 è identica nelle due finestre. L'ordine e la parentela concordano
con una riproduzione del percorso sano in BusyBox. L'associazione con i
comandi rimane inferita, poiché S7 registra il creatore e non il nome
del programma eseguito.

| Ramo compatibile | Creazioni | Cadenza 04, ms residui | Eventi 01, ms residui |
|---|---:|---:|---:|
| Controllo, snapshot e attesa | 9 | 63,91 | 64,24 |
| SMB | 7 | 50,71 | 50,19 |
| NFS | 10 | 59,67 | 61,10 |
| rTorrent | 10 | 71,12 | 71,43 |
| Osservatore | 7 | 42,10 | 41,57 |
| Discovery | 27 | 153,35 | 152,93 |
| Totale | 70 | 440,87 | 441,45 |

Il totale comprende anche il padre. Dai 477,57 e 471,06 ms correnti si
sottrae l'unione degli intervalli visibili di vettori e tick. Altri IRQ e
costo della sonda restano inclusi. Il ricevitore era eseguibile. Questi due
casi sotto carico motivano il controllo a riposo e la prima discriminazione
su Discovery. Non misurano il risparmio ottenibile. Un listener può
smettere di funzionare senza terminazione del processo, quindi rimangono
necessari i controlli di servizio, protezione, manutenzione e arresto.

## Come verificare i risultati?

Nel [kit al commit c3e9d6a](https://github.com/LoreXaI/Revival-OS/tree/c3e9d6aa0fed03aaa7eb17aa821e33ed43553717/tools/opt-03)
sono disponibili ricetta dei monitor, previsioni, criteri, riduttori e test.
Scaricare nella stessa struttura gli [estratti LCD](evidence/opt-03/lcd-v1/runs.json)
e il [riferimento GE0](evidence/hr-softirq-01/v2/ge0.json).
Il [rapporto per ciascun discendente](evidence/opt-03/lcd-v1/report.json)
distingue tempi correnti, sovrapposizioni e residuo.
Consultare [unità e limiti](evidence/opt-03/lcd-v1/method.txt),
[fonti](evidence/opt-03/lcd-v1/sources.json) e
[impronte](evidence/opt-03/lcd-v1/SHA256SUMS.txt).

```sh
p=wiki/docs/testing/evidence
(cd "$p/opt-03/lcd-v1" && sha256sum -c SHA256SUMS.txt)
python3 -B tools/opt-03/lcd_replay.py "$p/opt-03/lcd-v1/runs.json" "$p/hr-softirq-01/v2/ge0.json"
python3 -B -m unittest discover -s tools/opt-03
```

## Quanto costa il giro ordinario del supervisore?

Su DIAG v2, con il supervisore originale e senza traffico di prova, S7 vede un ciclo completo per ciascuna delle due finestre da 20 s. In entrambi nascono **70 processi**, compreso il timer del sonno successivo. La famiglia occupa **423,43 e 427,21 ms** fino all’avvio del timer. L’intervallo trascorso è di 434,29 e 571,02 ms. I primi due valori sottraggono le regioni vettoriali coperte da S7 e possono includere IRQ non separabili. I cinque discendenti di `timeout` ancora presenti alla partenza del timer aggiungono 4,28 e 4,32 ms. La geometria si ripete sotto RX, dove la quota residua osservata era di 440,87 e 441,45 ms.

| Ramo attribuito dalla sequenza della fixture | Creazioni | Prima finestra, ms | Seconda, ms |
| --- | ---: | ---: | ---: |
| Controllo e timer | 9 | 62,06 | 61,31 |
| SMB | 7 | 47,46 | 47,60 |
| NFS | 10 | 56,44 | 57,54 |
| rTorrent | 10 | 67,27 | 67,96 |
| Observer | 7 | 39,86 | 40,85 |
| Discovery | 27 | 150,34 | 151,94 |

S7 identifica relazioni e intervalli. I nomi delle operazioni derivano dall’abbinamento della topologia con il percorso sano riprodotto nella fixture. Le 16 creazioni legate a identità, directory e lock costano insieme circa 93–94 ms nelle finestre a riposo. Anche un eseguibile C separato ha un costo di avvio. Il prototipo esegue quindi i controlli nello stesso processo.

### Quanto si guadagna con le sole opzioni di BusyBox?

La BusyBox 1.37.0 della p1 N256 resta invariata. Il file di configurazione finale non è conservato accanto al binario. La configurazione ricostruita dal pacchetto di Buildroot 2025.02.20 e dal frammento di release, dopo `oldconfig`, disattiva `SH_STANDALONE`, `SH_NOFORK` e `PREFER_APPLETS`. Il simbolo `ASH_SLEEP` rimasto nel modello sparisce alla rigenerazione. Nel sorgente di ash è commentato. Sulla p1 originale eseguita con qemu-arm un PATH vuoto di applet non risolve `sleep`, `mkdir` o `readlink`. Il tentativo di `env` di eseguire `true` con quel PATH fallisce con 127.

Dei 40 nomi dichiarati `APPLET_NOFORK` dal sorgente, la p1 ne espone 36.

```text
[ [[ arch basename clear dirname echo false free hostid kill killall killall5
link logname mesg mkdir nproc pivot_root printenv printf pwd readlink realpath
rmdir sync test touch true truncate tty uname unlink usleep which whoami
```

Mancano `adjtimex`, `fsync`, `pwdx` e `ttysize`. Il censimento dei nomi sovrastima l’effetto sul lavoro di ash. Alcuni comandi sono già interni, altri sono in una sostituzione di comando che richiede ancora una subshell. `id` e `stat` sono NOEXEC. La normale creazione di ash passa da `fork()` in `shell/ash.c`, mentre `coreutils/timeout.c` usa anche `xvfork()`.

Nella fixture host con quattro ricompilazioni isolate, il percorso originale genera 70 processi con entrambe le opzioni spente e 70 con ciascuna da sola. Abilitandole insieme ne genera 65. Si risparmiano cinque `mkdir -p`, il **7,14% delle creazioni**. Il sesto risparmio è limitato all’avvio. Il percorso shell alleggerito ne genera 54 in tutti e quattro i casi. La frazione di CPU recuperabile richiede una misura distinta.

### Quanto pesa la creazione sul Feroceon?

Le configurazioni H3 e DIAG selezionano MMU, CPU_FEROCEON e CPU_CACHE_VIVT. In Linux 6.12.119 `arch/arm/include/asm/cacheflush.h` collega `flush_cache_dup_mm()` alla manutenzione della cache dello spazio di indirizzamento con la condizione sulla maschera delle CPU. Nel disassemblato DIAG, `cpu_feroceon_switch_mm` chiama `__flush_whole_cache`. La prova misura l’intero percorso, senza isolare il costo di quel richiamo.

| Operazione | Ritorno al chiamante, µs | Fino a wait, µs |
| --- | ---: | ---: |
| fork | 148,438 | 476,310 |
| vfork | 68,860 | 103,198 |
| fork + exec | 148,020 | 1.307,450 |
| vfork + exec | 253,525 | 945,235 |
| posix_spawn | 346,828 | 1.064,605 |

Mediane fisiche di 20 misure per metodo dopo un riscaldamento ciascuno, in ordine alternato. 105 esiti regolari e ritiro della prova RAM verificato. Il figlio termina subito oppure esegue lo stesso ELF in modalità minima. Il ritorno al chiamante ha semantica diversa per `vfork`. Per confrontare i metodi usare la seconda colonna temporale. Moltiplicare questi tempi per 70 lascerebbe fuori il lavoro degli script, le verifiche di stato, i dati letti e la concorrenza.

### Quali osservazioni si possono anticipare?

Il prototipo sperimentale `sn-v4` anticipa solo le letture prive di lock dei servizi. Controlla di nuovo sotto `check.lock` arresto, stato storage, pubblicazioni e identità. Per la rete mantiene aperto il descrittore della configurazione e verifica anche una sostituzione atomica con contenuto identico. Il numero di thread NFSD e i listener vanno osservati al momento della decisione. Un PID vivo o un descrittore invariato non bastano. Prendere i lock dei servizi prima di `check.lock` permetterebbe a `quiesce` di passare mentre l’arresto del singolo servizio trova il proprio lock occupato.

Il controllo avviene nel residente per SMB, NFS, rTorrent, Observer e Discovery. Un risultato incerto passa una sola volta al percorso originale, conservando lo stesso lock del controllo. La shell mantiene contatori dei tentativi, recuperi e pubblicazioni. Il limite di un secondo invalida un esito tardivo. Un’attesa kernel non interrompibile può durare di più. Nel prototipo RAM il timer `sleep 15` resta un figlio distinto per consentire al custode di riconoscere senza ambiguità il sonno naturale. La versione di misura registra su FD7 motivo, maschera, ripiego, esito e tempi monotoni. Una consegna diagnostica mancante lascia una lacuna.

Nel guest ARM926 sulla root N256 le prove comprendono arresto durante la prelettura e durante un recupero già avviato, sostituzione della configurazione, scadenza, indisponibilità del canale diagnostico e rientro. Il primo riscontro fisico `observe` su `sn-v1` ha riconosciuto i cinque rami sani con maschera 31, senza sostituire il supervisore. Due tentativi precedenti si erano fermati prima del classificatore. Il secondo veto si riproduce con CONFIG_NAMESPACES disabilitato. La verifica corretta richiede l’identità del kernel previsto, radice e namespace di mount uguali e assenza coerente delle due voci PID. I 6 ms osservati riguardano il controllo del custode sul timer.

### Che cosa si vede nella famiglia termica?

La riduzione riusa le sole tracce esistenti. La radice identificata in precedenza come `thermal-checkpoint` ha 125 e 147 discendenti creati nelle due finestre. La famiglia totalizza 1.060,75 e 1.182,23 ms residui, di cui 39,73 e 50,09 nella radice. Dei sette cicli interamente visibili, tre da 12 nascite occupano circa 61–63 ms, tre da 22 circa 119–126 ms e uno da 79 circa 818 ms. Due rami asincroni più pesanti iniziano a distanza di 32,639 s. Il secondo attraversa il bordo di acquisizione. Il profilo è compatibile con il percorso periodico di pubblicazione dello stato storage. Mancano gli argomenti dei discendenti e un’identificazione contestuale della radice a ogni bordo.

Nella traccia LCD-EVENT sotto carico la famiglia si sovrappone a 50 intervalli oltre 2 ms, il ramo asincrono a 46. Con il ricevitore eseguibile i residui sono rispettivamente 482,07 e 357,29 ms. Il secondo è incluso nel primo. La sovrapposizione non assegna causalmente le pause. Restano invariati termica, SMART, allarmi e protezioni.

### Come si verifica la riduzione del riferimento?

Il deposito conserva il [metodo](evidence/opt-03/idle-v1/method.txt), le [fonti e le revisioni](evidence/opt-03/idle-v1/sources.json) e le [impronte](evidence/opt-03/idle-v1/SHA256SUMS.txt). Le [tracce anonime a riposo](evidence/opt-03/idle-v1/idle.json) alimentano la [riduzione per discendente](evidence/opt-03/idle-v1/report.json) e quella [della famiglia termica](evidence/opt-03/idle-v1/thermal.json). Per le creazioni di processo sono disponibili la [fixture BusyBox](evidence/opt-03/idle-v1/nofork.json), i [105 campioni sul Feroceon](evidence/opt-03/idle-v1/fork.txt) e le [statistiche](evidence/opt-03/idle-v1/fork.json). Il [manifesto del supervisore](evidence/opt-03/idle-v1/native.json) identifica la variante di misura della [regressione ARM926](evidence/opt-03/idle-v1/arm926.json).

```sh
d=wiki/docs/testing/evidence/opt-03/idle-v1
(cd "$d" && sha256sum -c SHA256SUMS.txt)
python3 -B tools/opt-03/idle_report.py
python3 -B tools/opt-03/thermal_idle.py
python3 -B tools/opt-03/native/bench.py "$d/fork.txt"
```


## Quanto assorbe la macchina a riposo?

Le finestre misurano il tempo CPU globale
sul TS-419P+. Si sommano i primi otto campi della riga aggregata di
`/proc/stat` e si sottraggono idle e iowait per calcolare i tick occupati.

| Immagine | Dashboard | Durata | Tick occupati / totali | CPU | Task creati |
|---|---|---:|---:|---:|---:|
| [P4 derivata](p4.md) | Chiusa | circa 300 s | 2.727 / 30.000 | 9,09% | 4.444 |
| Composizione 96 | Una scheda Panoramica visibile | 150,95 s | 1.533 / 15.093 | 10,16% | 2.376 |
| H3 con BBL-02 `bfbc1f3f` | Chiusa | 120,45 s | 692 / 12.045 | 5,75% | 1.099 |
| H3 1.91-rc2 con nuova gestione termica `67d1d758` | Chiusa | 120,60 s | 617 / 12.059 | 5,12% | 1.102 |
| H3 1.91-rc2 con nuova gestione termica `67d1d758` | Una scheda Panoramica visibile | 120,60 s | 660 / 12.059 | 5,47% | 1.097 |

Fra i riferimenti storici cambiano immagine, durata e modalità di acquisizione.
Le finestre S7 da
20 secondi isolano le famiglie dei processi e hanno un altro denominatore.
Il [campione SIM09](evidence/raid1-bbl-02/phy-v1/services.json) è in `final.closed`. Le [impronte](evidence/raid1-bbl-02/phy-v1/SHA256SUMS.txt) coprono l’estratto. Sottrarre il primo campione dall’ultimo per ciascun campo CPU e per `processes`. I cinque campioni distano circa 30 secondi. Il tempo di attività è espresso in centesimi di secondo. Entrambi i membri risultano in standby, senza incremento dei contatori di I/O o di iowait. La differenza di −3,345 punti percentuali rispetto alla P4 con dashboard chiusa riguarda l’intera composizione.

Su RC2, a dashboard chiusa, la CPU occupata è inferiore di 0,63 punti
percentuali rispetto a SIM09. Il confronto riguarda due composizioni
complete. Nella stessa sessione RC2 Panoramica aperta è a +0,36 punti
percentuali. La visibilità della scheda è attestata dall’operatore.
I cinque bordi di ciascuna finestra non hanno intercettato connessioni
web aperte e non misurano il numero di richieste della pagina.

Lo standby dei due dischi, i contatori a blocchi del RAID e dei membri,
le acquisizioni SMART e i risvegli sono rimasti invariati, anche durante
il passaggio fra le due finestre. Ciascun disco ha registrato quattro
sonde di alimentazione per finestra e una fra le due. Sia il campione
SMART sia l’ultimo I/O osservato erano ancora all’uptime di 1.552 secondi.
La differenza CPU riguarda questa coppia a riposo e comprende la
variabilità dei servizi periodici.

[Metodo RC2](evidence/opt-03/cpu-rc2-v1/METHOD.txt),
[campioni per il simulatore](evidence/opt-03/cpu-rc2-v1/samples.json),
[risultati per finestra](evidence/opt-03/cpu-rc2-v1/report.json),
[riscontri dischi](evidence/opt-03/cpu-rc2-v1/disks.json),
[fonti](evidence/opt-03/cpu-rc2-v1/sources.json) e
[impronte](evidence/opt-03/cpu-rc2-v1/SHA256SUMS.txt).

Il [metodo](evidence/opt-03/cpu-v1/METHOD.txt) collega i
[campioni storici](evidence/opt-03/cpu-v1/samples.json) ai
[risultati per finestra](evidence/opt-03/cpu-v1/report.json).
Il [manifesto](evidence/opt-03/cpu-v1/sources.json) e le
[impronte](evidence/opt-03/cpu-v1/SHA256SUMS.txt) permettono il riscontro.

## Il vantaggio resta includendo i figli e il rientro?

Su GE0 a riposo, a parità di DIAG v2, H3, HR disattivata e RX128, B ha sostituito in RAM un solo componente per volta. Le sei finestre da 20 s usano la maschera S7 e non hanno perso eventi. Per il monitor sono stati verificati UART, identità, timeout a 300 s e numero di watch. Per il supervisore sono stati verificati processo, lock e canale diagnostico. Ogni sessione si chiude con il rientro dell'originale e il ritiro del materiale di prova.

| Monitor | Risvegli | Distanze da 308 a 312 ms | Residuo monitor, ms | Residuo con figli, ms |
| --- | ---: | ---: | ---: | ---: |
| 300 ms riaperto | 80 · 80 | 63 · 62 | 102,75 · 102,96 | 140,68 · 141,23 |
| LCD-EVENT | 64 · 46 | 0 · 0 | 30,35 · 29,13 | 68,33 · 66,61 |

I risvegli totali scendono del **31,25%**. I 125 intervalli nella fascia dei 310 ms scompaiono, mentre si osservano 13 e 15 distanze fra 988 e 1.012 ms. La riconciliazione rimane attiva. Le quattro creazioni per finestra restano incluse nei tempi della famiglia. Lo stato luminoso non era attestato. Il criterio sui risvegli periodici è soddisfatto nelle due finestre senza ricavare una stima del risparmio a display spento.

| Supervisore | Creazioni per giro | Trascorso con avvio timer, ms | Residuo con avvio timer, ms |
| --- | ---: | ---: | ---: |
| Originale | 70 · 70 | 434,29 · 571,02 | 423,43 · 427,21 |
| C in RAM | 1 · 1 | 12,01 · 12,11 | 10,59 · 10,72 |

Il controllo in C dura 6,939 e 6,921 ms di orologio prima di creare il timer. Il tempo di esecuzione residuo con il timer scende di circa **97,5%**. Il custode conferma la stessa generazione del supervisore durante le acquisizioni e il ritorno alla shell alla scadenza del sonno. Tutte le quattro decisioni registrate riportano cinque rami sani e zero ripieghi. Due decisioni cadono interamente in S7. L'avvio e un altro controllo sono fuori dalle tracce. Il campione sano documenta il percorso breve. Le prove di anomalia e la precedenza dell'arresto restano prove funzionali offline.

Il [metodo](evidence/opt-03/ram-v1/method.txt), le [fonti](evidence/opt-03/ram-v1/sources.json) e le [impronte](evidence/opt-03/ram-v1/SHA256SUMS.txt) accompagnano le [tracce LCD](evidence/opt-03/ram-v1/lcd.json) e il [confronto dei risvegli](evidence/opt-03/ram-v1/lcd-report.json). Per il supervisore si possono riesaminare le [tracce S7](evidence/opt-03/ram-v1/native.json), la [sessione FD7](evidence/opt-03/ram-v1/session.json), le [decisioni entro finestra](evidence/opt-03/ram-v1/windows.json), i [ripieghi](evidence/opt-03/ram-v1/fallback.json) e il [tempo della famiglia](evidence/opt-03/ram-v1/native-report.json).

```sh
d=wiki/docs/testing/evidence/opt-03/ram-v1
(cd "$d" && sha256sum -c SHA256SUMS.txt)
python3 -B tools/opt-03/lcd_idle.py "$d/lcd.json"
python3 -B tools/opt-03/idle_report.py "$d/native.json" --markers "$d/windows.json"
python3 -B tools/opt-03/fallback.py "$d/native.json" --session "$d/session.json"
```

## Il percorso sano resta breve durante la ricezione?

**Sì, nei due cicli osservati con S7.** Con il supervisore in C la famiglia
occupa 10,86 ms di tempo residuo. Con LCD-EVENT attivo nello stesso turno
occupa 11,43 ms. Nel riferimento con la shell erano 440,87 e 441,45 ms.
I due cicli nuovi creano un figlio ciascuno, il timer, e completano i cinque
controlli. Nessun ripiego tra i sei marcatori registrati nelle due sessioni.
Il dato riguarda cicli sani e include solo la parte della famiglia osservata
nella ricezione. L’assenza di ripieghi in questo campione non ne stima la
frequenza in presenza di guasti.

B ha mantenuto configurazione, porta GE0 e dose di 256 MiB uguali. I tempi
di ogni controllo si confrontano con le consegne sul clock del NAS. Il
ricevitore è un processo distinto. Le righe FULL includono il confronto
integrale del contenuto e rimangono controlli di integrità separati.

| Configurazione | Ricezione | Cicli interi | MiB/s a regime | p95 / p99 / massimo, ms | Pause >2 ms | Eccesso, ms | Ritrasmissioni / DSACK |
| --- | --- | ---: | ---: | --- | ---: | ---: | ---: |
| C | COPY | 0 | 111,43 | 0,701 / 0,794 / 7,716 | 13 | 40,84 | 0 / 0 |
| C | COPY osservata | 1 | 110,43 | 0,698 / 0,769 / 9,805 | 15 | 47,99 | 1 / 1 |
| C | FULL | 0 | 77,11 | 1,224 / 1,412 / 9,724 | 18 | 34,31 | 2 / 2 |
| C e LCD-EVENT | COPY | 1 | 110,39 | 0,697 / 0,806 / 11,414 | 14 | 69,18 | 0 / 0 |
| C e LCD-EVENT | COPY osservata | 1 | 103,36 | 0,720 / 1,198 / 15,394 | 28 | 149,95 | 3 / 3 |
| C e LCD-EVENT | FULL | 0 | 75,08 | 1,173 / 1,303 / 11,371 | 20 | 103,24 | 12 / 12 |

Il primo controllo senza sonde del supervisore singolo è terminato prima
della ricezione. La sessione conserva la mancata coincidenza nel giudizio di
fase. Nella prova congiunta il primo invio è stato anticipato di un secondo.
I due giri durano 14,617 e 13,966 ms prima della creazione del timer. La
durata a calendario comprende le interruzioni del lavoro. Nella seconda
COPY della coppia la traccia contiene 40.549 eventi e nessuna perdita.
La durata aumenta di circa il 6,8% rispetto alla sola COPY senza sonde.
Manca un secondo controllo COPY senza sonde nello stesso turno. La misura
descrive il lavoro dei processi ma non permette di attribuire al monitor
il divario di banda o il cambiamento delle pause.

Il contatore MAC `rx_discard` aumenta di 3 nella prima COPY e di 1 nella
FULL con il solo supervisore. Nei tre passaggi combinati il delta è zero.
La coincidenza dei conteggi di ritrasmissioni e DSACK non identifica la
causa dei singoli eventi. Entrambi i controlli FULL verificano tutti i
byte. I custodi hanno verificato il rientro degli originali e il ritiro dei
file in RAM.

Il [replay](evidence/opt-03/load-v1/method.txt) legge le [acquisizioni
anonimizzate](evidence/opt-03/load-v1/ge0.json) e riproduce il
[rapporto](evidence/opt-03/load-v1/report.json) con durate cumulative,
eccessi, CPU e contatori dei due estremi. Sono disponibili le
[impronte](evidence/opt-03/load-v1/SHA256SUMS.txt).

## Che cosa contiene la radice candidata?

La radice USB di prova per H3 deriva dalla composizione N256. Cambiano
l’eseguibile A125, lo script Lua e il launcher del supervisore. Si aggiunge
un solo eseguibile statico ARM, privo dei marcatori FD7. L'ingresso
`run` del launcher avvia il supervisore nativo quando installato. Le
azioni di controllo e recupero restano disponibili nella shell.
Gli strumenti diagnostici e la variante a 500 ms restano nel laboratorio.
Il profilo ordinario conserva BusyBox e la configurazione termica.

Due generazioni della radice da 128 MiB danno lo stesso SHA-256,
`15f48fd4…`. Cambiano 402 blocchi, con 125 blocchi da 4 KiB e un inode
in più. L’immagine di partenza `809b8018…` è ricostruibile byte per
byte. I due avvii di soccorso ARM926 provano le sequenze N256 → OPT-03 →
N256 e OPT-03 → N256 → OPT-03. Le quattro scritture verificate preservano
p2 e le copie GPT. Ogni avvio respinge la firma errata e due tentativi
con p2 montata. Il test di avvio S58 sulla radice combinata verifica
l’esclusione del doppio worker, la manutenzione, la precedenza dello
shutdown e la ripresa della shell in assenza dell’eseguibile C.

Le [istruzioni di verifica](evidence/opt-03/composition-v1/method.txt),
il [manifesto delle prove](evidence/opt-03/composition-v1/composition.json)
e le [impronte](evidence/opt-03/composition-v1/SHA256SUMS.txt) documentano
le prove offline. Le immagini e le chiavi restano fuori dal repository.

### Il recupero conserva il limite dei tentativi?

Su ARM926 il supervisore S58 ha interagito con il launcher S55 di Observer
sulla radice OPT-03 in sola lettura. In assenza del volume di stato il
primo giro e il timer consumano due tentativi. Il saldo resta invariato
durante la manutenzione. Alla ripresa viene addebitato il terzo tentativo
e quello successivo viene respinto. Lo stop del servizio ritira intento
e contatore. Dopo l'arresto del worker è stato verificato anche il ritorno
alla shell. Il caso copre il recupero su errore. L'avvio riuscito di
Observer e l'accessibilità dei servizi sulla macchina fisica richiedono
la verifica finale sulla candidata ordinaria.

Sono disponibili il [metodo](evidence/opt-03/service-v1/METHOD.txt),
il [confronto dei consumatori](evidence/opt-03/service-v1/consumers.json),
il [riscontro ARM926](evidence/opt-03/service-v1/report.json) e
le [impronte](evidence/opt-03/service-v1/SHA256SUMS.txt).

La regressione locale del recupero usa una directory di esecuzione
simulata con modo `0755`, come al boot, dentro una directory temporanea
privata. Con `umask 077` il test in precedenza creava la directory interna
con modo `0700` e il supervisore la respingeva correttamente. Il test
imposta ora il modo esplicito, lasciando intatte le verifiche di produzione.
Dalla radice del progetto si possono ripetere entrambi i casi.

```sh
(umask 077 && python3 -B buildroot/full-system/test-service-supervision.py)
(umask 022 && python3 -B buildroot/full-system/test-service-supervision.py)
```

## Come segnala il pannello A125 le copie a rischio?

**1.91 installata, allarmi riprodotti in laboratorio.** Il monitor usa il singolo avviso
attivo già scelto da RAID1-BBL-01. Il codice si riferisce all’intero
specchio, quindi il pannello non attribuisce il problema a una baia.
La seconda riga conserva la presa visione con entrambi i tasti.

| Evento attivo v2 | Titolo sul pannello | Significato |
|---|---|---|
| `raid-bbl` | Copia a rischio | Il controllo segnala un rischio per la ridondanza. |
| `raid-bbl-overlap` | Rischio 2 copie | Le aree segnalate sui due membri si sovrappongono. |
| `raid-bbl-unknown` | Verifica copie | Serve una verifica. Lo stato delle copie è incerto. |

I titoli occupano al massimo 15 caratteri su 16. L’avviso chiuso
scompare e la vecchia cronologia v1 non lo riattiva. Restano prioritarie
le condizioni termiche, la ventola e l’arresto. Cambia solo la presentazione
Lua, senza nuovi temporizzatori, processi o letture dei dischi.

Sul file system BBL `16245267` due composizioni indipendenti con la
stessa ricetta hanno dato la stessa p1 `2dbe2c52`. Cambiano sei blocchi
da 4 KiB e un solo file su 1.625 voci. Il test G13 su ARM926 con dischi
sintetici ha riconosciuto i 1.920 settori a rischio anche dopo il riavvio,
poi il ripristino. Le nove osservazioni coincidono con la base. I difetti
iniettati restano confinati al laboratorio. Sul NAS occorrono ancora il
controllo del pannello, l’assenza di falsi allarmi sul QNAP senza BBL,
la misura a riposo e la prova di ritorno. Ripetere G13 se cambia la p1.

### Come ripetere la verifica LCD e G13?

Il [manifesto](evidence/opt-03/lcd-bbl-v1/manifest.json) identifica
sorgenti e immagini. Con la ricetta B2 di `tools/opt-03/lcd/README.md`
eseguire `test-mirror.lua` sul profilo attuale con Lua host e ARM.
Usare `test-lcd-phase.py --replay-b2 DIR --qemu EMU` con i due Qcontrol
B2 e qemu-arm. L’orologio simulato deve avanzare anche sull’allarme
futuro, mantenendo la retroilluminazione configurata a 300 secondi.
Sono disponibili gli [esiti Lua](evidence/opt-03/lcd-bbl-v1/mirror-results.txt)
e la [prova seriale](evidence/opt-03/lcd-bbl-v1/serial.txt).

L’[adattatore](evidence/opt-03/lcd-bbl-v1/layer.py) riceve nell’ordine
il checkout, la directory `tools/raid1-bbl-01` di C al commit indicato,
il deposito H3, la directory con p1 e manifesto BBL e una destinazione
nuova. Eseguirlo due volte, confrontare immagine e manifesto, quindi
usare `g13.py` di C sulla p1 prodotta. Confrontare stati, settori e
codici nei [risultati G13](evidence/opt-03/lcd-bbl-v1/g13.json).
I digest delle console dipendono dalla singola esecuzione. Le immagini
e le console integrali richiedono l’archivio privato DIAG-V3-PHY di A.
Controllare le [impronte degli allegati](evidence/opt-03/lcd-bbl-v1/SHA256SUMS.txt).
