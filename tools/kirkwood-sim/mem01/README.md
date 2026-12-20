# MEM-01 · Riciclo RX su Kirkwood

**Decisione dopo M1.** Mantenere C2 64/64/64 come riferimento e provare per prima l'allocazione NAPI a geometria invariata, se B apre un banco dedicato. Nessun Page Pool a pagina intera ha superato i limiti in tutte le tracce confrontabili della campagna. Il risultato è condizionato ai vincoli pubblicati prima della prova. Nessuna promozione di driver e nessun caricamento fisico.

[Protocollo M1](PROTOCOL.md) · [Origine e schema](ORIGINS.md) · [R1 e costi](R1.md) · [Audit del driver](driver/README.md) · [Modello](model/README.md) · [Storage](storage/README.md) · [Estensione ibrida](HYBRID.md) · [Piano per B](LAB.md) · [Riproduzione](REPLAY.md)

## Esito della matrice ibrida

Su 71 tracce confrontabili, scegliendo col senno di poi a costi centrali, R1 vince in 40, R2 in 19, R4 in 10 e R3 con copia in due. R4 con copia non vince. Le due vittorie della copia riguardano ACK lenti o raggruppati con tagli di 64 e 96 B. Dopo il DMA decide la lunghezza reale. **Nessuna capacità globale consigliata.** Solo se le restituzioni fossero quasi tutte immediate, la prima controprova da valutare sarebbe R2/64 senza copia. Se il problema fosse la memoria dei ricevitori, la geometria a due metà meriterebbe una misura separata del costo della cache. [Matrice, casi contrari e denominatori](HYBRID.md).

Il risultato tecnico più semplice da verificare prima del Page Pool è R1B. Sul ramo ordinario del refill il controllo di contesto è esterno al ciclo. Nel [conteggio ARM](R1.md) un turno da 16 attraversa 99 parole di istruzione in meno rispetto a R1, uno da 1 ne attraversa sei in più. Il cambio di segno richiede la distribuzione dei refill reali. Nessun vantaggio temporale è deducibile dalla sola lunghezza dei percorsi.

## Quanta parte del lavoro si elimina

Nelle 345 sequenze M1 confrontabili su 360, R1 mantiene un map e un unmap per frame così come il frammento, la testa SKB e la pubblicazione. Evita la coppia esplicita di protezioni BH dell'allocatore dati in softirq e sostituisce la richiesta individuale della testa allo slab con la cache NAPI. Il risparmio fisico resta ignoto. Nelle quotazioni ipotetiche il delta favorevole è 5, 120 o 165 ns per frame. Il valore centrale implica il 5,49% medio a una traccia un voto e il 5,99% se si pesano i frame, da 2.004,07 a 1.884,07 ns per frame, circa 2,106 → 1,980 ms per MiB L2. A parità di prezzo il delta è zero. La famiglia meno favorevole nella scala centrale è DLNA con il 2,17% medio. Ingresso SMB e NFS danno rispettivamente il 7,96% e il 7,72% nelle 27 sequenze confrontabili ciascuno.

Nel modello M1 R2/128 evita circa 0,530 nuove map per frame rispetto a R1 nelle 268 coppie a servizio completo. Aggiunge 0,331 allocazioni di blocchi per frame, perché R0/R1 allocano anche blocchi di ordine superiore condivisi fra più SKB. Il risparmio dipende inoltre da quanto si ammortizza l'allocazione a lotti. Il prezzo di una richiesta di mapping necessario al pareggio con R1, a parità di tutti gli altri prezzi centrali, è circa 331 ns contro i 100 ns assegnati. A 32 slot sale a 971 ns. Se aumentano le allocazioni, rincararle non può ripagare la scelta. [Pendenze e pareggi](results/marginal.tsv) include anche i casi in cui aumentare la coda riduce il picco o non aggiunge KiB. In quei casi il rapporto per KiB aggiuntivo non è definito.

## Capacità e RAM

Valori estremi M1 per coda. La capacità indica gli elementi di ptr_ring. Pagine dati uniche e KiB comprensivi dei metadati stimati sono massimi separati su 360 episodi, esclusi i descrittori comuni. La differenza a riposo confronta R2 con R0 sulla stessa sequenza con controllo valido. Riposo indica stack drenato e ring ancora attivo. I limiti sono +384 KiB a riposo e +512 KiB di picco. I massimi includono le prove escluse e **non sono limiti fisici superiori**.

