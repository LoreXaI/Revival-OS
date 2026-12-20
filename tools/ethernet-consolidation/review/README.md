# Revisione indipendente di Ethernet e MEM-01

**Portare in review la serie C2 e le correzioni ETH-H.** Verificare R1 dopo ETH-H a parità di firmware, offerta e sonde. Finché manca quel confronto, il vantaggio netto dell'allocatore rimane ignoto. L'evidenza a favore di C2 riguarda in particolare gli IRQ per MiB con NFS libero. Il confronto con r4-firmware segnala anche una regressione di latenza della dashboard con offerta limitata.

## Decisioni e limiti delle prove

Nelle righe NAS le mediane confrontano tre finestre da 60 s per offerta e immagine. NFS 8 indica il limite di 8 MiB/s. Il traffico è soprattutto TX, con SMB cifrato. IRQ, poll e CPU usano come denominatore i MiB utili complessivi. Ogni p95 e p99 dashboard deriva da 20 richieste nella finestra, perciò il p99 equivale al massimo osservato. Le serie sono sequenziali. Il [ricalcolo](score.json) conserva intervalli e differenze appaiate.

| Decisione | Riferimento e modifica | Ambiente e denominatore | Effetto e dispersione | Controindicazione e verifica mancante |
|---|---|---|---|---|
| Conservare C2 in review | r4-firmware → C1 → C2 con C0 base | TS-419P+, 18 finestre, 360 risposte | NFS libero, IRQ/MiB 58,41 → 73,98 → 53,36 e CPU ms/MiB 41,98 → 42,92 → 41,91. C2 scende rispetto a C1 in 6/6 coppie per IRQ e poll/MiB. SMB libero resta 1,07 MiB/s | A NFS 8 la dashboard p95 peggiora in 3/3 coppie C2 contro r4, da 1,76 a 1,90 s nelle mediane. Ripetere a sonde assenti e ordine invertito. Verificare ingressi RX |
| Lasciare C0 in laboratorio | r4 OFF ricostruita → C0 base | NAS, primo confronto nelle due offerte | CPU/MiB −1,72% e −1,92%, con IRQ/MiB +10,5% a offerta libera | Ordine e ripetibilità irrisolti. La build C2 senza C0 ha bisogno di un controllo proprio |
| Mantenere RX/TX 250/0 µs | C2+C0, sei impostazioni complete e controllo 250/0 ripetuto | NAS, 42 finestre, 840 risposte | NFS libero, mediana IRQ/MiB del controllo da 54,27 a 68,02 e p99 da 2,77 a 2,33 s. TX 32 e 64 µs ricadono nell'intervallo degli IRQ. RX 125 raggiunge 76,85. SMB invariato | RX 64 sospeso per IRQ non gestiti. Primo 250/128 e primo controllo finale interrotti per guardia. Confronti successivi richiedono controlli intercalati |
| Separare la qualifica applicativa | Otto taglie READ su root r4 | QEMU ARM926, 78 GET da 16 MiB | 1.248 MiB verificati, zero timeout. Nessuna dispersione temporale trasferibile | NIC 8139cp. C2, CESA e IRQ Kirkwood assenti. Ripetere sul banco congelando provider e listener |
| Archiviare ML-01 | Fissa C2 contro albero e selettore ideale fra r4/C1/C2 | Simulazione, 144 valutazioni in ciascuna partizione di validazione e test, 16 tracce future per partizione | Risparmio ideale medio 0,001325% e 0%. Albero a 144 astensioni e 0% in entrambe | Un solo regime di test. Riaprire con spazio di scelta e margine teorico nuovi |
| Confermare i crediti correnti | C2 contro 384 terne di limiti | ML-02, 9 scenari di sviluppo, 4 di validazione e 5 riservati | Ideale 0,403%, 0,545%, 0,524%. L'albero eguaglia il terzo valore ma a NFS libero arriva a 138,56 µs per callback contro 89,36 e tetto 107,232 | Un caso escluso in validazione basta a scartare l'albero. La regola per poll raggiunge 44,93 µs contro tetto 34,18 su TX sostenuto. Necessari costi di decisione ed ETH-T0 |
| Tenere il turno interno a 16 descrittori | C2 contro 32 descrittori a credito invariato | ML-03, estratto C host e 500 episodi sintetici per ipotesi di visibilità | Host, 10.578 → 5.965 chiamate su 19.694 callback per variante. Modello, 0,288% medio risparmiato sui 100 test, peggior regressione CPU 5,86% in sviluppo | Massimo sotto lock più lungo in 376/500, inclusi 100/100 test. Estremo globale 29,95 → 41,15 µs. Misurare durata IRQ-off, reclaim e riarmo |
| Valutare ETH-H per correttezza | R0, cioè C2, → ETH-H | ARMv5, codice compilato LCD Lab | Da 3.951 a 3.992 parole statiche del driver, +4 nel refill e +18 nel poll. Sequenza riuscita su 16 richieste da 1.778 a 1.759 parole | Conteggio dipendente dalla build. Verificare separatamente mapping, lunghezze, ripresa OOM e teardown, poi costo sul NAS |
| Provare R1 per prima | ETH-H → R1 nel refill ordinario | ARMv5, percorsi selezionati | 124 parole per una richiesta in entrambi, 1.759 → 1.684 per 16. Frammento, mapping, unmapping e pubblicazione rimangono | La cache SKB può richiedere un lotto di 16 teste, circa 3 KiB. Misurare CPU/frame a taglie e byte uguali, picchi e pause. Open conserva il percorso ordinario |
| Trattare il risparmio R1 come sensibilità | R0 → R1 a costi assunti | M1, 51 casi ammessi di test | Centro +5,790% di risparmio medio, da +4,919% a +6,454%. Media +0,368% a prezzi bassi e +5,328% alti | L'intero vantaggio centrale è imposto da 30+90 ns per refill. A 120 ns di costo aggiuntivo si annulla, a 165 ns scende a −2,171%. Manca ETH-H intermedia in M1 |
| Conservare R1B opzionale | R1 → R1B con controllo di contesto fuori ciclo | ARMv5, parole attraversate nel percorso riuscito | Risparmio su n tentativi riusciti a budget consumato pari a 7n−13. Una richiesta costa 6 parole in più, sedici ne risparmiano 99 | Conteggio privo di cicli, cache miss e chiamate indirette. Prima rilevare turni zero, incompleti, fallback e costo dell'istogramma |
| Archiviare R2 e R3 | R1 → pagina intera con o senza copia selettiva | Sintetico, 71 casi ammessi a prezzo centrale | R2/64 passa 18 casi, R3/64 a soglia 96 B ne passa 30. Su 256 turni di 64 frame, R2/64 a 20 ms aumenta il picco di 2.928,75 KiB | Prezzi di sync e mapping possono invertire il segno. Misurare taglie, permanenza, riuso, RAM e CPU su RX reale prima di proporre il pool |
| Archiviare R4-frag e R4C | R2 → due teste per pagina, eventuale copia | Sintetico, 71 casi ammessi. Pannello separato a 64 slot | A soglia zero 21/71 e a 96 B 19/71. Con ACK immediati il picco di R4-frag scende da 128 a 64 pagine e la lunghezza sincronizzata sale del 33,3% | Stessa distribuzione di vita, picco da 192 a 256 pagine variando l'ordine dei rilasci. R4C ne impiega 144 copiando tutti gli ACK. Misurare durata congiunta di descrittori vicini e costo per byte |

