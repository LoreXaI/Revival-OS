# PHY-01-DIAG · Come riprodurre la variante della 96?

Laboratorio offline per TS-419P+ 6282. Il [dossier](../../wiki/docs/testing/phy01-diag.md) distingue verifiche ARM926 e condizioni ancora da qualificare. La [scheda per B](HANDOFF-B.md) descrive i vincoli del successivo eventuale turno fisico. Nessun programma qui installa il firmware sul NAS.

## Quali ingressi servono?

Base Git `c2d0cab569d378afee69eaf8322e2450eb82db93`, Linux 6.12.119 e [ricetta 96](../candidate-191/README.md) in modalità trial. Usare l'intera storia necessaria a `9f4f372`, Bootlin GCC 13.3.0, binutils 2.41, CROSS_COMPILE assoluto, Python 3 con pexpect, zlib, bison, flex, m4, kmod ed e2fsprogs 1.47.2. I programmi verificano i digest degli ingressi vincolati. Kconfig Kirkwood `e6f1dd08`, guest `da0aea5b`. Il target supportato è ARM LE a core singolo, PREEMPT_NONE, HZ 100. Evitare il riuso della sonda su SMP e kernel preemptible senza nuova revisione.

Dalla radice del ramo, predisporre percorsi assoluti. O è una directory privata nuova, capiente, esterna a Git. LINUX è il tar.xz verificato. CFG e VCFG sono le due configurazioni. PAIR è la coppia NOR della 96 già pronta, DTB è il file SATA-01B e P1 la root operativa b4a5403a. Non usare p1 di laboratorio come ingresso dell'altra build.

```sh
set -eu
umask 077
D="$PWD/kernel/phy01"
python3 -B "$D/build.py" "$LINUX" "$CFG" "$O/base" --control
for i in a b; do
    python3 -B "$D/build.py" "$LINUX" "$CFG" "$O/$i"
done
python3 -B "$D/package.py" "$O/base" "$O/a" "$O/b" "$PAIR" "$DTB" "$P1" "$O/kit"
python3 -B "$D/package.py" "$O/base" "$O/b" "$O/a" "$PAIR" "$DTB" "$P1" "$O/reverse"
diff -qr "$O/kit" "$O/reverse"
CC="${CROSS_COMPILE}gcc"
"$CC" -Os -Wall -Werror -static -s "$D/collect.c" -o "$O/collect.arm"
env -u CC python3 -B "$D/test-s12.py" "$O/a/src/drivers/net/ethernet/marvell/mv643xx_eth.c" --arm-cc "$CC" --qemu "$QA"
python3 -B "$D/test-md.py" "$O/a/src" --arm-cc "$CC" --qemu "$QA"
(cd "$D" && python3 -B -m unittest -v test_reduce)
```

Per il lotto v1 la prima build partiva da una copia dei sorgenti vergini della 96 già estratti e la seconda da una nuova estrazione. L'assemblatore richiede identità di sei artefatti Kbuild e 50 moduli. Controlla il delta dei simboli esportati, gli ingressi NOR, i tre moduli variati, i cataloghi usati dopo lo switch, la decompressione e le due radici. Una terza composizione dopo la rimozione di una variabile inutilizzata è identica. Le note ELF non sostituiscono il confronto del resto degli artefatti. La firma per il dispositivo resta fuori dal kit.

## Quale kernel gira nel guest?

VersatilePB esercita gli stessi sorgenti strumentati con MD e RAID1 incorporati, dischi SCSI temporanei, ARM926, 256 MiB e rete limitata al guest. IMAGES contiene rootfs.ext4 53d0f3c3 e versatile-pb.dtb c206bc02. QEMU è qemu-system-arm 1b1bc461. Ogni prova crea immagini ordinarie nuove. Eseguire esclusivamente il chiamante host, mai guest.sh su una macchina reale.

```sh
python3 -B "$D/build.py" "$LINUX" "$VCFG" "$O/plain" --guest --control
python3 -B "$D/build.py" "$LINUX" "$VCFG" "$O/guest" --guest
run_guest() {
    python3 -B "$D/guest.py" "$IMAGES" "$QEMU" "$O/$2/obj/arch/arm/boot/zImage" "$CC" "$O/$1" "${@:3}" >"$O/$1.log" 2>&1
}
run_guest control plain --control
run_guest diag guest
run_guest control2 plain --control
run_guest extra2 guest --extra
python3 -B "$D/report.py" "$O"
python3 -B "$D/reduce.py" "$O/diag/burst.bin" 12 45188
python3 -B "$D/reduce.py" "$O/diag/md.bin" 80 0
python3 -B "$D/reduce.py" "$O/extra2/solo.bin" 16 0
```

