# QK-01 · Come riprodurre il traffico Ethernet del guest

Il profilo sperimentale `qk-net-v1` estende QK-01 nel ramo permanente del simulatore. Esegue i servizi r4, salva la geometria del traffico della 8139cp e confronta due ipotesi di arrivo nel modello C2 di SIM-05. Funziona senza modificare QEMU, il firmware e le reti del NAS. Senza `--network` restano il client NFS locale e il percorso storico senza sonda.

## Riproduzione

Preparare [gli ingressi ARM926](README.md#ripetere-da-checkout-pulito) e [l'ambiente del client Samba](audit/README.md#riprodurre-il-client-del-banco). Usare una macchina di laboratorio fidata. Per NFS esterno serve la libreria host libnfs 5.0.2 con ABI `libnfs.so.14`. Il figlio registra il digest della libreria caricata. Non occorrono privilegi, mount NFS del PC o dispositivi TAP. Verificare che l'eseguibile QEMU del banco supporti `-object filter-dump,help` con `maxlen`.

Dalla directory di questa guida, con LAB, PY e le librerie già configurate, usare una directory privata nuova in OUT. La cartella per i temporanei deve avere un percorso breve adatto ai socket Unix NBD.

~~~bash
set -eu
umask 077
mkdir "$OUT"
mkdir "$OUT/tmp"
export QK_TMPDIR="$OUT/tmp"
"$PY" -B qk.py probe --lab "$LAB" --out "$OUT/probe"
"$PY" -B qk.py once --lab "$LAB" --scenario raid1-fast --network host --recheck --out "$OUT/recheck"
for mode in host local; do
    "$PY" -B qk.py once --lab "$LAB" --scenario raid1-full --network "$mode" --out "$OUT/$mode"
done
"$PY" -B -m unittest discover
python3 -B audit/network.py "$OUT" --export "$OUT/summary" --compare-r5
~~~

Il comando `once` controlla due replay identici per pacchetto. Per repliche fresche omogenee usare `pipeline` con le stesse opzioni in una cartella nuova. Il confronto storico di r5 richiede l'oggetto Git indicato in [audit/network.py](audit/network.py). L'export produce un nuovo estratto aggregato con le impronte delle proprie esecuzioni. Tra boot possono variare calendario, ordine, numero delle richieste e delle trame, oltre al seme di avvio.

Per ripetere il solo replay MAC pubblicato, senza accedere a un guest, a un PCAP o ai dati fisici, usare la geometria anonima allegata alla [pagina di laboratorio](../../../wiki/docs/testing/qk01.md).

~~~bash
E=../../../wiki/docs/testing/evidence/qk01/net-v1
(cd "$E" && sha256sum -c SHA256SUMS.txt)
python3 -B audit/network.py "$E"
~~~

## Cosa passa per la scheda

| Profilo | Richieste | Controllo |
| --- | --- | --- |
| `local` | SMB dall'host. NFSv3 TCP via loopback del guest | Verifica del loopback e assenza di RPC NFS sul netdev. Il caso solo NFS può essere silenzioso |
| `host` | SMB e NFSv3 TCP dallo stesso host, attraverso una rete QEMU usernet dedicata | Verifica delle due direzioni per ogni protocollo attivo, contenuti riletti dal client e confrontati nel guest, intervalli di lettura sovrapposti per i casi misti |
| `host --recheck` | Come sopra, con rTorrent reale nel guest e senza peer, solo su RAID1 rapido | Verifica dei 385 indici e digest di pezzo, del file da 24 MiB + 16 B e del progresso fra due campioni. Arresto e assenza del lock di sessione |

Nel percorso host la rete resta `restrict=on`. Le porte TCP effimere inoltrate sul solo loopback raggiungono SMB, mountd e nfsd. Il proxy presenta una porta sorgente non riservata. Per quella sola prova [una copia del lanciatore](net_guest.py) in RAM accetta la porta alta per il solo peer virtuale. L'export è sincrono, con root e utenti ricondotti all'identità della fixture. La root viene ricontrollata dopo il rilascio. Il banco richiede un host senza utenti concorrenti non fidati. Non trasferire questa opzione alla configurazione del NAS.

Il caso locale riusa il client del kernel e `sync`. Il client host usa libnfs e `fsync` sul file. Nel misto host le due letture vengono rilasciate dopo le due scritture e l'apertura dei file. Il caso locale accerta invece la sovrapposizione con il generatore NFS intero. I due percorsi permettono di verificare la visibilità del traffico. Una differenza di tempo o di I/O fra loro non isola il costo della scheda.

## Come leggere i risultati

- [Acquisizione](net_capture.py). Il [filtro QEMU](https://www.qemu.org/docs/master/system/invocation.html) registra una sola volta entrambe le direzioni sul netdev lab, al massimo 64 byte per trama. I prefissi rimangono privati anche se corti. Il PCAP viene eliminato con il guest temporaneo. Restano impronta, indice, tempo relativo in microsecondi, direzione dal guest, lunghezza Ethernet originale senza FCS, servizio dalla porta TCP del guest, classi L2 e indicatore oltre MTU. Rifiutare record parziali, clock decrescenti, VLAN e TCP frammentato. Un digest rileva modifiche successive, senza provare la completezza assoluta della sorgente.
- [Associazione delle fasi](bridge/network.py). Il [clock del filtro 10.2.1](https://github.com/qemu/qemu/blob/v10.2.1/net/dump.c#L60-L90) è virtuale. Gli offset osservati sul file prima e dopo ogni lavoro devono cadere su confini di record. Due letture monotone host racchiudono ogni osservazione. Usare l'intervallo interno per submit e complete NBD separati. Ogni richiesta inviata in tale intervallo conserva il proprio ID fino al completamento H0 simulato, anche se tardivo. Il check comprende la fase `after`. Non sommare fasi annidate o riapplicare RAID1. Nessuna relazione pacchetto → settore è osservata.
- [Contesa](guest/recheck.py). Le fotografie della VM racchiudono l'intero lavoro, inclusi preparazione e controllo. I delta CPU sono tick del guest, i fault sono eventi, nr_dirtied e nr_written pagine, i volumi NBD settori da 512 B. MemAvailable, Cached, Shmem, Dirty e Writeback sono due estremi in KiB. I conteggi riguardano il sistema intero. Il recheck usa la [fixture BitTorrent](../../../buildroot/full-system/test-rtorrent-hash.py) adattata alla RAM. Si avvia prima del rilascio dei lettori. Il secondo conteggio precede l'attesa del completamento finale. Il progresso fra campioni non dimostra coincidenza con ogni READ. Restano da provare recheck su ext4 a residenza nota, carico da peer e scarico differito delle scritture.
- [Replay](net_replay.py). La prima ipotesi usa il calendario catturato. La seconda serializza per direzione a 1 Gbit/s con padding minimo, preambolo, FCS e intervallo tra trame. Ogni record offre una ricezione o una disponibilità TX al modello C2, con refill, passaggio di proprietà dei descrittori, IRQ Orion e NAPI. Unità di lavoro, ipotesi DMA e pacchetti visti da Linux sono distinte. La sonda non vede mappature DMA, catene di descrittori, offload o comportamento fisico della cache. Contare sempre scarti e lavoro pendente. Il campo storico `quality.losses` non certifica l'assenza di scarti simulati. Controllare `network.captured` e `network.wire`.
- Ogni calendario MAC gira autonomamente. `--costs` rimane riservato allo storage, il MAC usa `mid`. Non sommare le due occupazioni CPU come se fossero una simulazione con arbitraggio comune. Il guest non riceve risposte simulate. Né H3 né CESA sono eseguiti nel guest. Le ricevute r5 vengono verificate separatamente per il catalogo storico e rimangono escluse dalla taratura.

Per tornare al controllo usare `--network local`. Per disattivare del tutto la sonda omettere entrambi i nuovi flag. Non resta alcun servizio installato sull'host o sulla scheda fisica.

## Contesa su un solo core · core-v1

Dalla cartella `tools/kirkwood-sim/qk01`, con Python 3.11 o successivo, il primo comando usa solo gli allegati del ramo. Il secondo parte dal pacchetto privato con la sua impronta, accetta anche gli altri due avvii di rete e richiede una nuova destinazione.

```sh
python3 -B audit/contention.py ../../../wiki/docs/testing/evidence/qk01/core-v1
python3 -B shared.py "$RUN/packet.json" "$OUT"
```

Per rigenerare il solo estratto del recheck originale usare `audit/contention.py NUOVO --export "$RUN/packet.json" "$OUT"` accanto a `net-v1`. Riusa `geometry.json.gz`. In `members.json.gz` ogni riga NBD contiene ID, membro, operazione, settore, numero di settori, FUA, invio e completamento in ns relativi. I settori appartengono alle immagini sintetiche del guest. La proiezione conserva le richieste dei membri anche fuori dai lavori. Il completamento osservato fissa il limite della cattura e resta separato da quello H0.

### Allineamento e ipotesi

- Il tempo di riferimento parte dal marcatore host di boot. Ogni blocco di trame del lavoro può traslare rigidamente entro i suoi limiti interni. Si provano primo, mediano inferiore e ultimo scostamento compatibile. Lo spazio TX massimo di una trama TCP è stimato in `max(0, length − 54)` byte. Le letture SMB e NFS host devono avere entrambe abbastanza capienza nel proprio intervallo. Il filtro è ottimistico, include eventuali ritrasmissioni e non attribuisce i dati alle singole richieste. Se manca una posizione compatibile il replay si ferma.
- Tutti i bracci usano SIM-05 C2 e H0 con costi `mid`, un core, un Orion e un canale di memoria. `base` e `bus` isolano NIC e dischi senza lavoro applicativo aggiuntivo, prima con trasferimenti istantanei e poi con 256 MiB/s. Per `software` e `cesa` lo stesso lavoro è ripetuto con bus ideale, FIFO e turni da 4 KiB fra richieste, con cambio turno gratuito. Sono ipotesi di sensibilità. Ogni trasferimento attivo detiene il canale in esclusiva.
- Ciascuna direzione NIC ha una FIFO illimitata prima del timer e del ring. Una trama richiede un trasferimento e un descrittore ipotetico. Anche una trama poi scartata ha impegnato il bus. Il traffico immesso non dipende dalle risposte del modello. Una diluizione degli arrivi può nascondere saturazione. H0 serializza per porta. DMA prima del servizio del disco in scrittura, dopo in lettura. Flush e barriera FUA occupano il disco senza un secondo trasferimento. I prezzi H0 del supporto restano aggregati e separati dal costo aggiunto del bus.
- Nel solo intervallo GET si offrono due passaggi per risposta SMB e un passaggio per pezzo del recheck, con avanzamento proporzionale ai byte e una sola unità in volo per produttore e lavoro. Il ritmo dei pezzi è ipotetico. I pezzi residui possono finire oltre il GET. In software il produttore attende i dati prima del calcolo, lasciando disponibile il core. È un limite ottimistico, senza stalli di cache. In CESA il task di invio precede la FIFO condivisa. Una sola operazione possiede il percorso dal trasferimento DMA al termine del calcolo. L’IRQ finale richiede CPU. Il modello non emula il routing CESA o la crittografia. I coefficienti in `core_load.PRICES` sono sintetici.

### Leggere i contatori

`observed` si chiude al più tardo fra fine lavori e completamenti NBD osservati. `pending_at_end` mostra più viste, talvolta sovrapposte, delle operazioni sospese. `total` include il drenaggio. Tutte le durate sono in ns. Il modello riconcilia quattro intervalli disgiunti per ogni tratto del calendario.

```text
elapsed = cpu_only + device_only + cpu_device_overlap + neither
cpu_busy = irq + napi + deferred + task
dma = cpu_dma_overlap + idle_dma
```

`autonomous_ns` misura l’unione di DMA, calcolo CESA e attività dei dischi. `media_port_sum_ns` somma le durate delle singole porte anche quando sono contemporanee. `neither_ns` può includere l’attesa software della memoria. `cpu_queue` separa l’attesa fino alla prima esecuzione e il tempo dopo una prelazione. Le attese di più richieste possono superare il tempo trascorso. Il tempo dei produttori in `transfer_ns` comprende già la coda del bus. Anche `irq_off_ns` è parte del tempo CPU.

Una sentinella di durata zero entra ogni millisecondo nella coda task di ciascun lavoro. `get_probes` considera le sole sentinelle che cadono nelle letture SMB. Le differenze sono calcolate per ID, indice e istante di rilascio, prima dei percentili. Valori positivi indicano maggiore attesa nel primo termine del nome della differenza. Il risultato descrive la disponibilità simulata del core. Non predice la durata dei GET, il throughput del NAS o la politica migliore. Nessuna taratura sulle riserve o sui verbali funzionali r5.

### Dove si forma la coda del bus? · dma-v1

```sh
E=../../../wiki/docs/testing/evidence/qk01
python3 -B audit/dma.py "$E/core-v1" --check "$E/dma-v1/results.json"
```

L’osservatore legge lo stato fra due eventi già previsti. Il controllo confronta le impronte delle tre matrici complete con `core-v1` e ricostruisce i contatori nelle 15 configurazioni con banda finita. I nove controlli istantanei rimangono nel confronto delle impronte. Non è definita una banda fisica per questi controlli.

- **Occupazione.** `busy_by_user_ns` misura gli intervalli di trasferimento concessi sul bus unico. Ethernet raggruppa RX e TX, SATA i due membri. Nel profilo CESA il calcolo e la coda del motore sono separati dalle concessioni DMA. Nel profilo software il traffico dei produttori rimane nella voce `software`. Nessun invio XOR fa parte dello scenario RAID1.
- **Banda.** `bytes` conta i byte modellati che attraversano il canale, anche per la porzione di un turno che interseca un GET. `effective_MiB_s` divide il volume per il tempo trascorso. Per aggregare GET di durata diversa sommare separatamente byte e durate. `high_ms` conta gli intervalli completi da 1 ms occupati per almeno il 90%, a partire dall'inizio di ciascuna finestra. Il resto finale entra comunque nel volume. Non sono incluse tutte le transazioni DRAM, le scritture differite, i descrittori e il traffico delle cache.
- **Attese.** Ogni riga di `wait_by_client_server_ns` identifica chi attende, ogni colonna chi detiene il bus. La diagonale conta la coda nella stessa famiglia. `other_user_wait_ns` include anche le interferenze con il software, `other_device_wait_ns` solo quelle fra periferiche diverse. Un intervallo può ritardare diverse richieste. `queued_wall_ns` lo conta una volta sola. Le code a monte del bus, ad esempio un frame dietro il precedente nella stessa direzione, sono escluse.
- **Lavoro indipendente.** `idle_dma_total_ns` misura l’intersezione fra core inattivo e trasferimenti DMA. `idle_cesa_by_source_ns` ne dettaglia la quota CESA. `contiguous_slots` contiene tre limiti alternativi. Per ogni intervallo continuo L si contano le unità intere di 10, 50 oppure 100 µs che vi entrerebbero, senza sommare le tre alternative. Il calcolo ipotizza lavoro già pronto, senza altri accessi al bus, dipendenze o spese di dispatch. `cpu_and_bus_idle_ns` richiede entrambe le risorse libere, anche quando il disco o il motore stanno ancora lavorando.

`drained` comprende avvio, intervalli fra lavori e drenaggio. `get.pre` e `get.post` ritagliano il medesimo calendario agli estremi delle due letture, prima e durante il check RAID. Per riprodurre le differenze conservare l'allineamento e il profilo di arbitraggio.
