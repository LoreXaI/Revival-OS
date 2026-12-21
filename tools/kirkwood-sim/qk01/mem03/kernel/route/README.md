# MEM-03 · la lettura raggiunge 0010?

**Escludere [0010](../README.md) dal confronto del [check P 0011](../../check-cpu/README.md)** sul RAID5 temporaneo a tre membri sani con chunk da 64 KiB, senza journal, errori o reshape. Le letture ordinarie della fixture vanno direttamente ai membri. Il controllo della parità usa un'altra funzione. Per questa geometria il costo delle copie evitate tramite 0010 non va accreditato ai servizi.

## Verifica su estratti Linux 6.12.119

Da questa directory, con Python 3, patch GNU e compilatore host con UBSan, eseguire su sorgenti precedenti a 0010 e 0011 e una directory privata di lavoro esistente

```sh
python3 -B verify.py "$LINUX" "$SCRATCH"
```

[Verifica](verify.py) e [fixture C](route.c.in) riusano gli ingressi con digest e i test dei due selettori. Applicazione nell'ordine 0010 → 0011 e ritorno inverso in copie temporanee, confronto finale per digest. Lo spostamento di quattro righe in `raid5.c` è ammesso, il fuzz è zero. Non servono privilegi, array o kernel in esecuzione.

| Caso sintetico | Esito |
|---|---|
| Tre riletture da 384 KiB dal settore zero | 18 segmenti diretti, nessuna deviazione |
| 128 settori iniziali × 768 lunghezze (da 512 B a 384 KiB) | 98.304 richieste, 392.832 segmenti diretti, nessuna deviazione |
| Journal presente, nessuna voce in cache | 4 KiB diretti |
| Voce presente nella cache writeback | Il percorso diretto si interrompe. Forzando poi un biofill compatibile si ottiene una deviazione CPU |
| Copia parziale, offset, dipendenza, scrittura con e senza skip-copy | Nessuna ulteriore deviazione |

## Cosa determina il risultato

Righe Linux prima delle patch. In `drivers/md/raid5.c` 6177–6182 e 5531–5552, MD suddivide il bio al confine del chunk. A reshape inattivo le due geometrie coincidono (7717–7722). Variare la lunghezza o il settore di partenza non basta a fallire il test di contenimento (5375–5385). In `raid5_read_one_chunk` (5455–5529) l'assenza del log esclude un riscontro in cache (`raid5-cache.c` 2964–2978). Un membro disponibile senza errori può soddisfare la richiesta prima del percorso stripe.

Per raggiungere 0010 servono invece una lettura in attesa sullo stripe (`raid5.c` 4671–4674), `ops_run_biofill` (1472–1503) e `async_copy_data(0, …)` (1370–1425). Il selettore richiede una pagina da 4096 B intera, offset entrambi nulli, pagine distinte, nessuna dipendenza o callback e un canale rilevato. Le scritture seguono `async_copy_data(1, …)` con FENCE o omettono la copia. Il check P passa per `async_xor_val_offs` (2241–2249). I due bit di selezione restano separati.

## Limiti

Si eseguono le condizioni Linux estratte e il frazionamento, con stub per le strutture MD, il radix tree e le primitive del kernel. Un membro sano rappresenta i tre membri equivalenti. Si presume successo dell'invio diretto dopo i controlli. La fixture non esegue I/O, scheduling stripe, coerenza DMA o validazione della parità. Il controllo positivo collega due prove distinte, cache hit simulato e biofill esplicitamente invocato. Non dimostra che un array reale completi tale transizione.

Riaprire 0010 solo per carichi rappresentativi che mostrino biofill eleggibile e un delta ripetibile del contatore dedicato, a integrità e lavoro invariati. Un eventuale journal writeback richiede una campagna distinta. Evitare di degradare un array per generare il caso.
