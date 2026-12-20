# Qualifica indipendente delle risposte SMB fino a 8 MiB

Revisione B3 della base `9131d2989d3b01e17fb86486ccf0ddc3f273c942`. I test qualificano la correttezza funzionale del [cursore TX Nettle](tools/smb-datapath/tx-buffers/stream.h). Il limite del server resta 8.388.608 B per READ. [Piano e criteri del banco](smb-8m-campaign.md).

## Riferimento storico

Il [ricalcolo degli estremi s12](../../../tools/smb-datapath/qualification-8m/check_history.py) legge in Git le sei finestre di `cesa-matched-01` alla revisione `389ded37b221669903200be7f369efce8482325c`, verifica il digest del JSONL e confronta i risultati con la [tabella pubblica](smb-server-data/k5-cesa/matched-01.tsv). Include tutti i 18 GET da 16 MiB. Per ogni GET ricostruisce 136 risposte da 120 KiB e una coda da 64 KiB. La mediana dei tick propri del worker per MiB SMB corrisponde a 146,875 ms in software e 64,375 ms con AF_ALG. Per le tre repliche i fault minori sono rispettivamente 2.223, 3.461, 2.927 e 11.917, 11.938, 11.956. I fault maggiori sono zero.

La percentuale di occupazione NAS pubblicata usa come denominatore i primi otto contatori di sistema sommati per differenza. L'intervallo in secondi usa i punti medi delle letture. I tick occupati comprendono user, nice, system, IRQ e softirq. Il controllo esclude la percentuale nfsd, priva degli estremi del gruppo in questo lotto. Ogni finestra ha lavoro SMB comparabile e byte NFS propri. La riproduzione storica resta separata da P0 e dalla riserva K5.

## Prove funzionali senza rete

| Test per architettura | Host x86-64 | QEMU ARM926 |
| --- | ---: | ---: |
| RFC 3610 §8, vettori 1 e 2 | 2 | 2 |
| Confronti storici Nettle/GnuTLS | 72 | 72 |
| Aperture GnuTLS valide, alterate respinte | 18, 53 | 18, 53 |
| Nuove uscite identiche a GnuTLS, tag incluso | 125 | 125 |
| Aperture indipendenti valide, alterate respinte | 125, 370 | 125, 370 |
| Righe strutturali identiche del replay staged/direct | 32 | 32 |

[Produttore C](../../../tools/smb-datapath/qualification-8m/differential.c) · [Verificatore indipendente](../../../tools/smb-datapath/qualification-8m/independent.py) · [Conteggi comuni](../../../tools/smb-datapath/qualification-8m/results.json) · [Vettori RFC](tools/smb-datapath/provider/ccm-api.c). Il riferimento GnuTLS condivide il backend Nettle. La decifratura indipendente usa `cryptography` 46.0.5 con AESCCM sul PC, anche per gli output ARM. I risultati sintetici passano in una pipe anonima. Si conservano solo i conteggi. Nessuna chiamata AF_ALG, nessuna misura prestazionale da emulazione.

La matrice copre cinque lotti interni da 32, 64, 96, 120 e 128 KiB. Per ogni lotto usa lunghezze 0, 1, 15, 16, 17 B, ciascuno dei cinque confini con scostamento −1, 0 e +1 B, quindi i messaggi da 120, 128, 256, 1.024 e 8.192 KiB più 80 B. I primi venti casi per lotto sono input di API. I restanti cinque rappresentano le dimensioni di una risposta singola. Il lotto interno da 120 KiB esiste solo nella prova software. Ogni messaggio ha nonce sintetico distinto, AAD di 32 B e tag di 16 B. Per ogni serie si riutilizza lo stesso handle di riferimento e si cambia chiave fra serie. Le iovec in-place sono disgiunte, con vettori vuoti, inizio disallineato e bordi interni al blocco. Si verificano i due byte sentinella e l'intero risultato. Si richiede il rifiuto di tag e AAD alterati e, sui 120 messaggi non vuoti per architettura, del dato alterato.

## Durata e proprietà dei buffer

Il [selettore Samba](tools/smb-datapath/tx-buffers/tx.c) appartiene alla sola ABI verificata di Samba 4.22.11. La risposta privata deve rimanere viva e scrivibile fino alla conclusione della chiamata sincrona. Il contesto locale al thread conserva per quel tratto il riferimento alla chiave e ai vettori, poi ripristina quello esterno. Il controllo di forma esige quattro vettori, lunghezze coerenti e intervalli disgiunti del transform e delle tre parti del messaggio. Con questo contratto gli offset a 32 bit sono rappresentabili anche per 8.388.688 B. Il controllo dell'indirizzo finale previene il riporto nell'esame delle sovrapposizioni. Proprietà della risposta e destinazione del tag dipendono dal chiamante. Il cursore isolato presuppone che il chiamante verifichi gli alias.