| Variante | Slot | Pagine picco | Pagine riposo | KiB riposo | Δ KiB riposo max | Ammesse / 345 |
|---|---:|---:|---:|---:|---:|---:|
| R0 / R1 | — | 384 | 72 | 312,5 | 0 | 345 |
| R2 | 8 | 832 | 199 | 799,1 | 518,6 | 55 |
| R2 | 16 | 832 | 207 | 831,1 | 550,6 | 58 |
| R2 | 32 | 832 | 223 | 895,2 | 614,7 | 47 |
| R2 | 64 | 832 | 254 | 1.019,6 | 739,1 | 32 |
| R2 | 96 | 832 | 280 | 1.124,2 | 825,3 | 30 |
| R2 | 128 | 832 | 313 | 1.256,2 | 975,7 | 30 |
| R2 | 160 | 832 | 339 | 1.362,6 | 1.081,8 | 30 |
| R2 | 256 | 832 | 435 | 1.746,6 | 1.465,8 | 30 |
| R2 | 512 | 832 | 691 | 2.771,6 | 2.459,1 | 30 |

In particolare R3/8 copre tutte le 30 tracce get-cesa nella scala centrale con +0,67% contro il +3,89% di R1. Il suo limite di capacità non si trasferisce ad altre famiglie. Per i casi completi prima delle guardie, [l'analisi di sensibilità](results/diagnosis.tsv) mostra R2/128 a −8,83% rispetto a R1, che diventa +3,23% azzerando artificialmente il prezzo variabile delle allocazioni in lotto. È una ragione concreta per misurare il prezzo del lotto. Restano 286 superamenti della soglia a riposo e 203 della durata massima fra 345 controlli ammissibili. Le cause si sovrappongono.

Le tabelle [capacità e latenza](results/capacity.tsv), [frontiere](results/frontier.tsv) e [famiglie](results/families.tsv) riportano denominatori e composizione. La colonna globale di costo per ciascun braccio in capacity.tsv riguarda solo i suoi casi ammessi. Confrontare R2/32 e R2/128 direttamente su tali medie mescolerebbe insiemi diversi. Il picco assoluto più alto in M1 è 3.551.424 B in R2/512, il differenziale massimo appaiato 1.818.304 B. Nello stress prolungato o senza tetto di pagine questi estremi non sono garantiti. La memoria di ogni pool include il lotto in cache, le pagine nei descrittori e quelle trattenute dallo stack. Nessuna scelta di pool_size costituisce un limite alla RAM totale.

![Variazione del costo](results/saturation.svg)
![Variazione del picco RAM](results/memory.svg)

Nella prova a rilasci immediati e gruppi di 15 poi 31, passare da 31 a 32 slot attiva invalidazioni differite a gruppi di 16. Il secondo gruppo perde 14 possibilità di riciclo. A 79 slot c'è sempre spazio per 64 restituzioni immediate anche con 15 slot ritirati in questo caso particolare. [Controesempio e limiti](model/README.md). Con la stessa distribuzione marginale delle durate, 34 riferimenti lenti concentrati o sparsi su 578 ricezioni fanno passare R0 di ordine 3 da 80 a 336 pagine a fine osservazione. R2/128 resta a 192. È quindi importante misurare anche la correlazione fra rilasci di vicini, oltre alla vita media.

## Se la restituzione rallenta

[Prova a 512 frame](results/lives.tsv), 16 turni da 32 frame di 1.514 B a distanza di 1 ms. Per R2/128 a vita zero tutte le pagine sono riutilizzate, zero nuovi mapping nel tratto attivo contro 512 su R0. Restano 512 sincronizzazioni CPU e 512 verso il dispositivo. I primi 128 mapping sono fuori dal tratto. A 5 ms il riuso scende al 62,5%, servono 192 nuovi mapping e 704 sync per il dispositivo. A 20 ms il riuso nella finestra si azzera e le sync per dispositivo salgono a 1.024. A 0 ms il delta contro R0 varia da −4,07% a +37,32% secondo i prezzi. Nella scala centrale R2 supera R1 fino a 2 ms, perde già a 5 ms e regredisce anche rispetto a R0 a 10 ms. La guardia di RAM a riposo fallisce già al primo punto positivo di 0,1 ms per R2/128. Non estrapolare una soglia fisica da questi passi.

![Riuso nel tempo](results/life.svg)
![Sensibilità al prezzo](results/uncertainty.svg)

Il [controllo a byte uguali](results/feedback.tsv) offre 117.760 B in 40 ms con 1.840 frame da 64 B oppure 80 da 1.472 B. Nel caso di frame piccoli e vita di 5 ms il limite ipotetico di 256 KiB e la retroazione semplificata ammettono 66.560 B con R1, 31.232 con R2/64 e 110.080 con R3/64. A offerta aperta tutti ne servono 117.760. È un esperimento di addebito e restituzione con limite di credito, non un modello TCP completo. Un ACK puro può essere elaborato senza fermarsi nella coda dati del socket. Non trasformare quei byte in una previsione di throughput SMB. Per due porte [la somma dei picchi](results/two-queues.tsv) è un limite conservativo separato. Nessun cambiamento a GE1.

## Decisione statistica

Il [modello precedente riprodotto](results/ml03.json) dava 83,16% e 21,74% di riuso storico a 0 e 5 ms con 32 token e sensibilità 5,78% in validazione e 2,11% in test dimezzando artificialmente il costo del refill. Non si opera alcuna conversione da token a slot.

Il [blocco di sviluppo e validazione](results/gate.json) sceglie R1 per ciascuna scala e nel minimax. Sulla [riserva](results/score.json) di due intere famiglie si qualificano 51 controlli su 60. Gli altri 9, più 6 dello sviluppo, restano presenti ma esclusi. La configurazione è fissa alla riapertura, senza ricreare pool durante il traffico.

| Prezzi | R1 sulla riserva vs R0 | Oracolo vs R0 | Ulteriore vs R1 |
|---|---:|---:|---:|
| Bassi | 0,368% | 0,611% | 0,244% |
| Centrali | 5,790% | 7,267% | 1,575% |
| Alti | 5,328% | 8,072% | 2,901% |

L'oracolo conosce l'intera traccia e non paga la transizione. In sviluppo e validazione con prezzi bassi il vantaggio aggiuntivo è solo 0,038% e 0,071%. Non supera il criterio preregistrato dell'1% su tutte le scale. Nessun addestramento e zero esecuzioni risparmiate dal ML. [Controllo di interpolazione](results/approximation.tsv) a cinque punti contro nove su griglie complete della riserva. Quattro punti su nove sarebbero stati omessi, ma tutti sono stati calcolati per misurare l'errore e il rischio di proporre un caso escluso. I risultati si riferiscono al costo prima dei filtri.

Nella riserva l'interpolazione per R2 a costo centrale ha errore assoluto medio di 1,57 punti sulle taglie saltate. Sulle 26 griglie complete sceglie un minimo di costo con scarto medio zero, ma 23 scelte violano un vincolo. Usare sempre 64 slot costa 2,47 punti sul minimo grezzo. L'errore di una scelta va giudicato insieme all'ammissibilità.

## Contesa e misure

I 512 casi storage e le ulteriori 1.584 prove del [filone indipendente](storage/README.md) mostrano il rischio di occupare pagine necessarie alle richieste RAID. Con 144 pagine marginali ipotetiche, 32 pagine private del worker e 64 necessarie a una coppia da 128 KiB per membro, restano 48 pagine. Il solo incremento di circa 59 pagine all'apertura di R2 è già troppo in questa condizione. Ridurre la taglia della coppia migliora l'ammissione ma può spostare i ritardi. Le opportunità di prestito in chiaro richiedono dati immutabili e un basso costo di gestione dei riferimenti.

Le [osservazioni fisiche](results/physical.json) di B sono storiche. Nel pilot B1 a 48 MiB si contano 3.207 e 11.939 minor fault del worker contro zero nelle due sessioni inattive. Sono fault dello spazio utente. Il ritmo dei GET e l'uso del provider non determinano né la sequenza RX né l'ultimo rilascio degli SKB. Il primo discriminante sul silicio è il costo CPU netto per frame utile a pari domanda, inclusi rilasci fuori dal poll, confrontando R0, H e R1. Se il margine è inferiore al disturbo o la coda di latenza peggiora, restare su C2.
