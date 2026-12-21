# ETH-06 F2.5 v2 · Copertura del trasferimento e costo della raccolta

Estensione sperimentale di [T0 v4](../t0) per H3 monoprocessore little endian, PREEMPT_NONE. Il [turno con SATA-01B](../turn) resta successivo a Samba/SYS-01. I dati sono separati dalle calibrazioni. I due controller, il MAC Marvell e la perturbazione vanno ancora verificati sul ferro.

## Decisione per il turno

* Conservare T0 statico leggero. Per un GET da conservare integralmente su due porte preferire **32.768 poll e 262.144 eventi per porta** se la memoria del carico lo permette. I 27,5 MiB dinamici sono 11,5 MiB di poll e 16 MiB di eventi. Sul profilo ordinario ricostruito bastano 131.072 eventi per porta, pari a 19,5 MiB complessivi. Si sceglie la taglia prima di armare. I 466 MiB in quiete sono un riferimento, senza garanzia di disponibilità sotto carico.
* Eventi per porta = IRQ + 2 × poll + SKB RX e TX selezionati + due marcature per richiesta di ritrasmissione effettivamente osservata a entrambi i punti. Una banca comune TCP/IRQ per porta, distinta dalla sua banca poll. Nessun prestito fra le porte. Il passo T0 agisce solo sui record da 184 B. Un passo 17 riduce il dettaglio NAPI e lascia i due eventi da 32 B ai bordi di ogni poll attivo.
* Verificare su prefinestra compatibile i conteggi per porta, le riserve RAM, lo spazio virtuale e la durata, compresi margini temporali e burst. Con il 25% di riserva progettuale, se la stima supera 26.214 poll su una porta, passare a 65.536 poll su quella porta oppure sospendere la cattura integrale. Con entrambi i banchi a 65.536 e gli eventi al massimo servono 39 MiB. Per 262.144 eventi la stima limite analoga è 209.715. Una riduzione di risoluzione richiede una traccia esplicitamente distinta.
* [Storia](history/README.md) per contatori e finestre reali dei 28 GET, modelli di raggruppamento e raffiche. [Sensibilità](sim/README.md) per gli scenari indipendenti di clock, banda e cache, compresa la sollecitazione a 143.051 eventi. I massimi dei contatori alle estremità non ricostruiscono una trama o l'ordine degli ACK. Il margine di progetto non è un intervallo di confidenza.

## Ciclo di una generazione

Un solo operatore controlla i parametri 0600. Tutte le operazioni di configurazione ed esportazione avvengono fuori misura. Nessuna scrittura sul NAS fa parte del replay. La build usa il driver incorporato e le due definizioni di compilazione descritte in [build-v2](build-v2/README.md).

1. Confermare entrambe le catture a zero, i due ifindex e i ruoli delle porte. Preparare `f25_sizes` con cinque decimali separati da virgola, nell'ordine poll0, poll1, eventi0, eventi1, circolare. Esempio a due porte `32768,32768,262144,262144,0`. Ultimo campo 0 lineare, 1 circolare comune ai banchi dinamici. I poll ammettono 4.096, 16.384, 32.768 o 65.536 record, zero mantiene i 256 statici lineari. Gli eventi ammettono anche 131.072, 262.144 e 524.288, massimo **524.288 in totale**. Zero esclude quella banca, la seconda richiede la prima. Un rifiuto di allocazione libera la preparazione parziale. Nessuna allocazione sul percorso caldo.
2. Assegnare `t0_ifindex` e `t0_peer`, controllare identità e corrispondenza delle porte. Usare un flusso IPv4 TCP già stabilito per porta, senza VLAN o frammenti, in init_net. Rilevare gli estremi TCP e l'identità delle socket durevoli. Escludere altri flussi con tuple ambigue. Abilitare T0 a passo 1 se si richiede ogni poll e, separatamente, `f25_capture`. I campi decimali di quest'ultimo sono modalità e uno o due gruppi di cinque valori (ifindex, IPv4 locale e remoto in ordine host, porta locale e remota). Passare i filtri in memoria privata senza registrarli nelle ricevute.
3. Per il GET intero usare **modo 2**, stop manuale, e includere i bordi con sovrapposizione provata. Per conservare la storia immediatamente precedente a un'anomalia, modo 1 circolare. Il primo esito locale di ritrasmissione avvia una coda di 64 eventi condivisa fra le porte, poi si ferma la sola raccolta F2.5. La coda può restare incompleta. Il trigger può essere un errore, non attesta perdita sul cavo. T0 ha comando di arresto separato.
4. Prima di chiudere la connessione, congelare con `f25_capture=0` e `t0_capture=0`. Attendere la fine delle callback e richiedere i metadati leggibili, senza accettare EBUSY come successo. Salvare dimensioni, intestazioni F2.5 e pagina zero per ciascun `t0_port` con `t0_offset=0`. Leggere fino a EOF i file attivi `/proc/mv_f25/{poll0,poll1,events0,events1}` (0400). L'esportatore fornisce blocchi binari in ordine cronologico, sostituisce il puntatore di motivo e azzera il riempimento. Trasferire a flusso sul PC dopo il blocco, senza duplicare i banchi sul NAS.
5. Confrontare byte, impronte, contatori, ancoraggio, clock e stato di ogni porta. Congelare la ricevuta anche in caso di errore. Chiudere tutti i lettori, poi liberare con `f25_sizes=0` e confermare la restituzione della memoria. I lettori aperti impediscono rilascio e riarmo. La verifica della copia spetta all'operatore. Un nuovo armamento dinamico richiede una nuova preparazione.
6. Rigettare come GET intero ogni finestra con perdita, sovrascrittura, anticipo dello stop, estremi non coperti, cambio d'identità, evento senza origine, risposta mancante o errore di decodifica. Il [recupero di una parte interna](clock/INNER.md) riguarda solo l'anello automatico e richiede ulteriori prove. Conservare il verdetto di incompletezza.

