# SIM-05 · sequenza NAPI interrompibile

[Generatore](timed_mac.py) · [Confronto](../adapters/timed_reference.py) · [Prove temporali](../tests/test_timed_mac.py) · [Controllo di fase 4](mac.md)

Il nuovo percorso conserva lo stesso oggetto `Mac`, con una porta e una coda RX. Il metodo storico `Mac.poll()` rimane il controllo atomico. Il generatore `poll_steps(mac, budget=64, fail_at=None, map_error_at=None)` permette di far avanzare dispositivi, timer e CPU fra due operazioni. I valori esposti a ogni sospensione sono il nome della fase e il numero di unità. Alla fine `StopIteration.value` restituisce il dizionario storico. Interrompere il generatore prima della fine lascia una callback incompleta.

## Origine e ordine

L'[inventario delle impronte](../adapters/eth_inputs.json) fissa i sorgenti Linux 6.12.119 r4 e le patch cumulative del commit `3d40776c54bf49a00fc706f52dc1fc9c4d3e793c`. Nel file `drivers/net/ethernet/marvell/mv643xx_eth.c`, le funzioni di riferimento sono `mv643xx_eth_collect_events`, `mv643xx_eth_poll`, `txq_reclaim`, `rxq_process` e `rxq_refill`. Restano esclusi cambi link, TX_END e gestione di più code. La prima raccolta nel gestore hard IRQ resta quella del modello di fase 4. Il generatore scompone le raccolte successive nel poll.

| Stadio | Vincoli del lavoro nella callback |
|---|---|
| r4 | TX, RX e refill riusciti condividono il budget. Il singolo turno vale al massimo 16. |
| C1 | Credito TX indipendente, con priorità rispetto a RX e refill quando disponibile. Con TX residui bloccati dal credito, in assenza di altro lavoro eseguibile si restituisce il budget pieno prima della rilettura di MAIN. |
| C2 | Si aggiungono 64 tentativi di refill indipendenti. Anche con budget RX pieno, prima di uscire si impiega il credito di refill rimasto. |
| C3 | Dopo 64 tentativi, se il budget è pieno con RX serviti, si recuperano fino a 16 buchi presenti già all'ingresso. |

I punti con unità positive precedono il servizio CPU della fase. Il chiamante addebita le unità in [costs.json](../profiles/costs.json) e riprende il generatore dopo il servizio effettivo, escludendo dal costo le interruzioni. I marcatori con zero unità indicano transizioni logiche appena avvenute.

1. `poll_base` segue la cancellazione del timer OOM preesistente. Con budget zero si passa direttamente a `exit`.
2. `tx_lock` precede la fotografia dei descrittori recuperabili. `tx_desc` e `rx_frame` addebitano quelli disponibili all'avvio del turno. I conteggi TX, RX e deficit cambiano al termine del turno. Il lock TX esclude i bottom half e lascia consegnabili gli hard IRQ.
3. `refill_attempt` comprende l'eventuale fallimento. `refill_publish` comprende solo gli slot riusciti. I buchi diminuiscono al termine della pubblicazione. Il modello aggrega fino a 16 slot, mentre il driver esamina singoli descrittori. L'esatto istante di servizio dentro il lotto resta incerto. Come nel controllo storico si conserva il buco in caso di mapping fallito. Questa divergenza precauzionale dal sorgente è documentata nella [scheda MAC](mac.md).
4. `read_main` fotografa RX e riepilogo EXT tenendo conto della maschera salvata, anche se la consegna IRQ è mascherata. `collect` rappresenta il costo complessivo della raccolta. Se MAIN aveva EXT, `read_ext` campiona TX. Le cause osservate vengono confermate e il lavoro è aggiornato in `update_work`. Nuove occorrenze sullo stesso bit ancora attivo sono accorpate fino alla conferma. I descrittori restano nei ring. Il modello tratta questa persistenza come ipotesi e non misura ritardi dei registri.
5. Se la raccolta non osserva cause e rimane budget, l'eventuale timer OOM è armato prima di `complete_request`. Seguono `complete_accept` o `complete_missed` e in entrambi i casi `rearm`. Il marcatore `write_mask` modifica la maschera software. Visibilità sul bus e propagazione della linea appartengono al chiamante. Il ramo di repoll per budget pieno non effettua questa scrittura.
6. `exit` indica l'uscita normale. Se il riepilogo EXT persiste senza lavoro riconosciuto, il generatore segnala `stalled=1` e omette l'uscita normale. Nessun tempo di rientro è ricavabile da quel caso.

Un arrivo TX a linea mascherata prima di una raccolta può essere servito nella callback corrente. Se MAIN non contiene EXT all'istante della lettura, un TX successivo non cambia retroattivamente la fotografia. La causa attende una nuova raccolta, eventualmente nel gestore dopo il riarmo. Se MAIN aveva già EXT, il TX può invece comparire durante la lettura successiva di EXT. Queste alternative sono coperte dai test con iniezione fra fasi. I tempi CPU, i ritardi della linea e la posizione delle operazioni all'interno dei lotti richiedono validazione separata.

## Riproduzione

Dalla radice del laboratorio, senza albero Linux né accesso di rete, le prove eseguibili sono

```bash
python3 -B -m unittest -v tests.test_timed_mac
python3 -B -m adapters.timed_reference
```

Per ciascuna delle 13 configurazioni il confronto applica i 293 carichi storici. Ogni callback viene replicata su una copia dello stato iniziale con il metodo atomico. Sono confrontati stato finale, tutti i campi del risultato e numero di unità addebitate per voce CPU. I 17 valori del tracciato C sono serializzati e confrontati con le [firme C congelate](../adapters/eth_expected.json). Le 22.267 callback coincidono in assenza di eventi intra-poll. Questo verifica la semantica funzionale ai confini della callback. Le prove con iniezioni intermedie sono regressioni del simulatore, senza attribuzione di fedeltà temporale al silicio.

Con i [prerequisiti del confronto nativo](mac.md) e `TREE_R4` impostato sulla radice dei sorgenti Linux si può ripetere anche il confronto byte per byte con le sonde C ricompilate. L'opzione `--repo` consente di indicare un clone locale con l'oggetto Git storico.

```bash
ASAN_OPTIONS=detect_leaks=0 python3 -B -m adapters.timed_reference --tree "$TREE_R4"
```
