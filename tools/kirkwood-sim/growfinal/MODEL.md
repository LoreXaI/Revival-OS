# GROW-FINAL-01 · Quando conviene il rinnovo anticipato?

**La prima controprova suggerita dal modello è E256 semplice.** A domanda invariata il rinnovo può anticipare l'avvio del prossimo I/O. Recuperare un'inversione fa risparmiare operazioni quando il flusso prosegue, ma non dà un vantaggio stabile né di banda né di latenza del secondo lettore. Rimane possibile conservare G512 dopo la verifica funzionale e fisica.

## Riferimenti e controlli

Su `experimental/kirkwood-sim` si riusano [ALIGN-01](../../../wiki/docs/testing/align-01.md) e [ALIGN-01B](../../../wiki/docs/testing/align-01b.md), base 0484c3f1. Da `tools/kirkwood-sim` eseguire `python3 -B -m growfinal.model` e `python3 -B -m unittest growfinal.test_model`. L'uscita JSON contiene le impronte delle sei riduzioni originarie. Non occorre il banco. Solo le due geometrie interessate sono ricalcolate nei 4.096 ambienti comuni, con lo stesso seed 2603869, e confrontate con il riepilogo originario. Le altre griglie restano archiviate.

* Con RPC 128 KiB, profondità e worker pari a due, E256 meno G512 vale 0 / 0,9594 / 6,4549 / 11,9062 / 15,5536 MiB/s (minimo, p10, mediana, p90, massimo). In 3.876 casi il guadagno supera 0,01 MiB/s. Nessuna perdita oltre 0,01. Costo globale mediano 9,0844 ms/MiB e 627 operazioni mediane per entrambe. Il modello non addebita il codice aggiunto. L'esposizione massima va da 1.216 a 1.280 KiB, la differenza appaiata massima è 128 KiB. L'esposizione conta una volta sola l'intervallo logico fra dati ancora da confermare e ultima pagina emessa.
* Con RPC 256 a profondità due, la mediana delle differenze è zero. Con la seconda famiglia di 4.096 ambienti archiviata, i minimi sono zero in tutti e quattro i gruppi, le mediane 6,0344 per 128/2/2 e zero per 128/4/4, 256/2/2 e 256/4/4. Queste prove presuppongono che la crescita sia entrata.
* Tagli da 16 a 64 MiB a passi di 64 KiB, compresi gli estremi, 769 posizioni equiponderate. Il residuo inutilizzato medio cresce da 351,3758 a 477,8778 KiB (+126,502) e il massimo da 576 a 704 KiB. A 16 MiB, 16 MiB + 192 KiB, 17 e 32 MiB i residui coincidono. Limitarsi a quei quattro punti nasconderebbe il costo.
* La voce `historical_clocks_phase_zero` conserva il calendario con tempi fisici locali e di consegna a caldo ruotati, distinto da quello medio. Nella fase di riferimento la mediana dopo il primo MiB passa da 68,25 a 80,08 MiB/s per RPC 128 e da 69,15 a 97,14 per RPC 256. HTTP passa da 97,40 a 97,52, AES e ChaCha restano a 8,40 e 24,48. I tempi delle due sorgenti furono misurati separatamente. Le rotazioni non sono repliche indipendenti né misure di E256. I p99 del calendario medio sottostimavano tutte le 15 dosi fisiche.

## Come leggere la matrice

`factorial.data` specifica nell'ordine scenario, RPC in KiB, profondità e costo storage per operazione in µs. Sono sempre due worker, 264 MiB utili, credito di consegna 1 MiB e ritardo di conferma 200 µs. Si riusano gli inviluppi CPU e di rete di ALIGN. L'ultima colonna misura la banda fra 32 e 264 MiB, con lo stesso costo per byte calcolato sul trasferimento completo anche nel prefisso. Il p99 e la pausa massima si calcolano sui 263 intervalli successivi al primo MiB.

I valori `first_64KiB` sono le posizioni del primo invio largo, in celle di 64 KiB, per G512 ed E256 senza e con recupero. La fase storica di READ-04, `reference`, è 262. Il caso ordinato ARM926, `ordered`, dà 260. Per `swap`, con scambio 79/80, il primo invio scende da 420 a 264, per `two_swaps`, con 17/18 e 79/80, da 420 a 268. Si parte dai marcatori a pagina 4128, 4192 o 4256 di ALIGN-01B e si aggiungono 32 pagine. Senza recupero il trigger 6688 è estrapolato dal tratto ininterrotto iniziato a 2592 e supererebbe i 20 MiB della dose. Si impone soltanto la posizione di ingresso. Le latenze dell'inversione, gli I/O corti necessari per colmare la lacuna e ulteriori reset non sono simulati. Il trasferimento dei medesimi ingressi alle RPC 256 è un controllo di sensibilità. Non dimostra che un'inversione da 256 soddisfi le guardie di R.