## Interpretazione

L'ingresso IRQ precede la prova di lavoro sul dispositivo. I bordi NAPI e gli identificatori di poll/IRQ danno l'ordine locale. Non provano che una specifica IRQ abbia causato un poll. Si registra RX prima di GRO e TX prima di TSO, inclusi gli ACK. I timestamp software comprendono il percorso fino alla scrittura. Il numero di segmenti TCP può essere diverso dal numero di SKB. Le marcature 6/7 seguono la contabilizzazione di ritrasmissione e l'esito nel mittente TCP locale. Non coprono i ritorni precedenti e non identificano il timeout, la causa del riordino o il momento di uscita dal MAC. Per RX verso il NAS serve anche il mittente esterno.

Usare [decoder v2](clock/V2.md), [correlazione e sincronizzazione](clock/README.md) e decoder poll in `sim/decoder`. Per QK-TCP conservare geometria, incertezza fra orologi, direzione e ambiguità. Un'eventuale cattura esterna deve conservare soltanto metadati derivati sul punto di osservazione, senza contenuto, IP, porte o sequenze assolute. Annotare posizione rispetto agli offload e perdite del collettore. Delimitare lo scarto fra clock prima e dopo. Se non è possibile assegnare un ordine univoco mantenerlo indeterminato. Nessun abbinamento a un peer fisico è stato qualificato da queste tracce sintetiche.

## Riproduzione

Dalla radice di questa directory impostare EVIDENCE alla directory assoluta `wiki/docs/testing/evidence/eth06` del ramo sperimentale. Python 3.10+ senza ottimizzazione.

```sh
set -eu
for d in build-v1 build-v2 clock sim history
do
    (cd "$d" && sha256sum -c SHA256SUMS)
done
(cd build-v1 && python3 -B verify.py)
(cd build-v2 && python3 -B verify.py)
(cd clock && sha256sum -c f25-inner.sha256 && sha256sum -c f25-v2.sha256 && python3 -B -m unittest -q)
(cd sim && python3 -B -m unittest -q && python3 -B ring_budget.py "$EVIDENCE" | cmp - budget.json)
(cd sim/decoder && python3 -B -m unittest -q)
(cd history && python3 -B -m unittest -q && python3 -B full.py "$EVIDENCE" | cmp - full.json)
python3 -B arm/check_results.py "$EVIDENCE/f25-v2"
```

La ricostruzione richiede i sorgenti esatti Linux 6.12.119 applicati a H3, incluso T0 v4. Il generatore verifica entrambe le impronte e scrive due sorgenti e due patch incrementali in una directory privata vuota. Per rigenerare il solo controllo [v1](build-v1/README.md), in una copia privata del generatore applicare prima `patch --fuzz=0 instrument.inc < v1.diff` nella copia di capture. Il decoder v2 e la prova a volume pieno usano la versione corrente.

```sh
export PKG="$PWD"
# TMP, T0 e TCP devono indicare percorsi assoluti. CC e QEMU sono
# il cross compiler GNU ARM soft-float e qemu-arm.
cd "$TMP"
python3 -B "$PKG/capture/derive.py" "$T0" "$TCP"
cp mv643xx_eth.c T0.c
cp "$PKG"/arm/* .
export PYTHONPATH="$PKG/clock:$PKG/sim/decoder"
sh replay.sh matrix
cmp matrix.json "$EVIDENCE/f25-v2/matrix.json"
sh full.sh volume
python3 -B verify_full.py volume
```

L'eseguibile ARM estrae funzioni effettive dal sorgente generato e sostituisce gli oggetti kernel con fixture. Si verificano anche l'ordine circolare, i campi riservati, l'assenza di allocazioni nel ciclo e il rilascio. Il profilo di volume ripartisce i conteggi uniformemente su poll sintetici a budget nullo, con pacchetti RX e ACK TX. Serve a esercitare il formato e la saturazione. Le raffiche alternative sono simulate in history. Le impronte dei dati sintetici con clock deterministico devono coincidere. I tempi CPU del processo in `micro.json` e `full.json` (pubblicato come `volume.json`) variano. Sei repliche per cella, ordine alternato delle capacità nel volume. In micro i modi da −1 a 6 sono controllo senza sonde, OFF, statico 256, poll, eventi, entrambi, poll a passo 17 e ritorno OFF. Nessun rapporto temporale QEMU viene proiettato sul NAS.
