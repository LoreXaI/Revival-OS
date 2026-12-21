# Samba · opportunità di costo delle guardie

La coppia 05 di MEM-03 chiusura presenta la stessa quantità di richieste di salute ma una diversa esposizione durante la pausa tra quarta e quinta consegna. Lotti storici H3/r5 stock da 49 MiB, nessun uso per calibrazione o promozione. Per verificare, tenere insieme `verify.py` e `spans.json` ed eseguire `python3 -B verify.py`. Le 31 letture restano nei rispettivi lotti di origine. Sono riportati gli SHA-256 dei manifesti e dei programmi. La ricostruzione delle finestre dai grezzi richiede l'archivio privato.

## Cosa viene contato

Tempi monotoni del PC in ns relativi all'inizio della traccia GET, dal primo evento alla fine registrata da `bench.py` 145–160. Il comando al client precede questa origine. Per ogni canale ogni richiesta va da invio a risposta. Una richiesta intera è contenuta nell'intervallo, una toccata lo interseca per durata positiva. Il secondo insieme include il primo. La dashboard usa l'inizio della richiesta per il proprio conteggio. Le parentesi interne ed esterne della CPU sono delimitate rispettivamente da risposta iniziale e invio finale, invio iniziale e risposta finale.

| Coppia 05 di chiusura | Prima | Seconda |
|---|---:|---:|
| GET, s | 6,097 | 7,509 |
| Salute intere / toccate | 1 / 2 | 1 / 2 |
| IRQ intere / toccate | 6 / 6 | 8 / 8 |
| Dashboard iniziate | 4 | 5 |
| Pausa 4→5, s | 3,885–5,922 | 4,131–7,338 |
| Seconda richiesta salute, s | 4,733–6,679 | 4,098–7,736 |
| Intersezione salute e pausa, s | 1,189 | 3,206 |
| IRQ intere / toccate nella pausa | 2 / 3 | 3 / 4 |
| Dashboard intere / toccate nella pausa | 1 / 1 | 1 / 2 |
| CPU occupata, tick da 10 ms | 588 | 743 |
| User / system / softirq | 171 / 402 / 15 | 172 / 557 / 14 |
| Worker, tick | 195 | 198 |

In entrambe le letture la seconda richiesta salute termina dopo la fine del GET. Nella seconda lettura copre tutta la pausa. I conteggi per GET della tabella restano uguali anche alle due delimitazioni della CPU. La differenza di 155 tick occupati coincide numericamente con quella di system, con user +1 e softirq −1. Mancano contatori figli e tempi di esecuzione per singola richiesta. La durata della risposta include attese e interferenze. Una lettura più lunga espone a più controlli e può allungare la risposta del monitor. Nessuna direzione causale assegnata. I canali possono sovrapporsi. Nessuna percentuale di costo trasferita da quiete e nessuna sottrazione dai GET.

## Provenienza e differenze delle sonde

* MEM-03 prima A/A, `bench.py` 188–214 e 271–291, 0dfbb77a. Due guardie continue distinte durante il servizio isolato. Campione del worker via SSH ogni 2 s, TCP del NAS agli estremi, dashboard assente. Otto GET, ultimo interrotto per copertura del worker, quattro non avviati. La coppia 05 qui manca.
* MEM-03 pilota b02dd8f9 e A/A di chiusura b3ccc381. `campaign.py` 25, 35–47, 78–88 e 202–210 riusa run_case e sostituisce la raccolta del GET. Misuratore persistente ai due capi. Il solo pilota ha quattro campioni intermedi oltre agli estremi e dashboard assente. Dodici GET A/A con soli estremi e dashboard a 1 Hz dalla scadenza iniziale di 150 ms dopo la richiesta del comando, con salti per chiamate lunghe, secondo `dashboard.py` 31–64.
* ETH-06 F0 diagnostica ef1e7047, `f0.py` 67–82 riusa il modello di chiusura alternando dashboard disattivata e attiva, quattro GET per stato. Accounting cedf0970, due GET con censimento in più e `bridge.py` 46–55, 84–113 che sostituisce il solo blocco SMART per standby e aggiunge verifiche esterne della cadenza. La quiete attiva 02 è separata dai 31 GET. `quiet_adapter.py` 18–57 aggiunge l'ancora di processo e controlla i due membri con età sotto 1800 s. Non è il protocollo standby.
* Implementazione disponibile di `compare-mac.py` 127–154 e `ethernet_guard.py` 12–16, 139–184. Due processi persistenti con sottoshell per ciclo. Periodo minimo, silenzio massimo e avvio rispettivamente 4/9/10 s per salute e 1/3/8 s per IRQ. Un solo invio in volo per canale. IRQ limitati a 5500/s. La salute include protezione, MD, termica, manutenzione, listener, client, kernel, link, SMART, identità e osservazioni. I pin storici dei programmi principali e le RPC sono verificabili. I singoli moduli transitivi non sono tutti fissati nei primi manifesti. Gli SHA nel campo local_sources_sha256 identificano le copie confrontate oggi. Le cadenze minime sono verificate sulle sequenze osservate per tutti i GET. L'identità storica byte per byte di ogni dipendenza resta indimostrata.
