# QK-TCP · Quanto pesa la fine della scrittura?

Estensione di [QK-01](../../README.md) per ETH-06. Due percorsi differenti. I risultati e le esclusioni sono nella [scheda ETH-06](../../../../../wiki/docs/testing/eth06.md). Nessun accesso al banco.

## Riproduzione

Usare la directory qk01, gli ingressi fissati in inputs.json e l'ambiente Python di QK-01. LAB identifica il deposito degli ingressi, PY l'interprete con le librerie del banco e CC il compilatore Linux ARM EABI soft-float. Servono mkfs.ext4 e un'area privata senza virgole nel percorso. Lo script crea una radice temporanea da 8 MiB con una sonda statica come PID 1. Il kernel è 6.12.119-arm926-md-lab. La sonda non monta i volumi del sistema ordinario.

~~~bash
set -eu
umask 077
export LAB CC
export PATH="$(dirname "$PY"):$PATH"
E=../../../wiki/docs/testing/evidence/eth06/qk-tcp-v1
T=$(mktemp -d)
sh eth06/qk_tcp/build.sh "$T/disk"
for tag in screen01 full01 condition01; do
    "$PY" -B -c 'import json,sys; print(json.dumps(json.load(open(sys.argv[1]))["cases"]))' "$E/$tag.json" > "$T/plan.json"
    timeout -k 3 300 "$PY" -B -m eth06.qk_tcp.run "$LAB" "$T/disk" "$T/plan.json" > "$T/$tag.jsonl" 2> "$T/$tag.log"
done
for mtu in 1488 1500; do
    "$PY" -B eth06/qk_tcp/probe_window.py --mtu "$mtu" --out "$T/w$mtu"
done
"$PY" -B eth06/qk_tcp/verify_window.py "$T/w1488" "$T/w1500"
"$PY" -B -m unittest discover -p 'test_eth06*.py'
~~~

I test statici verificano anche le acquisizioni congelate, senza QEMU. Una ripetizione fresca varia con scheduling, seed e tempi. Conservare piani e risultati separati, comprese le prove interrotte. A fine prova rilasciare le sole copie temporanee dopo la verifica. Non servono servizi dell'host sulla LAN.

## Che cosa misura il collegamento

Ogni VM usa un dispositivo 8139cp e un socket datagram Unix con FD ereditato. Il processo Python trasferisce le trame in ordine per direzione. Non termina TCP. Il tentativo di creare un namespace TAP senza privilegi è stato rifiutato dal sistema. Il primo trasporto Unix stream è stato scartato dopo un arresto di QEMU. La variante datagram conserva il confine di trama. Source 0 e 1 sono due guest identici. Le direzioni corrispondono ai ruoli, senza rappresentare i driver dei PC.

- La sonda verifica tutti i byte, misura MSS agli estremi, cadenza e chiamate. Il campo load_side identifica una contesa CPU sintetica. I tempi elapsed_ns e body_ns sono locali al singolo guest. Il secondo esclude il primo rilascio. Il ritmo è (count − 1) × size × writes diviso per body_ns in secondi. Una pausa esplicita abbassa la media. Il tick a 100 Hz può introdurre ritardi importanti. I contatori di scheda iniziano dopo la connessione e possono perdere i primi pacchetti.
- sequence.py osserva le trame all'ingresso del ponte, prima degli interventi. Mantiene l'unione degli intervalli per contare una seconda emissione anche con segmentazione diversa. already_acked significa che il ponte aveva già visto un ACK cumulativo coprente. Il mittente potrebbe ancora attendere quell'ACK. I tempi ACK e gli scarti di rilascio sono monotoni dell'host. I tempi del guest e quelli del simulatore rimangono separati. Le prime cinque sovrapposizioni sono conservate per flusso. Il PCAP e i payload restano esclusi.
- delay sposta gli ACK puri di 2 ms, group li allinea al bordo successivo di 2 ms. hold trattiene per 60 ms il primo ACK puro che copre il quarto rilascio e mantiene gli ACK seguenti in ordine. loss scarta una sola trama dati al primo attraversamento dello stesso confine. Sono manipolazioni del collegamento virtuale privato. TCPLossProbes è un delta globale sul guest mittente. Non attribuire una singola ritrasmissione alla sonda dal solo conteggio.
- condition01 introduce per tutti i bracci una pausa di 100 ms dopo il quarto rilascio e limita a 100 Mbit/s la consegna virtuale dei dati per contenere gli scarti 8139cp. Include preambolo, FCS e intervallo come ipotesi contabile. Non riproduce il ritmo continuo del NAS. Le taglie oltre 120 KiB rappresentano scritture TCP sintetiche delle stesse dimensioni delle risposte cifrate.
- c2 usa il replay esistente di net_replay con quattro raffiche teoriche da 64 KiB, ipotesi 1 Gbit/s e coalescenza RX da 250 µs. I 184 ritardi fino al completamento del poll vengono assegnati ciclicamente agli ACK puri come analisi di sensibilità. Non costituiscono ritardi osservati per ACK. La precisione di asyncio e la pressione sull'host possono superare l'intervento richiesto. Confrontare max_release_late_ns e peak_requested_ns. Un modello temporale predittivo richiede verifica della distribuzione effettiva di consegna.

## Samba reale

Il secondo percorso usa guest.acquire, un RAID1 sintetico, il servizio r4 e il client smbprotocol su loopback ristretto tramite usernet. Il proxy termina TCP. Solo l'MTU della VM temporanea differisce tra gli avvii. I marcatori di file delimitano le READ nel PCAP QEMU. Il parser verifica lunghezze e sequenze, SYN, finestre e opzioni prima dello smaltimento dei prefissi. I tempi del PCAP sono virtuali e i bracket del client monotoni dell'host. Il controllo pubblicato riproduce i bilanci dalle geometrie anonime. Una nuova decodifica di sequenze e opzioni richiede un nuovo avvio.