- Il test host con ASan e UBSan copre il codice dell'eseguibile e il cursore incluso. Le librerie esterne usano i rispettivi binari ordinari. [Il test storico](tools/smb-datapath/tx-buffers/check.c) ha superato 88 casi, forme delegate incluso alias, tre errori locali, due thread con richieste consecutive e un processo figlio.
- [Le coppie concorrenti](tools/smb-datapath/tx-pairs/README.md) interrompono una richiesta prima del secondo lotto mentre l'altra completa. Invertendo i ruoli si controllano il tag intatto e la diversa proprietà dei dati parziali. Il cursore pulisce il contesto e il blocco ausiliario all'uscita. Il buffer modificato in-place resta a carico del chiamante. In errore va scartata l'intera risposta. Nessuna ripetizione sul buffer già trasformato.
- [Il test Samba ARM](tools/smb-datapath/tx-buffers/check-samba.c) usa tre errori locali prima dei lotti 1, 2 e 3 a 64 KiB. Samba restituisce errore senza scrivere il tag. Nei percorsi integri verifica anche un controllo, i messaggi da 131.072 e 131.073 B, un residuo e la risposta da 8 MiB più intestazioni. Il limite è inclusivo per la delega a GnuTLS. Anche sul profilo stream un READ singolo fino a 130.992 B segue il percorso ordinario.
- Con sonde temporali e traccia disattivate hanno superato la prova ARM `stock`, `stream32` e `stream96`. Su 8 MiB l'osservatore dell'eseguibile rileva in stock 8.388.688 B raccolti e altrettanti ridistribuiti, con tre richieste di riallocazione. Entrambi i cursori evitano queste due copie e le tre richieste. Questi contatori riguardano il solo confine osservato. Per P2 mantenere uguali librerie e DSO precaricato, trasferimento, crediti e profilo software con selettore CESA assente. Solo il modo TX varia fra `stock` e `stream32`. Questa coppia cambia anche l'ingresso in Nettle. Il confronto che isola le sole copie resta [staged/direct](tools/smb-datapath/tx-pairs/README.md).

Per la qualifica del listener servono un GET isolato integro e una prova distinta di disconnessione con richiesta pendente, prima della consegna. Verificare assenza di invio della risposta incompleta, fine del worker, chiusura dei descrittori e ritorno della memoria del gruppo a riposo. Nuova connessione e nuovo digest completo. Ripetere con due client, una richiesta interrotta e una riuscita, verificando corrispondenza dei risultati, consistenza del servizio e picco simultaneo. Gli errori locali del replay non dimostrano cancellazione asincrona né scarto sulla coda TCP. Le prove d'indisponibilità del backend, transazioni parziali e memoria insufficiente restano specifiche di ciascun futuro percorso hardware.

## Riproduzione

Dalla radice del checkout, con la revisione Ethernet disponibile localmente. Usare l'output già verificato della [procedura TX](tools/smb-datapath/tx-buffers/README.md) e le stesse variabili assolute `CC`, `QEMU`, `HEADERS`. La prova ha usato GCC ARM 13.3.0, QEMU 10.2.1, GnuTLS 3.8.12 su host e 3.8.13 privata r4 su ARM, Nettle 3.10 su entrambi. Il replay controlla gli SHA-256 prima di usare gli artefatti r4. Il processo Python richiede il pacchetto `cryptography`.

```sh
set -eu
T=tools/smb-datapath/qualification-8m
python3 -B "$T/check_history.py"
export REPLAY="$out/tx-replay"
export O="$out/qualification-8m"
bash "$T/verify.sh"
cmp "$T/results.json" "$O/host.json"
```

## Scambio SIM-06

Il [convertitore](../../../tools/smb-datapath/qualification-8m/exchange.py) usa lo schema indipendente `sim06-smb-v1`, campagna `smb-8m`. Ogni lotto dispone del proprio manifest con SHA-256 dei file, sorgenti e configurazione. Il campo `fit_allowed=false` esclude l'addestramento. Gli identificativi sintetici di sessione, esecuzione e finestra legano `windows.jsonl` e `tcp.jsonl`. Il campo `pair_id` abbina i bracci all'interno del lotto. Le sessioni K5 restano fuori da questi file.

