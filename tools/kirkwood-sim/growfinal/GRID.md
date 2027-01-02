# GROW-THRESHOLD-01 · Quanto costa anticipare la prima finestra?

**M2 conserva 84 dei 90 invii nominali risparmiabili con M1 rispetto a M16 sulla sequenza completa e protegge le anteprime fino a 2 MiB.** La sua convenienza dipende dalla frequenza di riaperture, fermate e reset. Con soli trasferimenti lunghi e regolari il minor numero di invii spetta a M1. I conteggi della griglia sono emissioni logiche prima di ext4 e MD. Le misure del guest distinguono BIO, fusioni e operazioni sui membri.

## Ricetta

Da tools/kirkwood-sim nel ramo sperimentale, con NumPy. Il codice non usa immagini, contatori del NAS o sessioni di rete.

~~~sh
nice -n 19 python3 -B -m growfinal.threshold_grid > "$OUT/grid.json"
nice -n 19 python3 -B -m unittest growfinal.test_threshold_grid
~~~

Si riprende [il calendario di GROW-FINAL-02](GOALS.md) su 67.584 possibili punti di arresto da 4 KiB a 264 MiB, a passo di pagina, nelle quattro fasi. Soglia da 1 a 16 MiB a passi di 128 KiB, 121 valori, residuo di 256 KiB. G512 storico con residuo di 128 KiB e 16 MiB di credito è il solo controllo aggiuntivo. M16 corrisponde a E256 originale. Il replay controlla ciascun punto pubblicato delle due geometrie di riferimento. Un test indipendente conta aritmeticamente gli invii su sei soglie, due residui e quattro fasi.

Il primo marcatore idoneo è a pagina 32, 64, 96 o 128. Il primo marcatore che concede la crescita segue a distanza della soglia. Un arresto esattamente sul confine non lo attraversa. Dopo il primo invio largo, il successivo arriva 384 KiB più avanti con E256, i seguenti a passo di 512 KiB. Perciò in assenza di perdite, ogni MiB intero di anticipo della soglia sostituisce otto invii da 128 KiB con due da 512. La posizione del marcatore a regime torna in fase. Una soglia intermedia può invece cambiare anche l'anticipo finale. Tutto ciò assume lettura sequenziale legittima a freddo, invii integrali, marcatori presenti, file con margine da EOF, nessun veto o riuso. Le fasi riguardano il primo marcatore, non l'offset assoluto del file.

## Frontiera fra coda e aggregazione

I pesi sono espliciti e sintetici. Le quattro fasi pesano ugualmente. Una riga per soglia nel JSON, secondo labels e columns. Valori medi per singola apertura nella forma invii / KiB oltre l'arresto. La domanda è la stessa per tutte le varianti in una colonna.

| Profilo | Uniforme 4 KiB–264 MiB | Uniforme fino a 16 MiB | Uniforme fino a 2 MiB | Peso inverso ai byte | Stop a 264 MiB |
|---|---:|---:|---:|---:|---:|
| G512 | 360,35 / 370,18 | 65,50 / 189,50 | 9,47 / 186 | 78,09 / 211,63 | 627,25 / 320 |
| M16 | 360,59 / 490,18 | 65,50 / 189,50 | 9,47 / 186 | 78,15 / 241,97 | 627,50 / 448 |
| M8 | 314,83 / 499,88 | 54,53 / 343 | 9,47 / 186 | 65,51 / 260,39 | 579,50 / 448 |
| M4 | 291,41 / 504,73 | 40,06 / 423 | 9,47 / 186 | 57,83 / 278,31 | 555,50 / 448 |
| M2 | 279,56 / 507,15 | 30,58 / 463 | 9,47 / 186 | 53,34 / 295,33 | 543,50 / 448 |
| M1 | 273,60 / 508,36 | 25,27 / 483 | 8,81 / 294 | 50,79 / 310,83 | 537,50 / 448 |

La frontiera minimizza congiuntamente le due medie. Un punto è escluso solo se un altro lo eguaglia o lo migliora su entrambe e lo migliora su almeno una. Restano tutte le 121 soglie su distribuzione uniforme completa e inversa, e la sola M1 a 20 e 264 MiB tra i profili E256. Aggiungendo G512, nei due ultimi casi restano G512 e M1. La frontiera non premia la sovrapposizione del rinnovo anticipato perché non usa un tempo di servizio. L'esclusione di una variante da questa proiezione non decide la sua utilità applicativa.

