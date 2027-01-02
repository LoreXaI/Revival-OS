# ALIGN-01 · La finestra più stretta regge con due lettori?

**Conserverei GROW512 e il selettore nativo.** La variante da 256 KiB merita un confronto mirato solo dove si dimostri che il trasferimento blocca la progressione. Con una porta e 128 KiB di credito utile il vantaggio simulato è 0,051 MiB/s. Con due porte può valere 39 MiB/s oppure scendere sotto 0,1. Un secondo accesso breve può attendere 52,57 ms in più. Sono sensibilità del modello, non guadagni misurati sul NAS.

## Cosa si trasferisce dal banco

Il replay controlla gli ingressi prima delle varianti. I [dati READ-03](../read04/measured.py) hanno 496 concessioni larghe in entrambi gli ordini. I marcatori estremi a 16.640 e 270.080 KiB e i 541.440 settori su rd0 coincidono col calendario base. Banda fisica locale 98,28 e 96,60 MiB/s, 627 interrupt SATA in entrambi i casi. La corrispondenza di volume e posizioni non valida la temporizzazione fra servizi né la corrispondenza comando per interrupt.

[ETH-06](../read04/share.py) osservava due TX aggregati a 152,90 o 151,92 MiB/s secondo il bordo finale, senza letture su disco. I 3,7818 ms/MiB di CPU dei processi TX e i 4,10/4,05 del lettore locale non sono additivi. Nei [GET residenti a 48dbb568](https://github.com/LoreXaI/Revival-OS/blob/48dbb568ffedd322ef8634f4c25f8de92a6c4c49/wiki/docs/testing/evidence/grow512-191/nfs-read-01b-v1/data.json) il PC con N256 e BDI 256/128 riceve 111,35/106,79 MiB/s. I tick globali su finestre più larghe equivalgono a 6,63/7,69 ms/MiB. Il GET SMB cifrato arriva a 13,70 MiB/s, 32,5 ms/MiB per il demone e 47,65 globali. Non si può attribuire l'intero costo all'elaborazione dei byte. I campioni separati sono riferimenti di scala. Mancano misure fisiche congiunte equivalenti.

## Confronto a condizioni uguali

Il motore [PIPELINE-01](../pipeline01/concurrency.py) con calendario e velocità del primo HDD iniettabili mantiene i default originali. Confronto byte per byte superato contro l'allegato 6fcb2ae1. Nessuna modifica firmware. I due lettori indipendenti partono insieme su sequenze distanti 1 GiB, salvo indicazioni diverse. Ogni trasferimento è di 264 MiB entro un file maggiore. Costo per comando 50 µs oltre al trasferimento, 10 ms di avvio e per salto. Due HDD da 100 MiB/s. Il core con coda FIFO costa 6 ms/MiB utili come ipotesi favorevole. Bus da 512 MiB/s con due passaggi equivalenti. Una sola corsia da 110 MiB/s oppure due da 76,5 ciascuna. Cambiano anche le capacità per flusso, quindi confrontare le varianti entro la riga.

| Sigla | Larghezza a regime KiB | Ritardo del primo tratto largo KiB | Comandi per apertura prima di fusioni | Coda disco per apertura KiB |
|---|---:|---:|---:|---:|
| B, GROW512 ordinario | 512 | 0 | 627 | 384 |
| D | 512 | 128 | 628 | 512 |
| W | 256 | 0 | 1.122 | 128 |
| N, MD128 senza crescita | 128 | 0 | 2.113 | 128 |

Tutti mantengono il marcatore 128 KiB prima della richiesta successiva a regime. q è il lavoro per lettore già accettato che consente di iniziare un altro passo da 64 KiB. Non rappresenta il BDI, SO_SNDBUF o una dimensione di RPC. Il motore fa pagare tutti i byte al trasporto, senza imporre che sia completa l'intera risposta RPC prima dell'invio. Il ridotto effetto di D in questa matrice non esclude un effetto di fase nel [modello RPC](../pipeline01/chain.py).

| Condizione | q KiB | B | D | W | N |
|---|---:|---:|---:|---:|---:|
| Una porta | 0 | 83,078 | 83,113 | 101,493 | 105,001 |
| Una porta | 128 | 109,676 | 109,702 | 109,727 | 109,727 |
| Due porte | 0 | 73,750 | 73,772 | 86,853 | 86,853 |
| Due porte | 128 | 113,426 | 113,485 | 152,428 | 152,440 |
| Due porte | 320 | 152,343 | 152,343 | 152,440 | 152,440 |
| Due porte, HDD 40 e 100 | 128 | 61,388 | 61,448 | 79,143 | 78,597 |
| Due porte, ritiro per pressione | 128 | 95,783 | 95,794 | 102,961 | 102,966 |
| Due porte, CPU 8 ms/MiB, disturbo 10%, bus 256 | 128 | 100,483 | 100,560 | 112,199 | 112,199 |

Bande aggregate in MiB/s fino all'ultima consegna. A 40/100 l'inversione dei dischi scambia le bande dei due lettori. W rende 39,57 e 74,38 MiB/s, il secondo finisce prima. A due porte e q 128, il p99 per MiB dopo il primo cala da 17,87 a 13,07 ms con W. Se il produttore deve attendere la preparazione CPU, la sua banda aggregata scende a 138,40. Con memoria sotto pressione dal MiB 96 per apertura si scolano i crediti già concessi e si resta a 128 KiB e q zero. Il p99 diventa 22,98 ms in tutti e quattro i casi. È una simulazione del ritiro, non del reclaim.

La colonna `span_KiB` è il limite geometrico fra avanzamento e fine delle finestre emesse più q per lettore, ipotizzando la condivisione delle pagine consegnate. A q 128 per due file distinti scende da 1.536 a 1.024 KiB passando da B a W. Non include lo storico residente, strutture TCP, skb, XDR o repliche. Per il medesimo intervallo si assume riuso integrale del disco e si conserva il credito separato dei due trasporti. Non identifica la RAM occupata. Nella sensibilità `per_read`, aggiungere 20 µs CPU per comando prima delle fusioni aumenta il costo B/W da 6 a 6,0475/6,085 ms/MiB. Con q 320 si passa da 92,13 a 92,76% di CPU per meno di 0,1 MiB/s di differenza. È un prezzo ipotetico uniforme per dose. Non sommare tempi già presenti nei controlli.

## Controprove di servizio e robustezza

- A q zero, seconda apertura a 11 ms, due porte, B/W consegnano 73,64/86,70 MiB/s senza salti. A 11,9, 12 e 12,1 ms passano a 31,82/19,90 con 1.123/2.113 salti. All'avvio del secondo lettore nessuna richiesta pendente favorisce rd0. Il modello non emula il riordino NCQ. Il risultato è un controesempio alla robustezza dell'affinità, non una frequenza stimata.
- A due porte q 128, il secondo lettore di 1 MiB avviato a 500 ms aspetta 25,29/82,46/77,86/25,17 ms (B/D/W/N). Un flusso da 32 MiB a 8 MiB/s conserva 125 ms/MiB con B e W, mentre il trasferimento massivo passa da 56,71 a 76,06 MiB/s. Sono forme di domanda diverse.
- Nella sensibilità `encrypted` si ipotizza un secondo consumatore con tetto pari al GET SMB residente, costo del solo demone e quattro passaggi sul bus. A una porta q 128 il primo rende 55,10/66,79 MiB/s con B/W. Il secondo resta vicino a 13,70. Il modello per quanti regolari omette le raffiche SMB a 16 MiB osservate sul banco, l'arbitraggio CESA e i costi esterni. Non usare il primo MiB sintetico per predire l'avvio SMB.
- La frontiera di Pareto minimizza tempi iniziali, p99 e massimi successivi disponibili per ogni utente, salti, comandi, coda e intervallo geometrico, massimizzando bande individuali e aggregata. Domina solo chi migliora almeno una coordinata senza peggiorare le altre. La CPU per byte è fissa entro scenario e i comandi espongono il costo aggiuntivo incerto. Con le precisioni pubblicate, B/D/W/N rimangono in frontiera in 59/55/60/60 casi su 60. Il conteggio non assegna probabilità. W ha più banda di B in 50 casi, meno in due, con un rapporto minimo di 0,625 e con ritardo aggiuntivo del secondo fino a 79,41 ms. Nessuna sostituzione universale è dimostrata.

Come nel [protocollo](PLAN.md) confronto i rapporti di banda in ogni coppia senza pesi di traffico. Scarti percentuali dai valori pubblicati, quinto percentile al terzo valore ordinato delle 60 geometrie e mediana tra il 30º e il 31º.

| Variante rispetto a B | Peggiore | p5 | Mediana | Migliore |
|---|---:|---:|---:|---:|
| D | −1,14 | −0,034 | +0,03 | +1,75 |
| W | −37,47 | 0 | +11,02 | +42,84 |
| N | −37,70 | 0 | +11,17 | +62,68 |

Il p5 da solo perde entrambe le configurazioni sfavorevoli a W e N. Sono i due avvii differiti a 12 ms con q zero. Le differenze minuscole fra B e D non superano da sole l'incertezza derivante dalla rappresentazione del servizio. Per riprodurre le colonne, per ciascuna chiave di `cases` usare `100 * (rows[variante][0] / rows["B"][0] - 1)` e ordinare.

## Cosa accade durante il check?

La [politica attiva](https://github.com/LoreXaI/Revival-OS/blob/48dbb568ffedd322ef8634f4c25f8de92a6c4c49/kernel/grow512-191/grow512.patch) impedisce la crescita con MD_RECOVERY_RUNNING. La matrice usa solo N. [SCHED-00](../sched00/README.md) non dispone di GET SMB valido durante il check fisico. Il check isolato U-02 rende 76,58 MiB/s logici e costa globalmente 12,852 ms/MiB. Si esamina una disponibilità residua ipotetica con check a 8/16/32 MiB/s, sottraendo tale ritmo a entrambi i dischi e il doppio al bus. Il check riserva tempo sul core a ogni periodo di 10 ms. I prezzi estremi di U-02 sono sensibilità. A 32 il costo centrale lascia 5,887 ms per periodo. Con due porte, q 128, la banda dei lettori è 97,64 MiB/s su due dischi da 100 e 15,94 su 100/40. In quest'ultimo caso il lettore lento ha p99 129,51 ms.

Questo confronto ottimistico non prenota seek concorrenti o memoria del check. La vecchia simulazione SIM-08 ripresa da SCHED-00, con 31 posti e limite nominale 32, presenta finestre di 100 ms senza progresso nel 48,46% dei casi e fino a 7,69 MiB negli altri. Non importare la media del controllo isolato come regola di regolazione e non estrapolare a riparazioni o errori.

## Riproduzione

Da `tools/kirkwood-sim`, con storia Git comprensiva di 48dbb568 e Python 3 con asserzioni attive, eseguire

```sh
python3 -B -m unittest align01.test_mixed pipeline01.test_concurrency
python3 -B -m pipeline01.concurrency | cmp - ../../wiki/docs/testing/evidence/pipeline-01/v1/concurrency.json
python3 -B -m align01.mixed > "$OUT/mixed.json"
```

SHA256 907da3c7ce400a84b90ff711bf6d573711ec6196a66b2bbb941edc2b4d63c056. Le chiavi delle righe sono porte, credito e nome dello scenario. La lista `columns` mappa gli indicatori, tempi in ms e bande in MiB/s. La matrice `maintenance` usa ritmo MD, secondo disco e costo per MiB, riportando banda aggregata, bande singole, p99, CPU lettori e µs riservati per periodo. `contrasts` conserva le controprove di fase, il costo marginale per comando e la convivenza cifrata.

**Scelta minima.** Non aumentare thread, code o anticipo globale sulla base del solo modello. Usare lato client la geometria già efficace nei confronti appaiati, distinguendo la riduzione delle RPC dalla banda. Per il NAS valutare una variante solo dopo aver identificato il punto di rilascio del credito nella fase osservata e una perdita ripetibile a parità di secondo utente, cache, manutenzione e costo per comando.
