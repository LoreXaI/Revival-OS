# SYS-01 · Quanto costa sorvegliare il NAS?

**Ricerca su base 1.91 r5.** Il controllo web autonomo e quello termico possono creare meno processi per giro. Nel guest, però, la fase delle verifiche cambia e alcuni campionamenti incontrano più spesso un lock occupato. **Entrambe le modifiche restano sperimentali.** Sul NAS è stata verificata la sola [correzione di sincronizzazione](https://github.com/LoreXaI/Revival-OS/blob/e7fc907e0dbbcfcca27256e5a6f19b7016e2a3ad/wiki/docs/testing/sys-01-functional.md#verifica-sul-nas). Il risparmio di CPU sul Kirkwood resta da misurare.

[Collaudi](index.md) · [Termica](../domains/thermal.md) · [Dashboard](../domains/dashboard.md) · [Copertura ETH-06](https://github.com/LoreXaI/Revival-OS/blob/experimental/kirkwood-sim/wiki/docs/testing/eth06-coverage.md)

## Riferimento con il solo fix storage

Il ramo [candidate/1.91](https://github.com/LoreXaI/Revival-OS/commit/e7fc907e0dbbcfcca27256e5a6f19b7016e2a3ad) integra la correzione funzionale verificata sul NAS. Le varianti di costo dei servizi e il riuso dello standby restano esperimenti. Il confronto seguente precede ogni loro applicazione alla candidata.

Quattro avvii di 300 s in QK-01 usano la stessa configurazione dei servizi autonomi con due risposte ATA sintetiche di standby. Il carico concorrente lavora in RAM su 128 KiB per 2.900 cicli, uno ogni 100 ms dal quinto secondo. La finestra comprende il riscaldamento del processo concorrente. Il ritorno e il conteggio dei cicli attestano il lavoro, la somma periodica non è una prova di integrità. [Confronto nel simulatore](evidence/sys-01/standby-v1/baseline.json) e [classificazione degli avvii](evidence/sys-01/standby-v1/stages.json).

| Stato del guest | Task complessivi | Task salute, eventi e supervisione | Tempo CPU guest degli stessi alberi |
|---|---:|---:|---:|
| Base a riposo | 8.885 | 2.106 | 28,100 s |
| Solo fix a riposo | 8.791 | 2.048 | 27,790 s |
| Base sotto carico | 8.641 | 2.072 | 27,975 s |
| Solo fix sotto carico | 8.650 | 2.014 | 27,438 s |

L’unità è l’albero di servizio osservato dallo scheduler. I tempi comprendono gli intervalli contabilizzati ai cambi di contesto nel guest. Le coppie hanno la stessa domanda nominale. In entrambe il fix riduce di 20 le creazioni attribuite a storage-health e di 58 quelle del gruppo complessivo. Sotto carico un ciclo su 2.900 supera 100 ms con il fix (100,299 ms), nessuno nella base. Una replica per cella lascia aperta la variabilità. Questi numeri non misurano il risparmio CPU sul Kirkwood.

Ogni finestra contiene nove pubblicazioni termiche e una cron. Altre quattro chiamate provengono da storage-events. In ciascun avvio storico una quinta chiamata events incontra il secondo flock fallito e il padre restituisce zero. L’errore interno non si ricava da quel codice. Con il fix si leggono 14 ricevute e una contesa esplicita sul lock RAID prima dell’ammissione. Il campione impedito non è recuperabile. Nel riferimento storico il ritorno zero del valutatore non attesta l’elaborazione. Queste coppie non isolano il prezzo marginale delle ricevute e non dimostrano un recupero da coda sotto carico.

### Cosa resta del confronto fra i servizi

Il [riesame delle attivazioni](https://github.com/LoreXaI/Revival-OS/blob/38a592bcf9a2a603e1003da78fc4f098714ddd51/wiki/docs/testing/eth06.md#verifica-dei-58-task-e-delle-scadenze) attribuisce 24 delle 58 creazioni in meno al cambio di percorso. Si evitano 14 figli con `exec` e 10 invocazioni di `mv` con la pubblicazione affidata al valutatore. Le altre 34 corrispondono a una verifica kernel rinviata a 59 s su una scadenza di 60 s. Il confronto a parità di lavoro deve escludere questo secondo contributo. La [quiete fisica](https://github.com/LoreXaI/Revival-OS/blob/38a592bcf9a2a603e1003da78fc4f098714ddd51/wiki/docs/testing/eth06.md#quiete-fisica-del-solo-fix-e-costo-delle-chiamate) è descrittiva. Il [GET interrotto](https://github.com/LoreXaI/Revival-OS/blob/38a592bcf9a2a603e1003da78fc4f098714ddd51/wiki/docs/testing/eth06.md#guardiano-c-su-h3-e-finestra-sotto-carico) non consente ancora di quantificare il costo sotto carico.

Il [prototipo SATA-02](https://github.com/LoreXaI/Revival-OS/blob/38a592bcf9a2a603e1003da78fc4f098714ddd51/wiki/docs/testing/eth06.md#risveglio-attraverso-uno-stato-ata-incerto) recupera in laboratorio una transizione tra due stati energetici confermati. Il riuso dello standby esaminato qui sotto riguarda invece il costo dei campionamenti durante l'inattività.

## Standby confermato nel guest

Il [confronto di sei avvii](evidence/sys-01/standby-v1/mix.json) lascia cron completo e controlla la richiesta termica dopo i due lock. Solo nel guest si ammette una singola riutilizzazione della stessa coppia di conferme. Il percorso rapido controlla identità, contatori, RAID, manutenzione, ricevuta corrente e stato delle protezioni. Non scrive una nuova generazione e non ringiovanisce dati. La regola riconosce esclusivamente la topologia sintetica nota, con contatori iniziali nulli e policy disarmata. Un dato sconosciuto sulla potenza impone il percorso intero.

| Finestra di riuso | Task in 300 s, A / B | Riusi A / B | Risposte energetiche nella finestra | Età massima della pubblicazione vista dal controllo termico |
|---|---:|---:|---:|---:|
| Nessuna scorciatoia | 8.791 / 8.827 | 0 / 0 | 18 / 18 | 32 s |
| Inferiore a 15 s | 8.630 / 8.708 | 1 / 1 | 16 / 16 | 62 s |
| Inferiore a 35 s | 8.318 / 8.478 | 5 / 5 | 10 / 12 | 63 s |

La finestra da 15 s conserva il limite originario per il riuso energetico. Una contesa RAID e un avvio troncato per replica impediscono di attribuirle l’intera differenza. A 35 s il risparmio osservato è di 473 e 349 creazioni. Un riuso richiede sei task nell’albero della chiamata contro 97 per una pubblicazione che riusa già la lettura energetica o 111 con i due controlli. Nei sei casi non compaiono scadenze delle ricevute o fallback termici. Il massimo intervallo fra azioni PIC, inclusi i bordi, è 6,461 s. Le due repliche a 35 s arrivano a intervalli di 62,70 e 63,73 s fra risposte energetiche. Il limite di 35 s riguarda l’età al riuso e non fissa una scadenza indipendente.

Nelle [transizioni verificate](evidence/sys-01/standby-v1/transition.json) compaiono [due risvegli concorrenti](evidence/sys-01/standby-v1/probe5.txt), [manutenzione, sostituzione, attività MD, stato incerto e variazione silente](evidence/sys-01/standby-v1/probe6.txt). Quando cambia solo la risposta ATA, l’intervallo osservato fra due risposte è 59,63 s. Il primo controllo leggero non vede il cambiamento. Il percorso completo conserva a sua volta la deduplicazione energetica sotto 15 s. La [prova di contesa](evidence/sys-01/standby-v1/probe7.txt) restituisce 75 sul lock, conserva il vecchio timestamp, accetta l’età sintetica di 75 s, rifiuta 76 s e richiede ventilazione massima. Dopo il rilascio riprende il campionamento. Le soglie sono ingressi della funzione di decisione, senza attuazione fisica.

**Decisione.** Non promuovere il riuso diradato. Serve una scadenza di riconferma indipendente anche nelle contese. Il confronto non modifica curva, driver, servizi residenti o configurazione H3. Il modello delle notifiche del block layer resta separato. Per la riproduzione consultare il [manifesto](evidence/sys-01/standby-v1/manifest.json) e le [impronte](evidence/sys-01/standby-v1/SHA256SUMS.txt). Restano esclusi la prima coppia con indirizzo del guest non sostituito e servizio SSH terminato, tre diagnosi con risposta ATA simulata incompleta e la prima variante di parsing che non riconosceva il prefisso di capacità. Il confronto finale usa solo avvii completi.

## Connessioni HTTPS della dashboard

**Variante autonoma di laboratorio.** Il limite rimane di otto connessioni per processo lighttpd. Non coincide con il numero di persone connesse. Un solo Firefox ha usato fino a sei connessioni per la pagina e le API. Le prove in questa sezione usano server e modulo TLS ARM della p1 `f84e7320` in isolamento, certificati effimeri, contenuti statici e una sessione applicativa simulata. I risultati riguardano il riuso e la disponibilità degli slot. Il costo dei CGI e il risparmio di CPU sul Kirkwood restano da misurare. La configurazione della candidata è invariata.

### Perché cinque richieste possono avere costi diversi

- Il [collector di convivenza](https://github.com/LoreXaI/Revival-OS/blob/4d574f176dce5f70105aba4532b3e508d327da7f/wiki/docs/testing/evidence/eth06/app-standby-v2/collector.json) usa cinque processi curl distinti. Interroga sempre `/api/telemetry?workload=1`, a partire da circa 150 ms, a 1 Hz senza sovrapposizioni. La quarta risposta supera il secondo e il collector salta una scadenza. La sessione applicativa resta la stessa. [curl non conserva il pool tra processi separati](https://curl.se/docs/manpage.html). Sul NAS sono dedotte cinque nuove connessioni e negoziazioni. I log storici non permettono di contarne direttamente i messaggi TLS o distinguere la ripresa.
- Nella [controprova ARM](evidence/sys-01/web-keepalive-v1/collector-arm.json) cinque invocazioni hanno prodotto cinque connessioni, cinque ClientHello, cinque ServerHello e cinque messaggi Certificate. Con lo stesso URL in un'unica invocazione a 1 Hz, le prime cinque richieste usano un solo socket. La settima apre il secondo. Il campo `reported_resume` conta i messaggi client di tentato riuso di una sessione. Non dimostra l'accettazione del server. Il client isolato che ha offerto h2 e HTTP/1.1 ha negoziato HTTP/1.1.
- Nel [frontend r5](https://github.com/LoreXaI/Revival-OS/blob/e7fc907/ui/phase4/observer.js#L1774-L1815) la telemetria segue la vista, senza sovrapposizioni. Il periodo nominale è di 15 s dall'avvio della richiesta. La vista manutenzione chiede il dettaglio workload quando disponibile. La scheda nascosta sospende il ciclo. Navigazione, altri servizi e azioni dell'utente possono generare ulteriori richieste. Una finestra breve a pagina stabile può contenere zero o un aggiornamento automatico. Il rapporto 15 a 1 fra le frequenze nominali non stima il lavoro totale.
- Nel [template r5](https://github.com/LoreXaI/Revival-OS/blob/e7fc907/buildroot/package/revival-lan-observer/lighttpd.conf#L5-L10), `max-read-idle` e `max-write-idle` valgono 10 s. Il tempo di attesa fra richieste è un parametro separato, [5 s per impostazione predefinita](https://github.com/lighttpd/lighttpd1.4/blob/lighttpd-1.4.81/src/configfile.c). Nell'isolamento ARM si osserva EOF dopo circa 6 s. Il limite configurato di 5 richieste consente la prima più cinque riusi, coerentemente con il [confronto stretto nel percorso HTTP/1.1](https://github.com/lighttpd/lighttpd1.4/blob/lighttpd-1.4.81/src/h1.c). Il server decide se conservare la connessione in base alla richiesta appena servita.

### Telemetria a 15 secondi e connessioni del browser

Firefox 162.0 ha eseguito gli asset della p1. Il [controllo sintetico](evidence/sys-01/web-keepalive-v1/browser-control.json) usa un server Python con limite di cinque richieste totali, differente dal conteggio HTTP/1.1 di lighttpd. L'intervallo di 15 s ha richiesto una riapertura con inattività massima di 5 s e consentito il riuso a 25 s. I clic ravvicinati mostrano che `cache: "no-store"` lascia possibile il riuso.

Nel [confronto con lighttpd ARM](evidence/sys-01/web-keepalive-v1/browser-arm.json) le tre osservazioni contano i socket stabiliti del listener a circa 1, 10 e 16 s. Un secondo listener con lo stesso profilo ha ricevuto due richieste di controllo distanziate di 15 s. I tempi di connessione di Resource Timing riguardano la seconda richiesta. Il numero di connessioni all'apertura varia anche per il caricamento di asset in parallelo.

| Profilo con limite 5 | Socket dashboard | Socket controllo | Connessione telemetria / controllo |
|---|---|---|---|
| Predefinito | 6 / 0 / 1 | 1 / 0 / 1 | 5 / 4 ms |
| Globale 20 s | 6 / 6 / 6 | 1 / 1 / 1 | 0 / 0 ms |
| Solo telemetria 20 s | 5 / 1 / 1 | 1 / 0 / 1 | 0 / 5 ms |

Il socket superstite del terzo profilo mantiene la stessa identità. Il controllo riapre la connessione. Un socket preservato dopo la telemetria può essere riutilizzato per un altro URL dello stesso servizio. La condizione sull'URL non riserva uno slot.

### Limite delle richieste e memoria

In [QEMU ARM926 di sistema](evidence/sys-01/web-keepalive-v1/memory.json) ogni variante usa un nuovo processo con otto slot, inattività globale di 20 s, 132 GET sequenziali su payload statico di tre byte, poi otto collegamenti TLS simultanei. Memoria rilevata sul PID ARM del server. I processi condividono librerie con il client nel guest. Le 52 aperture TLS 1.3 comprendono le 24 dei gruppi simultanei.

| Limite configurato | Aperture per 132 GET | RSS dopo i GET | RSS con 8 collegamenti | Incremento PSS |
|---|---:|---:|---:|---:|
| 5 | 22 | 6.924 KiB | 7.024 KiB | 100 KiB |
| 32 | 4 | 6.904 KiB | 7.016 KiB | 112 KiB |
| 128 | 2 | 6.892 KiB | 7.008 KiB | 116 KiB |

Le connessioni stabilite scendono da otto a zero e i descrittori da 16 a 8. A 300 ms dal rilascio RSS e PSS sono ancora al picco. Un solo passaggio in ordine fisso non dimostra perdite di memoria o differenze stabili fra limiti. I 132 GET ravvicinati isolano il contatore di richieste. Non rappresentano 132 periodi di telemetria. Il [controllo in QEMU user](evidence/sys-01/web-keepalive-v1/limits.json) riproduce 22, 4 e 2 aperture. I suoi valori di memoria riguardano il processo emulatore sull'host.

### Concorrenza e disponibilità del servizio

Nella [prova di saturazione](evidence/sys-01/web-keepalive-v1/slots.json) ogni processo ha servito otto richieste su connessioni distinte. Il nono client ha poi iniziato una connessione fino al termine della negoziazione TLS. Nei casi con otto socket ancora aperti il primo è stato riusato a 15 s. Le misure includono la sospensione dell'accettazione di nuove connessioni da parte del server, il rilascio degli slot e la stretta di mano. Non sono letture dirette della direttiva di timeout.

| Inattività, limite 5 | 4 telemetria + 4 altri URL | 8 telemetrie |
|---|---:|---:|
| Predefinita | 8,01 s | 8,01 s |
| 20 s globali | 27,02 s | 27,02 s |
| 20 s solo telemetria | 8,01 s | 27,02 s |

La condizione sull'URL lascia scadere gli altri quattro collegamenti nel caso misto. Se tutte le connessioni servono la telemetria, anche la variante circoscritta può far attendere il nono client. A 20 s globali l'attesa resta circa 27 s per tutti e tre i limiti con quattro aggiornamenti al quindicesimo secondo. Le aperture evitate non garantiscono disponibilità ai nuovi utenti.


### Quale variante conservare?

Con limite 128, il [browser reale sul server emulato](evidence/sys-01/web-keepalive-v1/browser128.json) ha aggiornato la vista dopo circa 15 s. Le due varianti selettive hanno lasciato un solo socket aperto fra gli aggiornamenti. Il controllo su un altro listener con identica politica ha riaperto la connessione. Nella [prova concorrente separata](evidence/sys-01/web-keepalive-v1/profiles128.json) quattro dei primi otto client hanno riutilizzato a 15 s le connessioni ancora aperte. Le ultime due colonne indicano il tempo per connettere il nono client, TLS compreso.

| Inattività generale / telemetria | Socket della pagina a 1 / 10 / 16 s | Nuova connessione al secondo aggiornamento | Misto | Tutti telemetria |
|---|---|---|---:|---:|
| 5 / 5 s | 6 / 0 / 1 | Sì | 10,006 s | 10,006 s |
| 5 / 20 s | 6 / 1 / 1 | No | 10,006 s | 27,020 s |
| 5 / 17 s | 6 / 1 / 1 | No | 10,006 s | 24,016 s |

Conservare **128 e 17 s solo dopo telemetria** come variante sperimentale. Offre 2 s nominali oltre il periodo di aggiornamento e in questa prova riduce l'attesa peggiore di circa 3 s rispetto a 20 s. Rimane il rischio di indisponibilità per un nuovo utente quando tutti gli slot sono occupati da telemetria. Il tempo del nono client supera anche la scadenza ordinaria della fetch di telemetria. Il limite di 128 è stato provato su richieste consecutive e su due aggiornamenti reali del browser. Non si presume che un browser mantenga un socket per 129 aggiornamenti a distanza di 15 s.

I due esperimenti di saturazione sono distinti. I tempi fra serie con metodologia e fase diverse non isolano l'effetto del limite di richieste. Ogni esecuzione è preliminare. Nessuna promozione del timeout globale. Lo stress storico con processi curl distinti continuerebbe a pagare l'apertura a ogni chiamata anche con la variante.

Il [generatore sperimentale](https://github.com/LoreXaI/Revival-OS/blob/experimental/sys-01/tools/sys-01/web-keepalive/variant.py) scrive il template su stdout senza aggiornare l'immagine o avviare servizi. [Impronte dei template](evidence/sys-01/web-keepalive-v1/templates.json) · [Manifesto e verifica](evidence/sys-01/web-keepalive-v1/manifest.json) · [Impronte degli allegati](evidence/sys-01/web-keepalive-v1/SHA256SUMS.txt).

## Telemetria CGI in ARM926

**Con le cache e `workload=1`, il percorso attuale crea 30 task per richiesta. Il prototipo ne crea 3.** Il numero di connessioni HTTPS è una variabile indipendente. In entrambi i casi cinque richieste sulla stessa connessione hanno richiesto un handshake, cinque aperture separate ne hanno richiesti cinque.

La [patch sperimentale](https://github.com/LoreXaI/Revival-OS/blob/experimental/sys-01/tools/sys-01/telemetry-cgi/telemetry.patch) aggiunge `--cgi` a `revival-telemetry`. La build ordinaria resta invariata. Un piccolo avviatore restituisce 405 per il metodo errato e 503 se manca l'eseguibile. Il processo C gestisce le cache e compone la risposta. Un figlio campiona con le scadenze precedenti, TERM a 3 s e KILL dopo 1 s di grazia. Il genitore lo raccoglie prima della pubblicazione. Queste scadenze riguardano il campionatore, la durata HTTP comprende anche avvio e invio.

### Quanto lavoro comportano le cache?

QK-01 ha usato un core ARM926, 256 MiB e Linux 6.12.119 con TCG e `icount shift=3`. La base è la p1 `f84e7320` con BusyBox e avvio strumentato. I [144 campioni T0 e T1 riassunti per percorso](evidence/sys-01/telemetry-v1/direct.json) coprono due versioni e sei casi in ordine fisso, con dodici ripetizioni per caso. Tutte le risposte hanno superato i controlli JSON. I task includono il processo iniziale. Le due colonne temporali riportano mediane in millisecondi del guest, nell'ordine originale → prototipo.

| Caso | Task | Exec riusciti | CPU totale | Durata |
|---|---:|---:|---:|---:|
| T0, comando diretto | 1 → 1 | 1 → 1 | 10,592 → 10,877 | 11,199 → 11,547 |
| T1, cache assenti | 11 → 3 | 4 → 2 | 92,096 → 28,117 | 91,818 → 28,809 |
| T1, assenti e workload | 12 → 3 | 4 → 2 | 96,493 → 27,669 | 96,182 → 28,348 |
| T1, cinque cache | 26 → 3 | 19 → 2 | 302,893 → 28,010 | 303,882 → 28,717 |
| T1, cache e workload | 30 → 3 | 22 → 2 | 343,932 → 28,253 | 345,603 → 28,904 |
| T1, anche allarme visibile | 30 → 3 | 22 → 2 | 350,275 → 28,399 | 351,227 → 29,056 |

La durata termina alla raccolta del processo principale. La CPU da `wait4` comprende anche i figli e l'eventuale orfano del timeout, uno per CGI originale e zero nella variante. Per cache e workload le mediane utente e sistema passano rispettivamente da 122,974 e 217,765 ms a 9,684 e 18,617 ms. La mediana del totale è calcolata sui totali delle singole richieste. Il massimo RSS per processo, in mediana, passa da 1.926 a 1.660 KiB. Resta da misurare il picco aggregato con richieste concorrenti e un'area condivisa anonima di 1 MiB virtuale per richiesta.

### Quanto lavoro comportano le connessioni?

Il [confronto T2–T5](evidence/sys-01/telemetry-v1/https.json) usa due avvii indipendenti in RAM, uno per versione, su loopback senza interfacce fisiche. Ogni gruppo riparte con un server lighttpd e cinque GET consecutivi. Sono 40 risposte HTTP 200. Client e server condividono il core. HTTP/1.1 e TLS 1.3 sono verificati, con zero riprese TLS. Il CGI con `workload=1` usa sei cache e l'allarme sintetici. Il riferimento statico è di dimensione simile. La sequenza senza pause misura le aperture, senza riprodurre la cadenza del browser.

| Cinque GET | Handshake | Task globali | Tick server e figli | Durata guest in ms |
|---|---:|---:|---:|---:|
| T2, statico persistente | 1 | 0 → 0 | 5 → 5 | 222,335 → 222,360 |
| T3, statico con nuove connessioni | 5 | 0 → 0 | 17 → 17 | 631,262 → 631,265 |
| T4, CGI persistente | 1 | 150 → 15 | 184 → 16 | 1.964,795 → 273,286 |
| T5, CGI con nuove connessioni | 5 | 150 → 15 | 196 → 31 | 2.442,671 → 766,896 |

T3 rispetto a T2 aggiunge 12 tick per il percorso completo delle quattro connessioni aggiuntive, inclusa la gestione TCP. Il confronto CGI a trasporto invariato mostra una riduzione anche con un solo handshake. I task T2–T5 derivano dal contatore globale del guest. I tick a 100 Hz includono server e figli raccolti, con 300 ms di assestamento al bordo finale. I cinque orfani in T4 e i cinque in T5 della versione originale sono contabilizzati separatamente. La memoria a connessioni chiuse riguarda solo il server. Una sola serie per versione non misura la dispersione. Nessuna conversione dei tempi in CPU fisica o beneficio Samba.

### Come ripetere le verifiche?

Dalla radice del ramo sperimentale usare una directory temporanea privata e scrivibile. Servono un compilatore C con glibc e GNU ld, BusyBox ash, GNU coreutils, patch e Python 3.

```sh
sh tools/sys-01/telemetry-cgi/replay.sh .
python3 -B tools/sys-01/telemetry-cgi/verify.py
```

Impostare `TMPDIR` prima del replay. Il primo comando applica la patch a una copia temporanea dei sorgenti identificati. Sono passati 62 casi CGI, di cui 53 con confronto byte per byte, e sei prove dell'avviatore. Il secondo verifica i riepiloghi e i legami fra gli ELF e gli script delle due prove. Per rigenerare i dati dei guest servono le immagini e le tracce private. [Manifesto](evidence/sys-01/telemetry-v1/manifest.json) e [impronte](evidence/sys-01/telemetry-v1/SHA256SUMS.txt) identificano l'estratto pubblico.

Per ora conviene conservare il prototipo separato. I controlli delle cache usano descrittori, identità, proprietà, permessi, tipo, collegamenti e limiti di dimensione. Una cache indisponibile o non ammessa produce `null`. Si verifica l'involucro JSON dei produttori fidati, senza validare l'intera struttura interna. I test CGI diretti come 1002:1001 escludono `web-session.cgi` e il broker. La verifica autenticata di F3 completa queste prove nel guest. La convivenza con Samba resta da misurare sul dispositivo. Distribuire e ripristinare insieme avviatore ed ELF, perché la versione precedente rifiuta la nuova modalità. Campionamento rapido e grafici restano nella lista dei lavori futuri.

### F3 · Telemetria autenticata e ripristino

**Nel guest ARM926 le 52 richieste HTTPS hanno restituito gli esiti attesi.** Con la stessa p1 in snapshot, il servizio viene arrestato fra le fasi. I file sperimentali sono montati temporaneamente. Ogni avvio usa il percorso nativo di sessione, il broker, TLS verificato e account sintetici con ruoli distinti. La prova iniziale da 32 richieste è esclusa dal conteggio.

| Fase | Risultato per l’amministratore |
|---|---|
| CGI originale | Risposte ordinarie e con `workload=1` valide |
| Avviatore e binario C | Stessa struttura e stessi 13 campi stabili |
| Binario non eseguibile | HTTP 503 |
| Nuovo avviatore e vecchio binario | HTTP 503 |
| Ripristino della coppia originale | Ripetute con successo le verifiche iniziali |

Fra i 32 successi figurano 20 operazioni di sessione e 12 risposte di telemetria, inclusi allarmi e cache sintetiche. Tre query errate ricevono 400. I 15 rifiuti 401 coprono accesso anonimo, uscita dalla sessione e utente autenticato senza ruolo amministrativo. Nelle tre fasi sane due client partono insieme. Il test non misura la sovrapposizione interna dei CGI. Tutti gli avvii riportano lo stesso avviso di lighttpd sulla direttiva ignorata `dir-listing.activate`. Il ripristino riguarda i due file nel guest, senza aggiornamento dell’immagine di produzione.

Il [verificatore](https://github.com/LoreXaI/Revival-OS/blob/experimental/sys-01/tools/sys-01/telemetry-cgi/verify-auth.py) ricostruisce i manifesti delle cinque fasi e controlla la sequenza degli esiti. La verifica integrale dei corpi resta nei verbali privati. [Estratto](evidence/sys-01/telemetry-f3-v1/public.json) · [Manifesto e comando](evidence/sys-01/telemetry-f3-v1/manifest.json) · [Impronte](evidence/sys-01/telemetry-f3-v1/SHA256SUMS.txt)

**Decisione per ETH-06 F3.** Dopo il confronto direct e la decisione sul riuso socket, alternare originale e C sul NAS a ordine invertito. Tenere fissi Samba, guardiano, cifratura, file RAM, stato dei dischi, configurazione HTTPS e richiesta della stessa vista. Conservare separatamente il browser a 15 secondi e il carico storico di una nuova connessione al secondo. Registrare anche il numero di richieste effettivamente sovrapposte ai GET e il riuso delle connessioni. Un GET senza aggiornamento non stima il costo del CGI.

Per ciascuna condizione conservare CPU globale e del worker, task creati sul NAS, memoria disponibile e dei processi osservabili, esiti e latenze della dashboard, throughput, pause fra le consegne SMB e ritrasmissioni. Distinguere i contatori globali dal lavoro attribuibile ai processi. Verificare anche sul dispositivo rifiuti, protezioni e ritorno alla coppia originale. Proporre la promozione soltanto dopo un beneficio ripetibile senza regressioni di servizio. Il risparmio di task nel guest da solo non decide.

## Quale configurazione è in uso?

B ha verificato una volta i metadati in RAM, sullo stesso avvio H3/S1 della quiete ordinaria. Il lanciatore web autonomo controllava due server lighttpd, con stato operativo e marcatore TLS presente. Il controllo termico era adattivo, con pannello pronto, PIC campionato e controllo del pulsante attivo. Erano presenti il supervisore, Avahi, wsdd2 e crond. Entrambi i dischi erano in standby. Nessuna lettura dei dati, nessun risveglio richiesto.

La configurazione osservata dà priorità allo scenario autonomo della [prima serie QK-01](https://github.com/LoreXaI/Revival-OS/blob/0c2a6be14bf2f991424fbe4a4b9aa10aad275def/wiki/docs/testing/eth06.md#quiete-dei-servizi-r5-in-qemu). In quel guest abbiamo contato 8.858 creazioni in 300 s, circa 29,53/s. Il NAS aveva registrato 222 creazioni in 8 s, circa 27,75/s, poi 129 in 3 s. Una lettura successiva e due frequenze vicine non ricostruiscono la genealogia dei processi nella finestra fisica.

## Qualifica delle due modifiche sulla base funzionale

**Esito operativo.** Il costo in creazioni per ciclo completo si riduce anche dopo la [correzione delle protezioni](https://github.com/LoreXaI/Revival-OS/blob/907ded8e293361b432e8e4749ccc7024f9422d8b/wiki/docs/testing/sys-01-functional.md). Il numero di controlli eseguiti cambia con il calendario. Teniamo separati i due interventi e sospendiamo la promozione prestazionale. La prima verifica da fare sul prodotto è il solo intervento web a parità di percorsi esercitati. Il numero di task non dà la CPU liberata.

### Dodici avvii di 300 secondi

Ogni cella rappresenta un avvio ARM926 con servizi autonomi, PIC simulato e SoC a 36 °C. Gli orologi iniziali del guest hanno secondi 28, 45 e 30 rispettivamente per near, offset e standby. I primi due profili simulano dischi attivi. Cambiano anche le fasi relative dei servizi. Il confronto con standby non isola l'effetto della rotazione. La [distinta degli ingressi](evidence/sys-01/operational-v1/parity.json) confronta i nove file della nuova p1 con le copie di prova. Il campionatore contiene marcatori aggiuntivi. I due profili ottimizzati modificano anche le rispettive librerie web e termiche.

I [risultati per finestra](evidence/sys-01/operational-v1/integrated.json) usano i marcatori di apertura e chiusura del guest. I giri web e PIC sono interi. Le tre colonne successive riguardano il solo campionatore chiamato da cron e termica. Le consegne sono pubblicazioni con riscontro dello stesso istante di ingresso. Le contese precedono il campionamento. I troncamenti al bordo restano esclusi dai completamenti. Le ultime due colonne riportano le età massime in secondi lette dal controllo ventola, rispettivamente della pubblicazione e del campione dei dischi attivi.

| Profilo | Task | Δ dal riferimento | Web | PIC | Consegne | Contese | Troncamenti | Pubbl. | SMART |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| near-ref | 8670 | +0,00% | 108 | 56 | 8 | 2 | 0 | 60 | 222 |
| near-web | 8118 | -6,37% | 109 | 55 | 9 | 1 | 0 | 63 | 229 |
| near-fan | 8333 | -3,89% | 110 | 60 | 7 | 3 | 1 | 64 | 219 |
| near-both | 7467 | -13,88% | 111 | 60 | 9 | 2 | 0 | 65 | 210 |
| offset-ref | 8813 | +0,00% | 110 | 56 | 9 | 0 | 1 | 33 | 222 |
| offset-web | 8071 | -8,42% | 110 | 55 | 8 | 1 | 1 | 66 | 225 |
| offset-fan | 8610 | -2,30% | 109 | 59 | 10 | 0 | 1 | 34 | 220 |
| offset-both | 7772 | -11,81% | 112 | 60 | 9 | 1 | 1 | 34 | 219 |
| standby-ref | 8723 | +0,00% | 108 | 56 | 10 | 0 | 0 | 33 | — |
| standby-web | 8304 | -4,80% | 113 | 57 | 10 | 1 | 0 | 61 | — |
| standby-fan | 8144 | -6,64% | 109 | 59 | 8 | 3 | 0 | 60 | — |
| standby-both | 7351 | -15,73% | 112 | 60 | 6 | 5 | 0 | 64 | — |

Il ciclo web passa da 36 a 30 creazioni, mantenendo una verifica di rete e un controllo TLS conclusi con successo per ciclo. La verifica termica passa da 15 a 12 con cache e da 31 a 22 col riesame dei membri. I test su ingressi controllati hanno confrontato 68 decisioni web e 101 decisioni termiche comuni. Diciotto anomalie di terminazione delle righe sysfs ora impongono la velocità massima. Per gli attributi PREALLOC resta la lettura esterna.

Nel combinato in standby la riduzione del 15,73% coincide con cinque richiami termici in contesa su undici. Nella serie near la valutazione della capacità avviata dal servizio eventi ha ottenuto una ricevuta su cinque nel combinato e quattro su cinque nel riferimento. La contesa interessa anche il riferimento. Le sole differenze di calendario non identificano quale operazione tenesse occupato il lock.

### Perché 161 ricevute non equivalgono a 161 letture dei dischi

Dall'avvio fino al termine della traccia, inclusi i bordi esterni ai 300 secondi, l'[estratto dei processi](evidence/sys-01/operational-v1/lifetimes.json) consente di ricostruire [tutti i 207 avvii](evidence/sys-01/operational-v1/lifetimes-report.json). Il controllo assegna ogni generazione a un unico intervallo fra exec e uscita, verificando i figli che prendono i lock. Non deduce l'identità di chi pubblica la decisione dalla sola identità di chi la richiede.

| Chiamante | Ricevute | Lock campione occupato | Lock RAID occupato | Troncate |
|---|---:|---:|---:|---:|
| Termica | 109 | 3 | 13 | 2 |
| Cron salute | 10 | 3 | 0 | 3 |
| Eventi e capacità | 42 | 0 | 18 | 4 |

Tutte le 42 rivalutazioni degli eventi usano il timestamp di un ingresso già disponibile. L'età massima dell'ingresso alla valutazione è 37 s. Le 161 ricevute indicano stato normale, policy coerente e nessuna scadenza. Nessun ripiego termico osservato. Le fixture sane con spegnimento disarmato non esercitano una crisi termica. Rimangono valide le prove distinte di contesa e allarme. La coda recupera generazioni ammesse e non può ricreare campioni mai acquisiti.

[Strumenti e riproduzione](https://github.com/LoreXaI/Revival-OS/tree/f1faa030e17de4427b1a0e886e54bce32e1108ee/tools/sys-01) · [Manifesto](evidence/sys-01/operational-v1/manifest.json) · [Impronte](evidence/sys-01/operational-v1/SHA256SUMS.txt)

### Equivalenza termica alla lettura e continuità del PIC

**La variante termica resta qualificabile come modifica locale.** Il criterio è che il controllore mantenga dati utilizzabili oppure passi a un livello prudente. Saltare una richiesta ridondante durante la validità del dato non costituisce di per sé un difetto. La contesa resta visibile e va valutata separatamente per gli altri consumatori. Il numero di task sul calendario completo non quantifica il risparmio di CPU a protezioni equivalenti.

Le [osservazioni di freschezza](evidence/sys-01/thermal-v1/thermal.json) provengono dagli stessi dodici avvii. Raggruppano il sensore originale con e senza modifica web e il sensore ottimizzato con e senza modifica web. I valori sono massimi osservati su sei avvii per gruppo. I conteggi descrivono l'esposizione.

| Sensori | Letture valide | Età pubblicazione | Età dato attivo | Giri PIC completi | Intervallo massimo fra azioni, bordi inclusi | Durata massima processo PIC completo |
|---|---:|---:|---:|---:|---:|---:|
| Originali | 337 | 66 s | 229 s | 335 | 6,739 s | 4,650 s |
| Ottimizzati | 336 | 65 s | 220 s | 358 | 6,008 s | 4,672 s |

Le 673 letture rispettano il limite di 75 s della pubblicazione. In rotazione entrambi i campioni rispettano i 300 s del percorso ordinario. La soglia di rinnovo termico a 210 s lascia margine al campionamento successivo. In standby entrambe le unità hanno stato esplicito e timestamp SMART assente. Non si assegna età zero. La verifica riguarda l'istante di consultazione, senza interpolare la validità fra due letture della cache.

L'intervallo comprende anche lavoro esterno alla transazione. Il timeout di 6 s in modalità watch riguarda il comando PIC. Ciascun giro completo ha un processo terminato con successo e una risposta simulata. I marcatori di attività della seriale virtuale non certificano la latenza del pulsante, l'età di ogni pubblicazione chassis o la velocità della ventola fisica.

Il replay su BusyBox usa il vero controllo adattivo con orologio, sensori e comando di uscita sintetici. Le venti decisioni e le due scadenze di ogni caso coincidono. A 75 e 300 s il dato ordinario è ancora ammesso. Oltre la soglia si passa a piena velocità, salvo il periodo di quiete esplicitamente attestato per il disco attivo. Alla scadenza della quiete o in assenza di conferma PIC durante tale eccezione si richiede piena velocità. In standby senza temperatura il profilo di prova richiede velocità media. Con temperatura critica conservata, guasto della ventola o perdita del sensore SoC richiede piena velocità.

**Decisione.** Tenere separata la libreria di lettura. Nessuna revisione dello scheduler, della curva o della politica termica in questa campagna. Se la verifica sul dispositivo richiedesse una riprogettazione, archiviare la variante e proseguire con gli altri componenti. Restano da verificare sul prodotto i tempi reali, il comportamento con I/O e la continuità delle altre protezioni.

[Manifesto e replay](evidence/sys-01/thermal-v1/manifest.json) · [Impronte](evidence/sys-01/thermal-v1/SHA256SUMS.txt)

## Prima serie sulla base originale

### Quanto si risparmia a parità di controllo?

| Percorso completo nel guest | Prima | Dopo | Verifiche conservate |
|---|---:|---:|---|
| Web autonomo, tra le uscite di due sleep | 36 | 30 | Rilettura rete, portante, nome, identità TLS e digest |
| Termica con cache ancora valida | 15 | 12 | Stato RAID, sensore, PIC e pubblicazione |
| Termica con riesame di entrambi i dischi | 31 | 22 | Anche ruolo, partizione, unità rotante, percorso e generazione |

L'unità è una creazione di task, inclusi i figli senza exec. In ogni giro web completo gli exec di awk scendono da otto a sei. Restano una chiamata al backend di rete, una al controllo TLS, una a sha256sum e due a stat. Il [primo intervento](https://github.com/LoreXaI/Revival-OS/commit/1a70772b8034ef3527b9cd42ceed09d818c1f13e) accorpa in awk la verifica dell'indirizzo, il calcolo della sottorete e la verifica del prefisso, evitando pipeline ridondanti. Nessuna memorizzazione della decisione di accesso. Su host, il solo frammento rete e TLS passa da 30 a 24 creazioni. Il validatore generale mantiene la tolleranza preesistente per alcuni separatori anomali. Una correzione di formato richiede una verifica distinta dei chiamanti.

Il [secondo intervento](https://github.com/LoreXaI/Revival-OS/commit/2e84a54a19c7f8151d5ceb4d1f4e59cdde273a80) verifica nove valori sysfs con la primitiva read della shell. Esige una sola riga testuale completa. Un valore troncato o una riga aggiuntiva provoca il ripiego prudenziale. Il controllo conserva cat su sync_action e sullo stato di ciascun membro. In Linux 6.12.119 questi attributi usano `__ATTR_PREALLOC` e la funzione show può essere richiamata a ogni lettura parziale. Una shell che legge un byte alla volta rischia di combinare stati diversi. Riferimenti nel kernel della prova in `drivers/md/md.c` alle righe 3139 e 5176 e in `fs/sysfs/file.c` alle righe 100–129. Scartata la prima proposta che sostituiva anche queste letture. Nessun processo residente aggiunto.

### Che cosa cambia su cinque minuti?

Due avvii distinti per configurazione, temperatura sintetica 36 °C, controllo PIC attivo, orologio virtuale icount shift 3. Ogni cella riporta i due avvii nello stesso ordine.

| Configurazione | Creazioni totali | CPU guest (s) | Giri web interi | Valutazioni storage da termica | Intervallo massimo tra pubblicazioni termiche stimate (s) |
|---|---:|---:|---:|---:|---:|
| Riferimento | 8.928 / 8.770 | 134,53 / 132,34 | 110 / 108 | 9 / 9 | 33,13 / 33,79 |
| Web | 8.284 / 8.111 | 129,06 / 127,17 | 112 / 111 | 9 / 8 | 61,14 / 62,49 |
| Termica | 8.152 / 8.192 | 124,07 / 124,34 | 109 / 110 | 7 / 7 | 60,90 / 61,80 |
| Entrambe | 7.466 / 7.591 | 118,07 / 119,77 | 112 / 112 | 6 / 7 | 60,69 / 69,84 |

Il tempo CPU somma gli incrementi del contatore Linux sum_exec_runtime registrati ai cambi di contesto della macchina virtuale. Include il pilotaggio del guest e può attraversare i bordi. Nessuna conversione in punti CPU del NAS. La combinazione riduce le creazioni medie da 8.849 a 7.528,5, circa il 14,9%. **Il lavoro complessivo non è identico.**

Il campionatore può terminare correttamente se trova occupato uno dei due lock. Nei due avvii combinati, rispettivamente tre e due tentativi della termica hanno incontrato il primo o il secondo lock. Contiamo solo invocazioni intere arrivate a storage-protection con uscita riuscita. Il massimo intervallo interno comprende anche il campionatore avviato da cron. Stimiamo la pubblicazione della cache termica dall'uscita del penultimo mv riuscito nella sequenza finale di [revival-storage-health](https://github.com/LoreXaI/Revival-OS/blob/cf205050549800bd6593fad9b82eab1fc34fc8c7/buildroot/full-system/revival-storage-health#L814-L820). La stima esclude cicli tagliati ai bordi e non misura direttamente la freschezza dei dati SMART. Il servizio eventi può a sua volta richiamare la protezione senza pubblicare questa cache.

Nel controllo con termica e storage isolati, entrambe le versioni completano nove valutazioni con intervalli massimi di 34,06 e 33,15 s. Nel profilo completo a 52 °C anche il riferimento arriva a 62,07 s. Cambiando lo shift a 2 il massimo scende a 33,38 s nel riferimento e 32,78 s nella combinazione. La fase relativa tra i servizi è quindi una variabile da controllare. Restano da verificare la contesa sul ferro e il tempo tra campioni realmente utilizzabili.

## Come ripetere e come decidere

La matrice comprende 16 avvii e 80 intervalli controllati contro il contatore globale del guest. Alle otto prove principali si aggiungono web isolato, termica con storage, temperatura alta e orologio alternativo, due configurazioni per confronto. Le finestre 8, 30, 60 e 300 s sono annidate. La coda di 3 s segue i primi 8. Rete chiusa, nessun client, RAID1 sintetico, seriali e stato ATA simulati. Il codice di partenza è la p1 `6a9f0aad` archiviata, con gli adattamenti QK-01. La prima serie è esclusa integralmente perché il lanciatore del guest ha scambiato il secondo server per un duplicato. La ripetizione distingue i due file PID, ricontrolla i due server e conserva tutti i fallimenti. Le 24 prove precedenti con web mostrano entrambi i processi nelle console archiviate.

Le prove di regressione hanno verificato 60 casi web per versione su dash e BusyBox, errori di selezione e rinnovo e il comportamento durante una modifica concorrente. Per la termica sono stati esercitati guasti su 12 attributi, ritorno al regime ordinario, scadenze, sensore, standby e PIC. In modalità utente ARM i test impiegano il kernel host. Le protezioni del NAS restano invariate.

Il guardiano del banco segue un percorso separato. Due processi C sintetici hanno superato 4 sequenze valide e 11 anomale per ruolo su host e ABI ARM926. Su pipe locali il supervisore PC ha acquisito due campioni di salute e cinque IRQ con copertura finale, ha interrotto per perdita simulata di portante e per annullamento, e ha raccolto entrambi i figli nei tre casi. L'equivalenza con il trasporto remoto e il profilo dei dischi resta da dimostrare. Nessun guardiano di prova installato.

| Priorità | Passo discriminante |
|---|---|
| Immediata, banco | Qualificare avvio, annullamento, scadenze, ultimo campione, chiusura e ripristino sul profilo ammesso. Separare misura del prodotto e costo del guardiano. |
| Altissima, web e termica | Variare la fase di cron rispetto alla termica. Verificare con lock contesi e dati scaduti il ripiego sicuro, il rinnovo della cache e la continuità del pulsante. |
| Alta, supervisione e storage | Verificare se si possono evitare i 21 readlink per aggiornamento osservati con Samba, mantenendo identità e conferma del socket. Separare acquisizione, pubblicazione e valutazione della protezione. |
| Media, cron e manutenzione | Valutare il costo di normalizzazioni duplicate senza spostare o disattivare scadenze e controlli. |
| Rientro ETH-06 | Proseguire le prove funzionali indipendenti. Riprendere i confronti prestazionali dopo guardie equivalenti e fondo ripetibile, con nuovo controllo S1 appaiato. Nessun nuovo fit Ethernet sui tempi di queste prove. |

B conserva l'esclusiva del banco. Prima di ogni eventuale misura occorrono un nuovo controllo di ammissione e un accordo sullo stop degli altri lavori. Per la quiete del prodotto si propone un ordine A–B–B–A con quattro finestre di 300 s e fase civile omologa. I cinque punti percentuali di CPU sono un obiettivo esplorativo. Per ritirare le proposte usare come riferimento la base `cf20505`, oppure annullare i due commit indipendenti su un ramo di prova. Nessun rollback richiesto sul banco.

[Ricetta e test](https://github.com/LoreXaI/Revival-OS/tree/8cd0348355e796a1cb13f14641bf61dc48bdc351/tools/sys-01) · [Tracce aggregate](evidence/sys-01/v1/traces.json) · [Risultati](evidence/sys-01/v1/results.json) · [Controlli](evidence/sys-01/v1/checks.json) · [Manifesto](evidence/sys-01/v1/manifest.json) · [Impronte](evidence/sys-01/v1/SHA256SUMS.txt)

## Un produttore per cron e termica

**Il problema di sincronizzazione è riproducibile anche sul codice di riferimento strumentato.** Un campionatore può restituire successo senza aver aggiornato nulla. Lo stesso vale per il valutatore successivo. Nelle prove periodiche la riduzione del lavoro sovrapposto non ha giustificato una nuova politica di campionamento. Il prossimo intervento funzionale deve rendere visibili gli esiti e la generazione effettivamente valutata. Qualificare separatamente qualunque cambiamento di frequenza.

### Quali scadenze conservare

| Chiamante o consumatore | Contratto osservato nella base 1.91 r5 |
|---|---|
| Cron | Avvia sample ogni cinque minuti. L'intervallo SMART configurato di default è 30 minuti. Il servizio eventi ha un proprio lock di campionamento e condivide il lock RAID. |
| Termica | Lancia thermal in background ogni 30 secondi e consulta la cache a intervalli di almeno 5 secondi. Il percorso SoC, PIC, ventola e pulsante continua indipendentemente da SATA. |
| Dischi | Riutilizzo dello stato di alimentazione per meno di 15 s a identità stabile e senza nuovo I/O. La termica ha una soglia di rinnovo SMART di 210 s e può riprendere un'indicazione di I/O RAID per 75 s. Stato ATA, temperatura, errori, manutenzione e timer restano discriminanti. |
| Ventola | Pubblicazione valida fino a 75 s. Per un disco in rotazione la temperatura è valida fino a 300 s, salvo finestra di quiete ATA verificata. Lo standby ammette l'ultimo valore o un valore prudenziale. |
| Dashboard | Consulta lo stato pubblicato. La freschezza diagnostica dipende dall'intervallo configurato. Una diagnostica ancora valida può già essere inutilizzabile per la ventola. |
| Protezione | Accetta una pubblicazione fino a 330 s. Una misura termica corrente richiede disco in rotazione, identità valida e al massimo 300 s dal campione. Una nuova pubblicazione non costituisce una seconda lettura SMART. |

Le [39 osservazioni su BusyBox](evidence/sys-01/sync-v1/host.json) usano tempi sintetici e le funzioni della base. A parità di condizioni a 210 s cron conserva le due misure e thermal le rinnova. Con dati di un membro in rotazione e pubblicazione appena aggiornata, il livello richiesto passa a full a 301 s anche con diagnostica fresh. Nella prova di contesa la cache invariata provoca full a 76 s. Si tratta di richieste della politica, senza misura meccanica della ventola.

### Dodici finestre ARM926

Ogni cella è un avvio di 300 s, con servizi autonomi, PIC attivo e SoC sintetico a 36 °C. La sonda comune distingue il lock occupato da un errore di sistema e registra letture e pubblicazioni. Il riferimento usa il comportamento originale strumentato. Il profilo ottimizzato applica solo le due riduzioni di processi. Ripresa e coordinatore partono dai cicli originali. La ripresa rilascia entrambi i lock e riprova una sola volta dopo 5 s sul processo in background, solo in caso di occupazione confermata. Il coordinatore aggiunge richieste pendenti per chiamante e un marcatore di generazione pubblicato dopo le tre sostituzioni in RAM. Con entrambe le richieste pendenti sceglie thermal. È un'ipotesi da verificare in tutti i regimi, specialmente in manutenzione.

| Profilo e fase iniziale | Richieste | Pubblicazioni complete | Saltate | Al bordo | Recuperate¹ | Stato ATA / SMART² | Età massima cache / SMART al consumo (s) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Standby 04:30 · riferimento | 10 | 10 | 0 | 0 | 0 | 18 / 0 | 33 / — |
| Standby · ottimizzato | 11 | 9 | 2 | 0 | 0 | 18 / 0 | 65 / — |
| Standby · ripresa | 10 | 10 | 0 | 0 | 0 | 18 / 0 | 33 / — |
| Standby · coordinatore | 10 | 10 | 0 | 0 | 0 | 18 / 0 | 32 / — |
| Attivi 04:28 · riferimento | 10 | 8 | 2 | 0 | 0 | 16 / 2 | 61 / 222 |
| Attivi · ottimizzato | 11 | 8 | 2 | 1 | 0 | 16 / 2 | 63 / 218 |
| Attivi · ripresa | 11 | 10 | 1 | 0 | 2 | 20 / 2 | 38 / 221 |
| Attivi · coordinatore | 11 | 10 | 1 | 0 | 3 | 18 / 2 | 62 / 219 |
| Attivi 04:45 · riferimento | 11 | 9 | 1 | 1 | 0 | 18 / 2 | 32 / 218 |
| Attivi · ottimizzato | 11 | 10 | 0 | 1 | 0 | 20 / 2 | 34 / 219 |
| Attivi · ripresa | 10 | 9 | 0 | 1 | 0 | 18 / 2 | 33 / 222 |
| Attivi · coordinatore | 10 | 8 | 1 | 1 | 0 | 16 / 2 | 63 / 223 |

¹ Già incluse nelle pubblicazioni. ² Comandi ai dispositivi simulati nelle richieste intere, esclusi preriscaldamento e tentativi incompleti. Il calendario è indicato in minuti e secondi prima del preriscaldamento. Solo le ultime due fasi hanno le stesse risposte disco. La sonda legge il tempo di acquisizione registrato dal prodotto, che usa l'uptime intero a inizio campionamento.

Delle 126 richieste, 111 hanno pubblicato i tre file e ottenuto ritorno zero dal valutatore, 10 sono saltate e 5 restano troncate al bordo. In nessuna delle dodici finestre il coordinatore ha accorpato due richieste. Otto dei 222 passaggi per disco completi hanno evitato un comando di stato ATA. In ciascuna finestra con dischi attivi i comandi SMART estesi sono due. Lo standby registra zero richieste di attributi. La variazione dei comandi di alimentazione segue anche il numero di controlli completati.

In 10 dei 12 rifiuti sul lock RAID la notifica cade tra la presa del lock da parte di storage-events e l'uscita del suo processo. L'intervallo è un indizio di sovrapposizione, senza prova del proprietario all'istante del rifiuto. Anche il servizio eventi registra 14 prese mancate su 60 passaggi. Il suo controllo originale non distingue ogni errore di flock dalla contesa. Serve includere eventi e manutenzione nella diagnosi prima di spostare cron.

Il lettore termico ha accettato tutte le 669 coppie osservate. La massima età della pubblicazione al consumo è 65 s, quella dei campioni in rotazione 223 s. QK ha verificato 684 cicli PIC interi, con 53–57 letture cache per cella nei [risultati per finestra](evidence/sys-01/sync-v1/results.json). Questi conteggi riguardano il guest e non garantiscono le scadenze sul Kirkwood. Non è stato osservato un superamento di soglia in queste finestre. Un avvio per cella non consente una stima di ripetibilità.

### Che cosa succede se due richieste coincidono

Quattro avvii di guasto separati controllano la sequenza senza servizi concorrenti. Il primo tentativo, escluso, aspettava due rifiuti sul lock RAID. Il replay diagnostico ha visto un solo marcatore su quel lock. L'inizializzazione della fixture si è interrotta. Nella serie valida i chiamanti raggiungono il lock RAID in ordine controllato mentre il detentore lo conserva.

| Politica | Pubblicazioni dopo il rilascio | Comandi di alimentazione / SMART |
|---|---:|---:|
| Riferimento | 0 | 0 / 0 |
| Sole ottimizzazioni | 0 | 0 / 0 |
| Ripresa individuale | 2 | 2 / 2 |
| Coordinatore | 1 per entrambi i chiamanti | 2 / 2 |

La ripresa individuale riusa le misure del primo giro. Il coordinatore evita la seconda elaborazione, con **zero comandi disco aggiuntivi risparmiati**. Se il lock rimane occupato o interviene lo stop, nessun accesso ai dischi. Con errore dopo il primo rename la nuova generazione non è attestata. Il marcatore da solo non rende atomica la vista dei tre file per i consumatori attuali. Restano da qualificare letture consistenti, riuso PID, offerte orfane, cancellazione e rientro dopo stop/start. Le richieste del prototipo sono locali al guest e non sono una coda durevole.

**Secondo esito silenzioso riprodotto su tutte e quattro le configurazioni.** Con evaluate.lock trattenuto, il nuovo campione viene pubblicato, il valutatore restituisce zero e il suo status rimane identico. Rilasciato il lock, lo status cambia al controllo successivo. Bisogna distinguere la pubblicazione del campione dalla conferma della sua valutazione. Una perdita di protezione fisica non è dimostrata.

### Decisione e prosecuzione

Mantenere gli ingressi distinti e la cache per disco. La [correzione integrata](https://github.com/LoreXaI/Revival-OS/blob/e7fc907e0dbbcfcca27256e5a6f19b7016e2a3ad/wiki/docs/testing/sys-01-functional.md) distingue contesa, pubblicazione e valutazione della generazione. Le prove del produttore unico qui sopra precedono tale correzione. Un recupero deve rifare l'ammissione completa, rispettare arresto e transizioni RAID e mantenere il ripiego su dati scaduti. La semplice ripresa può aumentare le interrogazioni. Il coordinatore per ora non è qualificato. Nessun nuovo demone, intervento sul NAS o aggiornamento dei coefficienti.

Il [guardiano C](evidence/sys-01/sync-v1/deadline.json) ha raccolto 18 figli su nove coppie locali. Il [supervisore di B](evidence/sys-01/sync-v1/supervisor.json) ha completato due cicli nominali e interrotto dieci casi anomali. Il proprietario ha dovuto terminare e raccogliere un lettore sospeso. Il [controllo successivo su H3](https://github.com/LoreXaI/Revival-OS/blob/38a592bcf9a2a603e1003da78fc4f098714ddd51/wiki/docs/testing/eth06.md#guardiano-c-su-h3-e-finestra-sotto-carico) ha confermato la chiusura SSH e la pulizia senza trasferimento. La copertura sotto carico resta aperta. Prosegue la sospensione delle sole prestazioni ETH-06.

[Codice e riproduzione](https://github.com/LoreXaI/Revival-OS/tree/0e7d5e70f9df8626b4ff6c81e92c5857e613d44d/tools/sys-01) · [Osservazioni](evidence/sys-01/sync-v1/observations.json) · [Contesa imposta](evidence/sys-01/sync-v1/collisions.json) · [Verifiche dei guasti](evidence/sys-01/sync-v1/faults.json) · [Manifesto](evidence/sys-01/sync-v1/manifest.json) · [Impronte](evidence/sys-01/sync-v1/SHA256SUMS.txt)
