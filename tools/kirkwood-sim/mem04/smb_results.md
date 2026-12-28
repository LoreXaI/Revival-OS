# Cosa cambia nel percorso di Samba quando il socket accetta di più?

Nei quattro confronti strumentati la maggiore capacità ha eliminato i ritorni corti di `sendmsg` di Samba. Il guadagno sul servizio rimane da dimostrare. Le misure riguardano il server software ARM926 di QK-W02, Samba 4.22.11, Linux 6.12.119, radice r4, proxy usernet e RAID1 virtuale. Leggere i piani originali [SMB](SMB.md) e [PLAIN](PLAIN.md) per soglie e ordine. Il test chiede un MiB alla volta con massimo negoziato di otto. La candidata fisica 96, il motore CESA, le due porte e il controllo della congestione sul cavo rimangono fuori dal confronto.

## Quali byte contiamo?

La prima esecuzione del pilota si ferma sul vincolo storico di G11 di una sola risposta. Nel deposito privato restano il log e il codice del tentativo escluso. Per mantenere il controllo di G11 sulle READ più grandi abbiamo separato i messaggi intermedi dalle risposte finali. Il client verifica il messaggio cifrato con il normale percorso della libreria. La sonda riconosce a valle un eventuale STATUS_PENDING di comando READ, stato 0x103, 73 B interni, 125 B di trasformazione e 129 B compresa la testata Direct TCP. Esige una sola risposta finale riuscita con lo stesso MessageId. Nessun campo di identità o contenuto viene esportato. Rimangono obbligatori i controlli sulla risposta finale di 1.048.712 B, sugli ultimi 16 B utili della terminale, sugli hash dell'intero file e delle parti, sulla continuità in entrambe le direzioni e sui byte del controllo intermedio.

Il riduttore ricostruisce la sequenza integrale combinando tutti i segmenti corti con i segmenti pieni da 1.448 B. Controlla la richiesta da 169 B e ogni intervallo delle trame con eventuali ACK senza dati inviati dal server prima della risposta. Le trame restano nell'archivio privato originale in forma anonimizzata. Il PCAP temporaneo con prefissi viene eliminato da QK alla chiusura. Le firme in `short` sono coppie di fine esclusiva e dimensione del segmento in byte dall'inizio dei dati inviati per quella richiesta. Il controllo intermedio, se presente, occupa i primi 129 B e viene scorporato per il calcolo degli offset nella risposta finale.

## Dove si ferma la chiamata?

Nel solo primo lotto, un osservatore compilato per ARM viene caricato dal launcher di prova temporaneo dopo l'azzeramento dell'ambiente. Esamina i ritorni del vero `sendmsg` su porta locale 445 nel guest. Le misure di SO_SNDBUF, WMEM_QUEUED, TIOCOUTQ e SIOCOUTQNSD sono successive al ritorno e non atomiche. Sul ponte i dati possono avanzare durante la chiamata e durante le letture. I massimi campionati hanno un numero di opportunità diverso e possono mancare il picco di memoria. La dimensione effettiva del buffer esprime un limite contabile. Per stimare la RAM trattenuta serve misurare l'occupazione nel tempo. L'intervallo tra due invii documenta il tempo fino alla ripresa della chiamata successiva. Mancano le sonde interne a tevent e allo scheduler per attribuirlo a un risveglio preciso.

- Con `wmem_max` di 180.224 B, SO_SNDBUF richiesto di 1.048.576 B produce 360.448 B effettivi. Nel pilota osserviamo 14 ritorni positivi corti e la coda teorica da 360 B nella prima READ. In cinque delle sei READ compare un PENDING autenticato. Questo avvio è separato dai confronti.
- A e B usano `wmem_max` di 1.048.576 B, nel solo guest. Su tutte le sei connessioni A incluse le esterne, il primo invio della prima risposta da un MiB accetta 46.336 B, esattamente 32 MSS. Terminano tutti su segmento pieno. In B, con SO_SNDBUF effettivo di 2.097.152 B, tutte le 24 risposte principali sono accettate interamente in una chiamata ciascuna.
- Sulle 24 READ per braccio delle coppie interne, per i soli dati finali passiamo da 38 a 24 chiamate, da 14 a zero ritorni corti e restiamo a zero EAGAIN. Dodici corti su 14 appartengono alla prima READ della connessione. Un taglio dopo 607.087 B della quinta READ di sm06 cade dentro un segmento TCP. Il confine applicativo può essere attraversato durante la segmentazione.
- Le code da 360 B sono assenti nelle 48 READ centrali. La firma da 375 B che termina a 65.535 B manca nella prima READ di ciascuna delle otto connessioni. Ricompare nelle successive 20 su 20 per braccio. La sua persistenza in B con invio unico esclude la necessità di un ritorno parziale per questa firma. La prova non separa il credito effettivo del mittente dai meccanismi interni di accodamento.

