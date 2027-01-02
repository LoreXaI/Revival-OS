# READ-04B · Errori di lettura sul ramo Relative512

Due boot ARM926 6.12.119-opt01 su VersatilePB con 256 MiB, Virtio-SCSI, rete assente, p1 RC2 67d1d758 montata RO noload e init shell. RAID1 sintetico metadata 1.0, due membri rotazionali, bitmap disabilitata. Si riusano il guest GROW512, la catena di patch di mdcheck su LDMIA-U, il laboratorio OPT-01/02 e la ricetta DIAG-V3. Il modulo Relative512 contiene tre sonde printk. Il parametro hdd_next_kib passa da 0 a 512 con rilettura e torna a 0 prima del check. La base storica del runner usa le etichette LDMIA-U e RR-RETURN. Identificano la base e il ripristino del parametro, non implicano l'uso di RR-LBA. La prova verifica impronta, rifiuto di un modulo errato e nota GNU del modulo caricato.

* **triple**. Tre letture Linux AIO O_DIRECT da 512 KiB inviate insieme superano la condizione stretta nr > AIO_PLUG_THRESHOLD in fs/aio.c. La prima, settore MD 31744, va a rd0. Alla seconda, 32768, la sonda osserva seq_start=31744, next=32768, pending=1 e recovery=0. Il ramo di rivalutazione HDD è percorso e la scelta cade su rd1 con R1BIO_FailFast a zero. L'errore effettivo su sdc settore 34816 provoca il retry sullo slot 0. I tre risultati sono completi, le aree esterne alla sentinella risultano tutte zero e la sentinella è identica. Al terzo settore iniziale, 33792, è attestata la rivalutazione, non il membro finale. Il test esige il passaggio effettivo sul ramo e fallisce se il timing lo impedisce.
* **fault**. Con una singola lettura diretta da 4096 byte al settore MD 32768 il primo errore su sdb è seguito da retry sullo stesso slot 0. La dicitura del kernel «other mirror» da sola non certifica un cambio di membro. Durante il recupero l'errore di scrittura sul ricambio sdd lascia [UU], write_error, want_replacement e 15 intervalli da 128 settori. Il contenuto sul ricambio è errato, il peer e la lettura logica coincidono con la sentinella. La prova rimuove il ricambio difettoso e ne usa un altro, sde, con BBL finale vuota.
* In entrambi i boot la degradazione è indotta esplicitamente dopo il retry. Le letture in degradato e durante recover sono integre. Dopo il ritorno al selettore ordinario check con mismatch 0 e digest uguali all'atteso sui 130944 settori dati di ciascun membro rimasto. Seguono mkfs ext4, copia e verifica, check e repair, riassemblaggio RO, ulteriore verifica ed e2fsck. L'ordine conta perché mkfs riscrive il volume. Il digest dell'area dati precede mkfs. Le righe di errore duplicate da dmesg valgono una sola consegna. L'elenco bbl_sectors vuoto di triple significa nessun intervallo acquisito in quella prova.
* Un tentativo preliminare con due letture in RO ha lasciato entrambe su rd0. Per la seconda, pending=0 e recovery=4 (MD_RECOVERY_INTR) malgrado sync_action idle. Mancava il guasto richiesto su rd1. È conservato come negativo nel deposito privato in again/run/fault1/console, SHA-256 01732b29c3bb14a67a71b40a998f95bf80467db358b17f61c204de9799e7b70a. I cambi concomitanti di modo e numerosità impediscono di isolare una causa con quel confronto.

Il bit ff è R1BIO_FailFast, non REQ_FAILFAST_DEV. Questi boot non impostano il flag FailFast dei membri, non misurano il readahead buffered né le prestazioni dell'hardware, non esercitano un'intera release o un guasto di alimentazione. Le altre condizioni del selettore sono coperte separatamente da mdcheck. Nessuna conclusione per varianti diverse da Relative512.

## Riproduzione

Dalla radice tools/kirkwood-sim nel worktree sperimentale, con archivio locale e toolchain delle campagne. Preservare il vecchio deposito e usare una destinazione nuova per rigenerare. L'impronta del kernel può cambiare per metadati di compilazione. Le console contengono elementi variabili. Confrontare prima i testimoni semantici.

~~~sh
R="$(git rev-parse --path-format=absolute --git-common-dir)/.."
LAB="$R/out/lab-results/raid1-read-04"
OLD="$LAB/guest-b"
nice -n 19 python3 -B -m read04.virt04b.reduce "$OLD" | cmp - "$OLD/evidence.json"
G="$(mktemp -d "$LAB/replay.XXXXXXXX")"
PY="$R/out/smb-191-server/env/bin/python"
nice -n 19 python3 -B -m read04.virt04b.build "$R" "$G"
nice -n 19 "$PY" -B -m read04.virt04b.guest "$R" "$G" "$G/triple" 1
nice -n 19 "$PY" -B -m read04.virt04b.guest "$R" "$G" "$G/fault" 0
nice -n 19 python3 -B -m read04.virt04b.reduce "$G" > "$G/evidence.json"
~~~

Il riduttore verifica anche dodici omissioni singole nei log. Le due serie di file privati sono identificate nella ricevuta evidence.json. Le opzioni di QEMU indicano il guasto configurato, la console distingue consegna, decisione MD e risultati sulle copie. I dati sono sintetici.
