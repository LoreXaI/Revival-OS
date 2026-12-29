# Quali varianti S1 arrivano al confronto SMB?

**U8 supera la soglia per il confronto con CTR e REF a READ ordinaria di 8 MiB.** Su TS-419P+ con [1.91 LDMIA-U](raid1-191.md), p1 `2e6dee83`, il processo ha speso il 2,10% e il 2,41% di CPU in meno per MiB rispetto a CTR. Il primo margine supera di appena 0,10 punti la soglia prefissata. Resta da verificare quanto guadagni il servizio. A parità si preferisce CTR. Il ramo `experimental/opt-01-c` conserva la prova isolata, senza attivare patch nella candidata.

## Che cosa cambia con il provider Marvell?

B ha eseguito una prova RAM e una TX sullo stesso avvio. In RAM si riusa il buffer Direct120. In TX ogni dose contiene 49 risposte sintetiche da 1 MiB già residenti. Il tempo di riempimento iniziale e la verifica indipendente con Nettle sono esterni alla finestra. Tutte le 392 trasformazioni hanno superato il confronto integrale di dati e tag interno ed esterno.

| Variante | CPU preparazione in RAM, mediana ms/MiB | CPU processo TX, ms/MiB | CPU globale TX, ms/MiB | TX, MiB/s | p95, ms | Massimo, ms |
|---|---:|---:|---:|---:|---:|---:|
| REF | 6,954 | 27,47 / 27,64 | 35,31 / 34,90 | 15,99 / 16,00 | 80,55 / 69,64 | 86,36 / 91,82 |
| CTR | 1,644 | 24,13 / 24,25 | 30,82 / 29,59 | 17,05 / 17,03 | 63,09 / 66,69 | 85,51 / 72,53 |
| U4 | 0,724 | 23,57 / 23,61 | 40,20 / 33,47 | 16,12 / 16,79 | 94,32 / 71,89 | 101,69 / 81,47 |
| U8 | 0,724 | 23,62 / 23,66 | 28,37 / 27,76 | 17,13 / 17,41 | 65,28 / 62,07 | 81,59 / 65,59 |

Le coppie mostrano andata e ritorno. La mediana RAM usa quattro ordini. In RAM U8 risparmia il 55,99% rispetto a CTR. Su TX il risparmio di CTR rispetto a REF è del 12,17% e 12,29% sulla CPU del processo, del 6,19% e 6,03% sulla durata. I tempi RAM non si sottraggono ai tempi TX.

- **U8** supera sia il 2% di risparmio CPU in entrambi gli ordini sia la deriva di CTR dello 0,51%. Rispetto a CTR la durata scende dello 0,48% e 2,20%, con 12 e 9 tick occupati in meno. Il p95 varia di +3,47% e −6,93%. I massimi diminuiscono in entrambi gli ordini.
- **U4** risparmia CPU del processo ma consuma 46 e 19 tick globali in più rispetto a CTR. La durata cresce del 5,76% all’andata. Il p95 aumenta del 49,50% e 7,79% e il massimo del 18,93% e 12,33%. Queste finestre escludono U4 dalla selezione senza attribuirle la causa dei picchi.

Il binario usato sul Feroceon richiede `mv-cbc-aes` e `mv-ecb-aes` per ogni risposta senza ripiego. I due driver risultano attivi ai bordi e l’IRQ 38 di CESA aumenta di 7.056 sul turno TX, di zero in RAM. Il bilancio concorda con 392 × 18 operazioni. Manca la correlazione per singolo evento. Le 882 commutazioni volontarie per dose sono costanti. Il tempo esterno al processo include anche attese dello scheduler. Le letture di CPU globale a 100 Hz includono il lavoro concorrente.

Il contatore complessivo dei major fault è diagnostico e vale zero nei due processi. L’eseguibile interrompe la prova per ogni major fault durante la misura. Servizi e contatori I/O sorvegliati sono rimasti invariati ai bordi. B ha confermato la rimozione dell’eseguibile temporaneo e il massimo NFS del server di 65.536 B. La dimensione negoziata dal client resta da distinguere.

