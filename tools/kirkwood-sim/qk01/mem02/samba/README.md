# MEM-02 · quali copie restano nel TX Samba S1?

**H3/r5, TS-419P+, Linux 6.12.119.** Sul GET diagnostico da 49 MiB il modulo incrementale ha raccolto 51.380.784 B nel buffer di lavoro. In un prototipo sintetico si può presentare direttamente al consumatore ogni porzione già contigua dei dati. Si evitano 50.521.072 B di copie utente, il 98,33% della sola raccolta. Il tempo CPU risparmiato e l'effetto sul servizio restano da misurare.

## Perimetro e fonti

La [candidata d6d32868](https://github.com/LoreXaI/Revival-OS/tree/d6d3286878136ba77f5cbbb78daa9b6342ef4c23/buildroot/full-system/samba-s1) è il riferimento per i file C citati. La [qualifica S1](https://github.com/LoreXaI/Revival-OS/blob/d6d3286878136ba77f5cbbb78daa9b6342ef4c23/wiki/docs/testing/samba-s1.md) distingue la diagnostica strumentata, i tre GET autenticati sulla root d9cbf831 e l'avvio sulla 52406872. Le due root conservano lo stesso tx.so (SHA-256 8e979efb867a6430eae6d8446d8d56a198b241b48f587e336779e18721b49bbb). Solo la diagnostica isolata qui confrontata identifica il provider dei sette messaggi dati. L'avvio finale ha verificato la selezione del servizio senza GET.

- Samba 4.22.11 mantiene vivi i vettori fino allo svuotamento della coda TCP. Un READ cifrato singolo occupa 64 B di intestazione, 16 B di corpo e D byte di dati. Il transform di 52 B rimane separato. I 32 B autenticati a offset 20 vi sono già inclusi. Il buffer della lettura e le risposte in coda restano a carico di Samba. Il [dossier r4 sui buffer, righe 22–31](https://github.com/LoreXaI/Revival-OS/blob/138d4fc84636ec1a53ae347e3f36a475d4835ae0/docs/evidence/v1.91-rc1/smb-8m-memory.md#L22-L31) documenta anche il percorso GnuTLS 3.8.13 ordinario. La raccolta e ridistribuzione dell'intero messaggio nel temporaneo GnuTLS riguardano il percorso ordinario. S1 prende in carico i messaggi idonei prima di quel passaggio.
- `bridge.c:71–112,135–180` verifica la forma, copia i tre descrittori e 52 B di transform. M = D + 80 deve superare 131.072 B, dunque D minimo 130.993 B e massimo 8.388.608 B. Le altre guardie restano necessarie. I controlli piccoli sono fuori da questo conto.
- `tx.h:12–30`, `tx.c:19–52,381–440` delimitano una trasformazione sincrona sotto lock per processo. Per richiesta riuscita una sola malloc per il workspace da 122.912 B, di cui 32 per due campi e 122.880 per i lotti. Si inizializzano a zero i 16 B della catena. Prima di free si cancella tutto il workspace. Si azzerano anche le strutture di controllo delle operazioni e la coppia di descrittori. I 184 B della coppia nel replay con OFFLINE_CHECKS includono lo stato della fixture, assente in produzione.
- `format.h:11–35`, `tx.c:249–317`. Scrivendo R = M arrotondato a 16 B, la prima passata presenta R + 64 B in lotti da 122.880 B. Il prefisso comprende 14 B di riempimento a zero. Si copiano M byte dai vettori e si completano con 0–15 zeri. Della risposta di ciascun lotto si trattengono 16 B per la catena. La seconda passata prepara R + 16 B e aggiorna M byte nei vettori originali. Questo aggiornamento resta necessario. Il riempimento interno non aumenta i byte del file.
- `tx.c:78–191,223–246,349–410`. Due socket di base per richiesta. Per lotto una sequenza accept4, sendmsg, recv, close sul percorso riuscito. L'area di ricezione è privata. Gli errori dopo un tentativo di invio portano allo scarto e alla cancellazione dei vettori. La delega per mancata apertura iniziale richiede i dati ancora integri. Il prototipo non cambia né verifica queste garanzie.
- [Contabilità AF_ALG storica](https://github.com/LoreXaI/Revival-OS/blob/138d4fc84636ec1a53ae347e3f36a475d4835ae0/docs/evidence/v1.91-rc1/smb-close-backend.md#L207-L214). L'invio ordinario conserva la copia nelle pagine del kernel. I 122.880 B di S1 sono esattamente 30 pagine da 4 KiB, con copertura di 30 o 31 pagine per il buffer utente secondo la base. Il vecchio caso da D = 120 KiB aggiungeva overhead al lotto e aveva geometria diversa. Le pagine fisiche impegnate, il traffico DRAM, i descrittori DMA e la residenza restano ignoti.

## Bilancio della diagnostica fisica

Il file è suddiviso in sei READ pieni e un residuo, senza padding finale in entrambi i formati. I byte CBC ed ECB rappresentano le dimensioni logiche inviate per passata e restituite su successo. Le ultime due colonne sono derivate dal prototipo.

| D per risposta | M raccolti e altrettanti aggiornati | CBC, B | ECB, B | Lotti CBC + ECB | Copie piene evitabili | Coda evitabile, B |
|---:|---:|---:|---:|---:|---:|---:|
| 8.388.608 | 8.388.688 | 8.388.752 | 8.388.704 | 69 + 69 | 67 | 32.912 |
| 1.048.576 | 1.048.656 | 1.048.720 | 1.048.672 | 9 + 9 | 7 | 65.680 |
| Totale GET | 51.380.784 | 51.381.232 | 51.380.896 | 423 + 423 | 409 | 263.152 |

Le sette cancellazioni del workspace coprono in totale 860.384 B. I 102.762.128 B per direzione all'interfaccia AF_ALG descrivono lo stesso lavoro a un altro livello. Sommare questi contatori per stimare banda RAM produrrebbe un dato ingannevole.

## Controprova sintetica

`layout.c` confronta il contenuto consegnato a un consumatore sintetico con un riferimento contiguo. Non apre socket e non esegue crittografia. La copia finale nel consumatore è comune ai tre percorsi ed esclusa dal conteggio. Le allocazioni per l'oracolo, i riempimenti di verifica e le copie della fixture escludono l'uso del programma come benchmark.

1. Raccolta di ogni lotto nel temporaneo, come nella prima passata.
2. Un solo vettore per lotto. Per un intervallo interamente nel payload il consumatore riceve la vista contigua. Il primo lotto mantiene le copie da 64, 16 e 122.736 B. Anche un residuo con padding mantiene la copia. Sul GET diagnostico restano 859.712 B raccolti.
3. Vettori separati, fino a quattro nel primo lotto. Si elimina anche la raccolta residua al prezzo di gestire più segmenti.

**Prima scelta da verificare** è il secondo percorso. Preserva una sorgente per invio e l'area privata in ricezione. La [sensibilità](../sensitivity.py) considera i soli 409 blocchi interi, pari a 50.257.920 B. I 263.152 B delle code restano fuori dalla stima. Le prestazioni delle syscall, la gestione dei ritorni corti, il comportamento con cancellazioni e la corrispondenza delle risposte vanno verificati separatamente prima di proporre modifiche al servizio.

Il lotto pieno successivo al primo legge a `base_dati + 122736 + i × 122880`, con i da zero. Rispetto alla base vale −144 modulo 4096 e −16 modulo 64, con identico resto modulo 16. La destinazione è `malloc + 32`. L'indirizzo della destinazione mantiene il normale allineamento per parola. Il caso sperimentale di destinazione a +1 byte non rappresenta questa geometria. Le basi esatte su H3 non sono registrate. Misura minima futura su listener isolato con stesso carico e ordine alternato AB/BA, raccogliendo solo istogrammi dei resti modulo 64 e pagina, CPU del thread, fault e byte corretti per lotto. Ripetere senza sonde interne per il costo complessivo. Preservare il controllo del provider e separare i tempi di verifica del client.

## Riproduzione

Dalla directory corrente con una destinazione nuova esterna a Git impostata in D, compilatore C11 e Python 3.10 o successivo.

```sh
mkdir -p "$D"
TMPDIR="$D" cc -std=c11 -O2 -Wall -Wextra -Werror -pedantic layout.c -o "$D/layout"
"$D/layout" > "$D/layout.csv"
python3 -B verify.py "$D/layout.csv"
TMPDIR="$D" cc -std=c11 -O1 -g -fsanitize=address,undefined -fno-sanitize-recover=all layout.c -o "$D/san"
"$D/san" > "$D/san.csv"
cmp "$D/layout.csv" "$D/san.csv"
```

40 casi validati, con dieci lunghezze e quattro offset sintetici rispetto a pagina. CSV SHA-256 `2de0bca1e7f89ef6300de001ff7cfa3fa5e521467e064506b436240ef62c0b34`. Il verificatore rifiuta una riga mancante, duplicata o con conteggio alterato. Per la sola controverifica fisica aggiungere `--proof "$PROOF"` con la directory privata della sessione diagnostica H3 full-residual-01. Il verificatore controlla le impronte fissate di `result.json` e `S1/s1.csv` e riconcilia tutti i sette messaggi di dati escludendo 26 controlli. Senza archivio si verifica solo il modello sintetico. Nessuna taratura né modifica al firmware.
