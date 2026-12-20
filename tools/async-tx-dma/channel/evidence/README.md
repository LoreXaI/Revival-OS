# XOR-DMA-01 · evidenza canonica della selezione

Acquisizione sulla coppia LCD Linux 6.12.119 OFF/ON. Ricetta [5ebb51e5](https://github.com/LoreXaI/Revival-OS/tree/5ebb51e5f42e3919e8d7ec74b72ef235646bba0c/tools/async-tx-dma/channel). Il primo controllo del preprocessato riconosceva anche il suffisso di `async_dma_find_channel` come se fosse la funzione `dma_find_channel` ed è stato scartato. La ricetta registrata richiede l'identificatore intero. Ripetendo il [runner](../run.py) dalla copia pulita del sottoalbero esportato con `git archive`, a parità dei due alberi ARM, si ottengono i cinque file seguenti identici byte per byte. La replica concerne acquisizione e test degli estratti. Le build ARM sono ingressi condivisi.

| File | Contenuto | SHA-256 |
|---|---|---|
| [OFF.arm.txt](OFF.arm.txt) | Preprocessato e disassemblato del selettore e dell'inizializzazione OFF | `897974123c74788169236eb4065dd7dd843cacd0ea9ef85b7ec3c7c5ca4eb64e` |
| [ON.arm.txt](ON.arm.txt) | Preprocessato e disassemblato del selettore e dell'inizializzazione ON | `ad670d2702659c0a27e2b32fa19d7dd8be414404239e275531800dd734438b8f` |
| [OFF.tsv](OFF.tsv) | 42 casi host, tutti con esito ordinario | `54c19f798d886838d2b28c91a9e59e204f8565c3303779f7b544eb8ad9548745` |
| [ON.tsv](ON.tsv) | 42 casi host, 40 ordinari e due arresti attesi | `d0cb453688d2e0b517765184ac686acaea3409d1336ccbd15c046cbd59ad5642` |
| [report.json](report.json) | Configurazioni, sorgenti, chiamate, casi, digest e arresti | `636558f279c6881c9fd5029a6c90b752feebb8c0b6cb145168b1af19e0f83d02` |

La [matrice per operazione e i limiti](../README.md#matrice-per-operazione) separano le condizioni funzionali dalla selezione delle operazioni idonee. I conteggi TSV sono assoluti per invocazione della fixture. La colonna `lookups` misura gli accessi alla tabella di CPU. `unmap_requests` conta le richieste di record per gestire le mappature, incluso il caso di esaurimento. `maps` e `model_unmaps` misurano il bilancio logico. `refusals` si riferisce ai soli slot rifiutati dal sostituto. `submitted`, `done` e `failed` contano descrittori. `callbacks` e `waits` contano invocazioni. `CPU_*` conta chiamate alle primitive software sostitutive. L'iniezione di rifiuto persistente esegue un teardown artificiale dopo l'arresto. L'errore parziale non dimostra recupero.

Il dominio è una CPU logica, pagine di 4 KiB, provider sintetico e priorità di dipendenza di Async TX. La prova non include tempo reale, consumo CPU, DMA reale, concorrenza, avvio di un'immagine, qualifica del log PPL o funzionamento sul NAS. Nessun dato di training. Per il confronto con l'estratto pubblico usare `summary.py` come [descritto nella ricetta](../README.md#riproduzione) con `acquisition_sha=5ebb51e5f42e3919e8d7ec74b72ef235646bba0c`. SHA-256 dell'estratto con 17 casi per profilo `71879d80dac7c5fbe16fd976a783f9e9d9a48e4a5b2c499d582f62d8d048aed5`.
