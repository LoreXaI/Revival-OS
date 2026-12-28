# HTTP statico beneficia di un budget TCP di 2 MiB?

**MEM-04B, ricerca offline del 28 dicembre 2026.** Il server non bloccante evita circa nove EAGAIN su dieci. In nessuno degli otto confronti la variazione mediana di banda supera l'1% in valore assoluto. Con più memoria il server finisce prima di consegnare i dati al socket. Al client il file arriva quasi nello stesso tempo. Le attese di oltre 200 ms osservate in molte connessioni riguardano il FIN dopo l'ultimo byte. Il limite di 2 MiB non è candidato all'adozione.

[Metodo 1.1 di main](https://github.com/LoreXaI/Revival-OS/blob/6e617046795c67d2855106d51abc57a8c45a60d4/wiki/docs/testing/metodo-laboratorio.md) · [Piano comune](PLAN.md) · [Previsioni HTTP](web-plan.md) · [Controllo FIN successivo](web-fin-plan.md) · [Estratto verificabile](../../../wiki/docs/testing/evidence/mem04b/v1/web.json)

## Che cosa misura un GET?

Base del simulatore 4470af4. Due avvii di una coppia isolata QK-TCP, Linux 6.12.119 ARM926 a 256 MiB e un core per guest, MTU 1.500 e MSS 1.448, 8139cp virtuale. Affinità comune del processo di prova e dei figli sui processori host 5, 13 e 9. Il ponte tra socket locali applica un obiettivo di serializzazione di 100 Mbit/s alle trame dati della risposta. Gli ACK e la richiesta non ricevono quel limite. [Il controllore](web.py) avvia il server in ascolto nel guest 0. Nell'ABI del banco source = 1 indica il client che apre la connessione. Il ponte inverte il verso da limitare. Il campo pause_ms seleziona il profilo e non aggiunge una pausa.

[Il programma ARM](web.c) accetta un GET HTTP/1.1 prestabilito di 71 B. Il client verifica i 103 B di intestazione 200 con Content-Length, 64 blocchi con indice progressivo e tutti i 4.194.304 B attesi, quindi EOF. Nessuna seconda richiesta. File memfd caldo e privato preparato prima della connessione. Una lettura pread per blocco e successivi write sul suffisso oppure sendfile, sempre con avanzamento dei soli byte consegnati. Intestazione con MSG_MORE in tutti i casi. Nei due percorsi non bloccanti solo il corpo usa O_NONBLOCK, con poll dopo EAGAIN. Il lettore usa MSG_WAITALL per una quantità dovuta. La misura esclude preparazione del file e handshake. Il limite del banco, il lettore pronto e l'oggetto già residente possono nascondere altri colli di bottiglia. Il server è specifico per la prova. Non si esercitano Lighttpd, TLS, ReadyMedia, autorizzazioni, persistenza su disco o coesistenza di client.

Le quattro serie usano ciascuna dieci connessioni in ordine A AB BA AB BA A. A è automatico con SO_SNDBUF iniziale di 44.800 B. B richiede 1 MiB sul socket accettato, verificato a 2.097.152 B effettivi. In entrambi i casi wmem_max passa da 180.224 a 1.048.576 B solo nel server virtuale e torna al valore iniziale dopo ogni GET. Le due A esterne controllano la deriva. Le quattro coppie centrali determinano le variazioni. Il riferimento automatico può crescere durante il GET.

## Dove si sposta l'attesa?

Primo lotto con chiusura immediata dopo la lettura dei contatori di fine corpo. Le colonne A → B sono mediane per braccio sulle quattro coppie. Δ è la mediana delle variazioni percentuali dentro le coppie. Le attese contano EAGAIN seguiti da poll, i tentativi includono ogni ritorno positivo, anche parziale, e ogni EAGAIN sul corpo.

| Invio | Attese A → B | Tentativi A → B | Ultimo invio ms A → B | Coda addebitata B A → B | Δ banda al client | Δ CPU processo server | Δ CPU globale server |
|---|---:|---:|---:|---:|---:|---:|---:|
| pread + write | 0 → 0 | 64 → 64 | 310,0 → 211,9 | 586.720 → 1.761.903 | −0,10% | −0,11% | +14,22% |
| sendfile | 0 → 0 | 64 → 64 | 306,9 → 220,7 | 614.320 → 1.643.167 | circa 0% | −1,83% | +20,00% |
| pread + write non bloccante | 25,5 → 2 | 120 → 68 | 317,4 → 228,0 | 493.764 → 1.556.199 | +0,04% | +9,69% | −7,78% |
| sendfile non bloccante | 29,5 → 3 | 123,5 → 70,5 | 318,5 → 213,0 | 489.899 → 1.727.875 | −0,08% | −21,70% | −29,91% |

Il secondo lotto replica la matrice con attesa esplicita di coda vuota prima di chiudere. In ogni confronto non bloccante tutti e quattro i confronti appaiati richiedono meno tentativi con B. Il p95 è il 61° dei 64 intervalli ordinati, dal GET alla prima consegna e poi fra consegne. Le variazioni mediane del p95 restano fra −0,23 e +0,26 ms nei due lotti.

| Invio con svuotamento | Attese A → B | Tentativi A → B | Δ tempo ultimo invio | Δ banda al client | Δ CPU processo server | Δ CPU globale server |
|---|---:|---:|---:|---:|---:|---:|
| pread + write | 0 → 0 | 64 → 64 | −28,61% | −0,07% | −12,05% | −14,55% |
| sendfile | 0 → 0 | 64 → 64 | −34,29% | +0,86% | −12,11% | +18,64% |
| pread + write non bloccante | 24,5 → 2 | 116,5 → 68 | −26,42% | −0,40% | +12,79% | +30,09% |
| sendfile non bloccante | 28,5 → 3 | 122 → 70,5 | −33,76% | −0,16% | −38,78% | −14,36% |

La banda è 4 MiB divisi per la durata dal GET alla verifica dell'ultimo blocco. Il rapporto calcola anche i successivi 63 blocchi. Il server misura dal GET già verificato all'ultimo ritorno positivo, quindi fino all'EOF del peer. Il client misura separatamente l'intervallo fra corpo completo e ritorno da shutdown dopo l'EOF. Il costo di chiusura include anche la lettura dei due contatori di socket di fine corpo. La coda è WMEM_QUEUED in quell'istante, non il picco né il numero di byte da trasmettere. CLOCK_PROCESS_CPUTIME_ID e i tick globali di user, nice, system, irq e softirq coprono fino alla chiusura logica del rispettivo lato. I tick valgono 10 ms. I due costi si sovrappongono e non vanno sommati. I campioni a fine corpo e la verifica dei dati costano CPU anche se uguali fra bracci.

Tutti i controlli esterni di durata rispettano il 5%. In ogni serie almeno un controllo di CPU supera il maggiore fra 10% e due tick. Per il primo lotto falliscono nell'ordine client, server, entrambi, client. Nel secondo falliscono entrambi, client, entrambi, server. La variazione di CPU è descrittiva. Il controllo del tempo utile al client esclude un miglioramento di banda del 5% in queste mediane anche ignorando la deriva della CPU. Il risparmio di tentativi riguarda il ciclo locale. Attendere in una syscall bloccante può consumare tempo pur dando zero EAGAIN.

## Perché una ritrasmissione può valere zero byte?

L'analisi dei due versi ritrova 71 B e 4.194.407 B unici in ciascuno dei 112 GET, nessuna ripetizione del payload, zero scarti del ponte e zero errori RX censiti. La coda finale del server è vuota. Non si sommano le serie perché le condizioni di chiusura sono diverse. Tempi mediani del client in ms, calcolati separatamente.

| Condizione | GET | FIN su dati | Aumento ritrasmissioni dopo il corpo | GET fino al corpo | Attesa successiva | Totale |
|---|---:|---:|---:|---:|---:|---:|
| Chiusura immediata, lotto iniziale | 40 | 4 | 36 | 358,79 | 224,51 | 583,53 |
| Attesa di TIOCOUTQ nullo | 40 | 0 | 0 | 359,00 | 5,97 | 364,95 |
| Immediata, TSO verificato attivo | 16 | 2 | 14 | 358,71 | 223,66 | 583,92 |
| Immediata, TSO disattivato nel guest | 16 | 14 | 0 | 360,79 | 0,29 | 361,08 |

In ognuno dei 36 casi iniziali l'ultima trama dati mostra ACK senza FIN. Il primo FIN del server visibile al ponte arriva fra 220,131 e 234,678 ms dopo l'ACK cumulativo del contenuto. A fine corpo il server aveva ancora dati non emessi. TCP_INFO passa da zero a una ritrasmissione senza byte ritrasmessi, con zero RTO registrati e incremento unitario del contatore globale TCPLossProbes. La misura globale si riferisce al guest isolato. Non localizza l'istruzione di invio della sonda. Nei quattro controesempi il FIN compare già sulla trama finale con PSH e ACK. Le distanze ACK–FIN usano il solo orologio del ponte, all'ingresso del regolatore. Un FIN visto prima dell'ACK può essere ancora in attesa di inoltro.

[Il controllo aggiuntivo](web_fin.py) attende l'azzeramento di TIOCOUTQ con usleep richiesto di 1 ms fra verifiche. La durata effettiva comprende la granularità del guest. La mediana di 5,97 ms rispetta la previsione sotto 10 ms, il massimo raggiunge 10,84 ms. La verifica introduce lavoro e non è una proposta di modifica applicativa. Nella stessa seconda coppia di guest, col ritorno alla chiusura immediata, i due ordini alternati di TSO sul solo server rispettano il contrasto previsto. Nei due casi senza FIN accorpato a TSO spento, alla lettura di fine corpo il non emesso era già zero. Le due mediane diagnostiche della CPU globale server sono 145 ms a TSO attivo e 310 ms a TSO spento. Questo controllo varia anche il ritmo e la coda, non permette di proporre la disattivazione dell'offload.

Nel sorgente Linux 6.12.119 [tcp_send_fin](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp_output.c#L3594-L3639) può aggregare il FIN allo SKB in coda. Prevede anche un ramo sotto pressione di memoria con coda di scrittura vuota. La [8139cp](https://github.com/gregkh/linux/blob/v6.12.119/drivers/net/ethernet/realtek/8139cp.c#L751-L770) seleziona LargeSend in presenza di gso_size. [ethtool](https://github.com/gregkh/linux/blob/v6.12.119/net/ethtool/ioctl.c#L235-L283) verifica l'opzione di dispositivo. Il contrasto circoscrive l'interazione fra chiusura con dati pendenti e percorso TSO virtuale. Mancano i flag sull'ultimo SKB e sui descrittori immediatamente prima della segmentazione. La sola osservazione al ponte non separa stack, driver ed emulazione. Il conteggio senza byte non spiega il caso fisico B2 con 761.648 B ritrasmessi. Per l'analisi storica conviene separare sempre fine del contenuto, EOF e contatori TCP di controllo.

## Riproduzione

Dalla radice tools/kirkwood-sim, senza rete. Python 3.11 o successivo, sola libreria standard per il replay. ARCHIVE indica la radice privata mem-04b. L'estratto pubblico conserva dosi, tempi relativi, tutti i traguardi, estremi di sequenza relativi di chiusura e impronte. I controlli pubblici verificano geometria, coppie, limiti, firmware e sorgenti. Il confronto privato rigenera anche le misure di chiusura e confronta ogni campo.

```sh
python3 -B -m mem04b.web
python3 -B -m unittest mem04b.web_tests
python3 -B -m mem04b.web --archive "$ARCHIVE"
```

Le directory private web e web-fin contengono disco temporaneo, immagine del programma, sorgente risultante, manifesto, log seriale e guest.jsonl con le sequenze relative di entrambi i versi. Nessun payload nell'estratto. Nel log WEB il formato è lato, porta, indice di bordo (inizio, fine contenuto, chiusura), ns dal riferimento locale, vettore SO_MEMINFO e TCP_INFO esadecimale ARM little endian. CLOCK conserva il tempo d'inizio relativo e otto coppie di conteggi di /proc/stat. La prova legge il solo aggregato iniziale per i tick e i singoli contatori di interesse. In web-fin due righe WEB della sedicesima esposizione sono interrotte da avvisi AMBA. Il lettore accetta la sola continuazione univoca a 248 B, 288 + 208 e 78 + 418 caratteri esadecimali, poi controlla la coerenza con i risultati di entrambi i lati. Non modifica il log.

Per una nuova coppia di lotti occorrono gli ingressi privati QK già attestati, il compilatore ARM CC e due destinazioni nuove. Il laboratorio legge kernel e DTB del riferimento, genera root dedicate e avvia due guest a dischi in snapshot per lotto. LAB indica la radice degli ingressi QK e DEST una directory privata vuota. Gli esiti futuri possono differire. Il replay dell'archivio chiuso resta separato.

```sh
umask 077
export PYTHONPATH=qk01 CC
for module in web web_fin
do
    name=web
    if [ "$module" = web_fin ]; then name=web-fin; fi
    taskset -c 5,13,9 "$LAB/smb-191-server/env/bin/python" -B - "$module" "$LAB" "$DEST/$name" <<'PY' || exit 1
import sys
from pathlib import Path
from importlib import import_module
import_module("mem04b."+sys.argv[1]).acquire(*(Path(x).resolve() for x in sys.argv[2:]))
PY
done
python3 -B - "$DEST" <<'PY'
from mem04b.web import extract, report
import json, sys
print(json.dumps(report(extract(sys.argv[1])), indent=2))
PY
```
