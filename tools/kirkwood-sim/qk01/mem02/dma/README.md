# MEM-02 · Contratto CPU e DMAengine

**Interfaccia sperimentale offline.** Accoglie i successi della sonda `xor-lab-v1` per Linux 6.12.119 su TS-419P+, un profilo e un avvio per lotto. Costruisce il piano e convalida i record. Non contiene accessi al dispositivo, comandi di installazione, misure fisiche o coefficienti per il simulatore. I [test del contratto](test_contract.py) usano dati sintetici. Il [replay](replay.py) usa due matrici fisiche congelate e mantiene i risultati separati da H3.

## Protocollo con il banco

Dalla directory `tools/kirkwood-sim/qk01`, con Python 3.10+ e la sola libreria standard. `OUT` indica una directory privata nuova. Il banco consegna separatamente il lotto di ingresso.

```sh
python3 -B -m unittest -v mem02.dma.test_contract
python3 -B -m mem02.dma.contract plan > "$OUT/plan.json"
python3 -B -m mem02.dma.contract pin --plan "$OUT/plan.json"
python3 -B -m mem02.dma.contract validate --plan "$OUT/plan.json" --batch "$OUT/batch.json"
```

[Implementazione e impronte](contract.py). Il piano predefinito ha SHA-256 del file `75f40600face83e1574e52aacefe87dda959361f0b84b5bbae870c63b2f463f0` e SHA-256 canonico `a11e6c588cdafa9bb81c45f9cd3ad51a208c131d4b940420754d7f0dc3ba83c1`. Il comando `pin` calcola il secondo digest sul JSON Python ordinato per chiavi, separatori compatti, stringhe ASCII con escape e senza LF finale. Il campo `plan_sha256` usa il digest canonico. Conservare separatamente il digest dei byte effettivamente acquisiti.

Il piano `mem02-dma-plan-v1` contiene `purpose` e `steps`. Ogni passo ha `id` univoco, `rotation` e `command`, per esempio `cpu copy 4096 4096`. La grammatica dei comandi rispecchia la sonda. Il pilota usa un documento separato con `purpose=pilot` e `rotation=null`. I suoi campioni sono esclusi dalla matrice.

| Dimensione B | Ripetizioni per cella del piano predefinito |
|---|---:|
| 128, 512, 1.024, 2.048, 4.096, 16.384 | 4.096 |
| 65.536 | 1.024 |
| 131.072 | 512 |
| 262.144 | 256 |

