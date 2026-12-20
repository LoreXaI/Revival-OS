# Provenienza e lettura dei dati

Usare un clone completo con gli oggetti degli esperimenti. Il solo ramo MEM-01 parte da [SIM](https://github.com/LoreXaI/Revival-OS/tree/ee95a8b1243a0d8f0f71a6054ba265b4a4733552/tools/kirkwood-sim). Le dipendenze in history.py rimangono in lettura. I confronti vengono rigenerati in directory esterne. ML-01, ML-03, K5, i lotti di B e le riserve precedenti rimangono storici.

| Fonte | Uso |
|---|---|
| [Policy](https://github.com/LoreXaI/Revival-OS/tree/73a727824138d6410ce479260c6f961c47977ed6/tools/kirkwood-policy/ml03) | Ripetizione della sensibilità e del modello a 32 token |
| [SATA](https://github.com/LoreXaI/Revival-OS/tree/610c292ea8ada622f184970c5bdf1729f4715460/docs/evidence/v1.91-rc1/sata-mv/k6) | Ripetizione dei 512 scenari e arbitro |
| [Ethernet](https://github.com/LoreXaI/Revival-OS/tree/389ded37b221669903200be7f369efce8482325c/kernel/patches/6.12/ethernet/experiments) | C1 poi C2, overlay C0 base, ETH-T0 opzionale |
| [Samba](https://github.com/LoreXaI/Revival-OS/blob/9131d2989d3b01e17fb86486ccf0ddc3f273c942/docs/evidence/v1.91-rc1/smb-k5-cesa-performance.md) | Distingue provider effettivo, messaggi, CPU del worker e del thread |
| [Pacchetti aggiuntivi](results/physical.json) | P0 e B1 puntati in evidence.py, manifest e hash delle finestre e dei flussi verificati. Solo contesto |

Riferimento fisico comunicato da B nel programma C2 r4 con .notes 7c25219c0186714a822db6d9b274cd7888ac63595f4d834e90472f2fcb5678e9 e digest dell'FDT vivo d0f1a865bbe99b5a4d41a97827a1626229eb04851b00c481af2d8aea114488bb. È un riferimento storico e non un nuovo rilievo di A. Una finestra con sonda spenta non certifica il provider. Nel confronto storico a domanda uguale di 48 MiB il worker passa da 146,875 a 64,375 ms/MiB. Un READ da 120 KiB genera 122.960 B di messaggio pieno. Su AF_ALG l'uso di CESA è stato verificato per quella geometria. A 128 KiB i 131.152 B pieni vanno in fallback. Nessuna interpolazione di questa soglia nella vita dei buffer.

## Dataset mem01-v1

Ogni riga JSONL ha un parent SHA-256 sugli eventi e sulla concorrenza, un seed, la pressione, una famiglia e una partizione. Rappresenta tutti i bracci appaiati di una sola traccia. Ricostruzione esatta con trace(indice_famiglia, seed % 1000), salvo pilot che usa trace(j,j,True). Si tratta di esperimenti sintetici prima di MEM-T0. In arms ci sono i contatori, i massimi, il bilancio a riposo e agli estremi, i tre vettori di costi e le esclusioni per ogni scala. Little contiene le aree integrate in ns e i termini residui. La CPU aggregata include i rilasci tardivi. Apertura e chiusura sono riportate a parte. Il tempo dei poll e quello di restituzione derivano da prezzi ipotizzati, il clock di processo host serve solo al dimensionamento del replay.

Per ogni famiglia 14 turni con jitter uniforme intero 0–39.999 ns e quota di piccoli frame. I limiti dei servizi sono scenari di domanda. Nessuna cattura dei pacchetti di B.

| Famiglia | Frame prevalente in B | RX max / TX concorrente per turno | Periodo µs | Corrispondenza ipotizzata |
|---|---:|---:|---:|---|
| dashboard | 180 | 5 / 8 | 5000 | brevi scambi intermittenti |
| smb-upload | 1514 | 48 / 3 | 900 | dati in ingresso e risposte |
| nfs-upload | 1514 | 64 / 5 | 1050 | carico RX più fitto |
| get-sw | 64 | 8 / 40 | 1200 | ACK su GET a produzione lenta |
| get-cesa | 64 | 16 / 60 | 800 | ipotesi di maggiore frequenza degli ACK |
| torrent | 800 | 32 / 22 | 900 | rTorrent con pause e frame brevi |
| raid-mix | 1370 | 42 / 38 | 1050 | misto e interferenza storage periodica |
| sftp | 1250 | 26 / 10 | 1700 | ingresso limitato dal produttore |
| dlna | 64 | 6 / 56 | 1800 | streaming in uscita |
| amule | 380 | 30 / 17 | 1000 | molte operazioni brevi intermittenti |
| failover | 64 → 1300 | 5 → 52 / 30 | 1100 | inversione di domanda a metà, senza cambio fisico di porta |
| ingress-wave | 1514 | 64 / 4 | 1250 | ingresso a onde con tetto ridotto di pagine |

Il fondo TX costa 300 ns per descrittore più 1.400 ns di lavoro comune. Il disturbo SATA nei tre casi concorrenti vale 17,5 µs ogni tre turni. La latenza include una fase di attesa nominale 250–254 µs più serializzazione dei poll. Riarmo, IRQ e produttore sono condizioni imposte. Nessuna emulazione elettrica. Con 14 poll la scelta nearest rank fa coincidere p95, p99 e massimo. Le differenze di copertura vanno lette prima delle medie. Il bilancio di RAM è una stima per coda e non rappresenta la RAM totale del NAS.

## Consegna finale SIM-06

Tutti i 12 manifest dei [pacchetti di B](https://github.com/LoreXaI/Revival-OS/tree/f5d0fb125865539cc2de4867d8305f29dbcf39e2/tools/smb-datapath/qualification-8m/sim06) sono stati confrontati con la revisione finale, mantenendo i primi riferimenti per lotto. Sono 52 osservazioni, 51 successi e un'interruzione mantenuta con i valori mancanti. La chiave fisica include lotto, sessione, run e finestra. Un numero di finestra può essere ripetuto fra run. I valori nulli rimangono tali. Il [rapporto di B](https://github.com/LoreXaI/Revival-OS/blob/f5d0fb125865539cc2de4867d8305f29dbcf39e2/docs/evidence/v1.91-rc1/smb-8m-results.md) distingue prove a ritmo pareggiato e GET continui e identifica P2 come solo software. Nessun campione viene usato come durata di possesso RX o per scegliere i prezzi della simulazione.
