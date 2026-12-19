# SATA Marvell · fase 3 offline

**Esito per la r4 — mantenere la coalescenza a 0/0.** Nel simulatore ogni confronto in cui scende il numero di chiamate IRQ mostra anche una crescita del p99 del tempo fra domanda e completamento. Inoltre la possibilità di servire una seconda porta dipende, in una finestra precisa, da come il controller contabilizza gli arrivi durante la conferma. Prima di qualificare un profilo attivo occorre discriminare le due ipotesi e misurare il costo reale per il core.

Ramo `experimental/sata-mv`, [base 96b2c72](https://github.com/LoreXaI/Revival-OS/commit/96b2c725df64a31d07b08f643b44dbc763b1174f), Linux 6.12.119. Tutte le prove di questa fase sono avvenute sul PC. Nessun accesso al NAS durante la qualificazione C2. Nessun cambio al driver, al Device Tree o alla serie della candidata.

[Simulatore e istruzioni](sim/README.md) · [Confronti C](sim/oracle.md) · [Orion e ponte PCIe](sim/irq.md) · [Protezioni storiche del 7042](workarounds-7042.md) · [Matrice fisica](qualification.md)

## Cosa passa dal banco Ethernet a SATA

La versione importata è fissata a `3d40776c54bf49a00fc706f52dc1fc9c4d3e793c`. Solo l’implementazione necessaria vive sul ramo SATA. Il codice non cerca checkout fratelli, non scarica dipendenze e non richiama il banco di rete.

| Origine Ethernet | Adattamento SATA |
| --- | --- |
| [Ciclo IRQ](https://github.com/LoreXaI/Revival-OS/blob/3d40776c54bf49a00fc706f52dc1fc9c4d3e793c/docs/evidence/v1.91-rc1/tools/ethernet/irq-lifecycle/README.md) | [Orion locale](sim/irq.py) con propagazione di livello, fotografia della banca, maschere, riarmo e prove con nuovi arrivi. Aggiunto il demultiplexing INTx |
| [C0](https://github.com/LoreXaI/Revival-OS/blob/3d40776c54bf49a00fc706f52dc1fc9c4d3e793c/docs/evidence/v1.91-rc1/tools/ethernet/c0/README.md) | Impronte dei sorgenti, profili spento e attivo, costo della sonda distinto dal lavoro ordinario. La sonda SATA-00 resta separata |
| [Guardia delle prove](https://github.com/LoreXaI/Revival-OS/blob/3d40776c54bf49a00fc706f52dc1fc9c4d3e793c/docs/evidence/v1.91-rc1/tools/ethernet/guard/README.md) | [Verifica offline](sim/guard.py) di continuità, salute e identità, nuovi ingressi senza progresso e controlli negativi. Il limite di 5.500 IRQ/s di rete non è trasferibile a SATA |
| [Lavoro per callback](https://github.com/LoreXaI/Revival-OS/blob/3d40776c54bf49a00fc706f52dc1fc9c4d3e793c/docs/evidence/v1.91-rc1/tools/ethernet/compare-poll-work.md) | [Conteggi appaiati](sim/comparisons.tsv) con separazione fra lavoro modellato, accessi intercettati negli estratti C e pesi temporali ipotetici |

Il 7042 serve quattro porte attraverso INTA, figlio hardware 0 del ponte, ingresso Orion 9. Il 35 osservato su Linux è un numero assegnato in quell’avvio. Il Kirkwood integrato ha due porte e arriva direttamente a Orion 21. La sua simulazione presume un probe riuscito. Sulla r4 il conflitto con GE1 resta oggetto di [SATA-01](phase2.md). I budget NAPI, il refill RX e le cause estese del MAC restano fuori da EDMA.

## Il caso che cambia la priorità delle prove

Esempio PCIe con profilo B, due porte diverse e nessuna persistenza residua della linea.

1. Un completamento sulla porta 0 avvia il timer. Allo scadere dei 50 µs il modello alza COAL. L’handler legge MAIN dopo altri 3 µs sintetici.
2. Una risposta della porta 3 diventa visibile fra lettura MAIN e conferma HC. Il driver conferma COAL e la porta 0. La porta 3 manca nello snapshot usato per il servizio.
3. **Se il nuovo conteggio sopravvive**, il timer successivo genera un altro ingresso e viene servita la porta 3. **Se la conferma azzera anche quel conteggio**, restano MAIN `0x80`, HC `0x08` e un tag attivo. Il DONE individuale è mascherato in hardware. In assenza di altri eventi il modello non ha un nuovo risveglio.

Le [960 sequenze registrate](sim/sensitivity.tsv) incrociano i due percorsi, cinque profili, tre istanti di arrivo, stessa porta o un’altra, quattro ritardi residui, mascheramento temporaneo e due ipotesi sul contatore. Con conservazione dei nuovi eventi avanzano **480 su 480**. Con azzeramento indiscriminato si fermano **32 su 480**. Nelle prove con persistenza di 4 o 9 µs un ingresso residuo raccoglie la risposta e può nascondere la differenza. Nessuno stallo nel controllo A. Le frequenze descrivono una griglia di casi costruiti, senza valore di probabilità.

Il confronto C conferma le porte servite per gli snapshot forniti. Il comportamento elettrico dell’ACK rispetto al contatore richiede documentazione del chip o prove mirate a due porte con periodi di quiete. Una terza richiesta potrebbe sbloccare accidentalmente la coda. SATA-00 da sola non osserva l’istante di arrivo al silicio. Nessuna evidenza di perdita dati sul dispositivo reale.

## Contabilità e avanzamento

| Verifica | Risultato offline |
| --- | --- |
| Orion e INTx | 65.536 combinazioni di selezione confrontate con C e 500 confronti temporali nel modello |
| Driver e libata | 104 sequenze, 22.212 passi concordi, 528 chiamate IRQ. Controllo C separato di 131.072 stati CRPB |
| [Campagna](sim/results.tsv) | 240 esecuzioni, 1.334.400 I/O sintetici completati. Nessun errore ammesso nelle righe di confronto |
| [Errori e recupero](sim/progress.json) | 30 casi di porta, 5 di bus, tutti con un nuovo comando completato dopo il recupero. Le richieste incerte terminano con errore esplicito |
| Prove prolungate | 131.072 I/O per percorso, 1.024 giri per anello sul 7042, 2.048 sul SoC. Per prova 4.096 stop e riavvii, 2.048 flush logici |
| Controlli negativi | Intercettati riuso prematuro, risposta doppia, flush anticipato, due perdite simulate, assenza di risveglio e linea persistente. Nel C rilevati ACK incompleto e lettura omessa |

**Esempi PCIe con due porte, profondità massima 31 e 7.072 richieste da 128 KiB.** I tempi includono un servizio ipotetico di 40 µs. L’arrivo al driver cambia con la pressione sulle code. Il totale MMIO include l’emissione.

| Arrivi | Profilo | Azioni IRQ | MMIO per I/O | Risposte massime per IRQ | p99 dalla domanda, µs |
| --- | --- | ---: | ---: | ---: | ---: |
| Equidistanti | A · 0/0 | 7.072 | 8,00 | 1 | 43 |
| Equidistanti | E · 4/250 | 7.072 | 8,00 | 1 | 293 |
| Coppie a 10 µs | B · 2/50 | 3.536 | 6,50 | 2 | 53 |
| Quartetti a 10 µs | D · 4/100 | 1.768 | 4,25 | 4 | 73 |
| Indipendenti, seme 7042 | A · 0/0 | 7.065 | 7,997 | 2 | 43 |
| Indipendenti, seme 7042 | E · 4/250 | 6.680 | 7,831 | 3 | 293 |

Su 192 confronti con A, 104 riducono le azioni IRQ e 156 aumentano il p99. Tutti i 104 risparmi coincidono con un aumento del p99. Nel sottoinsieme PCIe sono rispettivamente 48 e 72 su 96. L’assenza di retroazione del tempo CPU impedisce di predire effetti netti sul throughput SMB. Le durate IRQ-off pesate servono solo per analisi di sensibilità. I conteggi per accesso, i percentili e la formulazione dei pesi sono nel [dizionario](sim/README.md#dizionario-delle-misure).

## Ottimizzazioni e piattaforma comune

L’inventario RC25 riporta revisione 02, coerente con B0. Verificare nuovamente il byte alla prossima finestra fisica perché il censimento r4 non lo include. La [revisione storica](workarounds-7042.md) colloca le riletture più interessanti nello stop EDMA e nel recupero errori. Il percorso caldo sfrutta già una fotografia di MAIN e un solo ACK HC. Un lotto con tag inattivo può essere rifiutato da libata anche se il driver restituisce lo spazio nel ring. La diagnostica di questa condizione avrebbe priorità su una semplificazione della maschera. Nessuna eliminazione di barriere, conferme, controlli dei tag o workaround.

Il nucleo Orion è ora riusabile senza importare il MAC. Per studiare la contesa serve un solo orologio di CPU e una sola fotografia delle cause per eccezione. Il banco verifica già l’ordine 21, 15, 11, 9 quando sono attivi SATA SoC, GE1, GE0 e PCIe. Le istanze correnti sono isolate. Sommare le loro eccezioni simulerebbe ingressi in più. Per proseguire si possono introdurre tempi calibrati delle sezioni critiche sullo stesso orologio prima di aggiungere CESA. Nessun modello sul NAS.

[Indice SATA](README.md) · [Fase 2](phase2.md) · [Qualificazione futura S0–S4](qualification.md)
