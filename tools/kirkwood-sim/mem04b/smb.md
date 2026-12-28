# La coda di Samba libera tempo per una verifica concorrente in RAM?

**La capacità maggiore del socket non ha dimostrato di liberare tempo per la verifica in RAM.** In entrambi i lotti il concorrente avanza meno, in mediana, con il buffer fisso. Anche l'instabilità dei controlli supera la differenza osservata. Mantenere il profilo automatico e riaprire il confronto soltanto con un controllo ripetibile del progresso a tempo comune.

## Cosa si confronta?

MEM-04B, ricerca offline, main 6e61704, simulatore 4470af4. Riuso integrale di [PLAIN](../mem04/PLAIN.md) e dei controlli di [G11](../sim07c/HALF.md). Il precedente [esperimento strumentato](../mem04/smb_results.md) ha visto il primo invio della prima risposta di Samba passare da 46.336 B all'intera risposta. Le prove precedenti senza concorrente non dimostrano un incremento del servizio. Qui il [piano](smb_plan.md) chiede se avanzi di più un processo indipendente su core condiviso, mantenendo il carico di Samba.

Ogni connessione usa un nuovo guest ARM926 Linux 6.12.119 con una vCPU, Samba 4.22.11 software, SMB3.1.1 cifrato, file sintetico appena scritto su RAID1 virtuale. Proxy usernet limitato a loopback, finestra 65.535 B, MSS di 1.448 B. Il client chiede sei READ da 1 MiB e una terminale da 4 KiB che restituisce gli ultimi 16 B. Un solo flusso e una sola richiesta in volo. PLAIN verifica i contenuti, anche l'eventuale PENDING cifrato da 129 B, le sequenze TCP, gli hash dei programmi e delle configurazioni e il rilascio del guest.

A mantiene il buffer automatico, B richiede SO_SNDBUF di 1.048.576 B e in entrambi i casi wmem_max vale 1.048.576 B nel solo guest. La misura del valore effettivo di 2 MiB sul socket di B appartiene alla precedente prova strumentata. Qui conserviamo gli stessi hash di configurazione senza sondare smbd. Il vincolo alle CPU 2 e 3 del PC ospite riguarda interprete, emulatore e client. I due lavori concorrenti si contendono l'unica CPU emulata.

## Cosa misura il traguardo comune?

Il processo ARM separato calcola un solo SHA-256 Nettle su 32 MiB deterministici, con aggiornamenti di 16 KiB e verifica finale indipendente sul PC. Cambia l'ordinale di ogni blocco. Il ciclo riusa un buffer da 16 KiB. È un costo di hashing in RAM senza un secondo flusso da disco. Il processo espone il segnale di avvio prima della prima READ con un breve controllo di disponibilità sul guest, condiviso dai due profili. I limiti temporali sono sul clock monotono del guest. Per ogni soglia salviamo il numero di blocchi completati entro il limite, l'istante prima e dopo il suo superamento, RX e TX di eth0, CPU del processo e il tempo di osservazione. L'unità che supera il limite resta esclusa dal conteggio a quella soglia. Il numero di blocchi da +150 a +550 ms è una differenza fra due conteggi cumulativi. Il lavoro residuo termina comunque e deve produrre lo stesso digest.

Le letture dei contatori di rete seguono la soglia e hanno una tolleranza predefinita di 20 ms ai due estremi. Servono per verificare la sovrapposizione con la richiesta iniziale e l'avanzamento del servizio prima del completamento. Sono contatori di interfaccia comprensivi di overhead. I traguardi successivi a passo di 100 ms servono alla lettura di sensibilità, possono mancare a fine lavoro e condividono parte della finestra primaria. La precisione della finestra non equivale a quella di una misura istantanea della capacità disponibile.

Il tempo di servizio principale è la somma degli intervalli del client per le sei READ. Il p95 a rango superiore coincide col massimo di sei. La CPU globale del guest è calcolata sui tick attivi tra campioni prima dell'avvio del concorrente e dopo il ritorno della terminale. La CPU del processo di hash resta separata. Il tempo completo del concorrente parte dal calcolo del digest. Come indicatore approssimativo per il limite di tempo complessivo del [piano comune](PLAN.md) usiamo il maggiore fra la durata dell'hash e la somma dei tick del guest inclusi idle e iowait. L'origine dell'hash segue il primo campione e il totale dei tick è grossolano. Questa quantità non individua l'ultimo completamento al microsecondo. I tempi delle trame, del guest e del client restano separati.

## Come contare una richiesta nel driver 8139cp?

La prima riduzione confrontava il delta rx_bytes con i 223 B della trama completa. Durante la replica il primo riferimento esterno ha restituito 209 B RX e 54 B TX al primo traguardo. Il confronto mescolava unità. Nel sorgente Linux 6.12.119 del laboratorio, `drivers/net/ethernet/realtek/8139cp.c` alle righe 423–426 chiama `eth_type_trans` prima di sommare la lunghezza del pacchetto. Il percorso `net/ethernet/eth.c` riga 164 e `include/linux/etherdevice.h` righe 668–672 rimuove ETH_HLEN. Il contatore conserva quindi 209 B per la richiesta da 223 B e 46 B per l'ACK da 60 B.