Per C2 il valore 64/64/64 indica reclaim TX, budget RX nominale e tentativi di refill. Il budget RX dipende da NAPI e il chiamante può ridurlo. ML-02 ha introdotto nel modello un ulteriore tetto variabile. Il turno da 32 descrittori studiato in ML-03 è distinto dalla coalescenza TX di 32 µs sul banco. Le stime CPU di queste campagne hanno perimetri e denominatori diversi.

Le immagini r4 ripristinata e OFF ricostruita hanno prefissi SHA-256 della sezione `.notes` rispettivamente `d96df2bd` e `04cb150c`. Nelle 18 finestre native i prefissi sono `f1bc8ad9`, `d7484001`, `7c25219c` con C0 base e snapshot MMIO spenti. La seconda finestra r4 aveva cinque pagine NFS già residenti su 196.608. Togliendo quella coppia il segno della differenza IRQ/MiB a NFS libero resta invariato. C0 registra richieste di completamento. Le durate del poll e il riarmo effettivo restano da verificare. I fault del worker appartengono allo spazio utente. I risultati SMB-H richiedono provenienza, versione, provider richiesto ed effettivo e stato di validazione distinti dalle osservazioni Ethernet.

### Un'anomalia da conservare

Nelle 18 finestre native il contatore C0 dei fallimenti di allocazione del refill resta a zero. Fra le 42 finestre di coalescenza, la sesta della serie 3 (250/32 µs, NFS libero) riporta **due fallimenti**, 106.610 RX processati e altrettanti refill riusciti, zero IRQ_NONE. Le altre 41 sono a zero fallimenti. L'uguaglianza agli estremi è compatibile con un recupero successivo. Questi contatori aggregati non dimostrano né la perdita di frame né un errore DMA o una relazione causale con TX 32 µs. Non scartare la finestra. Al prossimo confronto registrare tentativi falliti, deficit massimo, ritardo fino al nuovo refill e memoria disponibile. [Finestre fisiche](https://github.com/LoreXaI/Revival-OS/blob/389ded37b221669903200be7f369efce8482325c/docs/evidence/v1.91-rc1/smb-server-data/ethernet-c-series/coalescence-windows.tsv) · [Definizione C0](https://github.com/LoreXaI/Revival-OS/blob/389ded37b221669903200be7f369efce8482325c/docs/evidence/v1.91-rc1/tools/ethernet/c0/README.md)