- Nel [lotto diagnostico P0](../../../tools/smb-datapath/qualification-8m/sim06/p0-diagnostic-01/manifest.json) ho verificato le cinque ricevute, gli istogrammi e l'intera traccia dei comandi contro la [riduzione pubblica](smb-server-data/k6-8m/p0-provider.json). Si contano 329, 274 e 22 eventi complessivi nei tre casi AF_ALG, inclusi controlli e direzione inversa. I soli eventi dati corrispondono rispettivamente a 137 successi CESA e 128 e 2 fallback. I due GET software hanno traccia vuota e selettore verificato. Il framing documenta le dimensioni delle risposte. Nessuna ricostruzione delle richieste o dei tempi di produzione dai soli conteggi. La verifica locale aggiuntiva della negoziazione conferma il massimo configurato in tutti i cinque GET.
- Nelle prove temporizzate a sonde spente il provider in finestra, gli istogrammi e gli intervalli fra READ restano ignoti. `smb_progress` conserva istante relativo sul client in ns e numero di byte contigui osservati. La pausa massima comprende attesa iniziale, intervalli fra aumenti e coda fino al termine attivo del trasferimento. La risoluzione di campionamento del file è circa 100 ms. `smb_post_cutoff_bytes` misura i byte presenti nel file locale alla verifica in più rispetto all'ultimo campione valido. Sono esclusi dal numeratore. Il solo campionamento lascia incerto se la scrittura sia avvenuta prima o dopo il taglio. La dashboard considera i campioni avviati nella finestra semiaperta. Il p95 usa il rango superiore sui campioni validi.
- La CPU NAS riguarda gli estremi in uptime, risoluzione 10 ms, con ampiezze di lettura conservate. L'intervallo Ethernet adiacente ha estremi e limiti di invio e ricezione propri. `irq.eth` segue gli estremi di CPU. `eth_delta.irq` e i poll seguono quelli Ethernet. I rapporti per MiB complessivo sono stime su intervalli adiacenti. TCP usa il monotono NAS. Con continuità verificata i delta per socket riguardano il solo tratto fra i due campioni TCP. Nessuna conversione dei tre clock mediante offset presunti.
- L'[aggregazione per coppia](../../../tools/smb-datapath/qualification-8m/pairs.py) usa i byte utili SMB e NFS per finestra e calcola le differenze nella direzione del trattamento meno il riferimento, anche quando si inverte l'ordine di prova. Minimo, mediana e massimo descrivono le differenze appaiate. Alle finestre diagnostiche non sono applicati tassi prestazionali.

I [test](../../../tools/smb-datapath/qualification-8m/test_exchange.py) si eseguono dalla radice. Riproduzione di P0 diagnostico dai soli dati pubblici e controllo degli hash di ogni lotto disponibile nel checkout.

```sh
set -eu
T=tools/smb-datapath/qualification-8m
python3 -B "$T/test_exchange.py"
out=$(mktemp -d)
python3 -B "$T/exchange.py" "$out/check" --create p0-diagnostic-01
diff -r "$T/sim06/p0-diagnostic-01" "$out/check"
for d in "$T"/sim06/*; do python3 -B "$T/exchange.py" "$d"; done
```

Per le prove a tempo il lettore richiede una cartella privata chiusa e una destinazione nuova. Esempio per il blocco di riferimento con otto finestre.

```sh
python3 -B "$T/exchange.py" "$out/reference" --create p0-reference-01 --source "$closed"
python3 -B "$T/pairs.py" "$out/reference"
```

### Revisione tecnica B3 di P0

Il [lotto di riferimento](../../../tools/smb-datapath/qualification-8m/sim06/p0-reference-01/manifest.json) e la [tabella per finestra e coppia](../../../tools/smb-datapath/qualification-8m/p0-reference-01.tsv) si riproducono byte per byte da una seconda riduzione. Otto finestre da 60 s al taglio programmato con digest verificati, 16 confronti TCP con continuità confermata e 160 campioni dashboard. Sono esclusi 2.457.600 B SMB rilevati in più alla verifica finale rispetto all'ultimo campione valido. In r1 e r2 erano residenti 109 e 249 pagine della fixture NFS su 196.608. Per SMB erano zero in tutte le finestre. Si contano 56 scarti RX, zero overrun e nessun nuovo errore o drop netdev. In r2 i tick occupati danno 62,010 s contro 62,000 s fra punti medi, con letture di ampiezza 80 e 40 ms. Il valore grezzo resta disponibile e `cpu_ns` è nullo. La percentuale in tabella usa la somma dei tick.

A 120 KiB il guadagno SMB del selettore AF_ALG nelle tre coppie è +2,162, +2,488 e +2,229 MiB/s. La pausa massima del file scende rispettivamente di 5,600, 1,500 e 3,200 s. Il p95 dashboard varia da −0,273 a +0,320 s. Fra i due controlli automatici a 8 MiB si osservano 0 MiB/s di deriva SMB, −0,050 MiB/s NFS e +0,026 s per il p95. Rimangono quindi applicabili i margini di screening fissati per P2. La separazione fra attribuzione e prestazioni impedisce di ricavare il provider di ciascuna risposta dai soli dati temporizzati.

### Profili e copertura

Il convertitore riconosce i profili seguenti per lotti chiusi. La presenza di un lettore indica la disponibilità dello strumento. I risultati acquisiti sono esclusivamente quelli con manifest nella [directory dello scambio](../../../tools/smb-datapath/qualification-8m/sim06).

