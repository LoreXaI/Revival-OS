# Stream32 · Qualifica del percorso Samba e riproduzione delle coppie

**Il cursore passa la qualifica funzionale offline sullo stack r4. La DSO rimane uno strumento del listener di laboratorio.** Il limite di 32 KiB riguarda il lavoro interno alla chiamata. Il massimo READ annunciato al client resta 8 MiB. La [prova diagnostica con dati fisici](../../../tools/smb-datapath/closure/sim06/closure-copy-diag/manifest.json) e la [qualifica offline precedente](smb-8m-qualification.md) restano distinte dalle finestre di prestazione.

## Ipotesi B3 prima delle misure

Base `f5d0fb125865539cc2de4867d8305f29dbcf39e2`. Per S prevedo un temporaneo logico minore e una riduzione del massimo RSS per figlio rispetto a O su READ pieni ammessi. Un mancato calo oltre il margine nei dati comparabili smentirebbe la parte relativa a RSS. Per la banda a NFS 8 MiB/s prevedo che S/O dipenda dall'ordine e che C superi S. Un guadagno S/O oltre margine in entrambi gli ordini e le sessioni smentirebbe la prima previsione. Parità o perdita C/S smentirebbero la seconda. Una deviazione funzionale o una delega difettosa esclude S. Il [piano](../../../tools/smb-datapath/closure/plan.py) specifica soglie, ordine e abbinamenti.

## Comportamento riprodotto

Ho ricompilato la [DSO TX](tools/smb-datapath/tx-buffers/tx.c) e i binari ARM da sorgenti puliti, usando le librerie già estratte della r4 e verificando i digest di librerie, header ed eseguibili. SHA-256 della DSO `c599541dccef6dc73c01e6239ce5703c5cdaae8af41ecdcc4acba45aa5b7f8bd`, uguale al riferimento. Il replay usa GnuTLS 3.8.12 su host e 3.8.13 privata in QEMU ARM926, Nettle 3.10 su entrambi e Samba 4.22.11 su ARM.

- [Replay host e ARM](../../../tools/smb-datapath/qualification-8m/verify.sh) su ciascuna architettura con due vettori RFC 3610, 72 confronti, 18 aperture valide e 53 rifiuti. Il secondo confronto riproduce 125 messaggi identici a GnuTLS compreso il tag e 370 alterazioni respinte dal verificatore indipendente. Le 32 righe strutturali del confronto fra percorsi con e senza copie coincidono. Su host ASan e UBSan coprono eseguibili e cursore, escluse le librerie esterne. Verificati anche 88 casi di suddivisione, due thread, un processo figlio e tre guasti locali. Il test di errore in Samba ARM propaga tre fallimenti senza pubblicare il tag.
- [Nuove prove ARM](../../../tools/smb-datapath/closure/shapes.c) al confine della libreria Samba reale con due profili, stock e stream32. Per ciascuno, 14 andate e ritorni con confronto integrale di dati e tag e 3 errori di allocazione nel fallback. Il log della DSO conferma il percorso. I test sintetici controllano la forma dei vettori che raggiunge l'API. Il controllo cambia il codice del comando. La coppia di intestazioni e le lunghezze simulate non costituiscono una conversazione SMB completa.

| Messaggio alla funzione TX | Esito con stream32 |
|---|---|
| Dati da 1, 65.536, 122.880 B oppure messaggio da 131.071 e 131.072 B | Delega `small` |
| Messaggio da 131.073 B, 163.839/163.840/163.841 B oppure 8.388.688 B | Cursore |
| Dati con sette byte di padding | Delega `layout` |
| Vettore di risposta composta oppure dati spezzati in due vettori | Delega `shape` |
| Comando diverso da READ | Delega `control` |
| READ da 120 KiB, errore a turno nelle tre richieste a `gnutls_realloc` | Stato di errore da Samba, tag e dati intatti |

Il prototipo modifica sul posto solo una risposta privata, valida e scrivibile, con quattro vettori disgiunti e lunghezze coerenti. La soglia dipende dagli 80 B di intestazione. Un residuo fino a 130.992 B segue il percorso originale. La delega avviene prima della trasformazione. Dopo un guasto a metà operazione la risposta va scartata. L'iniezione di errore del cursore e l'interruzione di un client sono prove diverse. La seconda non dimostra l'istante di interruzione nel worker.

