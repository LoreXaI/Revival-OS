# Quanto lavoro si evita prima dello scheduler I/O?

**SCHED-01 · Riduzione retrospettiva DOM, da `8e69eaf`.** Nelle scansioni MEM-04 il produttore ha ottenuto **4.092 letture completate in meno su 8.196** cambiando un solo suggerimento al kernel. A pari contenuto la CPU di processo per MiB è scesa dell'8,32% sul totale delle scansioni e del 5,35% sul lavoro completo. Il vantaggio sulla regolarità dipende dalla finestra scelta. Resta ignota la quota di contesa evitabile sul TS-419P+ con servizi concorrenti.

[Quaderno ed estratti](sched01.md#domanda) · [P95 e page cache](sched01-cache.md) · [Percorso Linux](sched01-geometria.md) · [Produttori](sched01-produttori.md) · [Precedenti](sched01-precedenti.md) · [Inventario e ipotesi](sched01-mem04c.md)

## Cosa contano le 32 scansioni? {#scansioni}

**Misura storica.** Quattro avvii QEMU VersatilePB, ARM926 singolo, Linux 6.12.119, 96 o 192 MiB nominali, ext4 su secondo disco SCSI virtuale, rete assente. Nessun RAID1, motore EDMA o client concorrente lungo questo percorso. La composizione 96 è il riferimento competitivo sul NAS. Il numero 96 nella colonna RAM identifica invece i MiB assegnati al guest.

La riduzione confronta le quattro console con [l'estratto pubblico MEM-04](https://github.com/LoreXaI/Revival-OS/blob/fa55848/wiki/docs/testing/evidence/mem04/v1/storage.json), incluse le fasi fuori dal confronto. Le 192 fasi comprendono 160 letture di file o porzioni e 32 fasi di scrittura o verifica. Per ogni prova il [lettore originale](https://github.com/LoreXaI/Revival-OS/blob/fa55848/tools/kirkwood-sim/mem04/storage.c#L86-L132) riapre un file sintetico, verifica ogni blocco con `memcmp` e registra un intervallo ogni MiB. Il file di scansione parte con zero pagine residenti. Il limite di 128 KiB vale per la singola `read`, otto per MiB, 1.024 per scansione, 8.192 per politica.

**Ricalcolo da [scansioni.tsv](evidence/sched01/dom-v1/scansioni.tsv).** Ogni riga sotto riunisce otto scansioni. In ciascuna si leggono 262.144 settori di 512 B e si scrivono zero settori. Una riga vale quindi 1 GiB letto anche dal dispositivo virtuale. Per la velocità si dividono i MiB utili per la somma delle durate. CPU processo include confronto dei dati e gestione del file.

| Politica | Letture completate sdb | Fusioni sdb | KiB medi per lettura sdb | CPU processo ms/MiB | Tick occupati guest | MiB/s scansione |
|---|---:|---:|---:|---:|---:|---:|
| N · ordinaria senza chiamata esplicita | 8.196 | 0 | 127,94 | 7,591 | 823 | 126,97 |
| S · SEQUENTIAL all'apertura | 4.104 | 0 | 255,50 | 6,959 | 754 | 138,39 |
| R · NOREUSE all'apertura | 8.195 | 0 | 127,95 | 7,524 | 813 | 127,97 |
| D · DONTNEED su ogni MiB appena letto | 8.192 | 0 | 128,00 | 8,202 | 860 | 121,38 |

**Interpretazione.** I [primi tre campi di stat](https://docs.kernel.org/6.12/admin-guide/iostats.html) distinguono completamenti, merge riusciti e settori. Nel [codice delle fusioni](https://github.com/gregkh/linux/blob/v6.12.119/block/blk-merge.c#L830-L839) sono previste registrazioni sia fra richieste sia [all'aggiunta di un BIO](https://github.com/gregkh/linux/blob/v6.12.119/block/blk-merge.c#L1040-L1076). Il dispositivo registra fusioni fuori dalle scansioni, per esempio già una all'inizio della prima fase in ciascun avvio da 96 MiB. Durante le scansioni la variazione dei completamenti avviene **senza aumento delle fusioni contabilizzate**. Questo sostiene la formazione di unità più grandi a monte. Restano sconosciuti numero e taglie dei BIO originari, split e sequenza esatta delle richieste. Una media di 255,50 KiB non identifica la loro distribuzione.

### Dove si concentrano le eccezioni?

Il [suggerimento SEQUENTIAL](https://github.com/gregkh/linux/blob/v6.12.119/mm/fadvise.c#L72-L91) porta la finestra di quell'apertura al doppio del valore del dispositivo. Per il caso condizionale 128 → 256 KiB, una scansione interamente divisa in richieste di quella taglia darebbe 1.024 → 512 completamenti. **Sei S su otto** chiudono esattamente a 512. Le altre due, entrambe `later` a 96 MiB, ne hanno 515 e 517. Le due N dello stesso avvio ne hanno 1.024 ciascuna. Le sole N da 1.026 sono invece in `early` a 96 MiB. La finestra effettiva del guest non era campionata.

**Controllo indipendente della geometria.** Sulle [quattro immagini finali](evidence/sched01/dom-v1/estensioni.tsv) il file di scansione occupa sempre due extent ext4. Nelle prime tre immagini il confine è a 40 MiB, in `later/192` a 64 MiB con secondo extent collocato prima del primo sul disco virtuale. Inizi fisici, inizi logici e lunghezze sono multipli di 64 blocchi da 4 KiB. I due avvii a 96 MiB hanno la stessa mappa finale. Un confine fisso che spezzi sempre una finestra allineata da 256 KiB non spiega il residuo. Restano possibili finestre diverse o spostate, riempimenti parziali, vincoli sulla memoria o split. La mappa finale non osserva le decisioni in volo.

## Quanto sopravvive sul lavoro completo? {#continuita}

Ogni avvio contiene la sequenza `NSRDDRSN`. A parità di ordine e memoria confrontare gli indici 1 contro 0 e 6 contro 7. Le due coppie di ciascun avvio invertono l'ordine N/S. Il file da 24 MiB viene letto tre volte. In `early` due accessi precedono la scansione, in [`later`](https://github.com/LoreXaI/Revival-OS/blob/fa55848/tools/kirkwood-sim/mem04/storage/contrast.py) uno solo. Chiude la rilettura degli ultimi 8 MiB del file da 128. Si tratta di accessi seriali, utili per il riuso della cache. Gli avvii condivisi limitano l'indipendenza dei confronti.

| Confronto S rispetto a N | Scansione da 128 MiB | Cinque fasi da 208 MiB complessivi |
|---|---:|---:|
| Letture dispositivo sulle otto coppie | 8.196 → 4.104 | 10.116 → 6.024 |
| MiB dispositivo | 1.024 → 1.024 | 1.264 → 1.264 |
| CPU processo, variazione nelle coppie | −11,17…−4,54% | −7,28…−2,67% |
| Tick occupati del guest, variazione nelle coppie | −11,11…−4,08% | −6,29…−2,37% |
| Tempo nelle fasi, variazione nelle coppie | −10,91…−4,75% | −7,23…−2,82% |
| MiB/s utili sul totale, comprese le attese tra fasi | 126,97 → 138,39 | 120,27 → 126,14 |

Rimangono esattamente 1.920 letture fuori dalla scansione in entrambi i gruppi. Sul totale le cinque fasi passano da 7,143 a 6,761 ms di processo per MiB. Si recuperano 647,05 ms di processo nelle scansioni e 635,37 ms sul lavoro completo. La vicinanza identifica **dove si osserva il beneficio**. Dividendo il risparmio per i completamenti in meno si ottengono da 84,95 a 219,67 µs nelle singole coppie. Attribuire quel rapporto al costo di una richiesta ignorerebbe che cambiano insieme anticipazione, BIO, blocchi del lettore e servizio del dispositivo.

**Controesempio sulla latenza.** Primo MiB e mediana della scansione migliorano in 8/8. Il p95 si legge al rango superiore di 0,95 × numero di passi, separatamente per finestra. Si riproducono gli [otto confronti PHY-01](https://github.com/LoreXaI/Revival-OS/blob/fa55848/wiki/docs/testing/evidence/phy01/v1/memory.json) e si aggiunge il calcolo intermedio sui 208 passi ripartendo dal tempo iniziale di ciascuna fase.

| Coppie con p95 peggiore in S | Scansione, 128 passi | Cinque fasi, 208 passi interni | 208 passi con gli intervalli fra fasi |
|---|---:|---:|---:|
| 96 MiB | 0/4 | 0/4 | 0/4 |
| 192 MiB | 2/4 | 3/4 | 4/4 |
| Totale | 2/8 | 3/8 | 4/8 |

In `later/192`, coppia 1 contro 0, il p95 delle cinque fasi passa da 7,655 a 7,488 ms. Reintegrando gli intervalli fra fasi passa da 7,680 a 7,694 ms. Questi intervalli includono chiusura, fotografie di CPU, disco, memoria e residenza, più la transizione alla fase successiva. La [localizzazione per fase](sched01-cache.md#rango) ridimensiona il 4/4 a 192 MiB. Il segno può cambiare per il solo perimetro statistico. Il massimo **interno** della scansione nella coppia 6 contro 7 dello stesso avvio sale da 7,882 a 12,460 ms. Anche togliendo i bordi resta una coda da spiegare. Il raggruppamento a 192 MiB è retrospettivo, con due avvii per taglia, senza controllo del carico host. Nessuna causalità assegnata alla RAM.

**Controllo sulla cache.** In `later/96` N e S lasciano zero pagine del file condiviso subito dopo la scansione. D ne conserva 6.144, ma perde tutta la coda da rileggere. Il totale scende così da 176 a 160 MiB dispositivo. Negli altri sei confronti D contro N sale da 152 a 160 MiB. Eliminare la residenza della scansione non è sempre produttivo. R lascia invariato il volume. Il [percorso buffered](sched01-geometria.md) aiuta a capire perché R non faccia il lavoro di S.

## Come cambia la priorità di DEP-03? {#merge}

| Fonte ricontata | Evidenza | Domanda rimasta aperta |
|---|---|---|
| [ReadyMedia RC25](evidence/sched01/dep-v1/media.tsv) | 25 sessioni, 43.161 letture MD e zero fusioni su MD. Sui membri 31.776 + 11.368 completamenti e 13 + 4 fusioni | Una fusione per sessione con streaming, anche senza scanner. Mancano candidati scartati e loro priorità |
| [Laboratorio I/O](evidence/sched01/dep-v1/lettori.tsv) | 36 finestre, 38.936 letture MD e 38.717 sul membro attivo, 219 fusioni su quel membro | Lettore diretto casuale da 4 KiB, fondo a tempo o dose. Differenze di domanda e di compresenza |
| [ARM926 con debugger](evidence/sched01/dep-v1/gdb.tsv) | 113 ricerche e inserimenti, 104 coppie consecutive interne adiacenti e omogenee per priorità | Nessuna coppia mista. Il debugger altera la temporizzazione |
| [QK-01](evidence/sched01/dep-v1/adiacenza.tsv) | 3.404 operazioni, incluse 132 flush. 3.198 coppie adiacenti fra 3.272 operazioni dati, zero sovrapposizioni nel backend serializzato per membro | L'osservazione arriva dopo i merge. Le coppie includono accessi ripetuti |
| MEM-04 | Stessi byte richiesti e letti, stesse `read`, nessuna fusione nella finestra, diversa geometria media | Quanto sopravvive con lettori misti e limiti del RAID fisico? |

**Decisione.** Per scansioni sequenziali dare precedenza alla geometria nel produttore e al riuso della cache. [DEP-03](sched01-raid.md) resta secondaria e aperta per produttori misti. Riportarla in primo piano solo se ricorrono coppie pendenti sulla stessa coda, adiacenti e altrimenti compatibili, separate dal solo campo di priorità, con effetto misurabile su richieste/MiB e CPU. Non dividere i merge riusciti per tutte le letture per stimare quell'occasione. Nessun cambiamento a priorità o scheduler.

## Come ripetere soltanto la riduzione? {#riproduzione}

Da un clone con il commit del simulatore, senza avviare QEMU, dalla radice del ramo SCHED-01. Il file di ingresso pubblico è identificato per SHA-256 nel [riduttore](evidence/sched01/dom-v1/riduci.py).

```sh
d=wiki/docs/testing/evidence/sched01/dom-v1
tmp=$(mktemp -d)
git show fa5584868267a878c435308a48194b7b20d2193d:wiki/docs/testing/evidence/mem04/v1/storage.json > "$tmp/storage.json"
python3 -B "$d/riduci.py" "$tmp/storage.json" > "$tmp/scansioni.tsv"
cmp "$d/scansioni.tsv" "$tmp/scansioni.tsv"
(cd "$d" && sha256sum -c SHA256SUMS.txt)
```

Il secondo argomento facoltativo di `riduci.py` è la cartella storica privata `storage` di MEM-04. Verifica anche le impronte delle quattro immagini e rilegge le console campo per campo. Per gli extent serve la stessa copia privata, usando `debugfs -R 'extents /scan'` su ciascun file `scratch.ext4` senza opzione di scrittura. Il [manifesto](evidence/sched01/dom-v1/manifest.json) distingue i due livelli di verifica.
