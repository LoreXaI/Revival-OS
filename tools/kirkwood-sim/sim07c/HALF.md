# SIM-07C · G11 · Cambia davvero la raffica alla soglia di 46.336 B?

## Attese fissate prima degli avvii

Usiamo la [prova QK-W02](../qk01/eth06/qk_tcp/WINDOW.md) e le regole del [replay ACK](../qk01/eth06/qk_tcp/ACK.md). Le 72 risposte mature di W02–W03 sono già note. G11 usa undici nuove connessioni, ognuna su un nuovo avvio ARM926 isolato. Restano invariati Samba cifrato, SMB3.1.1, singola richiesta in volo, sequenza di richieste, geometria virtuale RAID1, filtro sul proxy usernet e guest Linux 6.12.119. Nessun NAS. La variabile M è il massimo payload TCP, ottenuto con MTU guest M + 40 B. La variabile W è la finestra costante offerta dal proxy senza scala.

1. Per M di 1.448, 1.200 e 1.024 B provare W pari a 32M meno 128 B, 32M e 32M più 128 B. Aggiungere per gli ultimi due M il riferimento a W fisso di 46.336 B. La statistica primaria è la corrispondenza esatta di entrambe le prime due raffiche con K = floor(W / (2M)), sulle READ da 2 a 10 in ciascun avvio. Raffica significa TX consecutivi senza RX interposta. Riportare la prima READ separatamente ed escludere la finale di 16 B.
2. Prevediamo coppie 15,15 subito sotto ciascun confine e 16,16 al confine e subito sopra. A W costante di 46.336 B prevediamo 16,16 poi 19,19 poi 22,22. Confrontare con 16 fisso e con un terzo della finestra arrotondato in basso. Sono ipotesi distinte dalle condizioni effettive del kernel. Se anche una risposta matura è discordante, l'uguaglianza universale su questo lotto fallisce.
3. Il residuo dopo due gruppi previsti è W − 2KM. Sotto il confine ci aspettiamo un primo segmento corto interno a W. Sopra di 128 B, se occorre altro credito e si applica l'ACK di tutto il prefisso, prevediamo il taglio a W + 2KM. Al confine esatto il residuo è zero e questi due bordi cadono su MSS interi. Nessun taglio corto è necessario per riconoscere il passaggio, conservare anche l'assenza. Ipotesi secondaria, senza cambiare la definizione delle prime due raffiche.
4. Verificare finestra su SYN e ACK, header, contiguità, contenuto, intervalli e chiusura del guest. Non dedurre il numero di SKB dalle sole raffiche o l'istante di applicazione degli ACK dalla cattura. Separare limiti dinamici e risultati del laboratorio.

## Risultati

**Le prime due raffiche passano da 15 a 16 al confine previsto per ciascuno dei tre MSS.** La regola della mezza finestra coincide con entrambe in 99 risposte su 99. Il controllo a 16 fisso ne riproduce 54 e il controllo a un terzo zero. Il replay storico separato ritrova 72/72. Le undici prime READ iniziano invece tutte con 5, 5, 10. Sono un controesempio all'estensione della stessa regola a qualunque fase.

| M in B | W in B | Prime due raffiche | Terza raffica, frequenza su 9 | Primo taglio corto interno in B, frequenza su 9 |
|---:|---:|---:|---|---|
| 1.448 | 46.208 | 15, 15 | 2 × 9 | 46.208 × 9 |
| 1.448 | **46.336** | 16, 16 | 32 × 9 | assente × 9 |
| 1.448 | 46.464 | 16, 16 | 33 × 8, 32 × 1 | 92.800 × 8, assente × 1 |
| 1.200 | 38.272 | 15, 15 | 2 × 9 | 38.272 × 9 |
| 1.200 | **38.400** | 16, 16 | 32 × 9 | assente × 9 |
| 1.200 | 38.528 | 16, 16 | 33 × 9 | 76.928 × 9 |
| 1.200 | 46.336 | 19, 19 | 39 × 6, 36 × 2, 38 × 1 | 91.936 × 6, 88.336 × 2, assente × 1 |
| 1.024 | 32.640 | 15, 15 | 2 × 9 | 32.640 × 9 |
| 1.024 | **32.768** | 16, 16 | 32 × 9 | assente × 9 |
| 1.024 | 32.896 | 16, 16 | 33 × 9 | 65.664 × 9 |
| 1.024 | 46.336 | 22, 22 | 2 × 9 | 46.336 × 9 |

A W costante di 46.336 B la coppia cambia in 16, 19 o 22 trame per raffica secondo M. L'intervento sposta il confine insieme alla geometria nel guest, sempre con lo stesso ordine delle richieste. Modificare la MTU cambia anche il numero di trame del flusso. Il passo di prova è 128 B ai due lati del punto teorico. I dati localizzano il passaggio fra il punto inferiore e quello centrale, senza una scansione byte per byte.

La regola secondaria coincide in 95/99 casi includendo le 27 assenze attese ai confini esatti. Dove si attende un taglio, le posizioni esatte sono 68/72. Con M 1.448 e W 46.464 manca il taglio nella READ 2. Con M 1.200 e W 46.336 manca nella READ 2 e cade 3.600 B prima del previsto nelle READ 4 e 9. Conoscere le prime due raffiche lascia dunque indeterminato l'avanzamento effettivo successivo.

Le undici sessioni SMB 3.1.1 cifrate con Samba 4.22.11 su 8139cp hanno superato i controlli di contenuto e contiguità TCP nei due versi. Il filtro usernet è vincolato a loopback con restrict attivo. Gli ACK data lato proxy riportano tutti W come nel SYN. Testate IPv4 e TCP di 20 B sui dati, nessun timestamp, SACK o scala negoziata. Non si sono osservate ripetizioni dei byte. Il trasferimento riguarda la struttura delle raffiche e non dimostra l'origine dei mancanti nel GET fisico.

