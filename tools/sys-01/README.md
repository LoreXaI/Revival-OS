# SYS-01 · Confronto dei servizi r5 a riposo

Questo ramo contiene due proposte sperimentali indipendenti. La [scheda di prova](../../wiki/docs/testing/sys-01.md) distingue carico per controllo, lavoro per intervallo e verifiche ancora da fare sul NAS. Non serve un NAS per queste prove.

## Verificare il risultato pubblico

Da questa directory, con Python 3.11 o successivo, eseguire

```sh
V=../../wiki/docs/testing/evidence/sys-01/v1
(cd "$V" && sha256sum -c SHA256SUMS.txt)
python3 -B report.py "$V/traces.json" | cmp - "$V/results.json"
python3 -B -m unittest test_report
```

Per ciascuna condizione in `trial.CASES` si controllano la coppia dei sorgenti, gli estremi dei cinque intervalli, il conteggio dei task, i cicli completi e gli esiti dei lock. Un errore di contratto ferma il replay. I dati dei singoli servizi conservano le unità nell'ordine di `fields`. I tempi CPU del guest non entrano nella calibrazione.

## Ricostruire la misura privata

Usare un checkout separato di [QK-01 alla revisione della prova](https://github.com/LoreXaI/Revival-OS/tree/af6f16ab7a9726b6d21cc5226b0b610657f8ec68/tools/kirkwood-sim/qk01/eth06/observer/idle). Seguire le istruzioni della pagina collegata fino a build-meter.sh compreso. Servono gli input archiviati, una p1 in file regolare, le variabili LAB, P1, CC, K, QK_IDLE_CIDR e Q che punta alla directory qk01. Impostare WORK sul percorso assoluto di una directory nuova. Eseguire senza privilegi.

```sh
set -eu
umask 077
python3 -B trial.py "$WORK"
PYTHONPATH="$Q" python3 -B analyze.py "$WORK" >"$WORK/traces.json"
python3 -B report.py "$WORK/traces.json" >"$WORK/results.json"
```

Il programma crea una base QK con chiave TLS effimera e tre copie che ricevono rispettivamente web, termica o entrambe. Il controllo della p1, le letture di ritorno dei due file e la verifica ext4 precedono gli avvii. Ogni avvio usa solo hardware virtuale, dischi sintetici nuovi e una rete senza uscita. Il lanciatore impiega fino a quattro guest. Conservare tracce e console in privato anche in caso di interruzione, ritirare le copie delle immagini e le chiavi dopo la verifica. Gli avvii sono distinti e possono cambiare fase.

Il ciclo web è delimitato dalle uscite di due sleep consecutivi interni all'intervallo. I campi di patterns sono creazioni, exec di awk, sha256sum e stat, e frequenza della combinazione. Controllare anche una chiamata a network-native e a revival-web-tls completata per giro. Nel ciclo termico si usa il riconoscimento del checkpoint di QK-01 con il numero di cat previsto per quel sorgente. Ogni sottoalbero storage o discovery contiene tempo di nascita rispetto al primo marcatore, confini, conteggi, stati di uscita Linux di flock e storage-protection. Il valore 256 corrisponde a uscita 1. Un ciclo al bordo non vale come intero.

## Regressioni su file sintetici

Dalla radice del ramo, con TMPDIR privata, BusyBox e strace disponibili, eseguire

```sh
set -eu
tmp=$(mktemp -d)
base=cf205050549800bd6593fad9b82eab1fc34fc8c7
web=buildroot/package/revival-lan-observer
fan=buildroot/thermal-autonomy
git show "$base:$web/web-access-policy.sh" >"$tmp/web.sh"
git show "$base:$fan/stable/fan-sensors.sh" >"$tmp/fan.sh"
python3 -B "$web/test-web-cycle.py" --reference "$tmp/web.sh" --trace
python3 -B "$web/test-web-cycle.py" --reference "$tmp/web.sh" --trace --busybox "$(command -v busybox)"
python3 -B "$fan/test-fan-sensors.py" --reference "$tmp/fan.sh"
python3 -B "$fan/test-fan-sensors.py" --shell busybox sh
(cd "$fan" && python3 -B test-adaptive-fan.py)
```

Per BusyBox ARM della p1 usare il lanciatore ARM in modalità utente e la radice estratta con `test-fan-sensors.py --shell "$EMU" -cpu arm926 -L "$P" "$P/bin/busybox" sh`. La prova termica usa valori sysfs testuali a riga singola. Il formato anomalo viene respinto. Il validatore IPv4 generale conserva la tolleranza preesistente sui separatori. Il suo irrigidimento richiede un controllo distinto dei chiamanti.

## SYS-01 · Sincronizzazione del campionatore

La seconda serie usa solo copie QK-01 monouso. Le modifiche funzionali restano in questa directory. Non installare il coordinatore nella root del prodotto. I file in `buildroot` presenti su questo ramo restano le due ottimizzazioni v1.

### Replay senza guest

Dalla directory corrente con Python 3.11 o successivo, Git, BusyBox e asserzioni attive, con TMPDIR in una directory privata dal nome semplice, eseguire

~~~sh
set -eu
V=../../wiki/docs/testing/evidence/sys-01/sync-v1
(cd "$V" && sha256sum -c SHA256SUMS.txt)
python3 -B sync_reduce.py "$V/observations.json" | cmp - "$V/results.json"
python3 -B collision_report.py "$V/collisions.json" | cmp - "$V/faults.json"
python3 -B freshness_test.py ../.. | cmp - "$V/host.json"
python3 -B -m unittest test_sync test_report
~~~

La prova host estrae la preparazione della fixture storage di cf20505 dopo averne controllato l'impronta. I tempi sono imposti. Le colonne calls contano comandi di alimentazione, SMART esteso e timer. Il livello deriva dalla politica e dal dato consumato, senza simulare la risposta meccanica della ventola.

### Ripetizione privata

Usare lo stesso ambiente di ricostruzione di v1 con QK-01 af6f16a e directory WORK nuova, senza privilegi. Per il lettore C e le scadenze locali vedere [protocol](https://github.com/LoreXaI/Revival-OS/tree/d1d2f8902da54a6354093b112bf0821f8fe4f8d3/tools/kirkwood-sim/qk01/eth06/observer/protocol).

~~~sh
set -eu
umask 077
python3 -B sync_trial.py "$WORK"
PYTHONPATH="$Q" python3 -B sync_reduce.py "$WORK" >"$WORK/observations.json"
python3 -B sync_reduce.py "$WORK/observations.json" >"$WORK/results.json"
python3 -B collision.py "$WORK" >"$WORK/diagnostic.log" 2>&1
python3 -B -c 'from collision import *; print(json.dumps(collect(Path(sys.argv[1])),indent=2,sort_keys=True))' "$WORK" >"$WORK/collisions.json"
python3 -B collision_report.py "$WORK/collisions.json" >"$WORK/faults.json"
~~~

Ogni avvio usa una rete virtuale chiusa e dischi sintetici. Il clock ARM926 è icount shift 3. Quattro profili software, ciascuno su tre fasi, con un avvio per cella. In standby il calendario guest inizia a 00:04:30, in near a 00:04:28 e in offset a 00:04:45. Solo le ultime due condizioni usano dischi attivi simulati e consentono il confronto della fase a parità di risposta. La data è fissata prima del preriscaldamento. Non interpretare i secondi impostati come offset dal marcatore di apertura.

In tutte le celle una piccola sonda compilata con la toolchain esistente distingue EWOULDBLOCK da errore sui descrittori ereditati. I marcatori di richiesta e lettura usano primitive della shell. Il loro costo e le differenze di fase escludono un confronto prestazionale con v1. Le creazioni della traccia sono riconciliate con /proc/stat dal riduttore QK. Le righe QKS usano centesimi di uptime, QKF e QKR usano il secondo che la ventola passa al lettore. Il campo events conta i passaggi del servizio eventi arrivati alla presa del lock RAID. La sovrapposizione con la vita del processo termina alla sua uscita QK e non costituisce una lettura del proprietario del lock.

Il conteggio per richiesta considera gli inizi interni ai 300 secondi. Le richieste ancora in corso al bordo sono cut e restano fuori dai comandi e dalle pubblicazioni complete. Un esito completo comprende due ruoli, le tre sostituzioni di file e il ritorno del valutatore. L'esecuzione interna di evaluate è distinta dal suo ritorno. Il massimo intervallo tra timestamp interni, l'età della pubblicazione al consumo e l'età SMART dei membri in rotazione sono grandezze separate. Con standby senza attributi il valore mancante resta nullo.

Collision usa avvii separati senza il carico dei servizi, un lock RAID reale del guest e attese limitate dal lanciatore. Nella stessa sessione segue un controllo di stop, poi una contesa su evaluate.lock, il rilascio e un errore iniettato dopo il primo rename. Il file events di questi soli avvii contiene il protocollo di prova testuale. Nessuna delle serie modifica la calibrazione o abilita il banco. Conservare log e input, poi ritirare le copie disco e il materiale TLS provvisorio come per v1.

## Dodici avvii sulla revisione funzionale

Usare la stessa preparazione di QK-01 indicata sopra con la root di base
`6a9f0aad`, il checkout del simulatore `3a179e4` e la revisione funzionale
`e08fad1`. Controllare prima l'ELF di produzione ARM dinamico e le otto
sorgenti rispetto alla distinta di firmware.json nella wiki funzionale v2.
Il valore di Q è il percorso assoluto di qk01. Impostare PYTHONPATH a Q.
WORK deve essere una nuova directory privata. La rete resta quella isolata
del lanciatore QK. Conservarvi le prove e ritirare le copie delle immagini
e le chiavi di prova dopo le verifiche.

```sh
export PYTHONPATH="$Q"
python3 -B integrated.py "$WORK" "$FUNCTIONAL_CHECKOUT" "$EVALUATOR"
python3 -B integrated_report.py "$WORK" > integrated.json
python3 -B integrated_lifetimes.py --extract "$WORK" > lifetimes.json
python3 -B integrated_lifetimes.py --replay lifetimes.json > lifetimes-report.json
```

La [nota metodologica](lifetimes.md) precisa le condizioni di attribuzione.
Per ripetere il controllo sull'estratto pubblico basta eseguire il comando
seguente da questa directory con Python e senza immagini.

```sh
d=../../wiki/docs/testing/evidence/sys-01/operational-v1
python3 -B integrated_lifetimes.py --replay "$d/lifetimes.json" | cmp - "$d/lifetimes-report.json"
python3 -B -m unittest discover
```

I campi matching_input_stamp contano pubblicazioni con almeno una ricevuta
dello stesso uptime. Per assegnare un ID usare il secondo riduttore.
Le righe QKE verificano pending e overflow al momento della lettura.
La prova letterale last-skip del primo lanciatore non copre i nomi con
suffisso di ruolo. Usare QKS e la catena dei processi per la contesa.
Gli esiti grezzi Linux sono codificati come wait status.
