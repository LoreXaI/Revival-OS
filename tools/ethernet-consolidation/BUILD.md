# Ricostruzione verificabile

Il ramo è un dossier. I file in questa directory sono esclusi dalla serie di scheda. Nessuna azione modifica la root di prova, genera un DTB per il dispositivo, installa un kernel o trasferisce dati. L'unico sorgente del kernel cambiato fra i profili è `drivers/net/ethernet/marvell/mv643xx_eth.c`. Tutti i cambi avvengono in una copia privata. Usare un albero di build per operatore, con percorsi assoluti senza spazi. Conservare separatamente gli output.

## Prerequisiti

Clone Git completo con gli oggetti dei rami [Ethernet](https://github.com/LoreXaI/Revival-OS/tree/389ded37b221669903200be7f369efce8482325c), [MEM-01](https://github.com/LoreXaI/Revival-OS/tree/29214f170259a58575da8ffac3a038b355db3cd1), [policy](https://github.com/LoreXaI/Revival-OS/tree/73a727824138d6410ce479260c6f961c47977ed6) e della candidata fissata. Consultare anche [R1](https://github.com/LoreXaI/Revival-OS/blob/29214f170259a58575da8ffac3a038b355db3cd1/tools/kirkwood-sim/mem01/R1.md), [ibrido](https://github.com/LoreXaI/Revival-OS/blob/29214f170259a58575da8ffac3a038b355db3cd1/tools/kirkwood-sim/mem01/HYBRID.md) e [piano fisico](https://github.com/LoreXaI/Revival-OS/blob/29214f170259a58575da8ffac3a038b355db3cd1/tools/kirkwood-sim/mem01/LAB.md). La riproduzione pubblica usa Git locale e i dati ridotti del dossier. Gli originali voluminosi restano nell'archivio scientifico.

Servono Bash, GNU patch, make, tar, xz, bc, flex, bison, dipendenze di compilazione Linux, Python 3.11+, compilatore host con ASan e UBSan, prefisso assoluto della toolchain Bootlin ARM GCC 13.3.0 con binutils 2.41. La [scheda delle build](inventory/README.md) riporta i dettagli. Se mancano flex e bison, il solo ripiego locale è `GENERATED_FROM` sulla directory fidata della campagna contenente source e build, con gli stessi input di Kconfig e DTC. Il preparatore confronta i file .l e .y e adatta i percorsi nei comandi di generazione. Questo ripiego dipende dai derivati originali già disponibili. La configurazione LCD è [fissata qui](lcd.config). Impostare `CROSS_COMPILE` incluso il trattino finale e `LINUX_ARCHIVE` sul [tarball 6.12.119](https://cdn.kernel.org/pub/linux/kernel/v6.x/linux-6.12.119.tar.xz).

## Da checkout pulito

Dalla radice del ramo, dopo aver acquisito la copia mainline indicata, tutto il resto è locale. Il controllo completo fallisce se i digest del riferimento non coincidono. In caso di differente toolchain, trattare il risultato come una nuova serie da verificare separatamente.

```bash
set -euo pipefail
export JOBS=4
T=tools/ethernet-consolidation
work=$(mktemp -d)
tip=1e61db4fe7c354e8414e0ea90424301678ab0d41
curl -fsSL "https://raw.githubusercontent.com/torvalds/linux/$tip/drivers/net/ethernet/marvell/mv643xx_eth.c" -o "$work/mainline.c"
source "$T/env.sh"
bash "$T/prepare.sh" "$LINUX_ARCHIVE" "$work/kernel"
bash "$T/verify.sh" "$work/kernel" "$work/mainline.c"
python3 -B "$T/build.py" "$work/kernel" "$work/images"
cmp "$work/images/arm.json" "$T/arm.json"
python3 -B "$T/upstream/replay.py" "$work/kernel/r4.c" "$work/mainline.c" \
    "$work/kernel/profiles/mem" "$work/net" > "$work/net.json"
cmp "$work/net.json" "$T/upstream/host.json"
python3 -B "$T/build.py" "$work/kernel" "$work/original" --stable "$work/net/6.12.119"
cmp "$work/original/arm.json" "$T/upstream/arm.json"
git status --porcelain
```

Per ricostruire solo il controllo e le alternative principali usare `--profiles r4-firmware R0 ETH-H R1` sul primo build.py con una directory nuova. Gli output parziali contengono solo le righe richieste. I sorgenti intermedi verificati sono già in `$work/kernel/profiles`. Gli script non modificano il catalogo o le patch usate dal firmware. Non eseguire contemporaneamente due build o verifiche nello stesso albero. Al termine il sorgente torna a r4. Per riusare i risultati selezionare la directory esportata del singolo profilo, mai lo stato incrementale di Kbuild.

## Ordine, dipendenze e rimozione

[prepare.sh](prepare.sh) controlla archivio, configurazione, nove patch e ordine della serie, verifica che il driver sia rimasto identico e genera due configurazioni. [series.py](series.py) materializza ogni profilo con SHA del sorgente e della patch o generatore. Verifica applicazione e inversione esatte con GNU patch, senza fuzz o offset. I nomi nel [manifest](manifest.json) identificano un singolo genitore. I file di altre campagne si leggono dai due commit in testa al manifest. `flags` elenca tutte le definizioni per oggetto necessarie nel profilo, con prefisso `CONFIG_MV643XX_ETH_`. Nessuna definizione per il percorso ordinario.

| Output | Abilitazione | Disattivazione |
|---|---|---|
| r4-firmware | Nove patch di scheda, configurazione LCD | Stato di ritorno sorgente. Per l'immagine in NOR seguire il [manifest di recupero](inventory/RECOVERY.md) |
| C1 → R0 | C1.patch, quindi C2.patch | Invertire prima C2 per C1, poi C1 per r4 |
| H1 → H2 → H3 → ETH-H | Quattro delta H nell'ordine indicato | Invertire in ordine H4, H3, H2, H1 fino al genitore richiesto. Per valutare una singola correzione sul driver originale usare i [diff U](upstream/README.md) |
| R1 oppure R1B | H-to-R1.patch oppure H-to-R1B.patch su ETH-H | Invertire il solo delta dell'allocatore e ripartire da ETH-H. Vietato sommare le patch complete alle guardie |
| r4-C0, c1-C0, c2-C0 | Generatore C0 sulla precisa base e IRQ_DIAG | Rigenerare il genitore e togliere la definizione per oggetto |
| ETH-T0, MEM-T0 | C2 con C0 → ETH-T0 → MEM-T0-R0 | Tornare al profilo precedente con i suoi flag, poi rigenerare R0 per OFF |
| R1-hist, R1B-hist | Una sola patch lab sull'allocatore corrispondente | Invertire la stessa patch. La cattura inattiva lascia il costo della sonda |

Per inversione manuale lavorare su una copia con la sorgente esatta della riga scelta, partendo dalla radice Linux. Esempio per R1, con `T` assoluto, `patch --batch --fuzz=0 -R -p1 < "$T/patches/H-to-R1.patch"`. Ricontrollare il digest del genitore. La rigenerazione dall'archivio è preferibile. Il replay confronta anche le forme complete H.patch, R1.patch e R1B.patch di MEM-01. H seguita dal delta R1 e R1 completa su R0 devono dare il medesimo file. Le patch agiscono su un solo percorso.

## Perimetro delle prove

[build.py](build.py) genera zImage e oggetti LCD per i riferimenti e gli allocatori, oggetti per gli intermedi e le sonde aggiuntive, oggetti NETPOLL separati per la serie priva di sonde. NETPOLL è abilitato tramite NETCONSOLE e non è il profilo della candidata. Il confronto storico copre driver, oggetto, configurazione, zImage, .notes e vmlinux.symvers delle quattro immagini. La riproduzione di una zImage non dimostra l'identità di wrapper, root, DTB e moduli. Build W=1 non implica assenza di warning nel resto del kernel.

[verify.sh](verify.sh) verifica l'inventario Git, il ricalcolo A3, i diff di laboratorio e gli estratti C con sanitizer, incluso il [replay C2](c2.txt). Il confronto Orion riproduce 1.750 righe uguali e il modello C2 copre 8.575 carichi e 65.318 callback a budget positivo. Contiene anche controlli negativi ereditati. Una prova superata conferma l'esito atteso della fixture, inclusi i limiti documentati. Ulteriori verifiche private sono descritte in [inventario](inventory/README.md) e [review](review/README.md).

## Risultati del consolidamento

Su Linux 6.12.119 sono stati generati 25 oggetti per la serie Revival e 16 per la valutazione delle correzioni sul driver originale. Nove profili hanno anche una zImage LCD. I quattro riferimenti r4 OFF, r4+C0, C1+C0 e C2+C0 coincidono con le impronte della campagna per tutti i campi confrontati. Le nuove immagini OFF hanno la medesima configurazione LCD e gli stessi 6.301 export. È stato usato il ripiego documentato per i sorgenti generati Kconfig e DTC. Il kernel completo ha emesso avvisi W=1, fra gli altri in bios32.c e in commenti kernel-doc. Nessun errore di compilazione. Il file [arm.json](arm.json) include i digest completi. Il confronto indipendente da checkout pulito usa un secondo albero Linux estratto dall'archivio.

| Profilo LCD | zImage B | SHA-256 .notes, prefisso | text dell'oggetto B |
|---|---:|---|---:|
| r4-firmware | 1.653.264 | 04cb150c | 20.960 |
| C1 | 1.652.840 | de84711a | 21.032 |
| R0 / C2 | 1.653.272 | ffc080d0 | 21.268 |
| ETH-H | 1.653.552 | 31ead436 | 21.432 |
| R1 | 1.653.000 | 9b1c68bf | 21.536 |
| R1B | 1.653.424 | 5d798e02 | 21.552 |

La colonna text di GNU size include anche dati di sola lettura. Non è un conteggio di istruzioni eseguite. L'istogramma porta R1 a 22.560 B e R1B a 22.584 B, rispettivamente +1.024 e +1.032 B. Per entrambe le alternative la BSS passa da 16 a 2.328 B, i dati inizializzati restano a 270 B. Il costo in CPU del lock e dell'aggiornamento resta aperto. Il costo in zImage non si deduce dalla dimensione dell'oggetto.
