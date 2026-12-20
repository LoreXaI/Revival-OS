# Riprodurre MEM-01

Usare un host di laboratorio offline libero e un clone completo dei rami sperimentali, con i commit elencati in history.py, evidence.py e storage/replay.py. Le verifiche locali non eseguono fetch. Necessari Python 3.11 o successivo con libreria standard, shell Bash, compilatore C con ASan/UBSan, Git, patch, GNU make, tar e sha256sum. Riferimento Python 3.14.4, GCC ARM Bootlin 13.3.0 Buildroot 2021.11-12449-g1bef613319. Non usare Python con assert disattivati.

Dalla radice del worktree, modalità breve con test modello, decoder e M0 deterministico.

```bash
cd tools/kirkwood-sim/mem01
out=$(mktemp -d)
bash verify.sh "$out" quick
```

La modalità replay aggiunge storage, prove C e simulazione con i due gruppi tenuti da parte. Per la modalità full indicare tre percorsi assoluti. LINUX contiene i sorgenti 6.12.119 del laboratorio prima della serie Ethernet. DONOR è la sorgente di riferimento pulita da artefatti Kbuild e BUILD il corrispondente output O= LCD con toolchain ancora raggiungibile, inclusi .config, comandi .cmd, oggetti e sorgenti generati di kconfig e dtc. Le tre variabili sono richieste solo per full. La configurazione e gli oggetti vanno rigenerati sulla stessa toolchain se mancanti. Una distribuzione generica Linux 6.12 non costituisce un sostituto della base verificata.

```bash
JOBS=4 bash verify.sh "$out" replay
LINUX="$linux" DONOR="$donor" BUILD="$build" JOBS=4 bash verify.sh "$out" full
```

All'arresto ripetere lo stesso comando nella stessa directory. Ogni famiglia ha un checkpoint verificato. Una modifica alle sorgenti congelate richiede una nuova destinazione. Gli esperimenti brevi e gli oggetti vengono ricreati in sottodirectory nuove. Le prove full ricostruiscono anche ML-03 dall'archivio Git senza cambiare checkout. Gli oggetti ARM e i sorgenti Linux restano fuori Git. Le verifiche richiedono un ambiente di compilazione equivalente, non installano nulla sul target e non generano firmware.

## Interventi

1. base.sh ricrea la serie C1, C2, overlay C0 base e T0 su copie private con digest di ciascuna variante. La copia attiva finale è la C2 senza sonde.
2. Sulla C2 verificata usare una sola delle [patch standalone](patches) H, R1, R1B, R2, R3, R3C, R4 o R4C. Per passare da H a R1 è disponibile anche il delta H-to-R1. Usare patch --batch --fuzz=0 -p1 su una copia temporanea e -R per tornare alla base. I generatori verificano anche le identità C0 e T0 prima delle modifiche. Le due patch MEM-T0 sono livelli separati per la base con ETH-T0, vedere [istruzioni di laboratorio](LAB.md).
3. Per il Page Pool, Kconfig seleziona PAGE_POOL. arm-prep.sh esegue Kbuild su viste private LCD e NETPOLL, con NETCONSOLE come selettore del secondo. Il comando reale del compilatore viene riutilizzato per le copie del driver con -Werror. Gli oggetti con C0 vengono prodotti sulla sorgente con overlay base. Per R0 e R2 con MEM-T0 viene verificata l'interfaccia. Il caso R2 ha anche il link parziale con il core strumentato. I test C su host usano servizi sostitutivi per PHY, DMA e stack. Una compilazione riuscita non certifica il comportamento del dispositivo.
4. I file [objects.tsv](results/objects.tsv), [diagnostic.tsv](results/diagnostic.tsv) e [side.tsv](results/side.tsv) contengono dimensioni e SHA-256. I campi nel nome sono modalità, variante, C0 abilitata, sonda e mapping transitorio. La serie C seguita dalla soglia indica i byte del copybreak. Confrontare a parità di strumentazione.

