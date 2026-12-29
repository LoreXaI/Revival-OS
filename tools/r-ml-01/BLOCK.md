# RAID1 · Cosa cambia a 128 e 256 KiB?

**Il solo aumento di `RESYNC_BLOCK_SIZE` cambia insieme dose, frequenza di controllo, riserva di memoria e granularità dei mismatch.** Audit statico sul guest REF ARM926 Linux 6.12.119 con 0008 e 0009, pagine da 4 KiB, due membri. Le taglie maggiori sono ipotesi per immagini usa e getta. Il confronto C4 rimane separato. Nessuna qualifica della candidata o dei percorsi di recupero deriva da questa ispezione.

## Riproduzione

Dalla radice del ramo `python3 -B tools/r-ml-01/context.py --linux "$L"` controlla impronte della configurazione e dei sorgenti di riferimento in `$L` ([inventario](CONTEXT.md)). Nello stesso albero verificare anche gli ingressi seguenti prima delle modifiche.

```sh
(cd "$L" && sha256sum -c - <<'SUMS'
8dc5d835ab007bc2d36ca02206a3e371b4b8693af88ec2f5c39656591dfe7b0c  drivers/md/raid1-10.c
b14f1b9bec6e9f36cf2f1f86b5028508679af24ad8071291e4acf847edd5efae  drivers/md/raid10.c
8e452b82549ddc57d55e66ca5e7cc78af9e9643a2c4932a34cd3a608dda4e272  drivers/md/md-bitmap.c
6a4a31885ba9d6ce74dbbd0ef518c8177ae8477cb7098121ebe177b17927924b  arch/arm/include/asm/thread_info.h
SUMS
)
```

| Unità massima (KiB) | Settori | Pagine | Invii pieni per raggiungere 256 KiB in assenza di completamenti | Riserva dati iniziale (MiB) | Array `page_len` (B) | Ultima richiesta su 130.944 settori |
|---:|---:|---:|---:|---:|---:|---:|
| 64 | 128 | 16 | 4 | 8 | 64 | 64 KiB, 1.023 piene |
| 128 | 256 | 32 | 2 | 16 | 128 | 64 KiB dopo 511 piene |
| 256 | 512 | 64 | 1 | 32 | 256 | 192 KiB dopo 255 piene |

I conteggi presuppongono inizio a zero, salute completa, nessun altro taglio. `raid1-10.c:3–4` è incluso da `raid1.c:51` e `raid10.c:79`. Per una variante privata limitare la sostituzione alla compilazione di RAID1, prima della definizione di `struct resync_pages`. Una ridefinizione tardiva può rendere incoerenti dimensioni degli array e cicli. La macro da sola investe anche repair e recovery di RAID1. Prima di ogni trasferimento servirebbe isolamento esplicito al check sano, inclusa la gestione del pool.

## Quanto costa il cambio di unità?

* `raid1.c:138–238,2745–2754,3132`. Il minimo del pool è 32 elementi. Nel check esplicito sono riservate pagine distinte per ciascuno dei quattro slot, incluse le posizioni di sostituzione. Quindi 32 × 4 × unità, al netto di strutture, vettori BIO e altre allocazioni. La riserva non è il picco né il numero di comandi sui membri. Il controllo a memoria costante richiede un esperimento distinto. Ridurre `RESYNC_DEPTH` cambia anche il limite in `raise_barrier` e la finestra cluster.
* `raid1.c:2307` usa un array automatico di interi. Su ARM32 il suo ingombro nominale aumenta di 192 B fra i due estremi. Il guest ha stack di 8 KiB, KASAN spento e `CONFIG_FRAME_WARN=1024`. Verificare frame compilati e catena attiva di `raid1d`, inclusi percorsi di errore, prima di concludere sul margine. I puntatori alle pagine di `resync_pages` sono invece nel pool. Le 64 pagine massime rientrano nei 256 vettori di `include/linux/bio.h`. Limiti e split a valle vanno misurati.
* `md.c:8770–8801,9318,9379–9455`. La finestra è 256 settori, la soglia 0009 è 512 settori pendenti. MD valuta dopo la chiamata e aggiorna la base al lavoro effettivamente emesso. Una singola unità da 256 KiB può oltrepassare la finestra senza un controllo intermedio. Restano i vincoli di velocità e l'uscita a fine dose. Distinguere accessi al rilevatore, drenaggi e unità pendenti. Per la distanza usare la differenza di settori logici ammessi divisa per due in KiB. L'indice storico `io_sectors/128` resta in multipli di 64 KiB e tronca le frazioni. Il riduttore v6 a 1.023 chiamate non valida queste nuove geometrie.

## Quali controlli discriminano una regressione?

1. **Confine e coda.** `raid1.c:560–577,2859–2883,2999–3041` limita il lavoro al confine successivo di 131.072 settori, alle transizioni badblock, a `resync_max` e alla fine del volume. Verificare intervalli consecutivi senza vuoti né sovrapposizioni, da un offset non multiplo dell'unità attraverso il confine e fino alla coda. Il caso 130.944 produce code di pagine intere. Per una frazione di pagina serve un caso separato compatibile col settore logico. `vcnt` arrotonda in alto e la [patch C4](../raid1-opt-01/C4.patch) usa il confronto nativo sulla lunghezza parziale.
2. **Bitmap e interruzione.** `md-bitmap.c:1807–1829` accumula almeno una pagina per chiamata. `raid1.c:2783–2859,3007–3039` può interrogare più chunk nello stesso invio. Conservare limiti, salti, fine e annullamento della sincronizzazione. Escludere inizialmente bitmap, cluster, array degradato e ricostruzione. Verificare separatamente confine di chunk, arresto in volo, ritorno a zero, rilascio del pool e riassemblaggio.
3. **Differenze e guasti.** `raid1.c:2255–2390` incrementa il contatore dell'intera estensione effettiva per ciascun secondario divergente. Due differenze nello stesso blocco possono quindi risultare in un solo incremento. Provare estremi delle vecchie unità, confine fra nuove, ultimo byte valido e byte esclusi dalla coda. Un mismatch leggibile in check non comporta riscrittura. Invece un errore di lettura può attivare la copia dal membro valido e una scrittura anche in check. Se tutte le copie falliscono, verificare interruzione ed esito del completamento. Controllare anche errore di scrittura, propagazione e risorse liberate (`raid1.c:2057–2110`). Usare esclusivamente copie sintetiche sacrificabili.
4. **Bilancio.** Confrontare prima a uguale dose, memoria disponibile iniziale e soglia in settori. Distinguere inizializzazione del pool, servizio e smaltimento finale. Riportare CPU per MiB logico, settori e operazioni per membro, attese sulla barriera, durata totale e latenza dei job. Il tempo del confronto C4 per singola pagina non determina il costo per richiesta né la continuità del servizio.
