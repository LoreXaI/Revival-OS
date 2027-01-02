# Quanto costa delegare la finestra a Linux?

Su Kirkwood H3, NG e NE eliminano il campo di credito e ricompilano anche `mm/fadvise.c`. **NE risparmia 84 byte rispetto a E256 e aggiunge 16 byte rispetto alla candidata G512** sul totale dei due oggetti. Al rinnovo ordinario NE attraversa una posizione A32 in più rispetto a E256. Il minor costo di decisione nella sequenza ideale deriva dagli ingressi più precoci, con più anticipo potenzialmente inutilizzato sulle letture interrotte. La convenienza dipende dalla domanda.

## Oggetti senza sonde

Si parte dal kernel di riferimento G512 e dalle sue ricette Kbuild. Linux indica la stessa composizione H3 privata della sola patch GROW. NG e NE usano `file_ra_state` originale e finestra 128 con residuo di 32 e 64 pagine rispettivamente. Il controllo assembla i delta sulla base G512 e li confronta col delta completo rispetto a Linux. La dipendenza emessa dal compilatore deve individuare il solo `linux/fs.h` della variante.

| Variante | readahead.o text | fadvise.o text | Totale text | Delta G512 | B condizionali statici |
|---|---:|---:|---:|---:|---:|
| Linux | 2707 | 860 | 3567 | −721 | 64 |
| G512 | 3420 | 868 | 4288 | 0 | 97 |
| E256 | 3520 | 868 | 4388 | +100 | 101 |
| NG | 3456 | 860 | 4316 | +28 | 96 |
| NE | 3444 | 860 | 4304 | +16 | 96 |

Unità in byte secondo GNU size, inclusi i dati di sola lettura classificati in text. Su tutti i profili, 52 byte data e zero BSS. Per G512 i due oggetti sono identici agli originali. Per NG e NE la ricompilazione di readahead.o con l'header ripristinato coincide con quella isolata di `growfinal.native`. Le asserzioni separate verificano `sizeof(struct file_ra_state) == 32`, `prev_pos` a offset 24 e `file.f_ra` a 88. Il credito occupava quattro byte di allineamento. Rimuoverlo non libera RAM per apertura. Nessuna deduzione sulla compatibilità di moduli esterni o sulla dimensione dell'immagine compressa.

## Percorsi di decisione

Si riusano le condizioni di [COST.md](COST.md), compreso il veto VM e il controllo con `prev_pos` arretrato di 64 pagine prima dell'ingresso. Il conteggio ora include anche le nove posizioni di `page_cache_ra_order` quando questo viene eseguito. Solo le concessioni larghe di G512 ed E256 lo saltano. La chiamata a `do_page_cache_ra` è conteggiata, il corpo è escluso per tutti. Le altre chiamate salvo `grow512` sono conteggiate al sito. I predicati veri sono identificati per indirizzo su cinque disassemblati con digest fissato. Le posizioni attraversate includono istruzioni condizionali con predicato falso.

| Evento | Linux | G512 | E256 | NG | NE |
|---|---:|---:|---:|---:|---:|
| S0 a pagina zero | 65 | 66 | 66 | 65 | 65 |
| A a pagina 16, primo residuo di 16 | 64 | 116 | 122 | 86 | 83 |
| C prima della soglia | — | 145 | 148 | — | — |
| Prima concessione larga | — | 182 | 193 | 200 | 197 |
| Rinnovo a regime | 64 | 182 | 193 | 195 | 194 |
| Veto VM a regime | — | 213 | 231 | 220 | 219 |
| Veto per prev_pos | — | 129 | 136 | 137 | 134 |
| Altro dispositivo, marcatore 32/32 | — | 87 | 93 | 104 | 101 |
| Somma ideale 264 MiB | 135233 | 109014 | 114860 | 103116 | 102583 |