Su 8 MiB di dati il [contatore di copie nel replay](tools/smb-datapath/tx-buffers/check-samba.c) osserva 8.388.688 B in raccolta e altrettanti in ridistribuzione nel percorso stock. Il cursore evita 16.777.376 B di copie esplicite a questo confine e tre richieste di riallocazione. Il massimo logico osservato di stock è 8.388.736 B. Il cursore conta 216 B di contesto e 16 B ausiliari, 257 lotti e 259 chiamate. I 232 B escludono lo stack e lo spazio interno della libreria. La [misura indipendente ARM](../../../tools/smb-datapath/backend-close/arm.csv) osserva singole chiamate interne fino a 512 B. Anche quella grandezza è una lunghezza di chiamata. Il buffer della risposta, il trasporto, il costo delle librerie e il picco di memoria del processo restano misure distinte. S/O modifica inoltre l'ingresso in Nettle e il profilo dei messaggi piccoli.

## Requisiti prima della distribuzione

L'interposizione dipende da `LD_PRELOAD`, `REVIVAL_SMB_TX`, opzionalmente `REVIVAL_SMB_TX_LOG`, dal simbolo privato `SAMBA_4.22.11_PRIVATE_SAMBA`, da `GNUTLS_3_6_10` e dalla struttura privata verificata per ARM. In assenza dei simboli o con ABI errata il processo può terminare durante il caricamento o l'uso. Le verifiche del filtro valgono per la chiamata sincrona esaminata. Non garantiscono proprietà e durata dei vettori in altre versioni. Il profilo stream richiede la selezione software del listener. L'uso automatico a 120 KiB è un altro profilo. L'assenza di log nelle misure lascia ignoto il provider per singola risposta.

Per una possibile integrazione mantenibile usare un'opzione di build disattivata per default e un punto TX esplicito nel sorgente Samba versione per versione. Lasciare a Samba convalida, nonce, framing e pubblicazione dopo successo. Richiedere vettori di proprietà certa, rispetto delle modalità e policy del provider, un'unica operazione della libreria mantenuta, fallback ordinario prima dell'uso, scarto su errore e copertura delle forme escluse. Eliminare l'interposizione, l'accesso a layout estratti e la selezione via ambiente. Qualificare ogni aggiornamento con regressioni host, ARM e [P4](../../../tools/smb-datapath/closure/P4.md). Il prototipo non è questa integrazione. Per tornare allo stock chiudere l'istanza sperimentale, controllare il rilascio del gruppo e aprire una nuova istanza con launcher ordinario senza DSO né variabili TX. Il listener di produzione resta separato.

## Verifica incrociata di P1

Il riuso a 120 KiB conserva la raccolta e la ridistribuzione. Per tre GET da 16 MiB ci sono 408 risposte piene e 3 da 65.536 B. Aggiungendo 80 B per risposta ai 50.331.648 B utili si ottengono 50.364.528 B di messaggi. Le copie restano 100.729.056 B. La pulizia del messaggio e del tag aggiunge 50.371.104 B. In assenza di contesa o scarti, una mappatura per worker risparmia 822 richieste di riallocazione sulle 1.233 stock. Il massimo trattenuto per mappatura è 31 pagine da 4.096 B. La delega durante contesa può richiedere un temporaneo stock aggiuntivo. Nel contratto di fork quiescente il figlio di un worker caldo deve ignorare il puntatore ereditato.

La verifica indipendente su due log funzionali da otto chiamate ciascuno conferma il conto delle copie, le differenze fra estremi e la somma delle cinque fasi del riuso. Per ogni modalità il lettore ha rifiutato record mancanti, duplicato in più, percorso occupato, risultato nonzero e dimensione errata. Nessuna deduzione su prestazioni reali da QEMU.

## Riproduzione

Usare le [variabili di build TX](tools/smb-datapath/tx-buffers/README.md) con `REPLAY` dalla procedura verificata e due directory di output nuove. Il test del secondo client usa il Python dell'ambiente con `smbprotocol` 1.17.0. Il profilo di osservazione riguarda solo i ritorni del thread client e non modifica il metodo della libreria. Il gestore può interrompere un proprio processo mentre resta un invio senza ricezione. Il controllo rifiuta l'interruzione se la ricezione è avvenuta prima del segnale.