Rimane invariata la condizione del piano che la richiesta sia già arrivata. Il replay richiede anche l'identità integrale per ogni sessione `Δrx_bytes = 7 × 209 + (Δrx_packets − 7) × 46`. All'inizio della finestra ricerca un numero univoco di richieste tra una e sette compatibile con il delta RX e un numero intero di ACK. Il campo `initial_223_exclusions` conserva separatamente i casi che il confronto iniziale avrebbe escluso. Le soglie temporali, di progresso e di servizio non cambiano. Le impronte delle tre fonti locali sono rispettivamente `9690c6c86ad511d7241277100873faeffb4d38617477339417e40d85f7f65193`, `89d73fac160a9f75864b03ea8690b6f803ce5c257c882929f5341b2df2ef09c9` e `079ea32cae0369d1cfc9c14979456b8187a11b16abbed7c835ce43392eedce8c`.

## Primo lotto

A parità di tempo nel guest si osserva meno progresso mediano per B. Il controllo esterno sulla stessa misura fallisce. Servono entrambi i risultati per interpretare il confronto. Tutti i flussi sono integri e le quattro coppie superano il controllo di sovrapposizione. La lettura più tardiva agli estremi della finestra primaria è a +18,926 ms dal relativo limite.

| Coppia | Ordine | Blocchi A | Blocchi B | Variazione hash | Banda SMB | Scarto p95 SMB |
|---|---|---:|---:|---:|---:|---:|
| 1 | AB | 805 | 812 | +0,87% | +1,57% | −23,183 ms |
| 2 | BA | 844 | 766 | −9,24% | −1,50% | +27,526 ms |
| 3 | AB | 848 | 800 | −5,66% | +0,98% | +0,523 ms |
| 4 | BA | 805 | 762 | −5,34% | +2,09% | −26,243 ms |

Una sola coppia migliora l'hash rispettando il limite sulla banda. La mediana dei cambiamenti appaiati dà −5,50% di lavoro concorrente, +1,28% di banda, −11,330 ms di p95, −0,41% di CPU globale attiva e −1,21% di durata stimata dai tick. A dose completa l'hash impiega il 3,96% di tempo in più in mediana. Sul singolo processo si osserva +5,20% di CPU. I due riferimenti A mantengono il tempo SMB entro la soglia (1.099,33 e 1.077,45 ms) e la CPU globale attiva passa da 1.230 a 1.220 ms. I blocchi entro la stessa finestra passano invece da 808 a 871, +7,80%, oltre il 5% ammesso. La deriva rende incerta l'entità del cambiamento e impedisce di attribuire a B un danno.

Spostando l'intervallo comune in avanti, il cambiamento mediano del progresso vale +2,21% tra 250 e 650 ms, −3,19% tra 350 e 750 ms e +1,56% tra 450 e 850 ms. A 950 ms due processi hanno già concluso l'intero digest. Le finestre sovrapposte sono diagnostiche. La soglia primaria resta quella iniziale.

L'intero lotto presenta 41 STATUS_PENDING autenticati su 60 READ da 1 MiB, inclusi 17 su 24 per ciascun braccio delle coppie interne. Il precedente [PLAIN senza concorrente](../../../wiki/docs/testing/evidence/mem04/v1/plain.json) ne presentava 7 su 60. Il contrasto fra lotti segnala una differenza da indagare. Cambiano anche la collocazione temporale e il vincolo alle CPU host, manca un confronto intercalato con assenza del concorrente. Tutti i controlli hanno la geometria di 129 B, distinta dalla risposta finale. Una sola coda di risposta termina con 360 B. La firma da 375 B che chiude i primi 65.535 B della risposta finale manca nelle dieci prime READ e compare in tutte le successive cinquanta. La continuità TCP è verificata sull'intera cattura.

Estratto `smb.json`, SHA-256 `af5e73ae6ea61612e79906e8f518fbc22d02750318ed1670a49cc0f1245cb218`.

## Replica a ordine interno inverso

La deriva del primo controllo ha motivato la [replica](smb_repeat.md). Restano invariati ingressi, binario ARM, quantità di lavoro, finestra primaria e soglie. Il controllo iniziale sui 223 B avrebbe escluso la sola A esterna sm00, preservando i numeri delle quattro coppie centrali. La riconciliazione con il driver conferma l'identità sul totale delle sette richieste per tutti i venti avvii. Ogni campione iniziale è compatibile con una sola richiesta e un numero intero di ACK. Il ritardo massimo ai due estremi di questo lotto è 18,814 ms.

