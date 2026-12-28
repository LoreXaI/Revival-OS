# Il confronto delle copie RAID1 è sensibile alla stessa distanza fra buffer?

**MEM-04C · Linux 6.12.119 · candidata 96 e guest R4.** Non possiamo trasferire l'anomalia di `memcmp` della prova applicativa a MD. Possiamo però identificare un altro costo ricorrente. **In entrambe le immagini il check confronta le copie un byte alla volta**, anche per pagine intere e allineate. Vale la pena misurarne la quota sul core prima di modificare la dimensione logica del check o il controller. Nessun cambiamento a firmware o banco.

[Dossier](mem04c.md) · [Controllo sulla distanza fra buffer](mem04c-confronto.md) · [TLB software di QEMU](mem04c-tcg.md) · [Comandi e completamenti](mem04c-sata.md) · [Profilo 96](evidence/mem04c/v1/profile.json)

[Riscontro fisico separato in RAM sulla 96](mem04c-ram1.md)

## Chi esegue il confronto?

* **Esperimento di lettura.** Il programma statico `/init` della matrice storage MEM-04C monta ext4 direttamente su `/dev/sdb` nel guest e verifica il contenuto dopo ogni lettura. Nel [primo eseguibile ARM](evidence/mem04c/v1/guest.json) il ramo a `0x11764` chiama `0x2505c`. Nel [controllo cronometrato](evidence/mem04c/v1/control.json) è `0x117b8 → 0x24bfc`, nel [lotto traslato](evidence/mem04c/v1/shifted.json) `0x11750 → 0x2504c`. Verificati tutti i 956 byte della funzione nei tre ELF, identici a `memcmp.o` nella libc statica Bootlin. I simboli `memcmp` e `__memcmpeq` coincidono. La routine contiene un percorso a parole per confronti lunghi e allineati. Cambiare la distanza virtuale di una pagina conserva l'allineamento a parola. La prova non localizza il fenomeno in uno specifico livello di cache o TLB.
* **Check RAID1.** Per una verifica richiesta, Linux [riserva pagine distinte per copia](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid1.c#L174-L202) con [allocazioni singole](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid1-10.c#L43-L57). Dopo le letture [raid1d](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid1.c#L2717-L2733) passa attraverso `sync_request_write` a [process_checks](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid1.c#L2255-L2366). Sceglie una copia valida e confronta le altre, in ordine inverso di pagina con la lunghezza effettiva del segmento. Il primo scarto tronca il confronto di quella copia e l'accounting interessa i settori dell'unità. Con `MD_RECOVERY_CHECK` e letture riuscite la discordanza non genera una riscrittura. Errori di lettura, riparazione e ricostruzione richiedono percorsi distinti.

## Quali precedenti hanno affrontato questo costo?

* **2018, stesso chiamante.** [Florian-Ewald Mueller, proposta inviata da Jack Wang](https://lkml.rescloud.iu.edu/1810.1/02253.html), 128 array RAID1 con I/O intenso e check su ciascuno. Il gruppo riporta con `perf top` una quota attribuita a `memcmp` da `process_checks` di circa il 50%, scesa al 4–10% confrontando parole da 64 bit e tornando ai byte sulla prima differenza o sulla coda. Nel [seguito della discussione](https://lore-kernel.gnuweeb.org/lkml/20181009161336.1abf11d48a9adf40486c30eb@linux-foundation.org/T/) Wang precisa x86-64. Andrew Morton segnala il rischio di indirizzi disallineati e suggerisce un ripiego. La quota relativa nel profilo non misura il guadagno di throughput, né predice il costo su un singolo array ARMv5.
* **2021, carico differente.** Il [commit di Linus Torvalds 291d47cc](https://github.com/torvalds/linux/commit/291d47ccad191322524d77e0769dadcc8a811630) risponde a una [segnalazione di Nikolay Borisov](https://lore.kernel.org/lkml/20210721135926.602840-1-nborisov@suse.com/) sulla deduplicazione `FIDEDUPERANGE`. Confronta `unsigned long` tramite `get_unaligned` soltanto con accessi disallineati efficienti. Conserva l'ordinamento lessicografico tornando ai byte alla prima parola diversa e per la coda. Nel carico provato la gestione supplementare dell'allineamento costava di più. Il commit non integra direttamente la proposta del 2018. La selezione è in compilazione e sulla 96 resta esclusa anche se entrambe le pagine sono allineate.
* **Verifica successiva.** Sia [6.18.68, lib/string.c](https://github.com/gregkh/linux/blob/v6.18.68/lib/string.c#L665-L698) e [RAID1](https://github.com/gregkh/linux/blob/v6.18.68/drivers/md/raid1.c#L2222-L2306), sia [mainline ec4bfec8](https://github.com/torvalds/linux/blob/ec4bfec84a86f7dc056c3d44d7bf27e394e2c2d7/lib/string.c#L648-L681) e [relativo RAID1](https://github.com/torvalds/linux/blob/ec4bfec84a86f7dc056c3d44d7bf27e394e2c2d7/drivers/md/raid1.c#L2203-L2288) mantengono il predicato generico e la chiamata per segmento. Ispezione dei sorgenti, senza affermazioni sul binario di altre architetture.

## Che cosa deve rimanere invariato?

Il [selettore MD](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/md.c#L5140-L5151) imposta `REQUESTED` e `SYNC` per check e repair, aggiungendo `CHECK` solo al primo. Una [lettura riuscita](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid1.c#L2038-L2054) basta per `R1BIO_Uptodate`. Dopo l'ultima lettura, `process_checks` sceglie la prima copia riuscita in ordine di slot. Non è un voto di maggioranza né una verifica di quale contenuto sia corretto.

| Due copie, unità di S settori | Incremento di `mismatch_cnt` | Check | Repair |
|---|---:|---|---|
| Due letture riuscite, dati uguali | 0 | Nessuna riscrittura per confronto | Stesso esito |
| Due letture riuscite, almeno un byte diverso | S | Segnala e lascia i dati | Prepara la copia dal primario al secondario |
| Una lettura fallita, altra valida | S | Salta il confronto sulla copia fallita, può riscriverla | Stessa possibilità |
| Tutte le letture fallite | Nessun confronto per questa unità | Interrompe la sincronizzazione richiesta | Stesso esito |

Il [ramo di scrittura](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid1.c#L2326-L2395) scarta i dispositivi marcati `Faulty` e l'esito dipende anche dal completamento effettivo. **Un check non garantisce assenza di scritture in caso di errore.** La correzione [b7c178d9 del 2025](https://github.com/torvalds/linux/commit/b7c178d9e57c8fd4238ff77263b877f6f16182ba), presente nel [ramo 6.12 con 387461fb](https://github.com/gregkh/linux/commit/387461fba314bba719d0277136ae397ff4d48c12), tratta l'assenza di sorgente nel chiamante `sync_request_write`, prima di entrare nel confronto. Con check o repair e nessuna lettura riuscita imposta `MD_RECOVERY_INTR` e chiude l'unità in errore. Nel resync non richiesto resta il tentativo distinto `fix_sync_read_error`.

Il [contatore esposto](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/md.c#L5188-L5195) è [azzerato per il nuovo ciclo](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/md.c#L8990-L9003). Viene sommato S per ogni copia secondaria discordante o fallita esaminata. Un solo byte diverso in 64 KiB vale 128 settori, anche se il primo scarto tronca il confronto. Zero non certifica che il ciclo sia stato completato o che i dati di due copie concordi siano corretti. Anche la [documentazione MD](https://github.com/gregkh/linux/blob/v6.12.119/Documentation/admin-guide/md.rst#L628-L680) distingue il conteggio in settori dal numero reale di errori.

La [costruzione delle letture](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid1.c#L2974-L3041) rispetta il limite di sincronizzazione e le transizioni dei blocchi difettosi. Le [pagine del BIO ricostruito](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid1-10.c#L95-L114) possono terminare con una frazione di pagina. A 4 KiB, `vcnt` vale S/8 arrotondato in alto e `page_len[j]` è il numero effettivo di byte da confrontare. Esempio con S = 9, prima 512 byte della seconda pagina e poi, se uguali, 4.096 della prima. Un confronto dell'intera seconda pagina potrebbe segnalare differenze fuori dall'unità.

## Cosa mostrano gli artefatti compilati?

Le due configurazioni ARMv5 hanno pagine da 4 KiB e GCC 13.3.0. In [lib/string.c](https://github.com/gregkh/linux/blob/v6.12.119/lib/string.c#L654-L687) il percorso a parole dipende da `CONFIG_HAVE_EFFICIENT_UNALIGNED_ACCESS`, assente in entrambe. Il disassemblaggio conferma il codice effettivo. Il guest usa il kernel attestato nel piano di lettura, distinto dalle immagini strumentate SIM-08.

| Reperto | 96 Feroceon | ARM926 VersatilePB |
|---|---|---|
| Configurazione e zImage, prefissi SHA-256 | `e6f1dd08`, `a94678e0` | `da0aea5b`, `2c0e1ba3` |
| Build | Ottimizzata per dimensione, RAID1 modulo | Ottimizzata per prestazioni, RAID1 integrato |
| Chiamata in `raid1d` | `R_ARM_CALL memcmp` a `0x57e8` nel modulo | `bl` a `0xc038ce28` |
| `memcmp` del kernel | `0xc0340754` | `0xc05758c8` |
| Ciclo sul cammino uguale | 8 posizioni ARM da `0xc034076c`, inclusa `ldmne` condizionale | 6 da `0xc05758e0`, inclusa `bxne` condizionale |
| Letture dati per byte | due `ldrb` | due `ldrb` |

**Deduzione a dose fissa.** Con due copie leggibili e identiche, 16 unità da 64 KiB per MiB logico richiedono 256 confronti di pagina e 2.097.152 istruzioni di caricamento a byte nel ciclo. Le 8.388.608 posizioni del ciclo principale sulla 96 includono le istruzioni condizionali saltate, escludono prologo, test finale e chiamanti. Non sono cicli CPU né accessi DRAM. Fondere i BIO in comandi più grandi a valle non elimina questo lavoro. La distanza fra le pagine di due membri resta ignota e cambia con allocazione e riuso. Non è fissata dalla distanza fra i due buffer dell'applicazione.

## Quale verifica cambierebbe la decisione?

Prima stimare quanto pesa il confronto rispetto ai 27,79 ms globali per MiB logico del [check isolato](evidence/phy01/resume-v1/solo.json). S5 e S7 delimitano il percorso MD e la disponibilità del core senza isolare `memcmp`. Solo se necessario, misurare a campione il confronto di intere unità in una variante guest separata, con controllo a sonde spente e costo della lettura del clock. Confrontare pagine uguali e differenze al primo, ultimo e singoli byte interni, lunghezze parziali, errori e annullamento. Conservare il conteggio dei settori discordanti e la semantica delle scritture.

Per un futuro confronto locale MD interessa solo l'uguaglianza. La [prova isolata](mem04c-pagine.md) confronta parole allineate da 32 bit, una o quattro per iterazione, mantenendo il ripiego a byte su indirizzi disallineati e code esatte. Combinare le differenze con OR conserva ogni scarto. Un semplice XOR cumulativo può azzerarsi se due parole presentano la stessa differenza. Nessuna lettura può oltrepassare il segmento, anche quando si riscontra una differenza nel primo byte di un gruppo. Una sostituzione con il solo nome `bcmp` non garantisce risparmio, dato il [rinvio generico a memcmp](https://github.com/gregkh/linux/blob/v6.12.119/lib/string.c#L689-L706). Anche [pages_identical](https://github.com/gregkh/linux/blob/v6.12.119/include/linux/mm.h#L4149-L4154) si appoggia a [memcmp_pages](https://github.com/gregkh/linux/blob/v6.12.119/mm/util.c#L1150-L1161). Nell'ELF 96 a `0xc00942dc` questa funzione chiama lo stesso `memcmp` su 4.096 byte, non compare tra gli export di `Module.symvers` e non accetta una lunghezza parziale.

Nessun cambiamento globale a libc, all'architettura ARM o alle funzioni di confronto. Riesaminare solo a integrità invariata e con costo globale, avanzamento RAID e latenze concorrenti misurati sul medesimo lavoro. La velocità di QEMU non quantifica il guadagno sul Kirkwood.

## Come controllare le impronte?

Ispezione offline degli artefatti privati, ricostruibile con gli ELF delle build corrispondenti. Le due build 96 A/B concordano. Decompressi in memoria i flussi XZ della 96 e gzip del guest, i contenuti coincidono con le rispettive `Image`. I confronti sono statici e non attestano un nuovo avvio. Usare l'objdump ARM della toolchain indicando ELF e modulo della versione corretta.

```sh
"$OBJDUMP" -dr "$RAID1_96" | grep -B2 -A3 'R_ARM_CALL.*memcmp'
"$OBJDUMP" -d --disassemble=raid1d "$VMLINUX_GUEST" | grep -B2 -A3 '<memcmp>'
"$OBJDUMP" -d --disassemble=memcmp "$VMLINUX_96"
"$OBJDUMP" -d --disassemble=memcmp "$VMLINUX_GUEST"
sha256sum "$VMLINUX_96" "$RAID1_96" "$VMLINUX_GUEST"
```

| Oggetto | SHA-256 |
|---|---|
| vmlinux 96 | `e6413c73265e1d2c8719741c57081f0b6b369c203876f77c73c8f7d80db7286d` |
| raid1.ko 96 installabile | `017fd7f2f4536cc85999a25dcfb543bb4effbc64737bba65c945603f5e0de073` |
| vmlinux R4 guest | `324ebe3cac059b5ca65e0a33db4bd9801f22ae390f88dcda2707ba57e2931f6f` |
| 956 byte libc, offset nei tre file init originale, controllo e traslato `0x1505c`, `0x14bfc`, `0x1504c` | `26b589568ba452e68aa00df661511b5ffd3f6ca5c9b399675b89774926d833d0` |
