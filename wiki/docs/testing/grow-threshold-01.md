# GROW-THRESHOLD-01 · Quando concedere 512 KiB?

**E256-M16 è il riferimento fisico della candidata 1.91 H3.** Il confronto sul NAS ha sostituito la precedente preferenza sperimentale per M2. G512 rimane il profilo di ritorno. Il simulatore conserva la previsione originaria per misurarne gli scarti.

## GROW-PHY-01 · Dove migliora la candidata? {#grow-phy-01}

[Decisione ufficiale su main](https://github.com/LoreXaI/Revival-OS/blob/569532eaa125dbfdd57ebed330b013f5e410e85b/wiki/docs/testing/laboratorio.md#grow-phy-01) · [Dossier della candidata](https://github.com/LoreXaI/Revival-OS/blob/3fa8a98bbdd8ae2d7852976672845b712a0b2b8a/wiki/docs/testing/grow-phy-01.md) · [Osservazioni per apertura](evidence/grow-threshold-01/phy-v1/observations.json) · [Confronti e scarti](evidence/grow-threshold-01/phy-v1/summary.json) · [Manifesto](evidence/grow-threshold-01/phy-v1/manifest.json) · [Impronte](evidence/grow-threshold-01/phy-v1/SHA256SUMS.txt).

La candidata [525409f2](https://github.com/LoreXaI/Revival-OS/blob/525409f2193589d8c03b05f03f9f53f520c4fd98/tools/grow512-191/build/profile.sh) seleziona E256-M16. Credito di 16 MiB, finestra di 512 KiB, rinnovo con 256 KiB residui. La patch coincide con E256 semplice. La stabile 1.90 è distinta. La selezione privilegia banda e uniformità a domanda invariata, preservando la protezione degli accessi brevi. M2 rimane un confronto di laboratorio senza misure fisiche.

**P2 ordinario.** Due aperture per profilo, da 264 MiB a offset 1 GiB su un file da 5 GiB, NFSv3 TCP, rsize 256 KiB, BDI e chiamate da 128 KiB, due worker NFSD, RAID1 MD128. La profondità apparente media passa da 1,86 a 1,79. È un rapporto temporale, non una profondità configurata.

| Misura fisica P2 | G512 | E256-M16 | Variazione |
|---|---:|---:|---:|
| Banda integrale MiB/s | 58,39 | 77,65 | +33,0% |
| Dopo 32 MiB, MiB/s | 56,38 | 78,70 | +39,6% |
| READ client / NFSD nella finestra NAS | 2.112 / 2.113 | 2.112 / 2.113 | invariato |
| Settori letti da 512 B | 541.696 | 541.696 | invariato |
| Operazioni sui membri | 1.075 | 747 | −30,5% |
| KiB per operazione, rapporto dei totali | 251,95 | 362,58 | +43,9% |
| IRQ SATA | 1.087 | 747 | −31,3% |
| CPU NAS globale ms/MiB | 15,97 | 10,95 | −31,4% |
| Primo MiB, ms | 27,12 | 16,26 | −40,1% |
| p95 / p99, ms per MiB | 32,66 / 45,94 | 15,18 / 25,45 | −53,5% / −44,6% |
| Massimo dopo il primo MiB, ms | 201,54 | 41,43 | −79,4% |

In media il saldo letture meno byte utili resta 512 KiB. Le letture sono più grandi a parità di volume totale. Il saldo comprende anche i metadati. I contatori da soli non identificano quante concessioni siano avvenute, quale frazione del risparmio CPU dipenda dalle IRQ o quanto abbiano lavorato simultaneamente i dischi. La decisione poggia sulla banda a regime in entrambi gli ordini. La media del p99 è descrittiva. Nessuna correzione delle pause.

**Uniformità.** Fra P2, P4 (richieste da 256 KiB) e P5 (128 KiB con SEQUENTIAL), il divario fra le bande medie integrali scende da 36,87 a 14,11 MiB/s (−61,7%). Dopo 32 MiB passa da 39,55 a 21,34 (−46,0%). Queste sono tre geometrie fisiche. Il confronto a quattro profondità e dimensioni del simulatore ha un altro denominatore.

### Dove fallisce la previsione?

[Calendari congelati](evidence/grow-threshold-01/v1/replay.json) · [Importatore e confronto](https://github.com/LoreXaI/Revival-OS/blob/7dec751fe5560d57da6116f64e5c23afa5b37d0c/tools/kirkwood-sim/growfinal/physical.py).

Differenze E256-M16 meno G512. I calendari simulati usano episodi ARM926 con cache condivisa, due worker, costo ipotizzato di 50 µs per operazione. Si associa a P2 la geometria 128 D2, a P3 la 128 D1 e a P4 la 256 D2. Sono confronti diagnostici. Il modello non vede i marcatori reali del NAS.

| Profilo | Δ MiB/s modello / fisico | Δ letture modello / fisico | Δ CPU ms/MiB modello / fisico | Δ p99 ms modello / fisico |
|---|---:|---:|---:|---:|
| P2 ordinario | +6,79 / +19,26 | +6 / −328 | +0,001 / −5,02 | −1,80 / −20,49 |
| P3 poco profondo | +5,92 / −2,18 | +6 / 0 | +0,001 / +1,14 | −2,49 / +34,79 |
| P4 richieste larghe | +0,07 / +12,94 | −23 / −56 | −0,004 / +1,17 | −0,01 / −2,74 |

La previsione P2 sottostima il guadagno di 12,46 MiB/s. I 1.520 e 1.526 I/O erano contatori del guest riutilizzati come ingressi, non un modello predittivo di aggregazione sul Feroceon. La frequenza delle concessioni emulata non si trasferisce automaticamente. Per P3 il segno sbaglia anche sulla continuità. Non correggere il simulatore con un fattore globale. Per confronti futuri usare le aperture misurate per profilo e distinguere sempre il percorso attivo. Nessuna ritaratura su queste dosi.

### Quali limiti restano?

- P1 locale conserva il regime (98,30 → 98,46 MiB/s) e l'aggregazione (628 → 627 letture). Una pausa iniziale incide sul totale. P4 include una pausa G512 da 418 ms e P5 una iniziale E256 da 446 ms.
- P3, accesso in ordine con advice RANDOM, rimane vicino a 52 MiB/s a regime. Il p99 passa da 26,21 a 61,00 ms, una apertura G512 pulita e tre E256. Conservare il costo anche nelle due aperture senza scritture. P7 e P8 migliorano in banda, il p99 del primario sale. Il lettore breve da 1 MiB passa da 17,50 a 17,93 ms a 480 ms e da 18,29 a 15,98 ms a 500 ms. P9 include la pausa deliberata.
- P10 con 16 MiB precaricati ha 1.048 operazioni G512 e 1.860 / 1.074 E256. La finestra NAS comprende preparazione e drenaggio. Le tre ulteriori prove E256-P10 rimangono separate. Non attribuire i picchi al solo marcatore o al disco.
- P6 è HTTP parziale 206. Le prove HTTPS sul listener di test hanno negoziato TLS 1.3 AES-256-GCM. La [configurazione della dashboard](https://github.com/LoreXaI/Revival-OS/blob/3fa8a98bbdd8ae2d7852976672845b712a0b2b8a/buildroot/package/revival-lan-observer/lighttpd.conf#L20-L31) preferisce ChaCha20-Poly1305 e richiede certificato client. La [controprova storica](https://github.com/LoreXaI/Revival-OS/blob/3fa8a98bbdd8ae2d7852976672845b712a0b2b8a/wiki/docs/testing/grow512-191.md#quanto-pesa-la-scelta-tls) aveva già mostrato il peso della suite a caldo.
- L'istanza SMB isolata era priva di `REVIVAL_CCM_LAB=afalg`, impostata dal [lanciatore quando seleziona il demone accelerato](https://github.com/LoreXaI/Revival-OS/blob/3fa8a98bbdd8ae2d7852976672845b712a0b2b8a/buildroot/full-system/revival-smb-read-only#L269-L324). La negoziazione CCM non identifica il provider. SMB isolata, CIFS e HTTPS restano verifiche dei percorsi esercitati, escluse dai riferimenti prestazionali ordinari. Per attribuire un confronto a quei percorsi occorrono configurazione effettiva del processo e parametri negoziati della sessione. Questo limite riguarda i rispettivi indicatori.

### Replay del dataset Kirkwood

Da `tools/kirkwood-sim` su `experimental/kirkwood-sim`. Senza oggetti Git della candidata omettere `--extract`. Il replay pubblico usa gli estratti locali. L'opzione di estrazione ricontrolla le 43 aperture e le impronte delle fonti della candidata, corrispondenti agli allegati di main 569532ea.

~~~sh
set -eu
i=../../wiki/docs/testing/evidence/grow-threshold-01/phy-v1
(cd "$i" && sha256sum -c SHA256SUMS.txt)
out=$(mktemp -d)
python3 -B -m growfinal.physical --extract --dataset "$out/dataset" > "$out/summary.json"
cmp "$out/summary.json" "$i/summary.json"
python3 -B -m unittest growfinal.test_physical read04.test_dataset03
~~~

Quattordici aperture G512 con archiviazione sul PC, nove a PC libero, diciassette E256 e tre approfondimenti P10. Per ogni profilo si usa la serie pulita G512 se presente. P1, P6, P9 e P10 hanno solo il riferimento con archiviazione. Nessuna media fra i due lotti. I p95 e p99 si calcolano per apertura su 263 intervalli con rango superiore. Il massimo è il peggiore fra le aperture. Le 86 finestre del dataset separano primo MiB e successivi. La tabella `matrix.tsv` e il file `timeline.jsonl` collegano per run_id i dati della finestra NAS senza assegnarne il tempo CPU alla sola consegna. Per le coppie si usa il volume di entrambi i file. Il gruppo fisico è già stato esaminato e resta escluso da fit e validazione indipendente.

## Confronto di laboratorio precedente alla qualifica

**La prima raccomandazione del laboratorio era M2.** Dopo 2 MiB di credito, M2 anticipa 512 KiB e rinnova con 256 KiB ancora da consumare. Protegge le anteprime fino a 2 MiB e recupera 84 dei 90 invii evitabili sulla sequenza ideale lunga rispetto a M16. Nel guest a 128 KiB riduce le operazioni sui membri del 35,2% rispetto a G512. **Nessuna promozione automatica.** Una domanda poco profonda può perdere banda. Il secondo utente può attendere più a lungo.

Revival OS 1.91 H3, Linux 6.12.119, pagine 4 KiB, ext4 md0 RAID1 a due membri, MD128. Base [48dbb568](https://github.com/LoreXaI/Revival-OS/blob/48dbb568ffedd322ef8634f4c25f8de92a6c4c49/kernel/grow512-191/grow512.patch), simulatore 3538fee9, Metodo 1.1 main 0be6f890. Solo laboratorio. Nessuna modifica alla candidata, al NAS, ai servizi o al selettore RAID1.

[Patch unica M2 su G512](https://github.com/LoreXaI/Revival-OS/blob/c0e369ea7f1af0a2939f31cf43ce9f5dd048d7e0/tools/kirkwood-sim/growfinal/patches/M2.patch) · [Applicazione, build, replay e ritorno](https://github.com/LoreXaI/Revival-OS/blob/c0e369ea7f1af0a2939f31cf43ce9f5dd048d7e0/tools/kirkwood-sim/growfinal/THRESHOLD.md) · [Credito e soglia storica](grow-final-02.md) · [Geometria E256](grow-final-01.md).

## Quanto costa abbandonare il criterio storico?

Le cinque M mantengono lo stesso meccanismo E256. G512 rinnova con 128 KiB residui e matura dopo 16 MiB. M16 varia solo il rinnovo rispetto a G512. M8, M4, M2 e M1 cambiano solo le costanti del credito rispetto a M16. Servono rispettivamente 64, 32, 16 e 8 incrementi da 128 KiB. La prima opportunità M2 con marcatore iniziale a pagina 32 è a pagina 544, dopo 2,125 MiB. Nessun recupero R.

Operazioni sui due membri **nel guest** a freddo. La prima colonna riporta operazioni e KiB oltre l'arresto. Le altre dosi sono da 20 MiB. Le inversioni controllano l'ordine del client NFS. La sequenza ordinaria lascia l'anticipo del client attivo. Cache 32/128 indica fasce alternate di 32 o 128 pagine, 384 pagine già residenti negli ultimi 3 MiB.

| Profilo | A 16 MiB | Ordinata | Inversione 79/80 | Doppia inversione | NFS ordinario 128 | Cache 32/128 |
|---|---:|---:|---:|---:|---:|---:|
| G512 | 129 / 128 | 144 | 162 | 164 | 141 | 146 / 146 |
| M16 | 129 / 128 | 144 | 162 | 164 | 142 | 146 / 146 |
| M8 | 89 / 256 | 97 | 94 | 152 | 95 | 99 / 99 |
| M4 | 67 / 256 | 73 | 73 | 81 | 99 | 75 / 77 |
| M2 | 58 / 256 | 61 | 67 | 73 | 70 | 63 / 71 |
| M1 | 53 / 256 | 56 | 63 | 63 | 66 | 58 / 68 |

Le quattro soglie brevi pagano 128 KiB aggiuntivi nel caso da 16 MiB, 112 oltre la tolleranza prudenziale READ-02. M2 evita 71 operazioni, M1 ne evita 76. I valori assoluti della precedente campagna sul silicio appartengono a una geometria diversa. Il vantaggio di M1 è reale per il conteggio degli I/O. Sulla lettura lunga da 128 KiB M1 ne risparmia il 49,4% rispetto a M16.

Il discrimine sono le visite ripetute. Su otto regioni distinte da 1,5 MiB, distanti 4 MiB, M2 e M16 costano 104 operazioni e 1.024 KiB in eccesso. M1 scende a 98 operazioni con 2.944 KiB in eccesso. Si pagano **1.920 KiB per sei operazioni evitate**. Con seek sullo stesso descrittore M1 ne usa 97, a identico volume. Sul prefisso riaperto otto volte a caldo, M1 costa solo 128 KiB in più sui byte unici e risparmia una operazione. A 1.152 KiB non cambia nulla, a 1.156 KiB M1 passa da 252 a 636 KiB in eccesso a parità di 11 operazioni. Nessun difetto di integrità specifico a M1.

## Dove si piega la frontiera?

[Griglia e Pareto](evidence/grow-threshold-01/v1/grid.json) · [Metodo di calcolo](https://github.com/LoreXaI/Revival-OS/blob/c0e369ea7f1af0a2939f31cf43ce9f5dd048d7e0/tools/kirkwood-sim/growfinal/GRID.md).

121 soglie in passi da 128 KiB, quattro posizioni iniziali del marcatore e 67.584 arresti da 4 KiB a 264 MiB. Totale 32.710.656 combinazioni E256 più G512. Ogni cella indica **invii logici medi / KiB medi inutilizzati** prima di ext4 e MD. File sequenziale freddo con margine da EOF, credito continuo. I profili sono ipotesi distinte.

| Profilo | Uniforme intero | Fino a 2 MiB | Peso inverso alla lunghezza | A 264 MiB |
|---|---:|---:|---:|---:|
| G512 | 360,35 / 370,18 | 9,47 / 186 | 78,09 / 211,63 | 627,25 / 320 |
| M16 | 360,59 / 490,18 | 9,47 / 186 | 78,15 / 241,97 | 627,50 / 448 |
| M8 | 314,83 / 499,88 | 9,47 / 186 | 65,51 / 260,39 | 579,50 / 448 |
| M4 | 291,41 / 504,73 | 9,47 / 186 | 57,83 / 278,31 | 555,50 / 448 |
| M2 | 279,56 / 507,15 | 9,47 / 186 | 53,34 / 295,33 | 543,50 / 448 |
| M1 | 273,60 / 508,36 | 8,81 / 294 | 50,79 / 310,83 | 537,50 / 448 |

Nella famiglia E256 tutte le soglie restano sulla frontiera per uniforme intero e inverso. A 20 e 264 MiB resta M1, oltre a G512 se incluso. Le cinque M hanno p95 globale 740 KiB e massimo 764. Fino a 2 MiB il massimo è 252 KiB tranne M1, che raggiunge 764. M1 costa in media 108 KiB per 0,656 invii evitati in questa fascia.

Con peso inverso il costo marginale per invio evitato cresce da 1,46 a 2,33, 3,79 e 6,08 KiB ai successivi dimezzamenti. Per un disco ipotetico da 100 MiB/s con 50 µs per comando il pareggio vale 5,12 KiB. **M2 è l'ultimo dimezzamento conveniente in questa ipotesi.** Il minimo continuo della griglia è 1,875 MiB, appena 0,041 KiB equivalenti meglio per apertura, variabile da 1,625 a 2 MiB secondo la fase. Accorcerebbe la protezione delle anteprime senza un vantaggio stabile. Non lo candidiamo. Con 10 o 350 µs vince invece M16 o M1. A 50 µs tra le cinque vince M16 fino a 16 MiB uniformi e M1 sull'intero uniforme. La scelta generalista è prudenziale, non una stima della frequenza reale degli arresti.

## Quanto dura la crescita sotto pressione?

[Sequenze ARM926](evidence/grow-threshold-01/v1/guest.json) · [Riferimenti brevi](evidence/grow-final-02/v1/brief.json) · [Riferimenti lunghi](evidence/grow-final-02/v1/use.json) · [Visite ripetute e guasti](evidence/grow-threshold-01/v1/extras.json).

NFSv3 TCP loopback, RAM 256 MiB condivisa, 264 MiB letti con pread da 128 KiB e anticipo del client disattivato per controllare la domanda. Da 2.118 a 2.122 READ effettive. Una dose per cella. Durata in volume di finestre consecutive, senza dedurre il tempo di residenza dagli indici. La perdita conta gli episodi interrotti. Gli incrementi persi contano solo il credito immaturo osservato prima di un azzeramento. La distanza mediana dal reset al prossimo ingresso esclude l'ultimo intervallo senza rientro, riportato a parte.

| Profilo | Concessioni / episodi | Serie massima MiB | Perdite / incrementi persi | Rientro / ultimo tratto senza rientro, MiB | Utile largo % | BIO / KiB medi | I/O rd0 + rd1 |
|---|---:|---:|---:|---:|---:|---:|---:|
| G512 | 216 / 4 | 96,5 | 4 / 690 | 33,29 / 45,50 | 40,57 | 1.520 / 177,96 | 1.231 + 289 |
| M16 | 213 / 3 | 95 | 3 / 834 | 62,63 / 16,75 | 39,96 | 1.526 / 177,30 | 1.325 + 201 |
| M8 | 272 / 3 | 106,5 | 3 / 722 | 55,34 / 10,25 | 51,17 | 1.362 / 198,64 | 1.279 + 83 |
| M4 | 373 / 15 | 107,5 | 15 / 108 | 4,65 / 1,82 | 69,42 | 1.054 / 256,61 | 743 + 316 |
| M2 | 407 / 26 | 111 | 26 / 27 | 2,65 / 0,94 | 75,00 | 976 / 277,18 | 805 + 180 |
| M1 | 476 / 26 | 114,5 | 25 / 6 | 1,12 / 0 | 87,38–87,43 | 761 / 355,58 | 553 + 219 |

Le BIO dati sono contate prima di MD. La frazione utile servita da BIO larghe è delimitata dai settori, dalla provenienza al primo accesso e dai campioni mancanti. La coda residua dei membri comprende anche metadati. I tempi comprendono la verifica dei dati e il lavoro di client e server. Il primo incontro può precedere la disponibilità. Eventuali pagine prive di campione sono indicate a parte.

| Profilo | Pronte / pendenti / assenti / senza campione | Attesa lock sommata ms | Scansioni dirette / kswapd | MiB/s guest | CPU ms/MiB guest | p99 guest ms per MiB |
|---|---:|---:|---:|---:|---:|---:|
| G512 | 67.534 / 12 / 38 / 0 | 10,47 | 11.480 / 70.170 | 43,16 | 23,86 | 28,45 |
| M16 | 67.536 / 12 / 36 / 0 | 28,77 | 11.385 / 69.816 | 42,13 | 24,36 | 32,94 |
| M8 | 67.519 / 14 / 51 / 0 | 11,44 | 10.433 / 71.059 | 43,82 | 23,48 | 31,10 |
| M4 | 67.524 / 16 / 38 / 6 | 14,25 | 9.147 / 72.339 | 44,41 | 23,18 | 32,61 |
| M2 | 67.508 / 27 / 49 / 0 | 16,41 | 10.787 / 71.544 | 44,04 | 23,37 | 40,38 |
| M1 | 67.534 / 12 / 33 / 5 | 11,07 | 9.634 / 71.686 | 45,04 | 22,84 | 34,26 |

Tutte registrano 23 refault file e zero OOM nella dose. Le scansioni VM sono globali. M2 rientra frequentemente dopo la perdita e non dimostra un minor tasso di attese. Il p99 peggiore richiede verifica. A cache già pronta la dose exact 128 non richiede crescita. Sul client che rilascia periodicamente la cache M2 passa a 520 concessioni e 707 operazioni contro 416 e 1.008 di G512. È una controprova sulla memoria condivisa, senza proposta di modifica lato client.

## Quanto valgono insieme rinnovo e disponibilità?

[Replay accoppiato e contatori completi](evidence/grow-threshold-01/v1/replay.json) · [Orologi PIPELINE](pipeline-01.md) · [Validità delle latenze ALIGN](align-01.md) · [Ammissione](align-01b.md).

A parità di calendario del consumatore, si inseriscono nel motore ALIGN posizioni e lunghezze degli episodi osservati. Le lacune tornano a emissioni native fino a 32 pagine. La stima fissa il volume letto e distribuisce le operazioni osservate fra i lotti. Non pretende di ricostruire offset di ogni BIO, frammentazione RPC o decisioni future dei worker dopo una modifica dei tempi. I confronti ideali assumono invece ingresso regolare e nessun reset.

Due worker, credito di consegna 1 MiB, ACK a 200 µs, disco 98,95 MiB/s, 10 ms iniziali, 50 µs di preparazione per operazione. CPU globale ancorata alla lettura a caldo per geometria, più 0,6 ms/MiB e 50 µs CPU per operazione, come limite di servizio. Il tempo del disco scorre separatamente. La banda è in MiB/s. D1, D2 e D4 limitano le richieste pendenti. Le ultime tre colonne riguardano il calendario osservato a 128 KiB D2. Il p99 esclude il primo MiB.

| Profilo | Ideale 128 D2 | 128 D1 | 128 D2 | 128 D4 | 256 D2 | CPU ms/MiB | p99 ms | Coda KiB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| G512 | 68,18 | 75,13 | 80,97 | 95,82 | 95,52 | 8,58 | 15,44 | 164 |
| M16 | 80,16 | 81,05 | 87,76 | 95,81 | 95,59 | 8,58 | 13,64 | 228 |
| M8 | 79,77 | 77,92 | 86,02 | 96,09 | 95,74 | 8,55 | 13,27 | 208 |
| M4 | 79,57 | 72,86 | 82,86 | 96,55 | 96,32 | 8,49 | 15,19 | 132 |
| M2 | 79,47 | 71,07 | 81,60 | 96,66 | 95,94 | 8,48 | 15,88 | 192 |
| M1 | 79,43 | 68,33 | 79,84 | 97,00 | 96,23 | 8,44 | 15,22 | 260 |

Per isolare l'interazione si rigioca la stessa serie di invii larghi con 128 e 256 KiB residui. La differenza sui soli episodi G512 misura il rinnovo a disponibilità fissa. Il cambio di serie a residuo 128 include anche il volume e le operazioni osservate. L'interazione è la variazione del beneficio del rinnovo fra la serie M e quella G512. Il totale confronta direttamente gli estremi. La colonna M16 tiene fisso il rinnovo a 256. Sono controfattuali del modello, senza attribuzione causale sul silicio.

| A 128 KiB D2 | Rinnovo | Disponibilità a 128 | Interazione | Totale vs G512 | Scarto vs M16 | I/O vs G512 |
|---|---:|---:|---:|---:|---:|---:|
| M16 | +6,67 | +0,17 | −0,04 | +6,79 | 0 | +6 |
| M8 | +6,67 | −2,95 | +1,33 | +5,05 | −1,75 | −158 |
| M4 | +6,67 | −7,73 | +2,96 | +1,89 | −4,90 | −461 |
| M2 | +6,67 | −9,25 | +3,21 | +0,63 | −6,17 | −535 |
| M1 | +6,67 | −12,09 | +4,30 | −1,13 | −7,92 | −748 |

I lotti larghi sono disponibili solo al completamento del lotto nel modello. Con poco lavoro pendente, il consumatore può quindi attendere di più. A 350 µs per operazione il vantaggio M2 su G512 in D2 sale a 3,75 MiB/s. A 256 KiB D2 le operazioni guest passano da 1.606 per G512 a 1.583, 1.389, 953, 902 e 756 per M16, M8, M4, M2 e M1. M2 anticipa 516 KiB contro 164 e guadagna appena 0,42 MiB/s. Nel caso di rilascio periodico della cache a 128 KiB il guadagno simulato M2 è 8,10 MiB/s. Con le fasce residenti da 32 pagine sul file da 20 MiB e un trasporto ipotetico 128 D2, M2 scende a 80,02 contro 89,63 per G512 e 90,36 per M16. La durata delle finestre, il lavoro già in consegna e la frammentazione cambiano il segno. Non sommare questi casi né usare i p99 simulati come soglie fisiche.

## Due dischi e secondo lettore

[READ-04B](raid1-read-04.md) · [Calendari per membro](evidence/grow-threshold-01/v1/multi.json) · [Affinità e metodo](https://github.com/LoreXaI/Revival-OS/blob/c0e369ea7f1af0a2939f31cf43ce9f5dd048d7e0/tools/kirkwood-sim/growfinal/MD_THRESHOLD.md) · [Sensibilità al secondo lettore](evidence/grow-threshold-01/v1/peer.json).

MD nativo, dischi già attivi a 100 MiB/s, 10 ms per salto, 50 µs per comando. La simulazione meccanica separata impone credito continuo e file contigui. Il comando resta pendente dall'invio al completamento, il servizio esclude la coda e il trasferimento utile esclude anche posizionamento, preparazione e coda non consumata. I salti indicano discontinuità di indirizzo per membro. I contatori reali del guest mostrano una ripartizione diversa fra rd0 e rd1, ma senza tempi di servizio non identificano la simultaneità.

**Un solo file.** Nei 60 casi, entrambe le fasi di partenza e cinque crediti di consegna, zero comandi su rd1, zero cambi, zero salti e zero trasferimento simultaneo. A p64 con 256 KiB già accettabili dal trasporto, G512 arriva a 81,26 MiB/s, M16 a 98,28, M2 a 98,43. Con 384 KiB G512 arriva già a 98,28. Senza coda G512, M16 e M2 producono 60,34, 69,24 e 68,18. Queste grandezze non corrispondono direttamente ai byte RPC pendenti.

**Due file indipendenti.** Due porte da 76,5 MiB/s, consegna da 320 KiB ciascuna, 6 ms CPU/MiB, bus 512 MiB/s, fase p64 e apertura a 13 ms di distanza. Ogni lettore mantiene il proprio membro, zero cambi o salti. I tempi indicano la sovrapposizione fra membri, in ms. L'ultima colonna è una prova diversa con una porta, nessuna coda e apertura a 12 ms. Entrambi i file ricadono su rd0 con zero trasferimento simultaneo.

| Profilo | Comandi rd0 / rd1 | Pendenti / servizio | Utili insieme | MiB/s aggregati | Salti a 12 ms, una porta |
|---|---:|---:|---:|---:|---:|
| G512 | 627 / 627 | 1.902 / 1.902 | 1.833 | 151,77 | 1.123 |
| M16 | 627 / 627 | 2.486 / 2.486 | 2.441 | 151,89 | 1.123 |
| M8 | 579 / 579 | 2.498 / 2.498 | 2.455 | 151,89 | 1.091 |
| M4 | 555 / 555 | 2.504 / 2.504 | 2.463 | 151,89 | 1.075 |
| M2 | 543 / 543 | 2.507 / 2.507 | 2.466 | 151,89 | 1.067 |
| M1 | 537 / 537 | 2.542 / 2.542 | 2.501 | 151,89 | 1.063 |

Aperture simultanee sulle due porte con la medesima coda danno 152,34 per G512 e 152,38 per M2. La maggiore contemporaneità a 13 ms si traduce in appena 0,12 MiB/s. Conservare per la futura doppia Gigabit la distinzione fra lavoro pendente, tempo di servizio, dati utili e vantaggio all'utente. Nessun motivo per modificare RAID1.

Per il secondo lettore breve M2 peggiora di oltre 1 ms in 26 delle 84 aperture a 50–70 ms e migliora in 15. A 470–530 ms peggiora in 50 su 244 e migliora in 90. A 60 ms su due porte il primo MiB passa da 48,01 a 82,46 ms con marcatore iniziale a pagina 32 e a 24,99 ms a pagina 64. Sfasando di 1–20 ms rispetto al primo ingresso di ogni variante, M2 peggiora in 22 casi su 80 e migliora in 14. Una soglia lunga sposta il rischio. Queste frequenze dipendono dalla griglia. Il secondo flusso limitato a 8 MiB/s mantiene il ritmo. Non si presume una distribuzione delle aperture sul NAS.

## Verifiche e costo del delta

[Oggetti e controlli](evidence/grow-threshold-01/v1/arm.json) · [Build e ritorno](evidence/grow-threshold-01/v1/build.json) · [Manifesto](evidence/grow-threshold-01/v1/manifest.json) · [Impronte](evidence/grow-threshold-01/v1/SHA256SUMS.txt).

* ARM926, 13 nuovi avvii. Per M2/M4/M8, 52 dosi brevi e cinque estese ciascuna. Si aggiungono dieci arresti per ciascuna delle cinque M, per 221 dosi nuove fuori dalla suite guasti. Per G512, M16 e M1 si è controllata nuovamente l'identità delle riduzioni originali. Dati confrontati con sequenza ripetuta di 8 MiB, con il limite che lo scambio di periodi interi è invisibile. Controlli su buffered, splice, queue, pressione, advice, ritiro e ripresa, scrittura, mapping, troncamento, offset e concorrenza. Sul codice di produzione tutte le M superano anche 20 veti e 36 combinazioni di pressione.
* Due avvii Virtio-SCSI dedicati a M1 e M2. EIO effettivo in lettura diretta, retry, BBL e ripristino. Nella regione osservata sette concessioni da sano, zero durante check, degrado e ricostruzione e sette al ritorno. Dati, riassemblaggio e filesystem verificati. Trenta omissioni di testimoni respinte. Nessuna iniezione sulla BIO speculativa stessa. M4 e M8 senza replica autonoma dei guasti.
* Testo ARM di readahead.o in byte, G512 3.420, M16 3.520, altre quattro 3.508. Rispettivamente 84, 88 e 88 salti condizionali statici. A32 a 264 MiB ordinati p32, 109.014 posizioni percorse G512, 114.860 M16, 108.475 M8, 105.283 M4, 103.687 M2 e 102.889 M1. Sono posizioni in cammini verificati del disassemblato, inclusi predicati falsi. Nessuna equivalenza con cicli. Dati 44 B e BSS nullo, file_ra_state invariato a 32 B. Nessun timer, worker o stato aggiuntivo.
* H3 senza sonde ricostruita da sorgente. Oggetto M2 identico alla build singola. zImage M2 1.654.024 B contro 1.653.584 B, configurazione, simboli e 50 moduli identici. Applicazione inversa e ricompilazione restituiscono sorgente, oggetto e zImage G512 identici. Il laboratorio conserva i binari privatamente. La build M2 resta sperimentale.

## Scheda M2 storica, superata dalla scelta fisica di M16

1. **A** controlla base, delta unico, argomenti 128/64, credito 512/544, revoca e limiti. Conservare RootFS1, DTB, p1, moduli e ritorno alla coppia installata verificata. Nessun cambio BDI obbligatorio. Le verifiche di packaging devono riconoscere la nuova geometria prima della transizione.
2. **B** confronta G512 e M2 sullo stesso file e intervallo, dischi naturalmente in rotazione, stato cache e manutenzione registrati. Ripetere i due ordini delle dosi sulla stessa immagine. Usare locale 16 MiB e NFS N256 da 264 MiB a chiamate 128 KiB. Distinguere le READ effettive dal limite di mount. Quando già disponibile, usare il profilo a READ da 256 KiB come controllo. Registrare primo MiB, regime, pause e p99 con identica finestra, CPU globale, settori e operazioni per membro, operazioni RPC, retry e integrità.
3. **Discriminanti.** Confrontare arresti da 1,5 MiB su regioni disgiunte e un arresto oltre il primo ingresso, per esempio 2,25 MiB. A 16 MiB verificare riduzione delle operazioni e prezzo in settori. Con una seconda lettura breve anticipata e una tardiva misurare il primo MiB e il rallentamento del primo flusso. I contatori da soli non provano il marcatore né il parallelismo. Nessun risveglio deliberato o mantenimento in attività. Conservare separatamente pause ambientali e servizio a regime.
4. **Decisione.** Richiedere integrità e protezioni intatte, aggregazione ripetibile e continuità, banda e servizio del secondo entro la dispersione A/A comparabile. Accettare efficienza a banda invariata. In caso di perdita ripetibile con lettore poco profondo, peggioramento del secondo, anomalia di integrità o risultato inconcludente mantenere G512. Registrare la nuova tolleranza esplicitamente prima della prova. Il limite storico di 16 KiB resta visibile come confronto. Il banco rimane di esclusiva A/B.

La futura verifica della doppia Gigabit può riusare i calendari conservati. Nessuna nuova campagna di rete o selezione dei membri è necessaria per decidere sulla soglia.