| Coppia | Ordine | Blocchi A | Blocchi B | Variazione hash | Banda SMB | Scarto p95 SMB |
|---|---|---:|---:|---:|---:|---:|
| 1 | BA | 805 | 779 | −3,23% | +1,09% | −11,012 ms |
| 2 | AB | 893 | 829 | −7,17% | +0,90% | −16,379 ms |
| 3 | BA | 877 | 815 | −7,07% | −1,40% | +1,058 ms |
| 4 | AB | 816 | 871 | +6,74% | −3,03% | +11,054 ms |

La sola coppia in cui il concorrente avanza di più scende oltre il limite ammesso di banda primaria. Mediane appaiate di −5,15% sul progresso a tempo comune, −0,25% sulla banda, −4,977 ms sul p95, +0,007% sulla CPU globale e +0,83% sulla durata stimata dai tick. Prima READ −4,58%, successive cinque insieme +1,47%. La durata completa dell'hash cresce del 3,79% e la sua CPU del 5,95%. Le A esterne riportano 1.025,52 e 1.045,12 ms per SMB e 1.170 e 1.140 ms di CPU globale. Il progresso passa da 813 a 888 blocchi, +9,23%. Anche questo controllo supera il 5% e impedisce una stima causale affidabile. Le tre finestre spostate di 100, 200 e 300 ms danno rispettivamente −1,06%, −4,32% e −1,72%. Tra 550 e 950 ms non resta alcuna coppia intera.

In questo secondo lotto ci sono 43 PENDING su 60 READ, di cui 18/24 in A e 19/24 in B sulle coppie interne. In tutte le venti connessioni dei due lotti è verificata la firma da 375 B che termina a 65.535 B in 0/20 prime READ e 100/100 successive. Un'unica coda di 360 B nelle 120 READ. Sono misure di segmentazione su risposte integre, senza alcuna discontinuità TCP. Una verifica dell'origine delle ritrasmissioni fisiche richiederebbe una cronologia relativa all'episodio fisico.

Estratto `smb2.json`, SHA-256 `f119fbf8dc472708d153a528a6e1f1e2f43be0985ba14d0e6a34bd85bcceac04`.

## Riproduzione

Dalla radice del simulatore, senza avvii o accessi di rete, utilizzare il [primo lotto](../../../wiki/docs/testing/evidence/mem04b/v1/smb.json) e la [replica](../../../wiki/docs/testing/evidence/mem04b/v1/smb2.json).

```sh
python3 -B -m mem04b.smb
python3 -B -m mem04b.smb --mirror
python3 -B -m unittest mem04b.smb_tests
```

Per verificare le fonti originali del deposito privato usare il percorso del lotto come WORK. Ogni avvio da sm00 a sm09 contiene i quattro file di PLAIN e competition.json con la cronologia del concorrente. Le impronte individuali sono in `smb.cases[].sources` e `competition[].source`. I prefissi PCAP temporanei sono rimossi alla chiusura dalla procedura storica di G11.

```sh
python3 -B - "$WORK" <<'PY'
import json, sys
from pathlib import Path
from mem04b import smb
data = smb.extract(Path(sys.argv[1]))
source = smb.REPEAT if "replication" in data else smb.PUBLIC
assert json.dumps(data, sort_keys=True, separators=(",",":")) + "\n" == source.read_text()
PY
```

Una nuova esecuzione su input G11 attestati richiede una nuova destinazione privata e breve, una sola istanza alla volta e un interprete distinto per ogni indice. La prova non avvia carichi sui servizi dell'host. LAB è la radice degli ingressi QK e CC e HEADERS provengono dal profilo ARM r4. I tempi dei nuovi avvii possono differire.

```sh
set -eu
umask 077
mkdir "$WORK"
cp mem04/PLAIN.md "$WORK/plan.md"
cp mem04b/smb_plan.md "$WORK/competition.md"
"$CC" -std=gnu11 -Os -Wall -Werror -I"$HEADERS" -s -o "$WORK/hash" mem04b/smb_hash.c -ldl
cd qk01
export LAB PYTHONPATH=..
for i in 0 1 2 3 4 5 6 7 8 9
do
    taskset -c 2,3 "$LAB/smb-191-server/env/bin/python" -B -u -c 'from mem04b import smb_guest; import sys; from pathlib import Path; smb_guest.acquire(Path(sys.argv[1]), int(sys.argv[2]))' "$WORK" "$i" >"$WORK/guest-$i.log" 2>&1
done
```

Per il [secondo lotto](smb_repeat.md), in una nuova directory, copiare lo stesso binario e i due piani e aggiungere `mem04b/smb_repeat.md` come `repeat.md`. Usare `smb_mirror` in luogo di `smb_guest` per l'import e per la chiamata. Il modulo applica il solo ordine inverso nelle coppie e ripristina quello originale a fine chiamata. Il deposito privato usa `mem-04b/smb` e `mem-04b/smb2`.