Per `purpose=matrix`, tre rotazioni di nove taglie × due operazioni × tre modalità, quindi 162 record. La lista delle taglie ruota di tre posti per giro. Per ogni taglia si osservano prima `copy`, poi `xor3`. La terna `cpu,dma0,dma1` ruota a sinistra di (indice della taglia originale + indice dell'operazione + giro) modulo tre, indici da zero. Ogni modalità occupa una volta ciascuna posizione per coppia taglia/operazione. Rimane confuso l'ordine fra le due operazioni e non si bilanciano tutte le coppie di vicinato. Nessuna serie ripetuta può essere costruita selezionando singoli successi di lotti incompleti.

Un piano esplicito congelato prima delle prove può cambiare ordine e ripetizioni mantenendo la griglia completa. A parità di operazione e taglia, il numero di richieste deve essere identico nei tre modi e in tutti i giri. Limiti della sonda di 4.096 richieste e 64 MiB **logici** per comando, profondità uno. Il piano non implica che canali o memoria contigua siano disponibili.

## Ingresso `mem02-dma-batch-v1`

Oggetto JSON con soli campi della tabella. Esempio eseguibile di costruzione di un lotto sintetico nella funzione `batch` di [test_contract.py](test_contract.py).

| Campi | Contenuto |
|---|---|
| `schema`, `purpose`, `plan_sha256` | `mem02-dma-batch-v1`, scopo e digest canonico corrispondenti al piano |
| `source_kind`, `profile`, `fit_allowed` | `physical` o `synthetic`, X0D o X1D, sempre `false` |
| `probe_source_sha256` | SHA-256 del sorgente `xor_lab.c` fissato in `PROBE` |
| `kernel_notes_sha256`, `module_sha256`, `evidence_sha256` | Sul fisico, digest di `.notes` atteso per il profilo, del modulo e dell'attestazione di provenienza separata. Nel sintetico tutti e tre `null` |
| `previous_seq`, `previous_end_ns` | Stato immediatamente precedente al primo passo. Entrambi zero dopo verifica di idle, altrimenti valori dell'ultimo record controllato del medesimo avvio, per esempio il pilota |
| `rows` | Registro ordinato delle righe JSON originali `xor-lab-v1` rilette subito dopo ciascun comando riuscito e prima della sigillatura. Esclusi idle e rilettura terminale |

La verifica offline controlla struttura, pin della sonda, kernel, sequenza, contatori, dominio temporale e corrispondenza col piano. Il banco deve verificare a parte le impronte del modulo e dell'attestazione rispetto agli originali, stato iniziale, identità dell'avvio, guardie, canali liberi, esito di ogni scrittura, diagnostica contatori disabilitata e chiusura. Il JSON da solo non certifica questi fatti.

Conservare il grezzo anche in caso di rifiuto. Un errore di esecuzione può sigillare il modulo. Con `held=true` lo stato di DMA, callback e mappature rimane incerto fino al riavvio. Nessun recupero automatico o invio aggiuntivo. X1D abilita Async TX e può trovare i canali già occupati dopo il caricamento dei moduli. La sonda richiede un canale esclusivo. Stabilire prima la disponibilità dai controlli del banco, tenere i profili separati e preservare anche gli esiti di indisponibilità.

## Interpretazione dell'uscita

- `mem02-dma-validated-v1` conserva la provenienza e l'ordine, senza esportare i tempi assoluti. La profondità è uno. `copy` trasferisce una sorgente verso una destinazione, `xor3` calcola la parità di tre sorgenti distinte. `logical_B` conta una volta l'uscita, `logical_inputs_B` conta le sorgenti. Nessuna equivalenza con byte DDR. La CPU usa rispettivamente `memcpy` **del kernel** e un ciclo scalare su parole da 32 bit. Tenere separati i confronti [libc](../alignment.py) e il percorso RAID di [Linux MD](../storage/README.md).
- Allineamento virtuale garantito per tutti i buffer di questa versione. Linux 6.12.119, `include/linux/slab.h:860–863`, garantisce per `kmalloc` un allineamento almeno pari al massimo divisore potenza di due della taglia. `xor_lab.c:run` richiede `size_B+128`, multiplo di 128, e aggiunge 64 B di guardia all'inizio. Sorgenti e destinazione hanno quindi residuo 64 modulo 128 e zero modulo 64. Il modulo non registra gli indirizzi DMA. Riuso dei buffer per comando, nessuna garanzia di cache calda o fredda.
- La sonda aggiorna e controlla le due parole estreme a ogni iterazione e verifica interamente l'ultimo risultato, le sorgenti e le sentinelle a fine misura. Un errore interno sovrascritto prima dell'ultima iterazione può sfuggire. Il DMA mappa le sorgenti verso il dispositivo e la destinazione dal dispositivo. Si esigono due coppie map/unmap per copia o quattro per XOR3, un submit e una callback per iterazione, nessuna di queste operazioni in modalità CPU.
- `wall_ns` misura tramite `ktime_get_ns` la durata della serie, con controlli per iterazione e `cond_resched`. Acquisizione del canale, allocazione, riempimento, verifica completa e rilascio sono esterni. `dma_phases_ns` raccoglie tempi cumulati disgiunti da `transfer`. `submit_to_cb_ns` include invio, dispositivo e latenza di callback. Il residuo di parete comprende anche risveglio, verifiche e scheduling. Nessuna stima del solo tempo hardware o dei percentili individuali.
- `writer_ns` è il delta di `task_cputime_adjusted` dell'autore della richiesta con estremi esterni alla finestra monotona. Entrambe le configurazioni usano `TICK_CPU_ACCOUNTING` a 100 Hz. Conservare zeri e valori superiori alla parete. Un periodo di 10 ms non definisce da solo un limite d'errore. CPU di sistema, errore temporale e tempo DMA autonomo restano `null`. Non sommare tempi CPU e intervalli DMA. Prima di stimare benefici, verificare separatamente la copertura degli eventuali contatori di sistema.
- **V2 condizionale.** Una futura sonda con offset fonte/destinazione 00, 01, 10, 11 e modalità `reuse` o `stream` richiede un contratto distinto e nuovi piloti. Cambiano anche la dimensione delle mappature con guardie e la direzione della destinazione. Questo validatore rifiuta tali record e non estende le osservazioni a DMA disallineato.

## Replay di MEM-02 e XOR-DMA-01

Usare la directory QK-01 e Python 3.10+. Il [lotto XOR](../../../../../wiki/docs/testing/evidence/qk01/xor-v1/physical.json) contiene 324 righe di misura e una proiezione separata delle prove RAID e CESA. Il [lotto MEM-02](../../../../../wiki/docs/testing/evidence/qk01/mem-v1/manifest.json) conserva la geometria di libc H3 e i confronti del prototipo CESA. I due lotti sono distinti per kernel, contesto e copertura dei timer.

```sh
E=../../../wiki/docs/testing/evidence/qk01
python3 -B -m unittest test_xor_replay mem02.dma.test_contract
python3 -B -m mem02.dma.replay "$E"
python3 -B -m mem02.dma.replay "$E" --profile X1D --workload mem02/dma/mix.json --route cpu dma0
```

Per ogni operazione e dimensione il rapporto confronta ciascun canale con la CPU nello stesso giro. Le mediane riguardano il tempo medio per richiesta delle tre serie. Si può consultare una singola geometria con `KernelTable(path, "X1D").cost("xor3", 16384, "dma0")`, dove `path` è il percorso dell'estratto in formato `pathlib.Path`. La tabella rifiuta taglie, profondità e allineamenti non coperti. Nessuna interpolazione a 8 KiB. Per la libc H3 usare invece `CopyTable` con il lotto, il modo, la dimensione e i due offset rilevati.

**Scenario sintetico.** Ogni riga di [mix.json](mix.json) indica operazione, byte di uscita e numero di richieste. A parità di lavoro si sommano le durate medie per richiesta, separatamente per giro. L'ordine di `--route` è COPY, XOR3. Con 1.000 copie da 4 KiB e 1.000 XOR3 da 16 KiB, il percorso CPU e DMA0 richiede 91,24–92,07 ms nei tre giri X1D. La sola CPU richiede 143,58–144,94 ms. Sono somme ipotetiche in serie, senza transizioni fra canali, cambi di cache, code, interferenze o costo di selezione. Non usare per stimare il RAID5, il tempo CPU disponibile, la banda MBus o la durata di Samba. Senza richieste di scenario, il comando restituisce solo analisi descrittive. Il calendario condiviso e i profili calibrati restano invariati.

### Come verificare la provenienza

Con l'archivio privato originale indicato da `ARCHIVE`, usare `python3 -B -m mem02.dma.intake "$ARCHIVE" > "$OUT/physical.json"` in una cartella di lavoro nuova e confrontare con `cmp "$OUT/physical.json" "$E/xor-v1/physical.json"`. L'importatore verifica l'inventario dei dieci file, le 269 impronte delle sorgenti, la convalida dei lotti e gli identificativi delle finestre K5. L'ordine e le ripetizioni derivano dal piano effettivo, diverso dal piano predefinito. Il file pubblico esclude orologi assoluti, identificativi di boot e percorsi privati. Il replay richiede il digest esatto dell'estratto. Una nuova acquisizione richiede una versione propria.

* **Prova diretta.** 54 casi pilota X0D esclusi. Le due matrici hanno nove taglie, COPY e XOR3, CPU e due canali, tre rotazioni. K5 indicizza anche 12 finestre di convivenza su X0D, 12 segmenti RAID e quattro precondizioni fallite. Le sue 406 finestre descrivono gli stessi eventi. I tentativi interrotti non hanno un costo nullo.
* **RAID5 temporaneo.** Per profilo, due prove su tre loop in RAM con confronto dei digest per membro. Con diagnostica spenta il numero di richieste hardware è ignoto. Con diagnostica accesa il contatore precedente alla prima scrittura resta separato. I delta contano operazioni XOR multisorgente completate. Una richiesta da 4.096 B è un'unità del contatore, non una misura del traffico sul bus. Nessun trasferimento dei tempi del ciclo scalare XOR3 al percorso MD.
* **Convivenza X0D.** La sonda XOR3 su DMA0 usa 2.808 richieste da 16 KiB. La copia CPU muove 512 MiB e il messaggio CESA misura 8 MiB + 80 B. Intervalli relativi all'inizio TX, estremi di fine esclusi. Intersecare tutte le finestre richieste, separando la verifica successiva. La compresenza di richieste non identifica l'attività autonoma dei motori. Le tre coppie CESA+XOR senza copia non hanno sovrapposizione TX. Non ricavarne un costo di contesa.