| Profilo | Osservazioni ammesse |
|---|---|
| `b1-pilot-01`, `b1-shape-01` e piani analoghi | [Riduzione del worker](../../../tools/smb-datapath/memory-8m/reduce_b1.py) e riscontro indipendente degli estremi e dei digest per GET. La CPU del worker include le attese programmate. Le pause di avanzamento riguardano il solo GET. Nei casi inattivi i campi READ restano vuoti |
| `b1-probe-01` e `b1-probe-02` | Diagnostica separata. Il clock delle chiamate è il monotono NAS. I contatori di fault per processo e per thread sono sovrapposti. Il controllo a vuoto non entra nella somma dei tre tratti della chiamata |
| `p2-diagnostic-01` | Chiamate complete all'ingresso del percorso TX. La durata osservata comprende solo questa funzione. L'intervallo completo di produzione della risposta rimane ignoto. Nel log stock i contatori interni delle copie sono indisponibili. Il valore zero del cursore riguarda la sola raccolta e ridistribuzione nel tratto osservato |
| `p2-copy-limit-01`, `p2-copy-solo-01`, `p2-copy-free-01` | Prestazioni a sonde interne spente. L'offerta NFS è 8.388.608 B/s, zero o nulla con motivo `uncapped`. In ciascun carico è prevista una sequenza di sei finestre |
| `p2-copy-observed-01` | Una sola coppia con strumentazione, esclusa dalle prestazioni. Il [lettore](../../../tools/smb-datapath/qualification-8m/observed.py) distingue callback, prefisso contiguo disponibile, scritture e crescita campionata del file. I delta del gruppo sommano i soli figli diretti stabili presenti in due campioni adiacenti, inclusi eventuali ausiliari. La CPU del singolo worker rimane ignota |

I tempi interni del provider e gli eventi del client restano su clock separati. La latenza del primo READ usa il comando GET nei casi B1 e l'inizio della finestra client nella coppia P2 osservata. Per P2 la misura a campioni della crescita del file conserva il proprio tempo iniziale. Il conteggio fuori ordine riguarda callback riuscite iniziate a un offset oltre il prefisso contiguo disponibile in quel momento. Il lettore esclude l'attività oltre il taglio temporale.

### Revisione tecnica B3 del pilota B1

Il [pilota con campioni dopo ciascun GET](../../../tools/smb-datapath/qualification-8m/sim06/b1-pilot-01/manifest.json) contiene quattro finestre, otto osservazioni TCP e pagine NFS da 4.096 B. La riproduzione ha verificato la continuità dichiarata del worker, il perimetro di ogni GET, le differenze degli estremi e il riscontro delle 411 operazioni CESA, comprese le tre code. Il totale SMB è 48 MiB per ciascun braccio attivo.

| Braccio | CPU worker, ms | Fault minori per segmento fino al GET 1, 2, 3 e alla chiusura della finestra | NFS, MiB |
|---|---:|---|---:|
| Software | 7.040 | 1.372, 1.668, 167, 0 | 479 |
| AF_ALG | 3.090 | 4.020, 3.956, 3.963, 0 | 471 |
| AF_ALG inattivo | 0 | 0, 0, 0, 0 | 477 |
| Software inattivo | 0 | 0, 0, 0, 0 | 476 |

Zero fault maggiori per il worker. Il valore zero della CPU inattiva indica zero tick osservati, a 100 Hz. La differenza NFS fra i due bracci attivi esclude l'attribuzione diretta della variazione globale a CESA. I segmenti includono il costo delle attese in programma. Le finestre del piano `b1-geometry-01` usano solo i due estremi del worker, con `sample_after_get=false`. Vanno confrontate all'interno di quel piano.

### Revisione tecnica B3 della sonda B1

Il [lotto diagnostico separato](../../../tools/smb-datapath/qualification-8m/sim06/b1-probe-01/manifest.json) comprende otto GET verificati senza NFS. Quattro hanno la sonda attiva. Le 548 chiamate dati osservate conservano gli estremi sul monotono NAS e la CPU del thread. La riproduzione conferma separatamente le differenze dei contatori prima, dentro e dopo la chiamata contigua, per i soli intervalli del thread. L'ordine delle due coppie si inverte fra repliche.

| Braccio | Fault minori prima della chiamata contigua | Dentro | Dopo | Intervallo processo fra inizio della prima e fine dell'ultima risposta dati |
|---|---:|---:|---:|---:|
| Software 1 | 1.024 | 0 | 0 | 3.934 |
| AF_ALG 1 | 1.629 | 60 | 0 | 3.798 |
| AF_ALG 2 | 1.663 | 60 | 0 | 3.809 |
| Software 2 | 846 | 0 | 0 | 3.979 |

I 60 fault interni con AF_ALG avvengono tutti alla prima risposta dati. L'intervallo vuoto di controllo ha zero fault. I totali del processo includono le attività fra le chiamate e degli altri thread. In questo carico il contributo ricorrente del thread è precedente all'ingresso contiguo. Il contatore non distingue allocazione, riuso, raccolta delle iovec o sito di memoria. Le frequenze osservate nel GET diagnostico non vanno applicate ai tre GET con NFS del pilota.

Il replay completo del [test software](../../../tools/smb-datapath/qualification-8m/verify.sh) è stato ripetuto dalla revisione `5a5e6ae` estratta in una directory pulita, con le stesse dipendenze esterne verificate. Tutti i risultati funzionali e strutturali del confronto coincidono.

### Controllo della cadenza dei READ

