# SIM-07C · Riprodurre il percorso dal produttore al lettore

Il [dossier di ricerca](../../../wiki/docs/testing/sim07c.md) riporta i risultati, i limiti e il confronto da proporre a B. Metodo 1.1, base c18f8df. L'estensione importa i costi SIM-07, la dinamica SIM-07B e gli strumenti QK-TCP ed ETH-06. Nessun coefficiente è ricalibrato. Le serie da G a G5 usano cinque coppie di avvii, 88 connessioni e 1.056 blocchi da 64 KiB. I modelli hanno risoluzioni diverse e si confrontano per condizioni ed eventi. Nessuna somma fra clock o conversione automatica del tempo ARM926 in tempo Kirkwood.

## Replay senza rete

Da tools/kirkwood-sim nel ramo experimental/kirkwood-sim, Python 3 del laboratorio. I moduli di acquisizione non partono durante il replay. Il controllo completo legge le impronte del manifesto, rigenera il report in memoria e lo confronta con la copia pubblicata.

```sh
python3 -B -m sim07c --verify
python3 -B -m unittest discover -s sim07c -t .
python3 -B -m sim07c | cmp - ../../wiki/docs/testing/evidence/sim07c/v1/report.json
```

Per confrontare anche gli originali, ARCHIVE indica la radice privata dei risultati, con le directory eth-06 e sim-07c. La verifica dei 15 estratti è passiva. Per il censimento occorrono anche mem03-close e sys-01. I decoder del ramo qk01 richiedono anche quella directory nel percorso di importazione.

```sh
PYTHONPATH=qk01 python3 -B -m sim07c --archive "$ARCHIVE"
```

| Domanda | Metodo e sorgente | Sezione del report |
|---|---|---|
| Dove si apre il primo buco e chi lo chiude? | [Piano G](PLAN.md), [sensibilità G3](CHALLENGE.md), [ponte](guest.py), [riduzione](bridge.py) | guest |
| Quando si ferma il lettore? | [G2](DELIVERY.md), [G4 e G5](CREDIT.md) | delivery, credit, credit5 |
| Il credito si esauriva anche sul Ryzen? | [Finestre fisiche](physical.py), [residuo e MAC](history.py) | physical, history |
| Dove si accumulano le trame? | [Code e controllo di flusso](path.py) | path |
| Quando può partire una sonda? | [RX sul cavo e dopo il poll](RECEIVER.md) | receiver |
| Si riesce a prevedere la coda? | [Prefissi W02–W04](GEOMETRY.md) | geometry |
| Il vantaggio sopravvive a pari volume? | [Avanzamento SMB](PROGRESS.md), [contesa](FEEDBACK.md) | progress, feedback |
| Quale limite e quale timer? | [G6](MSS.md), [G7](TIMERS.md) | mss, timers |
| La stessa coda può ritardare o scartare? | [G8](PRESSURE.md), [G10](TRANSITION.md) | pressure, transition |
| Che cosa identifica il rapporto 526/35? | [Vincoli](B2.md), [G9](JOINT.md), [TSO](TSO.md) | b2, joint, arithmetic, census, tso |
| Da quale lato compare il 16? | [G11](HALF.md), [G12](GRO.md), [G13](CLOCK.md) | half, gro, ackclock |

## Come interpretare i tempi

