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
