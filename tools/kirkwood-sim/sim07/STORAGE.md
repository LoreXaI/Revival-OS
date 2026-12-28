# Quanto costa affiancare un controllo MD alla lettura?

**SIM-07, ipotesi di contesa per TS-419P+, senza taratura.** Un MiB letto in RAID1 sano interessa un membro. Un MiB di avanzamento del controllo interessa entrambi. Nel modello il secondo flusso può quindi ritardare il primo alla coda dei dischi, sul bus oppure sul core. I rapporti fra byte sono sostenuti da QEMU. Le durate servono a discriminare meccanismi e non consentono di scegliere la politica sul NAS.

Dalla directory `tools/kirkwood-sim` si possono ripetere i controlli, stampare le domande per MiB e verificare separatamente i risultati storici.

```sh
python3 -B -m unittest sim07.test_storage
python3 -B - <<'PY'
from sim07.storage import PROFILES, storage_profile, historical_controls
for name in PROFILES:
    print(storage_profile(name))
print(historical_controls())
PY
```

## Dalla lettura alla ripresa del chiamante

[storage.py](storage.py) riusa gli ingressi del ramo a `83771aa`. `storage_profile(name)` restituisce `read` per MiB servito e `background` per MiB di avanzamento su ciascun membro. L'unico totale isolato è `cpu_us + wait_us`. Il chiamante passa uno dei due dizionari e il numero di MiB a `storage_chain`. Il calendario condivide fra flussi le risorse omonime e aggiunge le attese in coda effettive. A fine finestra contare solo le unità ritirate. Le durate in tabella precedono le code fra flussi.

| Profilo e lavoro | MiB letti dai membri | CPU µs | di cui completamento µs | Attesa µs | di cui DMA µs |
|---|---:|---:|---:|---:|---:|
| `ram`, lettura | 0 | 0 | 0 | 0 | 0 |
| `raid1` e `raid1-check`, lettura | 1 | 49,92 | 49,92 | 14.264 | 2.000 |
| `raid1-check` e `ram-raid1-check`, controllo | 2 | 1.123,84 | 99,84 | 14.464,08 | 4.000 |
| `raid5`, controllo P | 3 | 4.379,392 | 149,76 | 14.664,16 | 6.000 |

- `ram` e `raid1` tengono fermo il controllo. `ram-raid1-check` mantiene la lettura in RAM per separare la coda dischi dal costo CPU del controllo. La RAM azzera solo lo storage aggiuntivo. Il costo del servizio resta al produttore.
- [Due repliche ARM926 QK-01](../../../wiki/docs/testing/evidence/qk01/v1/comparison.json) danno 2.048 settori su un membro e zero sull'altro per la lettura diretta. Al check, 262.016 settori per membro e zero letture logiche di md0. Si proiettano le sole letture. Scritture concomitanti, journal, barriere e flush rimangono fuori. Nessuna seconda espansione di un ingresso già per membro.
- [Storage QK-01](../qk01/bridge/model.py) riceve otto richieste da 128 KiB per membro attivo al tempo zero, una in servizio per porta. Ogni richiesta costa per ipotesi 250 µs più 5 µs per settore di 512 B. I dischi procedono in parallelo. Dopo ciascuna lettura opera la [FIFO DMA](../qk01/core_memory.py), qui fissata a 500 MiB/s per esplorazione. Completano anello EDMA simulato, INTx, Orion 9, ISR e rilascio differito ai [prezzi intermedi](../profiles/costs.json). `block_irq_us` è il tratto a IRQ mascherati di `block_cpu_us`. Entrambi sono già in `completion_us`, compreso in `cpu_us`.
- Si toglie dal termine dell'ultimo I/O la CPU effettiva del replay. Il resto è attesa senza CPU. Per proiettarla si riserva prima `sata` per il residuo oltre il tempo del bus, poi `dma` per il trasferimento. La somma delle attese per richiesta può superare la durata e resta esclusa. La sola scansione aggiunge 4 µs ipotetici per pagina da 4 KiB, anche come approssimazione del confronto RAID1. Nessuna XOR in RAID1.
- [Engine](engine.py) scala linearmente il MiB e arrotonda cumulativamente CPU e attesa a µs interi per chiamata. Accorpa gli IRQ e i completamenti di una richiesta applicativa. Questa approssimazione può creare code artificiali con READ grandi. Perde interleaving per porta, granularità dei risvegli, attività DMA simultanea alla CPU e dipendenze fra pagine. Il prezzo di una richiesta da 64 KiB è un sedicesimo del MiB. Nessuna stima di seek reale, NCQ, cache hit, read-ahead, costo di submit del filesystem, coda dinamica interna MD o limite di velocità del kernel. Il bus contende solo con gli altri utenti esplicitamente inviati a `dma`.

## Quale lavoro cambia fra CPU, polling e seconda richiesta?

RAID5 sano a tre membri è un'estrapolazione. Si legge un solo membro per dato e si attendono tre MiB per controllare un MiB di P. Si separano servizio disco e calcolo successivo. Lo storico X1D su tre loop in RAM riporta 7.808 settori per membro su 8.192 logici, senza vincolare il traffico di dischi reali.