Il [lettore della cadenza](../../../tools/smb-datapath/qualification-8m/pace_reduce.py) tratta separatamente le finestre da 60 s con un GET da 122.880 B per appuntamento. Il programma primario ha 29 appuntamenti dal secondo 2 al 58 a passi di 2 s. Quello alternativo ne ha 15 a passi di 4 s. Ogni esecuzione ha la propria sessione SIM-06 e ogni coppia uno stesso programma per i due bracci. La variante con sonda di memoria costituisce un lotto distinto. Si tratta di controlli diagnostici esclusi dal confronto prestazionale.

Il lettore verifica il digest per GET e la corrispondenza fra i timestamp della traccia del client e il programma eseguito. Richiede un solo READ da 120 KiB, con offset zero e un completamento integrale. L'intervallo interno fra READ è quindi assente. La pausa attiva va dall'invio del comando fino alla scrittura osservata dal client, escludendo l'attesa programmata prima del prossimo comando. Il primo istante di submission misura l'ingresso nella funzione di invio, sul monotono del client. Restano distinti il ritorno della funzione, la consegna al callback di ricezione e la scrittura.

Il campo `cadence` conserva gli istanti relativi alla finestra, gli scarti dagli appuntamenti, gli intervalli effettivi tra due submission e le latenze sul client. Il secondo record di ciascuna coppia completa conserva le differenze punto per punto in `pair_differences`, sempre AF_ALG meno software. L'uguaglianza del numero di READ e dei byte esprime il lavoro completato. Gli intervalli effettivi e i relativi scarti servono per valutare la comparabilità del ritmo. Rimane sconosciuto il momento in cui ogni richiesta entra nel server.

### Revisione tecnica B3 della geometria B1

Il [lotto con due estremi del worker](../../../tools/smb-datapath/qualification-8m/sim06/b1-geometry-01/manifest.json) è chiuso con 10 finestre complete, 40 GET, 20 confronti TCP continui e 200 campioni dashboard validi. Il controllo aggiuntivo sulle tracce private ricostruisce 2.966 richieste e altrettanti completamenti con identici offset e lunghezze. Per ciascun GET il prefisso copre l'intero file, con digest verificato. Sono presenti 1.483 risposte dati attribuite a CESA, comprese le code. Nessun fault maggiore del worker.

| GET × MiB | READ per braccio | CPU worker software / AF_ALG, ms | Fault minori software / AF_ALG | NFS software / AF_ALG, MiB |
|---|---:|---:|---:|---:|
| 1 × 48 | 410 | 7.050 / 3.120 | 1.961 / 11.961 | 475 / 475 |
| 3 × 16 | 411 | 7.000 / 3.100 | 3.191 / 11.843 | 475 / 476 |
| 3 × 4 | 105 | 1.780 / 790 | 2.125 / 3.079 | 474 / 477 |
| 1 × 16 | 137 | 2.340 / 1.030 | 1.102 / 4.050 | 475 / 472 |
| 12 × 4 | 420 | 7.040 / 3.140 | 2.681 / 11.933 | 468 / 477 |

A parità di 48 MiB, passando da uno a dodici GET i fault minori in AF_ALG rimangono fra 11.843 e 11.961. Il conteggio varia di 118 contro un divario minimo di 8.652 fra bracci nelle stesse coppie. La frammentazione in più GET lascia quindi aperta l'ipotesi di una causa legata alle singole risposte. Il confronto non localizza il sito e non pareggia la cadenza dei READ in volo.

### Controllo dell'osservatore di memoria

Il lettore dei [contatori per risposta](../../../tools/smb-datapath/qualification-8m/site_records.py) usa il [decodificatore della sonda](../../../tools/smb-datapath/memory-8m/sites.py). Richiede una sequenza completa di 14 siti per risposta. Per la prova continua senza NFS si cercano 136 risposte da 122.960 B e una da 65.616 B, per quella a cadenza imposta una risposta da 122.960 B per GET. Ogni finestra ammette un solo tipo di strumentazione. Le letture di residenza non disponibili sono assenti con motivo.

L'export conserva i conteggi delle pagine e la ricorrenza osservata sul thread, escludendo gli offset entro la pagina. Ogni riepilogo è ricalcolabile dai record numerici. Il controllo di continuità ricostruisce anche i tick fra gli estremi NAS dei GET diagnostici. La somma dei fault locali ai singoli siti più il residuo deve uguagliare il totale del thread nell'intervallo osservato. Questi contatori si sovrappongono a quelli del processo. Il totale dei byte richiesti all'allocatore comprende le richieste di crescita. Il picco logico descrive gli oggetti richiesti dal chiamante ed esclude memoria interna e copie dell'allocatore.

### Revisione tecnica B3 della cadenza senza sonda dei siti

Nel [pilota da una coppia](../../../tools/smb-datapath/qualification-8m/sim06/pace-2s-basic-1pair-01/manifest.json) sono completi i 29 GET di ciascun braccio. Si contano 3.563.520 B SMB per braccio, nessuna sovrapposizione, 29 operazioni dati CESA confermate nel secondo braccio e nessun fault maggiore del worker. La traccia del provider è attiva solo in AF_ALG. Il primo GET di ciascuna finestra rientra nei conteggi.

