# Costo del produttore e fase TX a READ 120 KiB

**Il costo del produttore da solo non determina quale build convenga.** A fase TX rispetto a RX bloccata, la graduatoria CPU resta la stessa in tutti i 108 confronti tra i due costi. Ancorando invece il traffico RX regolare a uno dei due profili, il cambio di costo può invertire la graduatoria. Invertendo il riferimento RX si inverte anche la direzione del risultato. Questa dipendenza rende insufficiente il solo tempo aggregato del worker per scegliere una build.

## Riproduzione

Dalla radice `tools/kirkwood-sim`, con Python 3 e libreria standard, in una directory privata nuova.

```bash
python3 -B -m unittest -v k6.producer.test_producer
python3 -B -m k6.producer k6/examples/provider/production.json "$OUT/producer"
```

Due esecuzioni con `PYTHONHASHSEED` pari a 1 e 2 coincidono byte per byte. L'output `triples.tsv` ha SHA-256 `19816cb2371f0e8570054988b91ddcc71997b7988f2900e6743932c9f562dcd2`. Il manifest identifica codice, dati e scale per ogni coppia. Ogni riga appaia r4, C1 e C2 sulla stessa sequenza. Per contare i cambi tra costi selezionare un solo braccio dalla colonna `cost`. I test controllano sia l'indipendenza da s13 sia l'inversione intorno a MAIN.

## Origine dei parametri

La prova usa s12 a lavoro uguale, commit `389ded37b221669903200be7f369efce8482325c`, da [production.json](../examples/provider/production.json). Ogni braccio trasferisce 48 MiB. Per rappresentare una READ piena si moltiplica il tempo aggregato per 122.880 / 50.331.648, arrotondando al ns. Le scale includono le quote dei residui e dei costi della sessione. Le chiamate s13 restano fuori dal modello. Nessuna somma fra tempo CPU del thread, tempo del worker e durata dei GET. Nessun addestramento o scelta sul banco.

| Coppia | CPU software ms | CPU hardware ms | Periodo attivo software ms | Periodo attivo hardware ms |
|---|---:|---:|---:|---:|
| p128-1 | 17,212 | 7,544 | 49,754 | 26,522 |
| p128-2 | 17,310 | 7,520 | 52,131 | 21,754 |
| p128-3 | 17,090 | 7,666 | 44,529 | 24,985 |

Il periodo usa la somma delle durate attive dei tre GET. Applicando il calcolo ai 60 s della finestra, comprese le attese programmate, risulterebbero 146,484 ms per ogni braccio. Il costo normalizzato usa la CPU worker osservata sulla finestra. La combinazione ipotizza una distribuzione uniforme del servizio sui dati. I due orologi non rivelano la sequenza dei pacchetti, la durata delle IRQ, l'occupazione CESA o la contesa del core. Le differenze di copertura e la risoluzione dei contatori si propagano ai due parametri.

## Ipotesi del confronto

Il servizio unico interrompibile sostituisce la domanda software aggregata di K5. Si tratta di una quota CPU sintetica che prende la scala del worker e che si assume separabile da NAPI e IRQ. Le componenti effettivamente incluse nel worker restano incerte. Il bilancio di simulazione impone servizio + IRQ + NAPI + inattività = orizzonte. Non è una stima della CPU totale osservata sul NAS. I costi IRQ e MAC sono quelli alti esplorativi di [SIM-06](../sim06/SIM06.md). Nessun altro lavoro SATA, cifratura, attesa di hardware o servizio concorrente viene aggiunto in questo contrasto.

Ogni traccia offre dodici READ da 120 KiB. Per indice i da zero e gruppo g pari a uno o tre si presenta la richiesta al tempo `floor(i/g) × g × periodo`. Il TX è prefissato a tale tempo più `(1 + i mod g) × costo` più una coda ipotetica di 2 ms. Questa costruzione usa il completamento ideale seriale. Il vero completamento simulato può slittare per le prelazioni. Il margine fino al TX deve conservare almeno 983.680 ns per 122.960 B a 1 Gbit/s ideale, senza overhead di framing. La prova scarta dalla graduatoria ogni scenario impossibile. Il margine residuo minimo è 570.200 ns. I tempi TX restano esogeni per garantire domanda identica fra build.

Ogni TX offre 63 descrittori, ogni RX indipendente 40 frame, come nel caso limite SIM-06. Questi lotti astratti non sono una conversione dei byte SMB in pacchetti reali. Con fase bloccata ogni RX precede il proprio TX della fase prevista. Negli altri casi RX arriva a `i × periodo + riferimento + 2 ms − fase`. Il riferimento è il costo software, quello hardware oppure la loro media intera. Le fasi di 320, 400 e 402 µs riguardano il riferimento. L'effettivo scarto RX/TX può cambiare anche di millisecondi. Il riarmo rimane al 50%, RX/TX a 250/0 µs, MAIN allo 0%, 50% o 100% del costo di raccolta.

## Sensibilità

Tre coppie × due costi × due periodi × due gruppi × quattro riferimenti RX × tre fasi × tre punti MAIN danno 864 triple complete, 2.592 replay e 252 sequenze di ingresso distinte. I confronti sono deterministici e correlati. Non hanno interpretazione probabilistica. Entrambi i costi vengono provati prima a periodo software fisso, poi a periodo hardware fisso. Il criterio è il minor tempo IRQ + NAPI per l'intero lotto a domanda soddisfatta. Il p95 RX o TX può peggiorare anche quando si risparmia CPU.

| Riferimento RX | Cambi al periodo software | Cambi al periodo hardware | Passaggio da costo software a costo hardware |
|---|---:|---:|---|
| Fase bloccata | 0/54 | 0/54 | Nessuno |
| Costo software | 3/54 | 3/54 | C1 → C2 |
| Media | 0/54 | 0/54 | Nessuno |
| Costo hardware | 3/54 | 3/54 | C2 → C1 |

I cambi compaiono solo con arrivi regolari, MAIN iniziale e 402 µs. A fase bloccata in quel punto C1 usa 12 IRQ e C2 ne usa 24, con C2 più costosa di 100,56 µs. Spostando il TX lontano dalla raccolta le due build usano 24 IRQ ciascuna e C2 risparmia 82,80 µs. Con tre richieste simultanee e RX regolare ancorato allo stesso costo, soltanto il primo TX di ogni gruppo resta allineato. Il vantaggio C2 si riduce a 21,68 µs. Nessuna preferenza fisica si ricava da queste inversioni. Manca una cronologia indipendente che allinei produzione, completamenti TX, MAIN e IRQ.