La sequenza ideale parte a zero, prosegue per 67.584 pagine su un file più lungo, con tratti da 16 pagine, senza gare, pagine già presenti o marcatori persi. Dopo S0 e A, Linux incontra 2.111 marcatori da pagina 32 a passo 32. G512 ed E256 maturano su 128 eventi C e concedono 496 finestre da pagina 4.128. NG e NE concedono 528 finestre da pagina 32. Il secondo marcatore arriva a pagina 160 per NG e 128 per NE, poi a passo 128. Il conteggio dipende dalla fase. [GOALS.md](GOALS.md) considera anche altri primi marcatori e arresti parziali. Nessun dato di questa tabella misura cicli fisici, CPU dell'intero servizio o numero di BIO.

## Limite della forma nativa

Una lettura sincrona da 128 pagine con `ra_pages=32` e `io_pages>=128` può creare la forma 128/64 senza alcuna concessione speciale. La lettura buffered da 512 KiB a pagina zero basta come controesempio se il marcatore è formato. Alla pagina 64, nella stessa lettura, `filemap_readahead` chiama il percorso asincrono con 128 − 64 = 64 pagine residue. La richiesta supera 32 e nega la concessione. Su ext4 md0 NE riconosce comunque la forma larga e limita la finestra successiva a 32 pagine. Linux, G512, E256 e NG conservano 128 tramite il massimo nativo. Per riprodurre questo confronto scalare usare `page_cache_sync_ra` con indice zero e richiesta 128 e poi `page_cache_async_ra` con indice 64, ordine zero e richiesta 64. In tutti i casi la nuova finestra inizia a 128. Resta da attestare la geometria del BDI sul banco. Il veto è ora circoscritto al dispositivo e al filesystem. Restano distinti il rischio di contrazione di una finestra di origine diversa e la correttezza dei dati. Conservare il controllo `prev_pos` per evitare l'estensione da un salto diretto verso un marcatore lontano.

Il controllo [alias.py](alias.py) compila sull'host le funzioni reali di crescita, calcolo dei limiti e decisione sincrona e asincrona. Per ogni oggetto esegue 15 combinazioni di domanda da 64, 128 o 256 pagine e `io_pages` da 32, 64, 127, 128 o 256, più due controlli su dispositivo o filesystem diverso. **Tre differenze di NE** rispetto a Linux, per coppie domanda e limite di 128/128, 128/256 e 256/128. In tutte e tre la forma iniziale è 128/64 e il rientro è a 32/32. NG, G512 ed E256 coincidono con Linux su 17/17 casi. Il test assume lettura da pagina zero, fredda, contigua e marcatore consegnato. Non simula allocazioni, I/O o worker.

Per ciascuna delle due varianti native si verificano anche 24 condizioni dopo una prima concessione. A titolo di esempio, un `ra_pages` ridotto da 32 a 8 come dopo EIO fa rientrare a 8/8 anche se la richiesta corrente è 16. Writeback, congestione o disabilitazione fermano l'emissione. Scrittore, mapping scrivibile, degrado, recovery, EOF insufficiente e pressione senza cache pulita ritirano la crescita. La prova inietta i valori delle guardie, senza generare guasti o eseguire il driver MD. I vettori del JSON sono descritti dai campi `targets`, `probes` e `guards`. Le quantità di lettura sono in pagine da 4 KiB.

## Replay

Da `tools/kirkwood-sim`, con `R` radice principale e `N` deposito della campagna contenente `arm.json` prodotto da `growfinal.native objects`, scegliere una nuova directory di lavoro in `OUT`. Occorrono i sorgenti, gli oggetti e la toolchain della build privata `grow512-191/build/target2`.

```sh
nice -n 19 python3 -B -m growfinal.native_cost "$R" "$N/arm.json" "$OUT" > "$OUT.json"
nice -n 19 python3 -B -m growfinal.alias "$OUT" "$OUT.json" > "$OUT-alias.json"
```

Il JSON contiene impronte delle sorgenti, degli oggetti e dei disassemblati, predicati veri in conteggio, chiamate e pesi della somma. Un cambiamento delle istruzioni richiede una nuova lettura degli indirizzi. Il replay non richiede un guest.