| Misura | Software | AF_ALG |
|---|---:|---:|
| Intervallo fra submission, min / mediana / max, ms | 1.985,943 / 1.999,006 / 2.014,071 | 1.976,128 / 2.000,090 / 2.021,561 |
| Ritardo dall'appuntamento alla submission, mediana, ms | 6,525 | 12,982 |
| Tempo da submission a ricezione, mediana, ms | 45,835 | 21,357 |
| Tempo da comando a ricezione, mediana, ms | 51,923 | 32,111 |
| CPU worker, ms | 610 | 390 |
| Fault minori worker | 871 | 924 |
| NFS, MiB | 472 | 470 |

Le differenze assolute fra bracci hanno mediana 10,986 ms e massimo 26,003 ms per gli istanti relativi di submission. Per gli intervalli fra submission la mediana è 12,892 ms e il massimo 30,735 ms. Il programma e i byte coincidono, la cadenza effettiva differisce. In questa singola coppia con una sola richiesta in volo lo scarto fra i fault del worker è 53, pari a 1,83 per GET. Ogni GET comporta anche apertura e chiusura del file, mentre la sessione resta attiva. Le differenze rispetto ai GET lunghi comprendono questi costi, il parallelismo e i ritardi osservati.

Per riprodurre le statistiche del pilota dalla radice usare `python3 -B tools/smb-datapath/qualification-8m/pace_reduce.py pace-2s-basic-1pair-01`. Le terne in ns riportano minimo, mediana e massimo. La chiave `absolute_paired_difference` è presente solo nel secondo record di ciascuna coppia completa.

### Controllo dei criteri P2

Il lettore incrocia gli SHA-256 del runner, del launcher, della DSO e delle due prove diagnostiche fra il manifest P2 diagnostico e ciascuna serie di misure. Il processo richiede il profilo software per entrambi i bracci. La prova del percorso TX vale nei GET diagnostici. Nelle misure a sonde spente gli eventi del provider rimangono assenti. Il lettore conserva gli arresti con il rispettivo stadio quando disponibile. Le finestre senza avanzamento e i timeout rimangono in tabella, esclusi dalle differenze appaiate.

Per il profilo a NFS limitato eseguire `python3 -B tools/smb-datapath/qualification-8m/pairs.py --screen tools/smb-datapath/qualification-8m/sim06/p2-copy-limit-01`. Il confronto usa differenze stream32 meno stock in unità intere sulle coppie complete. Alle derive assolute fra i due controlli P0 si applicano margini minimi di 8 MiB SMB e 6 MiB NFS per finestra da 60 s e 400.000.000 ns per il p95 della dashboard. Il superamento richiede disuguaglianza stretta prima dell'arrotondamento. Il conteggio delle coppie oltre soglia va interpretato insieme a ordine, integrità, progressione e campioni disponibili.

### Revisione tecnica B3 della cadenza con sonda dei siti

Nel [secondo pilota da una coppia](../../../tools/smb-datapath/qualification-8m/sim06/pace-2s-sites-1pair-01/manifest.json) si confermano 29 READ pieni da 120 KiB per braccio. Lo scarto assoluto degli intervalli di submission fra i due bracci ha mediana 12,574 ms e massimo 34,421 ms. Gli istanti di submission relativi alla finestra differiscono in valore assoluto di 9,934 ms in mediana e fino a 39,145 ms. La latenza mediana fra submission e ricezione è 44,439 ms in software e 27,891 ms in AF_ALG.

| Grandezza | Software | AF_ALG |
|---|---:|---:|
| NFS, MiB | 475 | 468 |
| CPU worker, ms | 630 | 390 |
| CPU thread nelle chiamate, ms | 458,106 | 150,381 |
| Fault minori worker | 864 | 922 |
| Fault minori thread nelle chiamate | 814 | 874 |
| Allocazione iniziale del messaggio | 29 | 29 |
| Copia dei dati nel temporaneo | 785 | 785 |
| Chiamata contigua | 0 | 60 |

Il CSV privato e i record esportati concordano per sequenza, tempi, CPU e totali. Le 58 risposte hanno tutte la sorgente completamente residente. In entrambi i bracci, durante la raccolta dei dati nel temporaneo, la residenza sale da 2 a 31 pagine nella prima chiamata e da 4 a 31 nelle altre 28. I delta corrispondono in tutti i casi ai fault del thread durante la copia. La stessa base virtuale torna in 28 confronti su 28 per braccio, senza spostamenti nella crescita. I 60 fault in più del thread con AF_ALG compaiono solo nella prima chiamata contigua. Nessun fault maggiore. Il riuso della base virtuale è compatibile con la perdita di residenza fra GET. Manca l'osservazione dell'istante e della causa di tale perdita.

### Arresto del primo GET continuo con sonda