Esempio `swap-128-2-50`. La CPU include 50 µs ipotetici per operazione oltre alla base a caldo e 0,6 ms/MiB, distinti dal tempo di servizio del disco. Il residuo finale dipende dalla fase. Le operazioni precedono la fusione, senza conversione automatica in IRQ.

| Variante | Integrale MiB/s | Ultimi 232 MiB, MiB/s | p99 / max ms | CPU ms/MiB | Operazioni | Residuo KiB |
|---|---:|---:|---:|---:|---:|---:|
| G512 | 68,9571 | 67,1808 | 14,89 / 16,34 | 8,4193 | 686 | 256 |
| G512-R | 68,2209 | 67,1808 | 14,89 / 14,89 | 8,4083 | 628 | 512 |
| E256 | 80,6635 | 79,7082 | 12,55 / 15,17 | 8,4193 | 686 | 256 |
| E256-R | 80,1958 | 79,7082 | 12,55 / 13,87 | 8,4083 | 628 | 512 |

I delta sono calcolati prima dell'arrotondamento. R da solo vale −0,7362 MiB/s, E da solo +11,7065 e la combinazione +11,2388. L'interazione vale +0,2684. Aggiungere R a E vale −0,4677. Anche con 350 µs per operazione vale −0,0303. Risparmiare 58 operazioni equivale a 2,9 ms CPU in 264 MiB nell'ipotesi da 50 µs, prima di pagare il codice di R. Non si può attribuire questo risparmio a tutte le aperture.

La fase delle RPC 256 è particolarmente importante. Nel caso ordinato con profondità due e 50 µs, la finestra già copre il tratto utile e tutti arrivano a 97,2683 MiB/s. Nella fase storica spostata di 128 KiB, G512 arriva a 69,0112 ed E256 a 97,2213. La fase modifica il lavoro da attendere dentro la singola RPC.

## Quando il lettore breve perde?

`concurrency.offsets` riprende tutti gli sfasamenti di ALIGN. `concurrency.points` ricalcola sei punti a pari condizioni e ripete il confronto cambiando l'ingresso, perturbando solo l'apertura principale. Il modello [PIPELINE-01](../pipeline01/concurrency.py) usa due file distanti 1 GiB, due membri da 100 MiB/s, 10 ms a ogni salto e al primo accesso, CPU 6 ms/MiB, bus 512 MiB/s, una porta da 110 o due da 76,5 MiB/s. La coda per lettore rappresenta lavoro già accettato. Questo calendario avanza a passi di 64 KiB senza la barriera di risposta RPC completa. Confrontare entro lo stesso scenario.

* `1-0-skew` a 12 ms. E256 e G512 restano a 31,820 MiB/s e 1.123 salti nella fase storica. La regressione del 37,47% dell'archivio riguarda W256. Il rinnovo anticipato non risolve la contesa meccanica in questa geometria.
* `2-320-short`. Nelle 61 fasi storiche E256 perde oltre lo 0,1% di banda aggregata in 13 e il lettore da 1 MiB impiega oltre 1 ms in più in 13. Peggior banda relativa −1,7106% a 493 ms. A 480 ms il tempo del secondo passa da 25,65 a 82,46 ms (+56,81) e i salti da zero a sei. Con l'ingresso ordinato ARM la stessa differenza cambia segno. A 500 ms e con una inversione sul principale il secondo impiega 25,18 ms con E256 e 82,46 con E256-R.
* `1-0-short` a 484 ms. La fase storica passa da 31,96 a 124,05 ms sul secondo pur aumentando la banda aggregata da 41,697 a 50,157 MiB/s. Il massimo ritardo di +92,09 ms segnala un rischio, senza stimarne frequenza o ampiezza reali.

La contesa rende inaffidabile la scelta su un solo offset favorevole. Per la decisione conservare insieme le due velocità, il primo MiB del secondo utente, il lavoro storage e il confronto con la dispersione della candidata a domanda invariata.