### Dove entrano i diversi limiti?

Il termine «raffica» resta quello della cattura esterna. Il PCAP separa emissioni consecutive mediante una trama RX visibile. Una raffica può contenere più SKB. Le prime READ consentono di mettere in discussione una regola che dipenda dalla sola finestra pubblicizzata.

| Passaggio Linux 6.12.119 | Unità e dipendenze | Interpretazione |
|---|---|---|
| [tcp_bound_to_half_wnd](https://github.com/gregkh/linux/blob/v6.12.119/include/net/tcp.h#L728-L747), [tcp_xmit_size_goal](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp.c#L911-L940) | Byte, con max_window e limite GSO. Per le finestre grandi si applica la metà del massimo osservato, poi l'obiettivo è portato a un numero intero di MSS entro il massimo di segmenti. | Per scritture ampie consentite e limiti GSO non vincolanti si ottiene K quando max_window coincide con W. Un massimo precedente maggiore può lasciare un obiettivo più alto. |
| [tcp_cwnd_test](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp_output.c#L2085-L2102) | Segmenti. A credito positivo la quota è il minimo fra max(1, floor(cwnd/2)) e cwnd meno i pacchetti in volo. A credito esaurito è zero nel percorso ordinario. | Con cwnd 10 e zero in volo la quota è 5. Con 32 è 16, ma torna 8 con 24 in volo. Nessuna di queste cwnd è misurata nella prova. |
| [tcp_tso_autosize e tcp_tso_segs](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp_output.c#L2015-L2052) | Byte derivati da pacing e RTT minimo, poi MSS interi, minimo di segmenti e tetto GSO. | Un massimo dinamico inferiore limita la quota anche se la finestra rimane identica. |
| [tcp_tso_should_defer](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp_output.c#L2221-L2317) | Se si raggiunge il ramo con divisore positivo, la soglia è floor(min(snd_wnd, cwnd × mss_cache) / tcp_tso_win_divisor). | Una disponibilità sufficiente permette di inviare subito. Sotto soglia intervengono ulteriori condizioni, incluso il prossimo ACK atteso. Il divisore non impone una dimensione di gruppo. |

Il [percorso tcp_write_xmit](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp_output.c#L2776-L2846) combina questi controlli con pacing, crescita dello SKB, credito spendibile, Nagle, suddivisione e limiti della coda. La finestra costante applicata dal filtro isola una variazione del credito visibile. Non identifica quale decisione sia stata attiva nel kernel.

Il campo sensitivity esegue controfattuali espliciti a W 46.336 e M 1.448. Usa come ipotesi GSO di 65.536 B e 100 segmenti, pacing di 4 MiB/s con shift 10, RTT minimo 200 µs con parametro logaritmico 9, minimo due segmenti e cwnd 64. Sono valori di calcolo. A max_window di 65.535 B l'obiettivo passa da 16 a 22. Con limite di otto segmenti scende a otto. A RTT minimo di 3.072 µs la quota dinamica scende a tre. Con 17.376 B disponibili il confronto di rinvio supera la soglia di 15.445 B del divisore tre e manca quella di 23.168 B del divisore due, a obiettivo invariato.

### Riproduzione

Dalla radice del simulatore, con HALF_JSON che indica l'estratto pubblico, il replay usa gli allegati W02–W04 già versionati senza avviare guest.

```sh
python3 -B -m unittest sim07c.test_half
python3 -B - "$HALF_JSON" <<'PY'
import json, sys
from pathlib import Path
from sim07c.half import report
print(json.dumps(report(json.loads(Path(sys.argv[1]).read_bytes())), indent=2))
PY
```

L'estratto `half.json` ha SHA-256 `ad827263f6b1688f47838db19e9e1b9821809dbf592701ace86eec3047460b7e`. Il campo plan identifica il testo fino a prima della sezione Risultati, esclusa la riga bianca di separazione. Il deposito privato `sim-07c/half-g11` contiene `plan.md`, i log e le tre fonti originali per avvio in `g11-00` fino a `g11-10`. Le 33 impronte sono nelle proprietà sources degli undici bracci. La loro lista JSON compatta a chiavi ordinate senza LF ha SHA-256 `789e0ad0f48c9390b18ef196b5ae638234844e7ba3079f05691f8c6ef0eee048`.

La trasformazione `extract(work)` parte da questa directory privata. Il JSON pubblico usa chiavi ordinate, separatori compatti e LF finale. In stream i numeri positivi sono payload TX in byte e i negativi contano le trame RX consecutive interposte. La riduzione conserva le dieci READ lunghe di ogni connessione e verifica anche la terminale. Le impronte PCAP identificano le catture temporanee eliminate dalla procedura storica di chiusura. Gli intervalli sono ricostruibili dagli estratti, i pacchetti originali no.

Per ciascuna acquisizione si è usato un processo nuovo dell'interprete QK da qk01 con LAB attestato, PYTHONPATH impostato alla directory superiore e `half.acquire(index, work)` per un singolo indice di MATRIX. La cartella privata inizialmente conteneva il solo piano. Il filtro storico e il verificatore dei contenuti sono specializzati in memoria soltanto nelle rispettive liste di finestre e MTU ammesse, una per braccio. Senza una sonda interna restano ignoti max_window, credito e cwnd a ogni decisione. Registrare insieme queste variabili e i confini SKB nel punto di emissione permetterebbe di distinguere le spiegazioni compatibili.