Il [primo lotto](../../../tools/smb-datapath/qualification-8m/sim06/b1-sites-01/manifest.json) si è arrestato durante la riduzione del caso software. La risposta corta da 65.616 B occupava il posto 135 su 137 nella sequenza delle chiamate TX. Il lettore esigeva che fosse l'ultima. Il riscontro privato ha confermato 136 risposte da 122.960 B e una da 65.616 B, gli stessi conteggi osservati dal relay e 14 siti in tutte le chiamate. Il record resta interrotto, escluso dalle statistiche. Nessuna finestra successiva è stata completata nello stesso lotto.

Per le **nuove** ripetizioni continue con sonda il controllo richiede il multinsieme esatto delle dimensioni, la sequenza originale dei numeri progressivi, i tempi ordinati senza sovrapposizioni e la corrispondenza con l'istogramma del relay. L'ordine di ingresso nel percorso TX non identifica gli offset dei READ. Il lettore rifiuta ancora una risposta mancante o di dimensione diversa. I controlli delle prove precedenti restano identici.

### Revisione tecnica B3 della prova diagnostica P2

Il [lotto diagnostico](../../../tools/smb-datapath/qualification-8m/sim06/p2-diagnostic-01/manifest.json) ha verificato due GET da 16 MiB, ciascuno con due risposte protette da 8.388.688 B prima del framing. Il tracciato registra il percorso richiesto per tutte e quattro le risposte. Entrambi i bracci usano Nettle in software, senza selettore hardware. Il profilo stock passa per GnuTLS. Il profilo stream32 impiega il cursore. La prova ha usato il runner `a1ccc3a1`, il launcher `a310a780` e la DSO TX `c599541d`. Il manifest conserva gli SHA-256 completi e i digest delle due ricevute e delle tracce numeriche.

| Braccio | CPU thread TX 1 / 2, ms | CPU totale TX, ms | Tempo trascorso nelle due chiamate NAS, ms | Intervallo client del GET, s |
|---|---:|---:|---:|---:|
| Stock | 1.054,966 / 1.065,043 | 2.120,009 | 5.654,518 | 7,221 |
| Stream32 | 984,263 / 985,008 | 1.969,271 | 5.019,030 | 7,019 |

La differenza di CPU del thread sulle due chiamate è −150,738 ms, pari a −7,11%. Per ogni risposta stream32 la prova conferma zero byte di raccolta e ridistribuzione esplicita, zero allocazioni nel cursore, 232 B di memoria ausiliaria contabilizzata, 257 lotti e 259 chiamate interne. In stock i contatori interni delle copie restano ignoti. Il tempo client comprende il relay e i controlli diagnostici. La variazione di CPU riguarda solo la funzione TX nella singola coppia osservata. Restano distinti costo del worker, carico del sistema, tempo di produzione dell'intera risposta e prestazioni con NFS concorrente.

### Revisione tecnica B3 della ripetizione continua con sonda

Il [secondo lotto continuo](../../../tools/smb-datapath/qualification-8m/sim06/b1-sites-02/manifest.json) ha completato entrambi i GET da 16 MiB, senza NFS. L'istogramma delle 137 risposte coincide con il relay per ciascun braccio. La risposta corta, di 65.616 B, compare al posto 132 in software e 137 con AF_ALG. Per il secondo braccio sono confermate 137 operazioni dati CESA. I 274 record numerici concordano con i CSV privati su successione, CPU del thread e contatori.

| Conteggio nelle chiamate TX | Software | AF_ALG |
|---|---:|---:|
| Fault minori durante l'allocazione iniziale del messaggio | 7 | 61 |
| Fault minori durante la copia dell'intestazione | 0 | 2 |
| Fault minori durante la raccolta dei dati | 205 | 1.629 |
| Fault minori durante la chiamata contigua | 0 | 60 |
| Totale fault minori del thread | 212 | 1.752 |
| CPU totale thread, ms | 2.087,849 | 675,426 |
| Ricorrenze della base iniziale, su 136 confronti | 118 | 72 |
| Temporaneo già interamente residente, su 136 risposte piene | 127 | 78 |

Su ogni risposta piena la sorgente è interamente residente al campionamento. Il temporaneo diventa interamente residente entro la fine della raccolta. L'aumento delle pagine residenti durante la copia dei dati corrisponde ai fault del thread in tutte le 272 risposte piene. I totali per le sole risposte piene sono 205 e 1.626. La risposta corta aggiunge tre fault nel secondo braccio. I 60 fault osservati dentro la chiamata contigua si concentrano sulla prima risposta AF_ALG. Nessun fault maggiore, residuo non attribuito o movimento del temporaneo durante la crescita.

Nel flusso continuo la differenza dei fault durante la raccolta è 1.424. Nelle finestre a un GET breve per appuntamento è zero. I due disegni cambiano anche lunghezza dei GET, richieste contemporanee e presenza di NFS. I contatori individuano l'intervallo in cui i fault si manifestano, lasciando aperta la causa della diversa residenza iniziale. Il [riepilogo B1](../../../tools/smb-datapath/memory-8m/site_summary.py) distingue i cambi di base virtuale dalle osservazioni di residenza.