A ha ricostruito il binario identico. A, B e C concordano sulla selezione. Per il servizio verificare libreria caricata, uso effettivo di Direct120, profondità, banda, costo CPU, pause e integrità. Una dose SMB a 8 MiB può generare sei READ piene e una da 1 MiB, diversa dalle 49 qui provate.

### Come riprodurre la riduzione fisica?

Dal ramo con il kit `72c5d93804da4b76a9917f86dbcd4c1b3a9b9993` eseguire `python3 -B tools/opt-01/c/s1physical/replay.py` per ricostruire il rapporto dagli estratti. Il controllo dei bordi con `extract.py` richiede il deposito privato di B. I criteri originali restano in `s1physical/FREEZE.md`. Nessun nuovo accesso richiesto.

[Misure S1V1](evidence/opt-01-c/s1-v1/misure.json) · [Manifesto e riscontri](evidence/opt-01-c/s1-v1/manifest.json) · [Impronte S1V1](evidence/opt-01-c/s1-v1/SHA256SUMS.txt)

## Quali risultati aveva dato la selezione offline su a8ee03e?

| Percorso | Riscontro | Decisione |
|---|---|---|
| Samba S1-CTR | Su 49 READ da 1 MiB la preparazione dei prefissi passa da 3.211.558 chiamate a 441. Nel confronto a 8 MiB senza scritture MD concomitanti la banda aumenta del 2,25% e la CPU globale per MiB diminuisce del 2,00%. | Verificare su CESA a parità di READ e carico. |
| APP01 | Con CTR il limite da 1 MiB riduce i massimi ma perde il 12,62% e il 9,95% di banda nei due ordini. Cambia anche il numero di richieste in volo. | Conservare il limite da 8 MiB. |
| rTorrent MC-14 | Su 1 MiB allineato il preload esplicito attraversa 256 pagine invece di 2. | Verificare il pacchetto corretto mantenendo il preload disattivato. |
| RAID1 ordinario | Su 128 MiB, il riuso riduce le chiamate per gli oggetti da 11.443 a 176. La cache BIO porta quelle dei due allocatori da 11.443 e 15.786 a 0 e 16. Il risparmio CPU globale non si ripete nei due ordini. | Escludere entrambi i prototipi. Rimane il riuso della 0011 per il check. |

La prova SMB comprende nove GET e nove PUT in un solo avvio ARM926 con AF_ALG software. Le prime due finestre includono scritture concorrenti. Il kit conserva anche i risultati negativi per raccolta e buffer Samba, anticipo di lettura e ReadyMedia. Il massimo NFS di 32 KiB del guest è distinto dai 64 KiB rilevati sul server fisico.

## Come riprodurre la selezione?

Dalla radice del [commit del kit](https://github.com/LoreXaI/Revival-OS/tree/ceb64839bbca827620b6d11ceb275f6af2781c30/tools/opt-01/c) eseguire `python3 -B tools/opt-01/c/replay.py` con Python 3.11 o successivo. Il comando verifica le impronte e ricalcola gli esiti dagli estratti senza rete o dispositivi. Le nuove misure richiedono gli ingressi privati indicati nei README. Le prove RAID1 usano soltanto dischi sintetici sacrificabili. Per mantenere il riferimento basta conservare i pacchetti della base.

[Misure per ordine e profilo](evidence/opt-01-c/v1/misure.json) · [Manifesto e fonti](evidence/opt-01-c/v1/manifest.json) · [Impronte](evidence/opt-01-c/v1/SHA256SUMS.txt)

Nel JSON RAID, `ar/r` indica il riferimento, `ao/o` il riuso degli oggetti e `ab/b` la cache BIO. Le tre colonne dei conteggi seguono l’ordine oggetto, clone amministrativo e BIO dei membri. I suffissi 0 e 1 identificano andata e ritorno. Per DOM, D indica file distinti e U lo stesso inode. A cura la sintesi in main alla decisione di integrazione.