Il [riduttore nativo](../qk01/mem03/closure/native.py) controlla l'impronta di `qd.json`. Si fissa la seconda delle tre rotazioni isolate X0D a 4 KiB per ogni alternativa. La [partizione MEM-03](../qk01/mem03/model.py) attribuisce per ipotesi il 10% dell'intervallo invio→callback all'host, metà all'invio e metà alla callback. Mapping, preparazione, rilascio e residuo gravano sull'host. Non si aggiungono tick del produttore o tempi cumulati di drenaggio. Il calcolo usa 256 pagine per MiB e un motore seriale.

| Alternativa | Interpretazione |
|---|---|
| `raid5`, `raid5-0011` | CPU sincrona, velocità ipotetica quadrupla rispetto al ciclo scalare come nella [sensibilità originale](../qk01/mem03/closure/handoff.py). Nessun ripristino artificiale della pagina della sonda. H3 ha già Async TX DMA disabilitato. 0011 cambia il percorso su X1D e resta archiviata su H3. |
| `raid5-qd1`, `raid5-qd2` | Una o due prenotazioni per ondata. Attendere tutte le callback prima di liberare le mappature. `xor_engine_us` misura il servizio simulato complessivo. Solo la parte oltre `xor_overlap_us` entra in `dma_us` e nell'attesa. Il modello aggregato anticipa la preparazione, poi addebita il residuo di completamento su task. Il motore esposto non rappresenta una misura di occupazione fisica. |
| `raid5-poll` | Estremo QD1 che sposta tutta l'attesa XOR a CPU mantenendo la durata isolata. La quota effettiva di polling rimane ignota. |
| `raid5-s1` | Controllo negativo sullo storage. S1 direct evita una raccolta nel percorso SMB firmato. Mantiene invariati i costi MD. Il flag indica il contrasto, senza attribuire uno sconto di CPU o alterare il provider. |

Nel [check Linux X1D](../qk01/mem03/kernel/COMPLETIONS.md) manca XOR_VAL. Il chiamante attende la XOR. Il tasklet dopo IRQ o il polling possono raccogliere un descrittore. La visibilità dipende dall'ultimo rilascio. Seguono scansione degli zeri e callback MD, quindi rilascio della stripe. Il worker già attivo può proseguire senza un nuovo risveglio. QD2 è un controfattuale della sonda a destinazione separata. Il calendario non presume un risveglio per IRQ. Per discriminare servono sullo stesso clock durata del polling, risultati raccolti per ingresso, passaggi da lista vuota e ripresa effettiva di raid5d.

## Riscontri che limitano il trasferimento

`historical_controls()` verifica le impronte separatamente dai prezzi. Nessun aggiornamento dai risultati del lettore.

- [X0D a 4 KiB](../../../wiki/docs/testing/evidence/mem03-close/native-v1/result.json) ha perso il 21,08% mediano di unità lette a 500 ms con DMA QD1 contro arm4regs/do_3. [QD2 rispetto a QD1](../../../wiki/docs/testing/evidence/mem03-close/v1/measured.json) dà +0,262% e +4,827% a 16 e 256 KiB, sotto il 5% richiesto. Resta l'inversione in una rotazione a 16 KiB.
- [X1D e 0011](../../../wiki/docs/testing/evidence/qk01/mem03-xor-turn-v1/check.json) mostrano IRQ26 da 1.024 a zero nel check con selezione CPU. Mancano costo di polling e vantaggio per il lettore. [S1 direct su host](../../../wiki/docs/testing/evidence/mem03-close/v1/host.json) evita 50.521.072 B di raccolta su 49 MiB con sei READ da 8 MiB e una da 1 MiB. [Sei metriche oltre soglia nel controllo A/A](../../../wiki/docs/testing/evidence/mem03-close/v1/stock.json) sospendono il trasferimento ai servizi.
- [SATA-01B e 94](../../../wiki/docs/testing/eth06-f6.md) attestano quattro porte 7042 e due SoC enumerate con le due LAN. Il [riferimento 96](https://github.com/LoreXaI/Revival-OS/blob/a10ad8e6b058a84cb33755b7400c7bc6ce863b56/wiki/docs/testing/p4.md) ha GE1 scollegata al ritorno. L'assegnazione al 7042 è un'ipotesi del profilo. Restano aperti inventario fisico dei ruoli, prese eSATA, baie e LED. Il [replay a sei porte](../qk01/SIX_PORTS.md) isola la topologia. Qui si assumono dischi già attivi. [SATA-02](../../../wiki/docs/testing/eth06.md) distingue ultima conferma ed esito incerto della sonda. I 75 s inclusivi vincolano il recupero della transizione con nuova conferma coerente, senza definire una latenza di risveglio.

Per SCHED-01 confrontare a pari offerta pause di consegna, richieste complete e MiB di controllo ritirati allo stesso orizzonte. Per MEM-04 resta da isolare la contesa con memoria e CESA. Riaprire l'ordinamento fra profili solo con lavoro per membro, tempi di completamento e progresso concorrente indipendenti sulla stessa configurazione. Il ritorno al controllo è la selezione di `raid1` o `ram`. Nessuna mutazione del firmware.