A parità di numero di finestra su NFS libero, C2 meno r4 va da −7,25 a −2,64 IRQ/MiB e da −0,250 a −0,070 ms CPU/MiB. Con limite 8 la variazione del p95 dashboard va da +10 a +181 ms, mediana +139 ms. Una pausa SMB aumenta di 1,00 s anche se la mediana delle pause massime scende. La deriva di +13,75 IRQ/MiB del controllo libero nella campagna distinta di coalescenza supera in valore assoluto l'intervallo delle differenze native. Segnala un problema di ripetibilità. Non sottrarre la deriva di una campagna dai dati dell'altra.

## Quanto si perde tenendo il profilo fisso

La prima campagna M1 ha 360 tracce e 29 bracci. Nella riserva, 51 controlli su 60 sono ammissibili. A prezzi centrali R1 risparmia il 5,790% medio rispetto a R0 e il selettore ideale il 7,267%. Sul denominatore R1 il margine aggiuntivo medio è 1,575%. A prezzi bassi e alti è rispettivamente 0,244% e 2,901%. Le percentuali sono medie per traccia. Le differenze fra medie con denominatori diversi non forniscono il margine appaiato.

L'estensione ibrida è esplorativa, separata dalla riserva. Ha 75 tracce sintetiche, 146 bracci, 9.564 simulazioni dopo deduplicazione e 17 controlli di equivalenza. Ogni ipotesi di prezzo usa 71 tracce con R0 e R1 ammissibili. Sono esclusi i semi 17000109, 17000114, 17000314 e 17000414, tutti a restituzione lenta. Soltanto R0 e R1 passano in tutte le 71 tracce. R1 è la migliore fissa, con un risparmio medio su R0 del 5,682% e intervallo 3,603–8,367%. Il miglior pool per sola copertura passa al massimo 30 tracce a prezzi centrali, 31 nel caso ottimistico.

| Prezzi ibridi | Vincitori R1 / R2 / R3 / R4-frag / R4C | Tracce con più minimi | Risparmio ideale contro R1, mediana / media / massimo |
|---|---|---:|---|
| Centrali | 40 / 19 / 2 / 10 / 0 | 29 | 0 / 5,361 / 30,050% |
| Sync a costo fisso e frammentazione gratuita | 32 / 7 / 0 / 31 / 1 | 34 | 6,318 / 10,074 / 39,287% |
| Copia e rilascio più costosi | 41 / 20 / 1 / 9 / 0 | 26 | 0 / 4,883 / 30,050% |

I 40 successi di R1 provengono dal minimo **a posteriori** su ogni singola traccia, con parità risolta in ordine di manifest. Nelle altre 31, il selettore ideale risparmia su R1 da 2,410 a 30,050%, mediana 11,367%, media 12,277%. Il massimo viene dall'upload 17000110 con rilascio immediato e sei bracci a pari merito. Nello stesso caso R1 costa il 42,959% in più del minimo calcolato sul costo del minimo. Il selettore conosce anticipatamente le esclusioni, i ritardi e il tempo di rilascio dei vicini. Non sono inclusi costi di transizione o di osservazione.

| Fissa, prezzo centrale | Lavoro completo / 71 | Risparmio medio prima delle guardie, peggiore | Ammesse / 71 | Risparmio medio sulle ammesse, peggiore | Regressioni fra le ammesse |
|---|---:|---:|---:|---:|---:|
| R2/64 | 56 | −2,01%, −53,11% | 18 | +14,58%, +7,64% | 0 |
| R3/64 copia ≤96 B | 60 | −5,31%, −47,81% | 30 | +2,38%, −6,17% | 12 |
| R4-frag/64 | 71 | −5,40%, −36,72% | 21 | +8,32%, −7,77% | 2 |
| R4C/64 copia ≤96 B | 70 | −13,14%, −38,91% | 19 | +1,85%, −7,17% | 8 |

Confronti appaiati col costo R1 a parità di lavoro. Le colonne cambiano popolazione. In particolare i 15 casi di rilascio immediato passano tutti con R2/64 e risparmiano in media il 15,257%, da 7,636 a 30,050%. Restano solo tre casi ammessi fra i 56 a rilascio differito. Il guadagno medio sulle sole tracce ammesse sovrastima la generalità del risultato.

### Durata, prezzi e memoria