Le variazioni mediane appaiate sono +2,38% di banda, −2,91% di CPU del guest e −3,839 ms di p95 su sei READ. Tre coppie su quattro concordano sulla direzione di banda e CPU. Le soglie di beneficio falliscono e i riferimenti esterni divergono da 892,32 a 591,10 ms e da 1.020 a 650 ms di CPU. La serie è informativa sul conteggio delle chiamate. Il suo tempo risente dell'osservatore e della deriva.

## Cosa rimane senza osservatore interno?

Il secondo lotto, PLAIN, usa dieci avvii nuovi in sequenza. Il launcher è quello originale. Manca la misura diretta di SO_SNDBUF e dei ritorni delle chiamate. Il riduttore richiede identità delle impronte delle due configurazioni con quelle della serie strumentata e lo stesso tetto guest. I riferimenti A prima e dopo sono ammessi, da 596,66 a 609,16 ms sulle sei READ e da 650 a 660 ms di CPU globale. Le quattro coppie sono pulite.

| Mediana dei cambiamenti appaiati per B rispetto ad A | PLAIN |
|---|---:|
| Banda utile delle sei READ | +1,063% |
| Durata totale al client | −1,052% |
| Durata della prima READ | −0,138% |
| Durata delle successive cinque insieme | −1,151% |
| CPU del guest | −0,713% |
| Differenza del p95 per READ | −0,535 ms |

Soltanto due coppie migliorano insieme banda e CPU. Le differenze restano sotto la soglia del piano. Anche un risparmio di chiamate convincente sul primo invio della prima risposta lascia aperto il problema del costo di servizio. La raccomandazione resta mantenere l'automatismo per questo percorso. La prova non copre code di più richieste in volo o client con finestra scalata. I due lotti sequenziali non consentono di quantificare il costo della sonda per sottrazione.

La previsione sui segmenti si ripete senza la sonda. Nelle quattro coppie PLAIN manca il segmento corto da 375 B che termina a 65.535 B in 8 prime READ su 8 ed è presente nelle successive 40 su 40. Includendo anche i riferimenti esterni di entrambi i lotti e lasciando fuori il pilota, si ottengono 0/20 prime e 100/100 successive. Le READ appartengono a 20 connessioni. La lunghezza terminale di 360 B è assente in tutte queste 120 risposte. PLAIN presenta PENDING in 4/24 READ centrali di A e 2/24 di B. Nessuna discontinuità TCP nelle catture ammesse. La separazione fra prima richiesta e successive merita di essere preservata in eventuali altri confronti.

## Come verificare?

Dalla radice del simulatore, con SMB_JSON e PLAIN_JSON che indicano gli estratti, il replay offline usa questi comandi.

```sh
python3 -B -m unittest mem04.smb_tests
python3 -B - "$SMB_JSON" "$PLAIN_JSON" <<'PY'
from mem04 import smb, plain
from pathlib import Path
import json, sys
for mod, p in zip((smb, plain), sys.argv[1:], strict=True):
    print(json.dumps(mod.report(json.loads(Path(p).read_bytes())), indent=2))
PY
```

Le impronte SHA-256 degli estratti sono `e8eb5af678cca326500dd2d5b2251aa0906fbf41584e441b09d8f53a576a2a94` per smb.json e `8e9cefcff72fbb72b188e6989e32b6186009d1e061ba4150b9d219f15b34282d` per plain.json. La parte di acquisizione di plain.py termina prima della sezione Offline replay, con la stessa impronta del programma all'avvio.

Per ricostruire gli ingressi usare `smb.extract(work)` e `plain.extract(work)`, ciascuno nella rispettiva directory privata `mem-04/smb` o `mem-04/plain`. JSON compatto ordinato con separatori virgola e due punti, LF finale. Le impronte individuali sono in `sources`. I tempi `first_us` e `last_us` appartengono all'orologio virtuale delle trame dalla richiesta fino al primo e ultimo segmento della risposta finale, comprendendo l'attesa dell'eventuale PENDING. La somma dei sei intervalli `elapsed_ns` riguarda il client sull'host, dalla chiamata al ritorno. Il guest usa tick globali di 10 ms fra campioni ai lati delle sette richieste inclusa la terminale. Nessuna somma fra questi tre orologi. Il campo `cpu_ns` della sonda è cumulativo del processo al ritorno, manca il valore prima del lavoro iniziale. La sessione si chiude con il controllo del contenuto. Non c'è una lettura indipendente della memoria del socket a drenaggio avvenuto.

La procedura per una nuova esecuzione richiede gli ingressi G11 attestati di QK, una directory nuova e privata per ciascun lotto e il piano corrispondente copiato come `plan.md`. Solo per SMB produrre `smb.so` usando il compilatore ARM di r4 con `-std=gnu11 -Os -fPIC -shared -Wl,-z,now -s -o "$WORK/smb.so" mem04/smb.c -ldl`. Da qk01, come in G11, usare l'interprete QK con LAB attestato e PYTHONPATH impostato alla directory superiore. Una sola `mod.acquire(Path(work), i)` per interprete nuovo, per i in ordine da 0 a 10 per smb e da 0 a 9 per plain. Usare percorsi privati brevi per i socket locali. I due lotti sono indipendenti. Il riuso ordinario è il solo replay.