### Revisione tecnica B3 di P2 con NFS limitato

Le [sei finestre](../../../tools/smb-datapath/qualification-8m/sim06/p2-copy-limit-01/manifest.json) hanno copertura di 60 s al taglio, prefissi SMB verificati senza eccedenza rispetto al campionamento e dati NFS verificati. Tutti i 12 confronti TCP hanno continuità confermata. La [tabella per finestra e coppia](../../../tools/smb-datapath/qualification-8m/p2-copy-limit-01.tsv) si ottiene con `pairs.py` senza opzioni sullo stesso lotto. Il software è richiesto in entrambe le configurazioni, la misura diretta del percorso appartiene al lotto diagnostico separato.

| Coppia e ordine | Δ SMB, MiB/s | Δ NFS, MiB/s | Δ pausa file massima, s | Δ p95 dashboard, ms |
|---|---:|---:|---:|---:|
| 1 · stock, stream32 | +0,267 | +0,017 | −0,400 | +36,121 |
| 2 · stream32, stock | 0 | 0 | −1,700 | +16,825 |
| 3 · stock, stream32 | +0,533 | +0,017 | −1,900 | +74,269 |

La differenza è sempre stream32 meno stock. Il guadagno SMB supera 8 MiB complessivi in due coppie, entrambe con stock per primo. Nella coppia inversa i due bracci consegnano 144 MiB ciascuno. Il progresso SMB in byte resta quindi da confermare nell'ordine inverso. La pausa massima del file è minore in tutte e tre le coppie. Il p95 dashboard cresce in tutte, entro 400 ms di scarto, con 20 osservazioni valide per finestra e zero errori. Nessuna perdita NFS. Le differenze di occupazione NAS hanno segno variabile.

Nella finestra r5 stock risultano già residenti 35 pagine SMB su 196.608. Questa finestra concentra 72 dei 104 scarti RX del lotto. Le altre cinque hanno residenza SMB iniziale nulla. La residenza NFS iniziale è nulla in tutte. In r4 stock il delta TCP `total_retrans` arriva a 524 segmenti SMB e 882 NFS. Rimangono zero overrun, errori e drop netdev in tutte le finestre. Conserviamo anche i due casi con maggiori anomalie. Le differenze dei contatori non bastano a spiegare l'andamento delle pause.

### Revisione tecnica B3 di P2 con traccia READ

La [coppia osservata](../../../tools/smb-datapath/qualification-8m/sim06/p2-copy-observed-01/manifest.json) è separata dalle sei finestre di prestazione. Entrambi i bracci hanno completato 476 MiB NFS, con residenza iniziale nulla di entrambe le fixture. Il picco delle richieste READ in volo è 16 MiB. Al taglio rimangono due richieste pendenti per braccio. Per ricostruire gli estremi delle scritture e i contatori dei figli dalla radice eseguire `python3 -B tools/smb-datapath/qualification-8m/observed.py`.

| Misura | Stock | Stream32 |
|---|---:|---:|
| READ da 8 MiB completati, di cui fuori ordine | 15, di cui 1 | 16, di cui 2 |
| Prima ricezione rispetto all'inizio finestra, s | 10,126 | 8,736 |
| Intervallo massimo fra ricezioni, s | 11,263 | 8,471 |
| Prima / ultima scrittura osservata, s | 10,224 / 59,990 | 8,819 / 54,393 |
| Prefisso contiguo e byte scritti al taglio, MiB | 120 | 128 |
| File campionato entro il taglio, MiB | 112 | 128 |
| Durata fra estremi dei campioni dei figli, s | 57,004 | 57,015 |
| CPU dei figli negli intervalli adiacenti, s | 18,31 | 18,16 |
| Fault minori dei figli | 63.529 | 32.786 |
| Massimo RSS osservato di un singolo figlio, KiB | 37.376 | 29.172 |

La prima risposta per entrambi i bracci copre l'offset 8 MiB. Il prefisso diventa scrivibile dopo la ricezione del primo blocco a offset zero. In stock il client ha scritto l'ultimo blocco a 59,989706 s. Pur essendo entro la finestra, questo blocco non compare nell'ultimo campione valido del file. La differenza fra bracci è 8 MiB sulle scritture e 16 MiB sui campioni. Per questo motivo il campo `smb_post_cutoff_bytes` esprime un'eccedenza di byte osservati alla chiusura rispetto al campionamento, senza datare la scrittura.

I tre figli diretti sono stabili nei 58 campioni per braccio. Su 171 intervalli adiacenti tutti i tick e i fault osservati appartengono a un solo figlio. I fault maggiori sono zero. Il massimo di VmHWM coincide con il massimo di VmRSS osservato nello stesso figlio. La riduzione di 30.743 fault minori e di 8.204 KiB sul massimo RSS riguarda questa coppia con strumentazione, senza identificazione indipendente del worker della connessione né misura del picco simultaneo del gruppo.
