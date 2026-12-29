# Come scegliere una sola cessione dopo il drenaggio?

R-ML-01 seleziona offline la regola più promettente fra otto espressioni fissate prima del confronto. L'unità di valutazione è l'esecuzione completa a dose uguale nel guest ARM926. Ciascuna scelta cambia le opportunità successive. Un evento osservato non fornisce l'etichetta dell'azione alternativa. La scelta vale soltanto per la successiva prova indipendente secondo [il piano](PLAN.md).

## Quali informazioni usa la regola?

In [poll08](../raid1-opt-01/guest/pacing/resume/poll.c) e [inject.py](inject.py), x è la somma dei pesi presenti dopo il drenaggio di un check sano. La decisione vale una sola opportunità. In C equivale a `(mask >> x) & 1u` con mask unsigned a 32 bit e x fra 0 e 31. Le condizioni di sicurezza precedono la decisione e restano esterne alla ricerca.

| Peso | Osservazione | Costo e limite |
|---:|---|---|
| 1 | Settori ordinari oltre la baseline 0009 | Accumulo part0. Include le scritture, nessuna certezza sul ritorno applicativo |
| 2 | I/O ordinario in volo | Lettura dei contatori locali UP. Un vuoto tra richieste può sembrare inattività |
| 4 | Progresso su altre partizioni dei membri | Passaggio RCU sui membri e differenza dei contatori. Su dischi interi è sempre falso |
| 8 | Letture in volo o settori letti cambiati dal campione precedente | Contatore locale e confronto con una copia aggiornata a ogni decisione. Include qualunque lettore |
| 16 | Scritture in volo | Contatore locale. Pagine sporche non ancora emesse invisibili |

I campioni sono successivi e possono incrociare completamenti. I confronti sui contatori ereditano i limiti di larghezza e riavvolgimento del guest, in particolare `>` rispetto alla baseline. Il cambio di letture usa `!=` e perde un giro esatto. Non convertire il profilo UP in ipotesi SMP. Nessuna informazione sull'identità del task, sullo scenario o sugli esiti futuri entra nella decisione.

| Maschera | Famiglia | Azione se |
|---|---|---|
| 00000000 | manuale C4 | mai |
| fdfdfdfd | manuale R | nessun progresso oppure I/O in volo o altre partizioni |
| 01010101 | manuale vuoto | tutti e tre i segnali bassi assenti |
| fd00fd00 | manuale 19 | R e indizio di lettura |
| 55555555 | ricerca | nessun progresso |
| 0000fdfd | ricerca | R e nessuna scrittura in volo |
| 00005555 | ricerca | nessun progresso e nessuna scrittura in volo |
| 01000100 | ricerca | vuoto e indizio di lettura |

La grammatica ridotta enumera queste otto tabelle. Sono sottoinsiemi delle cessioni di R a parità di stato. Si escludono le duplicazioni di zero e le combinazioni vuoto con veto scrittura e assenza di progresso con indizio di lettura. La prima sarebbe ridondante se la scrittura implica il bit 2, la seconda resta fuori dal budget iniziale. Il test copre anche combinazioni improbabili. Prima di attribuire un effetto a due regole, verificare sulle tracce se compare almeno uno stato x in cui differiscono. Due maschere indistinguibili negli stati incontrati non forniscono prova di vantaggio causale. Il guest misura anche i segnali ignorati dalle espressioni semplici. La semplificazione potrebbe evitare il passaggio RCU aggiuntivo, da verificare separatamente sul codice ridotto.

## Come si riproduce la selezione?

Dal presente percorso, senza dipendenze esterne, eseguire i test in qualunque momento e la selezione soltanto dopo la discriminante sulle barriere.

```sh
python3 -B -m unittest test_learn
python3 -B learn.py sessioni.csv > scelta.json
```

Intestazione CSV `fold,order,case,mask,app_ms,total_ms,ticks,p95,max`. Maschere decimali. Ogni blocco di scenario e ordine ha l'identico insieme di maschere. Ogni ordine identifica una replica appaiata. Separare train e select per scenari interi con identificativi distinti, annotare gli avvii di provenienza e tenere test fuori dal file. Per difesa il parser ignora qualunque riga test prima di leggerne le metriche. Il coordinatore verifica esternamente provenienza, equivalenza di dose, sovrapposizione, integrità e drenaggio. Escludere interi blocchi invalidi. Nessuna imputazione di dati mancanti o nulli.

1. Per ogni metrica calcolare 100 × (valore / R − 1) nello stesso blocco. Valori minori sono migliori. Una riduzione del tempo applicativo a dose uguale va convertita per valutare l'incremento di throughput. Ricavare la mediana sugli ordini per scenario. Conservare anche il peggior ordine per ogni metrica.
2. Separatamente fra manuali e regole di ricerca, tenere la frontiera di Pareto su train rispetto alle cinque medie per scenario, a peso uguale. Una regola è dominata se un'altra è almeno altrettanto buona ovunque nelle cinque medie e migliore in almeno una. Il JSON riporta anche le frontiere globali per ciascun insieme.
3. Per ogni scenario sommare le variazioni di tempo applicativo, tempo complessivo, tick, p95 e massimo con pesi 30%, 25%, 15%, 20%, 10%. Il rischio è 75% della media degli scenari più 25% della perdita nello scenario peggiore. Minimizzare il maggiore dei rischi train e select, aggiungendo 0,25 punti per segnale usato. I pesi esplicitano una preferenza sperimentale, il costo logico è un'approssimazione. Non dedurne cicli ARM.
4. Sciogliere parità per numero di segnali e maschera crescente. Segnalare concorrenti entro due punti e ripetere togliendo uno scenario alla volta se rimangono dati. Una scelta instabile o vicina richiede prudenza. Nessuna stima di significatività da soli due ordini.

`winner_mask` e `winner_c` indicano la finalista della ricerca, `manual_mask` il confronto manuale. Un esito è prodotto anche se tutte le alternative perdono rispetto a R. La decisione finale resta vincolata al piano, compresi secondo lavoro, progresso RAID, massimi e ordini separati. Test va aperto solo dopo aver congelato le finaliste. Nessun riaddestramento su quel risultato.
