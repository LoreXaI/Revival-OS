# Quali tempi può distinguere S7 al controllo MD?

Questa è una verifica su guest ARM926 Linux 6.12.119. La ricetta ordinaria e il kit PHY-01-DIAG v1 rimangono invariati. Il [dossier](../../../wiki/docs/testing/phy01-diag.md) riporta i risultati, i costi della lettura di procfs e le limitazioni. Nessun programma di installazione. Usare soltanto il chiamante host con dischi QEMU sintetici. Lo script interno test.sh crea un array e va eseguito esclusivamente dal chiamante nel guest effimero.

## Riproduzione

Usare la [toolchain, le immagini e i prerequisiti del kit](../README.md). LAB identifica il deposito privato dei risultati. Servono la configurazione risolta e l'immagine del guest nativo SIM-08, il kit v1 e le evidenze di compilazione e di identità della 96. WORK e OUT sono directory nuove e distinte. Usare percorsi assoluti. Il riduttore controlla anche le impronte del kernel effettivamente passato a QEMU. Riprodurre il guest esteso solo per qualificare una modifica o una nuova misura. Per verificare la consegna basta il replay.

```bash
set -eu
umask 077
D="$PWD/kernel/phy01"
mkdir "$WORK" "$OUT"
for i in a b; do
    python3 -B "$D/sched/build.py" "$LINUX" "$LAB/sim-08/config-arm926" "$WORK/$i"
done
cp "$WORK/a/obj/.config" "$OUT/config-plus"
cp "$WORK/a/obj/arch/arm/boot/zImage" "$OUT/plus.img"
cmp "$OUT/config-plus" "$WORK/b/obj/.config"
cmp "$OUT/plus.img" "$WORK/b/obj/arch/arm/boot/zImage"
run_sched_guest() {
    python3 -B "$D/guest.py" "$IMAGES" "$QEMU" "$2" "$CC" "$OUT/$1" --sched "$1" >"$OUT/$1.log" 2>&1
}
run_sched_guest native "$LAB/sim-08/native.img"
run_sched_guest diag "$LAB/phy-01-diag/qemu/zImage"
run_sched_guest plus "$OUT/plus.img"
```

Per ricalcolare l'estratto con i grezzi privati porre OUT uguale a `$LAB/phy-01-diag-sched`. Confrontare l'output con results.json dell'allegato sched-v1. Una nuova esecuzione produce tempi e conteggi propri.

```bash
python3 -B "$D/sched/report.py" "$LAB" "$OUT"
(cd "$D" && python3 -B -m unittest test_reduce)
(cd "$D/sched" && SCHED_RAW="$OUT" python3 -B -m unittest test_report)
```

## Confine di compatibilità

La variante plus inserisce 5.12 soltanto nel guest sched-v1, con entrambi i gruppi S5 e S7 attivi e ACTION_CHECK. Abilita SCHEDSTATS per selezionare SCHED_INFO. La sola configurazione non misura il costo della sonda o viceversa. L'uso di SCHED_INFO cambia il layout del task e introduce contabilità anche a sonde spente. Non mescolare moduli e immagini. Il formato base PY01 non trasporta l'identità della build. L'evento locale 5.12 ha un significato diverso nell'esperimento SIM-08 v2. Usare solo il manifesto del lotto, l'immagine e lo [schema](sched-v1.json) abbinati. L'estensione viene rimossa dal parser alla fine della decodifica. Il riduttore v1 ordinario continua a rifiutarla.

Dopo il calcolo della velocità (6), all'ingresso (7) e all'uscita (8) delle attese, il record condivide minor, punto e motivo con S5. Le due letture sono ordinate e separate. Sulla CPU unica il campione protegge la lettura delle metà dei due contatori a 64 bit disabilitando localmente le IRQ, senza aggiornare il clock della coda. Bit 0 per need_resched, bit 1 per la presenza di altri eseguibili. Le letture registrano il valore all'istante del controllo. Gli interi alti e bassi rappresentano nanosecondi. I cambi di contesto e pcount sono contatori a 32 bit. Rifiutare reset e ritorno a zero nella finestra.

S7 separa solo sequenze complete sullo stesso thread. A ogni uscita bloccante associa il risveglio e la ripresa. Per un'uscita con stato zero considera il thread ancora pronto. Conta separatamente i risvegli mentre il thread è ancora corrente. Rigetta cronologie ambigue, tracce perse, scadute e troncate. La classificazione per stato richiede un controllo indipendente con i contatori del task, perché il kernel può aggiornare lo stato durante il passaggio allo scheduler. Le finestre vanno dal primo all'ultimo punto osservato. Le attese ancora aperte alla chiusura restano censurate.
