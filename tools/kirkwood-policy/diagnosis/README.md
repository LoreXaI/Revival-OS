# ML-01 · perché il modello si astiene

**Il limite principale è il margine CPU.** Sulla validazione la scelta
perfetta a posteriori guadagnerebbe in media lo 0,00132519% rispetto a C2.
I 6 casi favorevoli su 144 sommano appena 960 ns di CPU simulata e nessuno
supera lo 0,034%. La regola di pareggio all'1% classifica quindi tutti i
casi come astensione. I limiti di latenza non eliminano alcun vincitore CPU
in queste due partizioni.

Questa diagnosi posteriore è separata dal protocollo ufficiale. Legge
esclusivamente le righe di training e validazione del pilota e il modello
congelato. Non riapre la riserva, non ricalibra le probabilità, non cambia
le soglie ufficiali e non addestra modelli aggiuntivi. Tutti i tempi sono
simulati. I pesi descrivono la griglia, senza stima delle frequenze sul NAS.

## Dal limite teorico alla scelta realizzabile

| Risparmio medio rispetto a C2 | Training, 864 casi | Validazione, 144 casi |
|---|---:|---:|
| Migliore CPU a lavoro completo equivalente | 0,06563498% | 0,00132519% |
| Migliore CPU rispettando anche la latenza | 0,06563498% | 0,00132519% |
| Una scelta comune per vettore di 8 segnali identici, a posteriori | 0,02486583% | 0,00132519% |
| Una scelta comune per vettore di 5 segnali identici, a posteriori | 0,02486583% | 0% |
| Albero congelato, 8 segnali | 0,02486583% | 0% |

Il [margine per scenario](results/margins.tsv) è il massimo di
100 × (1 − CPU variante / CPU C2), con C2 fra le opzioni. Si verifica prima
che tutte le esecuzioni abbiano lo stesso lavoro, servizio completo, integrità
e refill concluso. Il criterio grezzo rimuove il solo filtro di latenza.
Si media il rapporto per scenario come nell'esperimento. Il rapporto fra
somme, che pesa maggiormente i casi CPU più costosi, dà invece 0,11417158%
sul training e 0,00084950% sulla validazione.

Per il [limite con osservabili identici](results/bounds.tsv) si raggruppa
ogni partizione per vettore esatto di segnali disponibili prima della scelta.
Si seleziona retrospettivamente **una sola build** per gruppo massimizzando il
risparmio medio e richiedendo ammissibilità su tutte le sue righe. Le parità
favoriscono C2, poi C1, poi r4. La media finale pesa ciascun gruppo per numero
di righe. È un limite superiore empirico per regole deterministiche con quei
segnali e zero violazioni nella partizione. Usa gli esiti della partizione
stessa e quindi non misura la generalizzazione. In particolare il limite sul
training scende da 0,065635% a 0,024866% perché lo stesso stato osservato
può richiedere scelte diverse.

I [gruppi](results/buckets.tsv) riportano il vettore in ordine TX completati,
RX processati, quota RX per mille, IRQ Ethernet, IRQ SATA, poll, massimo
debito e fallimenti di allocazione. La vista ridotta usa i primi cinque.
Due gruppi su 35 completi del training hanno vincitori divergenti. Fra le
12 righe con vettore `[32,320,909,15,16,16,48,0]`, scegliere sempre C1
recupera 0,679169% a fronte dell'1,383463% disponibile conoscendo il futuro.
Nei 60 casi `[32,320,909,16,0,16,0,0]` conviene invece C2, pur perdendo
uno spazio teorico dello 0,446217%. Dare lo stesso peso ai 35 vettori farebbe
salire artificialmente il limite aggregato a 0,146396% rispetto alla griglia.

## Trasferimento dal training alla validazione

La [copertura esatta](results/support.tsv) è **0/144** sia con otto segnali
(35 vettori di training, 8 di validazione) sia con cinque (30 e 7). Lo
stesso vale per i soli TX e per la sola quota RX. In 72 righe i TX superano
anche il massimo del training. Un guadagno condizionato alle corrispondenze
esatte tra le due partizioni **non è stimabile**. Imporre C2 quando manca una
corrispondenza produce il guadagno operativo nullo, distinto da tale stima.
I modelli ufficiali congelati forniscono la prova di trasferimento senza
richiedere corrispondenze esatte. Tutti tornano a C2 nelle 144 finestre.
Resta un'unica famiglia differente dalle tre del training.

