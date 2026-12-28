# Quale aumento minimo supera il prossimo confine?

Previsione congelata dopo STEP e il diagnostico sui primi 29 socket. Le soglie 48.640/46.704/47.184 e l'esito Q+2 erano già stati misurati quando è arrivato l'ultimo suggerimento, quindi restano sviluppo. Prova indipendente sulle combinazioni seguenti. Riutilizzare TCP del guest ordinario senza sonda interna. Un giro iniziale di riscaldamento visibile. Nessuna modifica dell'instradamento o dei client fisici.

| Clamp del solo listener virtuale | W atteso | MSS sender atteso |
| --- | --- | --- |
| 40.000 | 39.096 | 1.448 |
| 56.000 | 55.024 | 1.280 |
| 64.000 | 63.712 | 1.408 |
| 40.000 | 39.096 | 1.280 |
| 64.000 | 63.712 | 1.448 |

Il listener arrotonda a 1.448. Variare il solo MSS a W uguale e W a MSS uguale. Prima di nuovi ACK e con cwnd 10 e due tagli da 5, per j ≥ 1 calcolare G = M floor(W / (2 M)), Xj = 10 M + j G, Qj = Xj + (2+j) × 768. Se la scrittura è già terminata a Xj non serve altro budget. Altrimenti la prima soglia pari che supera il controllo è Qj + 2. Esaminare j=1,2,3 con S pari a Qj e Qj+2 e scritture di 128 KiB. Sul primo confine variare anche a X1−1, X1+1 e 65.536 B. Provare gli stessi X1 e X2 anche nella stessa scrittura più lunga. Quattro invii logici per sessione e stesso contenuto verificato. Prevedere il primo ritorno e conservare separatamente primo EAGAIN e l'intera dose. Intervento inteso come incremento di budget ammissibile, senza assumere che la memoria aggiuntiva impegnata sia due byte.

Controllo di limite. Per ogni combinazione e scrittura da 1.048.712 B calcolare l'ultimo j che precede la fine, confrontare Qj e Qj+2. La previsione senza progresso ACK può fallire su scritture lunghe. Non escludere errori sotto carico del guest. Per i casi corti richiedere almeno 90% di previsioni esatte del primo ritorno per promuovere la formula a strumento di laboratorio. Per chiamate successive il modello statico non conosce ACK, proprietà, TSQ, pressione globale, aggregazioni e crescita di cwnd. Riportare gli scarti e le differenze di memoria. Nessuna titolazione automatica in produzione. La verifica sceglie la finestra come perturbazione a cwnd iniziale costante.