Usare Bash. Il campione di costo a tre avvii è stato raccolto con bbf1bbe. Il controllo aggiuntivo 12c86d8 separa in due chiamate la scadenza del proprietario e il check. Il primo tentativo combinato superava i 40 s della shell dopo la prova di abbandono. La raccolta incompleta rimane esclusa. Le latenze del guest dipendono anche dall'host.

## Quali prove richiedono l'archivio privato?

Per i 12 avvii storage si riusa la fixture `rc191-r5/guest/adapter/tools/async-tx-dma/md/base.py` 8c4df9b1 e il runner nativo d07bb550. Il file mdtest conservato nel lotto riporta la preparazione. Usare la directory radice del laboratorio come LAB e la directory della fixture come J. Compilare i moduli guest dello stesso albero con ARCH=arm e CROSS_COMPILE. Installarli con INSTALL_MOD_STRIP=1 in O/md/OFF/modroot, eseguire depmod per 6.12.119 e formare modules.sha256 con le impronte dei .ko ordinate per percorso da lib/modules. Inserire il contenuto di lib/modules in modules.ext4 da 16 MiB con mkfs.ext4 -d. Nel profilo OFF collocare kernel/arch/arm/boot/zImage e SHA256SUMS di quest'ultimo, modroot/lib/modules/modules.sha256 e modules.ext4. Il wrapper adatta solo la release attesa. La p1 fornita rimane in snapshot, con catalogo guest montato a parte.

```sh
export BASE_ROOT="$P1" BASE_SHA256=b4a5403abf2528fe82fd61ae058fe2ba23d5756993fce432f3ccea2c14aa54c2
export TARGET_ROOT="$O/kit/diag.ext4" TARGET_SHA256=9e3f6bfd7f5dfa35168f81ee76fd5cb8217c99cc7bb89273610dbb14cecdd35c
python3 -B "$D/matrix.py" "$J/base.py" "$LAB" "$O/md"
mkdir "$O/usb"
bash "$J/rescue.sh" "$LAB" "$O/usb"
```

Il launcher 4ebf7dec applica rescue-r4.patch db59ed21 al test 3477c020. Occorrono runtime di recupero, fixture RC25, spazio temporaneo di almeno 7 GiB e chiavi effimere generate dal test. Il primo tentativo col percorso generico /state resta escluso. Il derivato 48421c6d verifica /var/lib/revival-state. Il kernel EHCI di soccorso 4e87cb81 e il writer ebf4db61 esercitano installazione, ritorno e preparazione USB. La nuova CPIO sul Kirkwood resta da avviare.

Sul deposito originale X usare `python3 -B kernel/phy01/audit.py "$X"` e confrontare il JSON con audit.json. Richiede anche la controverifica di B, i log, il collector, le immagini e gli artefatti effettivi. Una nuova esecuzione avrà cronologie e firme di laboratorio proprie.

Per il riscontro separato di contabilità dello scheduler e costo di procfs vedere [S5 e S7 nel guest ARM926](sched/README.md).

## Come verificare il confronto RAID1 senza avviare il firmware?

Il controllo offline `raid1_compare.py` accetta solo le immagini e i kernel
identificati per il turno 96 e DIAG v1. Non è un microbenchmark. Estrae il
modulo con debugfs in sola lettura, verifica la rilocazione e riproduce i 64
byte identici del simbolo sui dati sintetici con QEMU user. Il binario di
prova è autonomo, assemblato per ARMv5TE, senza libc. Un secondo passaggio
del riduttore usa la registrazione S5/S7 del guest v1 per controllare i limiti
di attribuzione. I numeri del controllo fisico entrano solo come dose ipotetica.

Dalla radice del ramo, usare binutils Bootlin 2.41, e2fsprogs 1.47.2, qemu-arm
10.2.1 e i file immutati del laboratorio. BASE e DIAG sono le due directory
con `.config` e `vmlinux`. P1 è la p1 operativa c2d0cab. KIT contiene
`diag.ext4`. GUEST è il file `diag/md.bin` del laboratorio PHY-01-DIAG.
SOLO è l’estratto `wiki/docs/testing/evidence/phy01/resume-v1/solo.json`
di experimental/kirkwood-sim a 48a762b. Il prefisso CROSS_COMPILE include
il trattino finale. Il riepilogo nell’allegato è consultabile senza gli ELF.

~~~sh
D=kernel/phy01
E=wiki/docs/testing/evidence/phy01-diag/raid1-v1
python3 -B "$D/raid1_compare.py" "$BASE" "$P1" "$DIAG" "$KIT/diag.ext4" \
    "$GUEST" "$SOLO" "$CROSS_COMPILE" "$QEMU" | cmp - "$E/result.json"
(cd "$D" && python3 -B -m unittest test_raid1_compare)
~~~

Il tracciamento di ogni singola istruzione serve al solo controllo del
percorso. Non convertire il tempo dell’emulazione in cicli del Feroceon.
La pianificazione di una misura eventuale è nella [scheda S5](s5.md).