- Il ponte riusa il rilascio QK-TCP e controlla i contatori TCP e l'integrità dei byte a fine connessione. In bridge.json si conserva il quarto blocco. Gli ACK includono il confine precedente e la fine del blocco. Ogni riga segue fields. B è zero per il ritorno, edge indica ACK cumulativo o primo byte dei dati. Gli intervalli sono semiaperti, gli offset partono dal primo byte TCP. ts è relativo nel proprio verso. in_ns e out_ns sono osservazioni al ponte, wire_ns e service_ns scadenze teoriche. Un'uscita assente segnala scarto. Le statistiche di connessione coprono anche gli altri blocchi. Le attese di asyncio possono addensare gli invii.
- [bridge.py](bridge.py) riordina per rilascio effettivo e ricostruisce le unioni di byte prima e dopo il ponte. Un arrivo ripetuto rispetto alla prima emissione chiude da copia solo se arriva per primo nel vuoto. L'analisi di G/G3 richiede repliche integrali nel quarto blocco. Il replay di coda reinserisce il concorrente sintetico nelle date previste. Le variazioni a emissioni fisse simulano il primo accodamento, senza alterare la storia osservata a valle.
- In windows.json ogni ACK del PC conserva [ns dal primo dato della READ, ACK relativo all'inizio del frame, finestra grezza, intervalli SACK relativi, flag TCP, byte di payload]. L'ultimo ACK precedente ha tempo negativo. shifts segue PC e NAS. Il punto di cattura TX locale non osserva la ricezione del riscontro sul NAS. Per B1-r3 e B2 busy_time, rwnd_limited e sndbuf_limited sono in µs, snd_cwnd in segmenti, le finestre in byte. Le ipotesi B2_accounting distribuiscono solo volumi e conteggi. Non hanno clock.
- In path ogni slot ammette al più una partenza per link. Il parametro phase riferisce il concorrente alla produzione, il primo dato arriva in porta dopo uno slot e al ring dopo tre nel caso commutato. Il concorrente precede i dati nei pareggi. L'altra uscita è contabilizzata senza latenza, l'ingresso indipendente condivide il ring. Il servizio RX segue la FIFO e precede i nuovi ingressi. I valori stop_resume_slots includono le prime tre sospensioni. Il credito PAUSE si rinnova se necessario. down indica la pressione del PC, up quella dello switch. Nella variante diretta si usa solo down. L'ACK sintetico è la disponibilità del prefisso continuo nel TCP, senza pacchetto di ritorno. Il lettore isolato non modifica il credito, effetto verificato separatamente in G4/G5. first_delivery_slot include il tempo dall'avvio. max_next_slots esclude l'avvio. Dopo l'orizzonte di offerta e lo svuotamento delle code una sostituzione ideale per slot ripara gli assenti. Questi tempi sono contabilità del modello e non prevedono la latenza TCP o SMB.

## Nuove acquisizioni facoltative

Per ripetere l'esperimento funzionale occorrono gli ingressi attestati di [QK-01](../qk01/README.md), il disco privato di [QK-TCP](../qk01/eth06/qk_tcp/README.md) per G e G3 e il compilatore ARM statico CC per gli altri. Verificare prima il registro locale di build. LAB indica la radice assoluta contenente gli ingressi QK e lab-results. Destinazione privata nuova esterna a Git. Nessun TAP, servizio IP host o collegamento fisico. La nuova acquisizione verifica un meccanismo e può dare tempi e conteggi diversi. Non sostituire i testimoni di questa edizione.

```sh
set -eu
umask 077
export PYTHONPATH=qk01
RUN=$(mktemp -d "$LAB/lab-results/sim-07c-replica.XXXXXX")
python3 -B -m sim07c.guest "$LAB" > "$RUN/G.jsonl" 2> "$RUN/G.log"
python3 -B -m sim07c.guest "$LAB" --challenge > "$RUN/G3.jsonl" 2> "$RUN/G3.log"
python3 -B -m sim07c.bridge "$RUN/G.jsonl" "$RUN/G3.jsonl" > "$RUN/bridge.json"
python3 -B - "$LAB" "$RUN" <<'PY'
import json, sys
from pathlib import Path
from sim07c import credit, delivery
lab, dest = map(Path, sys.argv[1:])
for name, mod, args in [('G2', delivery, ()), ('G4', credit, (credit.ORDER,)), ('G5', credit, (credit.ORDER5,))]:
    work = dest / name
    mod.build(lab, work, *args)
    mod.acquire(lab, work, *args)
    data = mod.extract(work, *args)
    (work / 'extract.json').write_text(json.dumps(data, sort_keys=True, separators=(',', ':'), allow_nan=False) + '\n')
PY
```

Fermare la serie se falliscono i controlli. Le sorgenti iniziali del ponte sono fissate in f65bf54 per G e in 62617c3 per G3. Le impronte delle sorgenti derivate e dei dischi strumentati sono negli estratti. Gli originali rimangono separati. Per tornare ai modelli precedenti usare i comandi indipendenti.

```sh
python3 -B -m sim07 --verify --jobs 4
python3 -B -m sim07b --verify
python3 -B runner.py validate examples/sample
python3 -B -m unittest discover
```

## Altre serie

G6 e G7 usano 72 connessioni ciascuna, G8 altre 72, G9 ne comprende 38 inclusi i quattro tentativi con errori RX e G10 ne aggiunge 36. G11 usa undici avvii singoli del guest Samba. G12 e G13 condividono la cattura storica. Per nuove prove, dopo aver preparato gli ingressi come sopra e la zImage diagnostica separata di G7, usare una destinazione nuova per ogni serie.

```sh
python3 -B - "$LAB" "$RUN" "$ZIMAGE_G7" <<'PY'
from pathlib import Path
import sys
from sim07c import joint, mss, pressure, timers, transition, volume
lab, out, z = map(Path, sys.argv[1:])
mss.build(lab, out/'mss-g6')
mss.acquire(lab, out/'mss-g6')
timers.acquire(lab, out/'timers-g7', z)
pressure.build(lab, out/'g8')
pressure.acquire(lab, out/'g8')
pressure.acquire(lab, pressure.continuation(out/'g8'), second=True)
joint.acquire(lab, out/'joint-g9')
joint.acquire(lab, out/'joint-g9b', second=True)
volume.acquire(lab, out/'joint-g9c')
transition.acquire(lab, out/'g10')
PY
```

G10 verifica il digest del disco originale G8. Se un nuovo disco non è bit per bit uguale usare la fixture G8 attestata del deposito privato nella directory sorella, senza sovrascrivere la replica. Per G11 vedere [il profilo SMB](HALF.md). Le acquisizioni conservano le impronte delle versioni dei piani al momento della prova. Gli estratti pubblici servono al replay esatto. Le nuove connessioni hanno altri orari e possono seguire decisioni TCP diverse.

[census.py](census.py) cerca la chiave snd_cwnd nei JSON ordinari non compressi fino a 100 MiB sotto le sei radici ROOTS, escludendo link simbolici. Le coppie di valori vengono espanse, i file identici per SHA-256 deduplicati. Le famiglie indicano la prima radice di reperimento e il tipo di proiezione. Sono comprese copie di estratti storici, tentativi parziali e osservazioni sovrapposte. Le frequenze descrivono il materiale conservato. Per ripetere il censimento aperto usare census.extract(archive), per il replay si selezionano le sole impronte pubblicate. In b2 le due prime colonne sono estremo e bordo, seguite dai campi numerici indicati in fields senza molteplicità. Non si conservano cookie, indirizzi o tempi assoluti.