* A 16 MiB, p32, M16 emette 129 richieste con 128 KiB di coda. M8, M4, M2 e M1 ne emettono 82, 58, 46 e 40, ciascuna con 256 KiB. Nelle altre tre fasi le quattro soglie brevi lasciano 384, 512 e 640 KiB. Con M1 a p32, fermarsi a 1.152 KiB conserva la coda da 128. A 1.156 KiB si passa da 252 a 636 con lo stesso numero di invii. A 1.664 KiB si passa da 128 a 640 risparmiando due invii.
* Su tutto l'intervallo uniforme il p95 della coda di ciascuna delle cinque varianti E è 740 KiB e il massimo 764. Nelle sole anteprime fino a 2 MiB il massimo è 252 per M2 e superiori, 764 per M1. M1 emette più byte di M2 nel 34,375% di queste combinazioni. Il costo marginale medio è 108 KiB per 0,65625 invii evitati. Per le interruzioni oltre 16 MiB, M1 risparmia sei invii rispetto a M2 a parità di coda.
* Su arresti con peso proporzionale a 1/lunghezza il rapporto fra KiB aggiuntivi medi e invii evitati medi per ogni dimezzamento consecutivo M16→M8→M4→M2→M1 cresce da 1,46 a 2,33, 3,79 e 6,08. Con arresti uniformi sull'intero intervallo resta fra 0,20 e 0,22 per ogni dimezzamento. Non esiste un unico punto di svolta indipendente dall'uso.

## Quanto varrebbe evitare un invio?

Per sensibilità si sommano alla coda media gli invii medi moltiplicati per un prezzo ipotetico in KiB equivalenti. A 100 MiB/s, 10, 50 e 350 µs equivalgono a 1,024, 5,12 e 35,84 KiB. I 50 µs riprendono il costo esemplificativo di [PIPELINE-01](../pipeline01/concurrency.py). Sono approssimazioni additive prive di contesa, sovrapposizione e accorpamenti. Il risultato non è una previsione di tempo o banda sul silicio.

Con peso inverso, al prezzo centrale il minimo è M1,875. M2 dista 0,041 KiB equivalenti per apertura, M1 dista 2,482. Considerando le quattro fasi separatamente il minimo cambia da M2 a M1,875, M1,75 e M1,625. Ai prezzi estremi prevalgono M16 e M1. A 5,12 KiB/invio il migliore dei cinque è M16 negli arresti uniformi fino a 16 MiB, M2 nell'inverso, M1 nell'uniforme intero e nei tre arresti fissi. Le preferenze riflettono anche il peso assunto per le aperture brevissime. M2 protegge tutte le anteprime fino a 2 MiB e sacrifica solo sei dei 90 invii risparmiabili sul file lungo. Per preferire una delle soglie intermedie servirebbe un vantaggio confermato sulla distribuzione reale di arresti e sulla continuità in concorrenza.

## Lettura degli allegati

* cases contiene all, short, preview, long, inverse e gli arresti in MiB 16, 20 e 264. Long esclude i primi 16 MiB. Per i pesi uniformi ogni punto di arresto ha la stessa probabilità, per inverse si normalizzano i pesi su tutti i 67.584 valori. Il percentile è la prima coda che raggiunge la probabilità indicata.
* mean_issued_KiB divide il volume totale emesso per il totale invii, wide_useful_pct divide i byte utili coperti da emissioni larghe per la domanda totale. I valori sono ponderati con la distribuzione della riga. L'aumento di coda si calcola per lo stesso arresto e la stessa fase confrontati con M16.
* pareto_E e pareto_all distinguono la sola famiglia E e il confronto comprensivo di G512. half e step_down misurano il passaggio dalla soglia indicata alla metà e allo scalino immediatamente inferiore. Il prezzo marginale è nullo in JSON quando nessun invio è risparmiato. prices indica i minimi fra le 121 soglie e fra le cinque principali. excess_KiB è relativo al minimo E e può essere negativo per G512. I valori numerici sono arrotondati dopo i confronti.