Configurazione originaria e6f1dd0846f208efe38330dc95c6bc0ce3b46c450e68a847b108ae424d547d06, LCD con Page Pool bd9fd337489ec97a3ed2aeddc2d90ef165060100e08676a66563b871598d1aad, NETPOLL con Page Pool 1d781828a41e3e03054adf599124b2a32e96140fd9d474e776dcedb1e04273f6. I vincoli sull'allocazione e la coerenza seguono [Page Pool](https://docs.kernel.org/6.12/networking/page_pool.html), [DMA API](https://docs.kernel.org/6.12/core-api/dma-api-howto.html) e [NAPI](https://docs.kernel.org/6.12/networking/napi.html), verificati nella sorgente del laboratorio.

## Integrità dei dati

Il [manifest M1](results/SHA256SUMS) copre i file rigenerati in run, compresi JSONL completi e controlli. Il [manifest ibrido](results/hybrid/manifest.json) elenca configurazioni, hash delle righe, codice e tabelle. La matrice completa è in hybrid/matrix.tsv dopo il replay. Ogni file JSON di famiglia contiene le righe nella chiave rows. Le soglie equivalenti riusano lo stesso record nella traccia. La corrispondenza con i bracci è posizionale e verificabile dalla chiave arms del manifest. Gli artefatti estesi sono archiviati localmente fuori Git. I digest non comprendono percorsi personali, timestamp di esecuzione o log del banco.

M0 ha richiesto circa 0,57 s a un processo per 145 simulazioni e un picco RSS osservato di circa 26 MiB. Il blocco sviluppo e validazione M1 ha impiegato circa 6 s a quattro processi per 8.700 simulazioni. Il massimo RSS riportato da time per il processo non va letto come somma dei figli. Dimensionare prudentemente almeno 0,5 GiB per analisi Python, oltre a Kbuild e al clone. Il dataset M1 originale occupa circa 17 MiB. Il primo ordine di grandezza a parità di stimolo è circa 1–2 minuti e 160–200 MiB per M2, 12–20 minuti e 1,6–2 GiB per M3, esclusi i test di preparazione. Aumentare il numero di semi non misura l'onere reale dei metadati né la distribuzione fisica delle restituzioni. Il budget ulteriore è stato dedicato a flussi più lunghi, prove di falsificazione e registrazione di una geometria diversa.

## Verifica incrociata

A1 ha verificato il ciclo del driver rispetto al modello, A2 ha riprodotto i 512 casi storage e A3 ha contestato il bilancio di pagine e mapping. La [review](storage/REVIEW.md) documenta anche le correzioni prima di M1. A0 ha eseguito full in un clone separato e pulito al commit 808aed4, senza installazioni. Il comando ha richiesto 118,68 s sul PC del laboratorio con RSS massimo riportato 176.216 KiB. I due profili wiki esistenti sono stati compilati con --strict, senza modificarli.

- 29 oggetti ARM di confronto, due con MEM-T0 e 28 aggiuntivi, oltre al core strumentato con link parziale. Per ETH-T0 su R0 la BSS dell'oggetto passa da 16 a 41.032 B e con MEM-T0 a 57.512 B. Il costo in cicli di sonda spenta e accesa deve ancora essere misurato.
- Sette configurazioni principali host e altre 15 per frammenti e soglie, più R1B. ASan e UBSan, 2.564 frame validi per configurazione, stessa firma 508135062. I casi di errore aggiuntivi hanno denominatori distinti.
- Confronti C e Python su 6.474 snapshot della coda e 1.003 per i frammenti. Nessuna differenza rilevata nei campi sottoposti a verifica. Il [differenziale dei frammenti](frag/diff.json) usa estratti del kernel, quello della coda usa una fixture C indipendente. I test includono 13 casi per il modello principale, 12 per i frammenti, 5 per il copybreak e 8 per lo storage.
- L'[indice completo](results/FILES.sha256) dell'archivio esterno comprende run, hybrid, copy, storage e review.txt del disassemblato. Per ricomporlo usare run e hybrid del replay, la directory copy/a e storage/201 e il file arm/review.txt nella stessa directory check.* generata dall'esecuzione full. Copiare queste ultime tre voci come copy, storage e review.txt. Eseguire sha256sum -c sull'indice dalla radice dell'archivio.