```sh
set -eu
T=tools/smb-datapath/closure
O="$out/qualification" bash tools/smb-datapath/qualification-8m/verify.sh
O="$out/shapes" bash "$T/verify.sh"
"$python_smb" -B "$T/test_p4.py"
python3 -B "$T/test_reduce.py"
```

Per una sorgente privata chiusa, con i manifest diagnostici già presenti, e un identificativo del piano.

```sh
python3 -B "$T/reduce.py" "$dest" --create "$batch" --source "$closed"
python3 -B "$T/reduce.py" "$dest"
python3 -B "$T/pairs.py" "$dest"
```

Il [riduttore](../../../tools/smb-datapath/closure/reduce.py) aggiunge lotti `sim06-smb-v1` con `fit_allowed=false`. Le otto prove diagnostiche sono collegate per hash. La chiave `closure.plan` conserva la posizione progettata, `run_id` il numero progressivo, `pair_id` la coppia entro la sessione. Le prove a sonde spente hanno provider richiesto noto ed effettivo nullo. Le CPU di sistema, dei figli e del worker non si sommano. Il campionamento del file circa ogni 100 ms esclude dal numeratore le eccedenze alla verifica finale. La dashboard usa il rango superiore sui campioni validi. I delta TCP richiedono continuità del socket. I contatori NAS sono adiacenti alla finestra client. Non si presume sincronismo fra clock. Nel gruppo osservato si somma RSS del master e dei figli diretti stabili per campione, poi si prende il massimo. Le pagine condivise possono essere ricontate e i picchi fra campioni possono sfuggire.

Le [differenze](../../../tools/smb-datapath/closure/pairs.py) seguono il verso della colonna confronto anche se cambia l'ordine di acquisizione. Solo le coppie complete con digest e copertura di 60 s concorrono alle mediane per carico e ordine. Gli arresti, le scadenze e le posizioni non raggiunte restano distinti. I margini usano la deriva assoluta fra controlli O e i minimi preregistrati prima di arrotondare. L'indice sopra margine vale −1 o +1 secondo il segno e zero entro il margine, uguaglianza inclusa. Un valore nullo indica che la verifica manca. Le coppie con osservatore e i [GET programmati a byte uguali](../../../tools/smb-datapath/closure/fixed.py) hanno differenze separate. Per questi ultimi il tempo attivo somma dal comando alla fine della lettura di ciascun GET. Le pause si misurano entro ciascun GET e la CPU del worker include le attese programmate.

## S/O bilanciato con NFS offerto a 8 MiB/s

La [prima sessione](../../../tools/smb-datapath/closure/sim06/closure-os-1/manifest.json) e la [seconda sessione indipendente](../../../tools/smb-datapath/closure/sim06/closure-os-2/manifest.json) hanno completato 12 finestre da 60 s su 12, inclusi i quattro controlli O. Zero timeout e interruzioni. Ho ripetuto entrambe le riduzioni dai lotti chiusi con esito identico byte per byte. Verificati sugli originali taglio, prefissi SMB, esiti di integrità, NFS, massima pausa tra campioni di progresso includendo gli estremi, p95 e settori. Il piano acquisito ha SHA-256 `cbd1699763e9cff8e1f41b93e5385fe3d893490fb913a4b570998c15b1510046` in entrambe le sessioni.

| Sessione e ordine | SMB O / S, MiB | Δ S−O SMB, MiB/s | Δ NFS, MiB/s | Δ pausa massima, s | Δ p95 dashboard, ms |
|---|---:|---:|---:|---:|---:|
| 1 · O poi S | 128 / 128 | 0 | +0,033 | −1,000 | +243,794 |
| 1 · S poi O | 128 / 144 | +0,267 | +0,033 | −0,900 | +228,495 |
| 2 · S poi O | 128 / 144 | +0,267 | +0,067 | −0,700 | +96,824 |
| 2 · O poi S | 128 / 144 | +0,267 | 0 | −1,800 | −85,659 |
| Mediana appaiata | | +0,267 | +0,033 | −0,950 | +162,660 |