Una prova lunga distinta da 256 turni di 64 frame isola il cambio di segno. Per R2/64 a rilascio immediato il risparmio CPU contro R1 è −4,817%, +17,442% e +32,849% alle tre scale complete M1. Queste scale variano anche il prezzo di mapping, allocazione e sincronizzazione. Nell'estensione ibrida cambia solo il sovraccosto della frammentazione e della copia. A 100 µs il riuso è ancora del 99,61% e il risparmio centrale del 17,21%, ma il massimo del poll passa da 89,480 a 100,125 µs e a riposo la differenza raggiunge +458,81 KiB. La configurazione è esclusa sia per durata sia per memoria. A 20 ms i differenziali di picco e riposo sono +2.928,75 e +464,75 KiB. [Stress prolungato](https://github.com/LoreXaI/Revival-OS/blob/29214f170259a58575da8ffac3a038b355db3cd1/tools/kirkwood-sim/mem01/results/long.tsv)

I limiti registrati sulla differenza da R0 sono +512 KiB al picco e +384 KiB a stack drenato con ring attivo. I 64 slot riguardano il ptr_ring. Il modello include anche cache locale, descrittori alimentati, pagine in prestito e metadati stimati. La carica iniziale allo stack per SKB segue un altro conto. A MTU 1500 vale 2.016 B per R0/R1, 4.288 B per R2, 2.240 B per R4-frag e 1.216 B per la copia piccola. La permanenza effettiva nella coda dati del socket e gli effetti GRO dipendono dal traffico. Un ACK puro può lasciare subito lo stack. Sommare la carica del socket alle stesse pagine già contate duplicherebbe la memoria.

**Criterio per riaprire il Page Pool.** Misurare l'istogramma congiunto della lunghezza L2, durata fino all'ultimo rilascio, tempo fino al riuso e dipendenza fra descrittori consecutivi. Conservare i riferimenti ancora attivi alla chiusura. Misurare nello stesso regime il costo del lotto a freddo, mapping, sync, CPU/frame e pressione RAM. Solo un insieme di condizioni fisiche compatibile con il ramo favorevole giustifica il confronto successivo R1 contro R2/64, con le stesse guardie di servizio. R4-frag richiede anche il costo di sincronizzare aree più estese. Nessuna inferenza da fault Samba o conteggio IRQ isolato.

## Verifica riproducibile

Dalla radice del checkout eseguire con Python 3.11 o successivo e gli oggetti Git locali delle basi elencate sotto. Lo script usa la libreria standard e legge i blob via Git. La seconda modalità è facoltativa e usa l'archivio esterno con le directory `run/` e `hybrid/`.

```sh
python3 -B tools/ethernet-consolidation/review/audit.py
python3 -B tools/ethernet-consolidation/review/audit.py --archive "$MEM01_ARCHIVE"
```

[Lo script](audit.py) ricalcola mediane e differenze sulle 60 finestre, controlla i riepiloghi ML e ricalcola i confronti ibridi da [costs.tsv](costs.tsv). Ogni riga riporta seme, scala e 146 interi ordinati dal manifest. Valore positivo per CPU stimata in ns ammessa, negativo per costo assoluto di una prova completata ma esclusa, zero per servizio incompleto o lavoro diverso. Il confronto verifica anche serie, capienza, soglia, pareggi e risparmio per ogni vincitore pubblicato. In [score.json](score.json) gli intervalli a quattro elementi sono minimo, mediana, media e massimo. ML-01 riporta numerosità, astensioni, violazioni e risparmio percentuale, ML-03 media e peggiore.

Con l'archivio si verificano le impronte delle 12 famiglie M1 e dei cinque lotti ibridi, si ricalcolano i punteggi M1 di test e si ricostruiscono i filtri ibridi di carico, memoria e ritardo dalla matrice completa. La modalità ordinaria legge i punteggi M1 pubblicati. `--write` insieme a `--archive` rigenera i due derivati locali. Nessun replay del simulatore, addestramento o accesso al banco.

- [Ethernet e coalescenza sul TS-419P+](https://github.com/LoreXaI/Revival-OS/blob/389ded37b221669903200be7f369efce8482325c/docs/evidence/v1.91-rc1/kernel-mv643xx-c-series-results.md) e [perimetro ARM926](https://github.com/LoreXaI/Revival-OS/blob/389ded37b221669903200be7f369efce8482325c/docs/evidence/v1.91-rc1/smb-arm926-read.md).
- [Politiche ML-01, ML-02 e ML-03](https://github.com/LoreXaI/Revival-OS/tree/73a727824138d6410ce479260c6f961c47977ed6/tools/kirkwood-policy).
- [MEM-01, risultati congelati](https://github.com/LoreXaI/Revival-OS/tree/29214f170259a58575da8ffac3a038b355db3cd1/tools/kirkwood-sim/mem01/results) e [geometria SKB](https://github.com/LoreXaI/Revival-OS/blob/29214f170259a58575da8ffac3a038b355db3cd1/tools/kirkwood-sim/mem01/driver/truesize.json).
