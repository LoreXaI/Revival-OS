# Come ritrovare i risultati della 1.91?

**CONSOLIDAMENTO-02 · 30 dicembre 2026.** La [candidata](laboratorio.md#opt-01) conserva LDMIA-U, CTR, MC-14 e il Device Tree H3-01B. I laboratori attivi riguardano simulazione, manutenzione e diagnostica. Dopo la verifica degli archivi sono rimasti sei rami remoti su dodici. Le sei linee concluse si recuperano per tag o per commit. La [stabile 1.90](v1.90.md) rimane separata.

[Registro delle prove](laboratorio.md) · [Priorità e limiti](opportunita.md) · [Riproduzione](#archivi)

## Quali rami permettono di ricostruire la 1.91?

La fotografia iniziale comprende dodici punte pubblicate il 30 dicembre 2026 o già presenti a quella data. La colonna **Esclusivi** conta i commit irraggiungibili dalle altre undici punte. **Fuori candidata** conta quelli assenti dalla storia di `4734d02`, anche se condivisi con un altro ramo. Lo zero su R-ML-01 e RAID1-OPT-01 dipende dalla discendenza dei rispettivi rami 02. La colonna **Percorsi** conta i nomi cambiati dalla base comune con la candidata, con le rinomine contate come rimozione e aggiunta.

| Ramo iniziale | Punta | Esclusivi | Fuori candidata | Percorsi | Destinazione e motivo |
| --- | --- | ---: | ---: | ---: | --- |
| `main` | `55dcc62` | 15 | 15 | 70 | Guida ufficiale, registro e metodo |
| `maintenance/1.90` | `64534cf` | 1 | 1 | 4 | Stabile invariata |
| `candidate/1.91` | `4734d02` | 3 | 0 | 0 | Integrazione e qualifiche della versione standalone |
| `experimental/kirkwood-sim` | `e6eb483` | 383 | 383 | 2772 | Laboratorio permanente, profili storici e controlli QK-01 |
| `experimental/sched-01` | `2c5585b` | 3 | 3 | 38 | Confronto della manutenzione con LDMIA-U e decisione sulla necessità di un coordinatore |
| `experimental/phy01-diag` | `01728f3` | 11 | 11 | 62 | Decoder e controlli S5/S7. Kit offline non firmato, basato su `c2d0cab`. Verificare nuovamente i punti di misura prima di una futura build |
| `experimental/dashboard-191` | `8b29e06` | 0 | 0 | 0 | Archivio. La candidata include la storia e l'intera preparazione SATA-02 |
| `experimental/opt-01-c` | `88904b0` | 6 | 6 | 124 | Archivio. CTR e MC-14 integrati. Conservare U4/U8, S1-PIPE, OBJ e BIOCACHE per il confronto dei costi |
| `experimental/raid1-opt-01` | `b79d163` | 0 | 40 | 233 | Archivio. REF, BITMAP, C4, LDMIA e tentativi SMB esclusi |
| `experimental/raid1-opt-02` | `11f62d7` | 20 | 60 | 341 | Archivio. Riuso integrato, R ancora sperimentale, controlli delle acquisizioni e del rientro |
| `experimental/r-ml-01` | `877b5ef` | 0 | 30 | 276 | Archivio. Selezione a singolo segnale insufficiente e limiti del riuso sotto contesa |
| `experimental/r-ml-02` | `bfaff82` | 7 | 37 | 385 | Archivio. Pause sui dischi virtuali, controllo a pari velocità e kit RAM2 |

La chiusura ha rimosso insieme i sei riferimenti remoti previsti, poi quelli locali. Nessuna riscrittura di storia. Le directory di lavoro storiche sono conservate sui commit originari. Dopo la chiusura la verifica di 12 punte e 6 tag ha dato lo stesso esito dalla radice, dalla directory degli allegati e dal repository di recupero.

Per ciascun ramo archiviato, anteporre `archive/191-02/` al nome intero del ramo. Il tag annotato conserva anche la revisione dei collegamenti della wiki. Per la riproduzione esatta dei risultati usare il commit della colonna **Punta**. In un clone completo `git show archive/191-02/experimental/r-ml-02:wiki/docs/testing/r-ml-02.md` recupera per esempio la guida R-ML-02. Le riduzioni sugli estratti pubblici sono distinte dalle ricostruzioni che richiedono gli ingressi privati di laboratorio.

Il confronto Git per patch intera (`git cherry`, esclusi i merge) non trova duplicati rispetto alla candidata. Una singola parte di un esperimento può comunque essere presente. Le patch LDMIA, U e MC-14 coincidono byte per byte con le patch Linux 0010, 0011 e `chunk-preload.patch` della candidata. Il delta di `format.h` rispetto ad `a8ee03e` coincide con S1-CTR tolte le intestazioni aggiunte da Git e il nome della funzione nella riga di contesto. L'albero `tools/dashboard-191/sata02` è identico nei due rami. Il controllo dei sei temi originari copre 198 voci SHA-256 in 32 indici. Misura l'integrità dei file pubblicati, lasciando a ciascun dossier i limiti delle prove.

### Quale materiale resta locale?

All’apertura erano presenti altre 42 punte locali. Nove erano raggiungibili dai dodici rami pubblicati e altre 17 da tag remoti. Le restanti 16 comprendono 46 commit senza riferimento remoto, di cui 13 con patch equivalente nella candidata. Conservare questi lavori separatamente. Fra i residui figurano il dossier sulla riconnessione di rete, le prove di ripresa rTorrent e un audit di QK. L’equivalenza del codice lascia aperta la verifica di note e strumenti. Il ripristino di Samba dopo cambio di indirizzo è coperto nel guest, la conferma fisica resta distinta.

I checkout storici usati come ingressi dei replay restano sui commit fissati. Le immagini personalizzate, le console integrali e i pacchetti di ripristino restano negli archivi privati. I tag pubblici recuperano codice, documentazione e dati filtrati.

## Quale riferimento usare per il simulatore e la diagnostica?

Il [profilo di identità](https://github.com/LoreXaI/Revival-OS/tree/8e61ed1618b9891e8da4d6809d1475f5d3bf1a5e/tools/kirkwood-sim/sched00/identity) collega gli alberi Git, le note dei moduli, il DTB e le impronte delle radici. Distinguere il riferimento fisico 96 `b4a5403a` dalla prima installazione `5bec08e6`, da LDMIA-U `2e6dee83` e da CTR con MC-14 `f831bdda`. La [ricetta di SATA-01-R](https://github.com/LoreXaI/Revival-OS/tree/8c18797d74b81813ff5fdf2dbec0e931226179e3/kernel/candidate-191) riproduce il DTB 01B servito. La fixture SMART cambia nei test della candidata, i programmi distribuiti restano identici.

Il comando `python3 -B sched00/identity/verify.py` da `tools/kirkwood-sim` verifica il profilo dopo la chiusura dei rami. DIAG v1 `9e3f6bfd` va conservata per i decoder e i replay. Un'indagine che richieda gli eventi interni di RAID1 con U imporrebbe prima l'allineamento di moduli, sonde, radici e rientro e la misura della perturbazione. Nessuna ricompilazione per leggere contatori già esposti.

## Quali conclusioni si possono trasferire?

| Tema | Fonti e decisione |
| --- | --- |
| Rete | [ETH-06](https://github.com/LoreXaI/Revival-OS/blob/e6eb48382773b84af0e2c61d062f452ffea8f821/wiki/docs/testing/eth06-coverage.md) e [F6](https://github.com/LoreXaI/Revival-OS/blob/e6eb48382773b84af0e2c61d062f452ffea8f821/wiki/docs/testing/eth06-f6.md) separano validazione, prove escluse e caratterizzazione di GE0 e GE1. Conservare il modello dei descrittori e le tracce TCP. Né un segmento osservato due volte né una pausa applicativa bastano a dimostrare la causa di una ritrasmissione. |
| Core e servizi | [SIM-07 e 07B](https://github.com/LoreXaI/Revival-OS/blob/e6eb48382773b84af0e2c61d062f452ffea8f821/wiki/docs/testing/sim07.md) e [07C](https://github.com/LoreXaI/Revival-OS/blob/e6eb48382773b84af0e2c61d062f452ffea8f821/wiki/docs/testing/sim07c.md) conservano errori di trasferimento, sospensioni e ipotesi sul recupero TCP. Il guest usa un MAC diverso e il modello dipende dai tempi di completamento. |
| Memoria | [QK-01](https://github.com/LoreXaI/Revival-OS/blob/e6eb48382773b84af0e2c61d062f452ffea8f821/wiki/docs/testing/qk01.md) raccoglie MEM-02 e MEM-03 dopo [MEM-01](https://github.com/LoreXaI/Revival-OS/tree/29214f170259a58575da8ffac3a038b355db3cd1/tools/kirkwood-sim/mem01), con geometrie DMA e cache. [MEM-03](https://github.com/LoreXaI/Revival-OS/blob/e6eb48382773b84af0e2c61d062f452ffea8f821/wiki/docs/testing/mem03-close.md), [04](https://github.com/LoreXaI/Revival-OS/blob/e6eb48382773b84af0e2c61d062f452ffea8f821/wiki/docs/testing/mem04.md), [04B](https://github.com/LoreXaI/Revival-OS/blob/e6eb48382773b84af0e2c61d062f452ffea8f821/wiki/docs/testing/mem04b.md) e [04C](https://github.com/LoreXaI/Revival-OS/blob/e6eb48382773b84af0e2c61d062f452ffea8f821/wiki/docs/testing/mem04c.md) separano costo delle copie, SKB, BIO, IRQ e completamenti. Il [limite PCIe](https://github.com/LoreXaI/Revival-OS/blob/e6eb48382773b84af0e2c61d062f452ffea8f821/wiki/docs/testing/mem04c-pcie.md) è 128 B di payload per il root port del banco. Nessun aumento proposto. |
| Controllo RAID | [PHY-01](https://github.com/LoreXaI/Revival-OS/blob/e6eb48382773b84af0e2c61d062f452ffea8f821/wiki/docs/testing/phy01.md), [SIM-08](https://github.com/LoreXaI/Revival-OS/blob/e6eb48382773b84af0e2c61d062f452ffea8f821/wiki/docs/testing/sim08.md) e [RAID1-OPT](laboratorio.md#raid1-191) conservano REF, BITMAP, C4, LDMIA, cessione R, riuso U, credito frazionario e adattivo. Mantenere separati ritmo libero, tetto impostato e avanzamento effettivo. Il ritardo del backend virtuale non motiva interventi sui timer globali. |
| Servizi e ARM | [OPT-01](laboratorio.md#opt-01) seleziona CTR e MC-14. Il [bilancio S1-PIPE](https://github.com/LoreXaI/Revival-OS/blob/88904b0a9c84b3db9324d6f8a63d82f862e3bf7b/wiki/docs/testing/opt-01-c.md) conserva anche U4, U8, OBJ e BIOCACHE. Ridurre istruzioni o allocazioni non assicura un beneficio al servizio. |
| SATA | [SATA-MV](https://github.com/LoreXaI/Revival-OS/blob/e6eb48382773b84af0e2c61d062f452ffea8f821/wiki/docs/testing/sata-mv.md) descrive il conflitto del riferimento r4. La 96 usa SATA-01B. La [preparazione SATA-02](https://github.com/LoreXaI/Revival-OS/blob/4734d020ddaf403c74d56a5a42178eb82eaf291a/tools/dashboard-191/sata02/README.md) riguarda le spie verdi del 7042. Due rifiuti prima dell’impulso lasciano aperta la mappa. La prova storica sui risvegli e le prese eSATA sono questioni diverse. |

### Quando ricostruire il firmware diagnostico?

Il [kit PHY-01-DIAG](https://github.com/LoreXaI/Revival-OS/blob/01728f3fee48c6d4e506a11a4c54e12a95b4410a/wiki/docs/testing/phy01-diag.md) resta operativo per la lettura delle prove precedenti. S5 osserva MD ed EDMA, S7 risvegli e lavoro differito. Le build storiche si riferiscono alla 96 e sono prive di firma per il banco. Prima di misurare con le sonde sulla candidata aggiornata, riprendere 0010/0011, verificare gli innesti sui moduli effettivi, i decoder, la perdita di eventi, il costo con sonde spente e attive e la coppia di ritorno. Riaprire solo se una decisione richiede tempi interni che i contatori nativi non distinguono.

### R-ML-03 · Le richieste più piccole con il riuso richiedono un'altra patch?

**Nessuna modifica aggiuntiva.** Sui due membri del RAID1 del Kirkwood, la media per lettura è scesa da 282,03 KiB con LDMIA-R a 202,56 KiB con LDMIA-R-U. Le medie degli otto intervalli per profilo occupano rispettivamente le fasce 255,64–357,33 e 193,93–233,52 KiB. Ogni profilo ha un solo check osservato, con intervalli dipendenti, velocità e regioni differenti. Il successivo campione ammesso U-02 amplia il confronto senza R. Si passa da 272,48 KiB con LDMIA a 217,04 con LDMIA-U, con fasce sovrapposte. In tutti e quattro i profili le letture più le fusioni sui due membri restano fra 31,98 e 32,03 per MiB logico.

Nel guest ARM926 a 256 MiB e 100 Hz, 16 check isolati su 32 fasi in quattro avvii mostrano 32.736 BIO da 64 KiB, 24.056 fusioni nel plug, 2 nel tentativo dello scheduler e 8.678 letture completate. La cessione condizionata non è intervenuta. Entrando in `sync_request` con almeno 31 unità attive, 1.479 dei 1.884 ingressi hanno osservato un solo completamento prima del ritorno. A limite nativo la media R → R-U è passata da 252,79 a 251,82 KiB e, in ordine inverso, da 245,21 a 233,83 KiB. Il guest non riproduce un calo della stessa entità del NAS. Mancano istanti di fusione e segmentazione fisica sul 7042. Rivalutare soltanto in presenza di una perdita ripetibile a velocità comparabile associata ai riavvii con un solo posto liberato.

Il replay usa i 16 intervalli di lavoro del guest in isolamento e i 32 intervalli del NAS. Nel JSON, `nas` riporta per ogni intervallo MiB logici, letture completate, fusioni e settori da 512 B, sommando i due membri. La media del profilo divide la somma dei settori per due e per la somma delle letture. Nel guest `sizes_64KiB` raggruppa le richieste da una a sei unità di 64 KiB. `limit_KiB_s` è il limite configurato. La serie concorrente resta fuori da questo estratto. Non si aggiungono misure sul NAS.

Con entrambi i file nella stessa cartella, `python3 -B rml03.py.txt` ricalcola il risultato offline. In un clone completo aggiungere `--git` per confrontare i quattro ingressi con [RAID1-OPT-02](https://github.com/LoreXaI/Revival-OS/tree/11f62d77d875f4bd9d5f309120771cd2bef9480f/wiki/docs/testing/evidence/raid1-opt-02). Il replay integrale del guest richiede le quattro console private. La modalità `--extract CARTELLA` rigenera il JSON pubblico da Git e dall'uscita sigillata di `reduce03.py` del deposito R-ML-03. Lo script conserva le impronte delle sorgenti e del manifesto privato.

## Come verificare l’archivio? {#archivi}

Il [censimento](evidence/consolidamento-02/v1/inventory.json) contiene i riferimenti esatti di partenza, le basi comuni, gli oggetti dei tag, i commit conservati e le impronte delle integrazioni. I sei tag sono stati scaricati in un repository vuoto, con verifica del grafo e degli oggetti tramite `git fsck --full`. La versione di ogni wiki all’archiviazione è stata generata nelle due edizioni con verifica dei collegamenti locali e confronto binario degli allegati.

Scaricare nella stessa cartella il [verificatore Git](evidence/consolidamento-02/v1/inventory.py.txt), i [dati R-ML-03](evidence/consolidamento-02/v1/rml03.json), il [riduttore](evidence/consolidamento-02/v1/rml03.py.txt), il [manifesto](evidence/consolidamento-02/v1/manifest.json) e le [impronte](evidence/consolidamento-02/v1/SHA256SUMS.txt), oltre al censimento. In un clone completo con i tag, dalla cartella degli allegati eseguire

```bash
sha256sum -c SHA256SUMS.txt
python3 -B inventory.py.txt --tags --verify inventory.json
python3 -B rml03.py.txt --git
```

Per ricostruire un laboratorio usare ad esempio `git worktree add --detach ../replay-raid archive/191-02/experimental/raid1-opt-02`. Le immagini del banco richiedono anche gli ingressi privati indicati nei dossier.