S consegna 560 MiB contro 512 MiB in quattro finestre per braccio. Tre coppie superano il margine di 8 MiB. La quarta è pari. Gli estremi O consegnano sempre 128 MiB SMB. Le mediane dei guadagni per sessione sono +8 e +16 MiB. Per ordine sono +8 MiB con O prima e +16 MiB con S prima. Il primo valore uguaglia esattamente il margine, anche se la seconda sessione supera la soglia in entrambi gli ordini. Non emerge un'inversione di segno. Resta senza conferma un guadagno strettamente oltre soglia ripetuto in tutti gli ordini e sessioni.

Le pause diminuiscono in tutte le coppie. La deriva assoluta dei controlli O è 1,300002 e 1,499936 s, superiore al minimo di 1 s. Solo l'ultima coppia supera la deriva della propria sessione. Le mediane di variazione delle pause per ordine valgono −1,400 s con O prima e −0,800 s con S prima. Le differenze NFS sono comprese fra 0 e +4 MiB per finestra. Per il p95, 20 campioni validi in ogni finestra, 240 complessivi, nessun errore. Nessuna variazione oltre 400 ms.

In r3 della prima sessione la verifica finale di S trova 8 MiB in più rispetto al campionamento. Non entrano nei 560 MiB. In r4 della stessa sessione S parte con 203 pagine SMB già residenti su 196.608. Negli altri casi le due fixture risultano inizialmente non residenti. I settori MD coincidono con la somma dei membri in 12 finestre su 12. Tutte le 24 coppie di estremi TCP risultano continue. Gli scarti RX sono 71 e 58 per sessione, senza overrun, errori o drop netdev. Si mantengono le finestre con ritrasmissioni e differenze di residenza. L'assenza di sonde interne impedisce di attribuire ogni risposta al provider o stimare da queste finestre il picco di memoria del worker.

[Controllo indipendente della riduzione](../../../tools/smb-datapath/closure/reconcile.py) su prefissi, pause, rango p95, tick, differenze con segno, mediane, minimi e massimi. I confronti fra sessioni richiedono intervalli disgiunti.

```sh
T=tools/smb-datapath/closure
python3 -B "$T/reconcile.py" "$T"/sim06/closure-os-*
python3 -B "$T/pairs.py" "$T"/sim06/closure-os-*
```

## Screening S/O con le altre due offerte

Ciascuna serie comprende i due controlli O e una sola coppia. Tutte le otto finestre si chiudono con digest e lunghezza verificati, con 20 osservazioni dashboard valide per finestra e senza errori. Il singolo ordine osservato per carico limita la generalizzazione.

| Carico e ordine | SMB O / S, MiB/s | NFS O / S, MiB/s | Δ S−O pausa massima, s | Δ p95 dashboard, ms |
|---|---:|---:|---:|---:|
| [Isolato](../../../tools/smb-datapath/closure/sim06/closure-screen-solo/manifest.json) · O poi S | 2,667 / 2,933 | 0 / 0 | +0,400 | +36,195 |
| [NFS libero](../../../tools/smb-datapath/closure/sim06/closure-screen-free/manifest.json) · S poi O | 1,067 / 1,067 | 22,433 / 23,400 | −1,800 | −50,096 |

In isolamento il guadagno SMB di 16 MiB supera il margine di 8 MiB. L'aumento della pausa rimane entro la deriva dei controlli di 1,100112 s. Non è stato offerto traffico NFS. Il socket del mount è assente ai due estremi TCP nelle prime tre finestre e compare solo alla seconda osservazione in r4. Il campo `closure.nfs_tcp_status` conserva la distinzione tra `absent` e `missing_first`. Nessun delta TCP attribuito a NFS.

A NFS libero S e O consegnano 64 MiB SMB ciascuno. L'aggregato passa da 23,500 a 24,467 MiB/s per la differenza NFS di 58 MiB. La quota SMB scende dal 4,54% al 4,36%. La deriva dei controlli O di 51 MiB NFS è vicina al guadagno. La pausa massima si riduce da 14,400 a 12,600 s, oltre il margine di 1 s. La variazione di carico NFS limita l'attribuzione.
