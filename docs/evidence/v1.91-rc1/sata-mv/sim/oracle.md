# Confronto del simulatore con Linux 6.12.119 r4

[Il banco](oracle.py) ha confrontato [edma.py](edma.py) con estratti C su **104 sequenze e 22.212 passi**. Coincidono gli indici dei due anelli per porta, le bitmap dei tag attivi, lo stato EDMA, le soglie, le maschere software e hardware, gli esiti IRQ, le conferme HC e i conteggi MMIO nel perimetro descritto sotto. [Sintesi e impronte](oracle.json)

## Riproduzione

Dalla directory `sim`, con Python 3.10 o successivo, host little endian e `cc` con GNU C11, ASan e UBSan. Impostare `TREE_R4` alla radice dei sorgenti Linux 6.12.119 usati per r4.

```sh
python3 -B oracle.py "$TREE_R4"
TREE_R4="$TREE_R4" python3 -B -m unittest -v test_oracle
```

Il primo comando emette JSON su standard output. Il secondo verifica anche la corrispondenza con la sintesi salvata. Senza la variabile d'ambiente i test unitari controllano la matrice Python, il rifiuto di un sorgente diverso e il confronto di tracce alterate o tronche. In questo caso viene saltato il test nativo.

Prima dell'estrazione si controllano gli SHA-256 integrali di `sata_mv.c`, `libata-core.c`, `libata-sata.c`, `libata.h` e `ata.h`. Le sezioni specificate da `extract()` sono copiate per intervalli di righe inclusivi in una directory temporanea. Le direttive `#line` mantengono i riferimenti di sorgente. Nessuna patch, rete o scrittura nell'albero del kernel. Come nei banchi Ethernet IRQ e C0, la compilazione riguarda solo il programma host. Il runner disabilita LeakSanitizer perché incompatibile con ptrace. Gli anelli e i registri simulati sono statici.

## Cosa si confronta

[oracle.c](oracle.c) prepara un HC Gen-IIE alla volta con porte dirette già in NCQ. Il profilo PCIe ha quattro porte e INTx, il SoC due porte. [oracle.h](oracle.h) fornisce le strutture host, il contesto libata minimo e i servizi simulati. I registri hanno effetto immediato. Le conferme HC cancellano i bit scritti a zero. Il banco conta le chiamate effettive a `readl` e `writel`, inclusa la rilettura di `writelfl`. Il campionamento interno legge gli array direttamente, senza incrementare i contatori.

| Operazione nella traccia | Passi | Controllo |
| --- | ---: | --- |
| N | 104 | Configurazione con `mv_set_irq_coalescing` e `mv_start_edma`. I contatori partono dopo l'inizializzazione |
| I a caldo | 10.760 | `mv_qc_defer`, `mv_qc_prep_iie`, `mv_fill_sg`, `mv_qc_issue`, pubblicazione dell'indice |
| I al riavvio | 18 | Ripristino NCQ e invio del primo comando dopo il polling |
| P | 10.766 | Il dispositivo sintetico consuma tutte le richieste disponibili e pubblica una risposta |
| Q | 528 | `mv_interrupt`, `mv_host_intr`, `mv_port_intr`, scansione CRPB e completamento multiplo libata. Dodici ingressi includono una pubblicazione tardiva aggiuntiva |
| A | 36 | SMART PIO e FLUSH EXT senza dati. Il costo termina all'ingresso in `ata_bmdma_qc_issue`, sostituito da una callback che verifica il polling |

Il driver prepara richieste in lettura e scrittura con tag da 0 a 30. Il banco C controlla i campi CRQB, l'invocazione di `mb()` prima dell'invio, la suddivisione al confine dei 64 KiB e la codifica della lunghezza esatta di 64 KiB con bit finale e lunghezza bassa zero. Sono controlli locali su descrittori sintetici. Il modello Python rappresenta l'identità delle richieste. Ogni sottoinsieme non vuoto di porte esegue lotti di 1, 2, 7, 24, 31, 31 e 3 comandi per porta, con completamenti in ordine inverso e riavvolgimenti. Una sequenza separata riutilizza il tag 15 mentre 0 e 30 restano attivi.

