# ASYM-01 · Come riprodurre la selezione?

**Linux 6.12.119, ricerca offline per 1.91.** Prima scelta Ethernet
[H3 e ring statico](ether/README.md). La prova NFSD usa esclusivamente
il loopback del guest ARM926 su dispositivi sintetici. Le patch restano
fuori da firmware e immagini di distribuzione. Il [protocollo di verifica](nfs/fixture.md)
separa le condizioni in cui è possibile offrire una pagina da quelle di ripiego.

## Replay senza compilazione

Dalla radice del simulatore, con Python 3 e una destinazione nuova.

```bash
set -eu
K=$PWD
D=$K/wiki/docs/testing/evidence/asym01-selezione/v1
J=$K/tools/kirkwood-sim/asym01/convergence
T=$(mktemp -d)
(cd "$D"; sha256sum -c SHA256SUMS.txt)
python3 -B "$J/ether/ether.py" "$K" > "$T/ether.json"
cmp "$T/ether.json" "$D/ether.json"
python3 -B "$J/reduce.py" "$D/observations.json" > "$T/results.json"
cmp "$T/results.json" "$D/results.json"
python3 -B "$J/check.py" "$D"
```

Per ricostruire observations.json, usare `reduce.py --extract "$ARCHIVE"`
sul deposito privato converge. Servono h3-final.log, module.config e
per ciascun avvio log, services.sh e run/{console,start.json,end.json}.
Sono verificati i pin dei grezzi, i profili, le due firme di fine e la
presenza dei confronti di contenuto. I contatori STATS sono cumulativi
per boot. Il riduttore sottrae i bordi consecutivi. I campioni di CPU
includono il client e il server. Somma user, nice, system, irq, softirq e
steal una sola volta. Il denominatore è 16 MiB + 37 B. Il costo di ripristino
su errore non è incluso in ordinary_copy_B, che conta solo il payload rimasto
al percorso di copia ordinario in caso di successo completo. I registri
sintetici contengono numeri di inode del solo tmpfs effimero.

## Rigenerazione nel laboratorio

Conservare il [kit precedente](../rxcopy/README.md) e i suoi ingressi.
R punta alla radice con out, G a tools/raid1-opt-02/guest del commit
11f62d77d875f4bd9d5f309120771cd2bef9480f. Usare Bash, sorgente ARM926
congelato RAID1-OPT-01, toolchain Bootlin, QEMU e strumenti QK-01 già
verificati. Eseguire i guest solo nella finestra assegnata. Non eseguire
sull'host gli script di servizio generati. Nessuna interfaccia di rete
esterna. Verificare spazio per due alberi kernel e destinazioni nuove.

```bash
export R G
nice -n 19 bash "$J/nfs/build.sh" "$T/images"
bash "$J/nfs/replicate.sh" "$T/images" "$T/run"
cp "$T/images/linux/.config" "$T/run/module.config"
```

Le quattro immagini baseline, miss, guarded e fault includono ciascuna
sei moduli da caricare nel guest. La ricostruzione del laboratorio ha
riprodotto i quattro zImage e i 24 moduli byte per byte. I tempi e il numero
di cessioni ext4 dipendono anche dall'ordine con cui arrivano le RPC.
La replica è un confronto funzionale. Non attendersi log identici.

Per la sola compilazione H3 usare un checkout pulito della candidata
a6c926c692ec84652811d394b080033b810ccab5, tarball Linux originale,
.config H3/96 e CROSS_COMPILE della medesima toolchain. Il primo script
riusa la ricetta della candidata fino a olddefconfig. Il secondo
aggiunge ALIGN, PAGE, MISS ed EXT4. L'iniezione guest è esclusa.

```bash
set -euo pipefail
export CROSS_COMPILE
nice -n 19 bash "$J/nfs/h3-prep.sh" "$CANDIDATE" "$TARBALL" "$CONFIG" "$T/h3"
nice -n 19 bash "$J/nfs/h3-build.sh" "$T/h3" | tee "$T/run/h3-final.log"
python3 -B "$J/reduce.py" --extract "$T/run" > "$T/new.json"
python3 -B "$J/reduce.py" "$T/new.json" > "$T/new-results.json"
```

L'ordine di applicazione è vincolante. Il ramo di distribuzione non usa
queste patch. Per il ritorno chiudere il guest ed escludere l'intero
output sperimentale, conservando i registri. Per il controllo testuale
applicare patch -R in ordine inverso nel solo albero temporaneo.

## Interpretazione dei modi

| Modo | Percorso |
|---|---|
| 0 | originale in baseline, parametri spenti in miss |
| 20 | RX-ALIGN a vettore unico |
| 21, 22 | RX-PAGE tmpfs con controllo separato, reintegro immediato o differito |
| 23 | tmpfs, offerta dopo la ricerca nativa, reintegro differito |
| 24 | come 23, al primo riscontro rinuncia per il resto della RPC |
| 25 | ext4, offerta dopo la ricerca senza creazione, riserva privata per il retry |

Il filtro sul record serve a selezionare la disposizione dei vettori.
Restano attive decodifica, autorizzazioni e validazione del messaggio.
Per cambiare i parametri del prototipo attendere zero worker e proprietario
esclusivo. Gli hook sono attivi solo con ARM, NFSD integrato o modulare,
tmpfs, senza NUMA, memcg e THP. Il registro temporaneo delle offerte
usa task, file e iteratore, con armamento di una singola posizione per
ext4. Anche il costo delle ricerche, del lock e della riserva va compreso
nel bilancio. Nessun puntatore al payload ceduto deve essere riletto
dopo lo sblocco. Le parti di prova non sono API di produzione.