[Confidenza e voti](results/confidence.tsv) spiegano il risultato. Gli
alberi instradano i 144 profili verso il ramo destro della radice, con TX
oltre 32. Nella foglia, 720 etichette su 720 del training sono pareggi. Tutti
i 17 alberi della foresta votano pareggio in ciascuna finestra di validazione.
Queste proporzioni sono frequenze empiriche di etichette o voti correlati.
Non costituiscono probabilità calibrate, soprattutto fuori supporto.
Indovinare 144 etichette di pareggio non prova la capacità di identificare
i sei piccoli guadagni che la regola di etichettatura assimila al pareggio.

## Frequenze e pesi

Il p95 del margine è zero in entrambe le partizioni. P99 e massimo salgono
a 2,766926% e 4,462170% sul training, a 0,033697% entrambi in validazione.
Si usa il rango superiore più vicino. La [curva a posteriori](results/hindsight.tsv)
conta solo i guadagni strettamente maggiori del margine indicato. I 18 casi
positivi del training restano tutti sopra l'1% e 15 sopra il 2%. In
validazione nessun caso supera lo 0,05%. Questa curva usa il futuro.

I [pesi per condizione](results/conditions.tsv) riportano numerosità, tracce
distinte, percentuale della griglia e contributo in punti percentuali alla
media oracle. Ogni asse ripartisce di nuovo le stesse righe. L'asse congiunto
è famiglia, profilo di costo, fase TX in ns e tupla di `split.json` (scala,
debito iniziale, SATA, pressione di memoria). Tiene insieme semi e riarmi.
Nel training solo quattro combinazioni su 144 contribuiscono, tutte RX,
costi alti e scala unitaria. Fase 400 µs contribuisce per 0,015433 punti,
402 µs per 0,050202. In validazione solo due su 48, entrambe a 80 µs
con scala doppia, debito 48, SATA spento e fallimento iniziale. I profili
basso e medio contribuiscono per 0,000702 e 0,000623 punti. Condividono la
stessa traccia futura. I sei casi non sono sei repliche indipendenti.

## Soglie e controprova forzata

Nelle [curve di copertura](results/curves.tsv) la soglia è applicata alla
quota della classe più votata, solo se la classe vincente è diversa da
`tie`. A zero si riproduce la decisione congelata. La copertura è la quota
di decisioni diverse dal ritorno a C2. In training la sola foglia attiva
dell'albero ha 12 etichette C1 su 18. Fino al 66% compreso la copertura
è 2,083333%, con 12 miglioramenti e 6 peggioramenti, il peggiore −1,408588%.
Al 67% la copertura scende a zero. La foglia attiva del ridotto ha 12/21
e la foresta sceglie C1 solo in tre righe con 9/17 voti. In validazione
la curva resta piatta a zero anche azzerando la soglia, perché vince la
classe di astensione.

| Ritorno sostitutivo sulle astensioni, validazione | Copertura | Risparmio medio | Migliora | Peggiora | Peggiore | Violazioni |
|---|---:|---:|---:|---:|---:|---:|
| C2 ufficiale | 0% | 0% | 0 | 0 | 0% | 0 |
| Forzare C1 | 100% | −0,054724% | 0 | 27 | −0,522218% | 0 |
| Forzare r4 | 100% | −0,124501% | 6 | 66 | −0,522218% | 0 |

La controprova sostituisce le sole astensioni, senza consultare la validità
futura per correggere la scelta. Le metriche grezze includono i superamenti
di latenza e le vincolate usano solo coppie valide, pubblicandone il numero.
`NA` indica assenza di casi confrontabili. Nessuna delle controprove seleziona
una nuova politica.

## Riproduzione separata

Da questa directory, con CPython 3.14.4 e libreria standard, impostare
`PATH_DATI` alla directory del pilota contenente `train.jsonl` e
`validation.jsonl`. Il programma accetta soltanto i due file con i digest
previsti e [il modello congelato](../results/model.json). Per ricostruire gli
input senza aprire alcuna riserva bastano i due comandi `pilot.py` per train
e validation indicati nel [README principale](../README.md).

```bash
set -eu
OUT=$(mktemp -d)
python3 -B -m unittest -v
python3 -B explain.py "$PATH_DATI" "$OUT/report"
diff -r results "$OUT/report"
```

[Il manifest](results/manifest.json) identifica gli ingressi, lo script e
gli otto TSV riprodotti in due directory indipendenti. Per le prossime
campagne il [controllo del massimo teorico](../README.md#diagnosi-successiva-e-prossime-campagne)
precede qualsiasi addestramento.
