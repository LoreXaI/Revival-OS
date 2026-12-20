# QK-01 · Verifica indipendente

Il riferimento prima delle prove è [EXPECTATIONS.md](EXPECTATIONS.md). Il controllo verifica il suo SHA-256 prima di elaborare i casi. Le repliche usano la stessa famiglia di sviluppo. Non costituiscono una riserva fisica.

Dal checkout completo del ramo QK, nella directory `tools/kirkwood-sim/qk01`, con i prerequisiti del banco e una cartella di uscita privata e vuota, usare l'interprete dell'ambiente indicato per QK. Ad esempio, con `LAB` che punta alla directory degli artefatti verificati e `OUT` esterna al checkout,

```sh
set -eu
umask 077
PY="$LAB/smb-191-server/env/bin/python"
"$PY" -B audit/negative.py > "$OUT/synthetic.json"
"$PY" -B audit/legacy.py "$LAB" > "$OUT/legacy.json"
"$PY" -B qk.py pipeline --lab "$LAB" --scenario raid1-fast --out "$OUT/pair"
"$PY" -B audit/negative.py "$OUT/pair/r1/packet.json" > "$OUT/adversarial.json"
"$PY" -B audit/external.py "$OUT/pair/r1/packet.json" > "$OUT/external.json"
git status --porcelain
```

Per ripetere una singola regressione usare `--profile md` o `--profile services` in `audit/legacy.py`. I due runner storici sono processi separati e intatti. Il primo verifica l'inventario MD e il caricamento dei moduli sulla root ARM926 con i moduli di laboratorio. Il secondo esegue il proprio overlay su copia privata della root, compreso lo stato RAID simulato sui dischi temporanei. Mantiene separate le verifiche di policy access e accounts opzionali. Il volume di stato ext4 effimero ha l'UUID atteso dalla root. Ciascun boot riceve una copia VersatilePB con un nuovo seme RNG. L'originale e i runner vengono controllati prima e dopo. Non pubblicare console o file del guest.

## Verifiche discriminanti

- `negative.py` ricostruisce il bilancio indipendente degli eventi con i byte, i flush e le scritture FUA di ogni membro. Modifica anche un risultato a valle simulando una seconda duplicazione RAID1. Le alterazioni semantiche degli ingressi hanno un nuovo digest valido per non confondere gli errori con un semplice danno al file. Un digest ricalcolabile verifica la coerenza interna e richiede comunque provenienza tramite commit e manifest.
- La traslazione dell'origine dell'host e la variazione della durata di risposta del backend a invii invariati devono lasciare identico il replay temporale. Gli intervalli fra invii restano quelli osservati sull'host. Questa dipendenza è intenzionale e impedisce di usare i risultati per prevedere le richieste che il guest emetterebbe a latenze diverse.
- Aumentando il costo di un settore, ogni membro deve assorbire esattamente il costo supplementare per i suoi settori. Una traccia sintetica senza flush né FUA resta identica se cambia il solo costo del flush. Non si impone un aumento proporzionale del tempo di fine, perché attese e sovrapposizioni possono assorbire l'intervento.
- `external.py` lavora su oggetti Git già disponibili. Richiede Ethernet `389ded37b221669903200be7f369efce8482325c` e `6c405bb087850471627ec7fdb0860542c143d473`, Samba `9131d2989d3b01e17fb86486ccf0ddc3f273c942`, simulatore `ee95a8b1243a0d8f0f71a6054ba265b4a4733552`. Verifica la sostituzione di pause-01, rigenera i sei lotti K6 provider in una cartella temporanea e confronta i file byte per byte. Non scrive sui rami di origine e non esegue fit. Il confronto opzionale con il guest controlla taglia READ, classe di domanda NFS e integrità. Un limite NFS nel guest non equivale alla stessa cadenza ottenuta sul banco. I settori rilevati agli estremi rimangono aggregati. Nessun orario fisico viene importato nel replay.

I risultati con SHA, contatori e limitazioni vanno riportati insieme alla revisione eseguita. La sola disponibilità degli script non prova l'esito della campagna.

## Riprodurre il client del banco

La verifica del binario da sola non rileva una transizione dei simboli privati di Samba nelle librerie di sistema. Prima del guest eseguire `"$LAB/smb-physical-size.DGoNy68D/client/usr/bin/smbclient" --version` nello stesso ambiente di prova. Il client sigillato è 4.23.6 Ubuntu 1ubuntu2.4. Dopo l'aggiornamento delle librerie del PC a 1ubuntu2.8 il caricatore lo rifiuta. Per la replica indipendente è stato usato un albero privato dei pacchetti amd64 della stessa revisione, estratti da B dalla snapshot Ubuntu firmata 20261210T120000Z. Verificare [i pacchetti](client.sha256) e la firma dell'indice alla fonte. Non sostituire i pacchetti dell'host. Estrarre gli archivi verificati con `dpkg-deb -x` nella stessa directory privata e limitare la ricerca delle librerie ai processi del banco:

```sh
D="$OVERLAY/usr/lib/x86_64-linux-gnu"
env LD_LIBRARY_PATH="$D:$D/samba" "$LAB/smb-physical-size.DGoNy68D/client/usr/bin/smbclient" --version
env LD_LIBRARY_PATH="$D:$D/samba" "$PY" -B audit/legacy.py "$LAB" > "$OUT/legacy.json"
env LD_LIBRARY_PATH="$D:$D/samba" "$PY" -B qk.py pipeline --lab "$LAB" --scenario raid1-fast --out "$OUT/pair"
```

Il controllo dei servizi richiede quattro risultati applicativi e la verifica finale di integrità della root. La verifica MD richiede il proprio risultato. Le asserzioni del wrapper identificano ogni messaggio per contenuto e molteplicità.

L'inventario [captures.sha256](captures.sha256) indica con `./` i file nell'archivio della prima campagna e con `independent/` quelli nell'archivio separato di A3. I file grezzi restano esterni. Per verificare la prima campagna dalla sua radice usare `grep '  \./' "$AUDIT/captures.sha256" | sha256sum -c -`. Per la seconda, dalla sua radice, usare `sed -n 's|  independent/|  |p' "$AUDIT/captures.sha256" | sha256sum -c -`, indicando come AUDIT la directory di questo documento.