Le soglie includono disattivazione con un parametro nullo, saturazione a 255 e a 24 bit, e moltiplicazione unsigned a 32 bit. Per esempio 28.633.116 µs producono 104 cicli per riavvolgimento prima del limite. È un caso di controllo del codice. Il bit PCI_ERR resta nella maschera di entrambi i profili. Con coalescenza, le abilitazioni DONE individuali restano nella copia software e scompaiono dalla maschera scritta. Il banco presenta anche cause nulle, estranee, tutte a uno, un solo COAL e DONE senza risposte.

**Il valore di MAIN e lo stato HC prima di ciascun ingresso sono ingressi comuni alle due esecuzioni.** Possono essere imposti dal caso o prodotti da Python. Il confronto verifica la decisione del driver per quella fotografia, il valore di ACK e i bit HC rimasti. Le condizioni elettriche per l'ingresso, il conteggio fisico degli eventi, il timer, la propagazione della linea e la rigenerazione di MAIN restano ipotesi. Alcune chiamate sono forzate anche senza linea attiva. [Modello IRQ](irq.md)

Senza coalescenza, su ciascun profilo si inietta una risposta dopo la lettura MAIN, dopo la rilettura dell'ACK HC o dopo la lettura di RSP_IN. Sulla stessa porta, i primi due arrivi entrano nel lotto corrente. Il terzo rimane per la chiamata seguente. Una seconda porta assente dalla fotografia iniziale attende in tutti e tre i casi. I due controlli negativi alterano la conferma DMA della porta 0 e omettono dal conteggio la rilettura di RSP_OUT. Il runner richiede uno scarto rispettivamente in `ack` e `reads`.

## Costi osservati nel modello

| Singolo passaggio | Letture | Scritture |
| --- | ---: | ---: |
| Invio NCQ caldo | 1 | 1 |
| IRQ senza causa pertinente | 1 | 0 |
| IRQ con una porta e risposte | 4 | 2 |
| Ogni porta aggiuntiva con risposte nello stesso HC | 2 | 1 |
| SMART o FLUSH da NCQ | 9 | 7 |
| SMART o FLUSH successivo con EDMA già fermo | 4 | 3 |
| Ritorno a NCQ incluso il primo invio | 11 | 14 |

Per lo stop il registro di stato indica subito cache vuota e motore inattivo, il comando di disabilitazione è confermato al primo controllo. Con supporto PMP attivo e nessun moltiplicatore, la selezione legge SATA_IFCTL una volta. Le conferme HC di servizio durante stop e riavvio sono verificate in C. Sul SoC si aggiungono una lettura e una scrittura LED quando si ferma l'ultima porta NCQ o riparte la prima. I conteggi non esprimono tempi, costi DMA o durata del polling reale.

## Limiti sugli errori

Il C verifica tutti i 65.536 valori del campo flags CRPB in ciascuna modalità NCQ e non NCQ. BSY, DRQ, DF ed ERR escludono il successo. In NCQ il byte basso non influisce. Fuori NCQ si considerano anche i bit bassi diversi da EDMA_ERR_DEV. Il differenziale osserva cinque stati di errore mescolati a un successo prima del relativo ERR_IRQ. L'indice avanza e il tag in errore resta attivo.

Controlli C separati verificano il rinvio di FLUSH con un tag attivo, un IRQ misto DONE ed ERR fino alla chiamata simulata di `mv_err_intr` e un tag inattivo nello stesso lotto di uno valido. In quest'ultimo caso `ata_qc_complete_multiple` rifiuta l'intera transizione e il driver aggiorna comunque RSP_OUT. Il completamento finale del singolo comando è simulato. Il banco esclude il recupero errori effettivo, i tag interni, MSI, FBS, gli accessi fisici DMA, i timeout e la persistenza dei dati.
