# Ripristinare S1 rev2 durante la qualifica r5

Il percorso di riferimento per il TS-419P+ parte dalla p1 S1 rev2 con servizio S0 all'avvio. Se si deve ripristinare questa configurazione dopo un aggiornamento della root, usare l'immagine corrispondente all'[impronta congelata](s1-rev2.sha256) in [G2](../qualification/core-report.json). Il [percorso storico r4](README.md) rimane disponibile per verifiche indipendenti. Il suo rollback ripristina anche il crontab ridotto.

## Quali controlli eseguire offline

Servono artefatti privati in file regolari, un manifesto r5 indipendente, il modello USB risultante dal piano S1 rev2 e una nuova destinazione privata. La variabile `LAB` indica la radice del laboratorio, `ROOTS` la cartella assoluta delle nuove immagini e `S1` il digest SHA-256 già fissato per la p1 da provare. Dalla radice del checkout di integrazione con Bash e dipendenze del [banco ARM926](../qualification/README.md) disponibili, eseguire

~~~bash
set -euo pipefail
umask 077
export ROOTS S1
t=tools/rc-int-01
a="$LAB/rc-int-01-v2/a"
out=$(mktemp -d "$LAB/r5-rescue.XXXXXXXX")
python3 -B "$t/root/test-rev2.py" "$LAB"
python3 -B "$t/root/usb-plan.py" --from-rev2 "$S1" \
    "$a/usb-S1-v2/after.raw" "$a/roots-v2/S1.ext4" "$ROOTS/S1.ext4" "$out/plans"
python3 -B "$t/qualification/prepare.py" "$out/adapter"
bash "$t/qualification/profile.sh" "$LAB" "$out" S1 rescue-rev2 \
    "$S1" "$a/roots-v2/S1.ext4"
python3 -B "$t/root/test-rev2.py" "$LAB" --guest "$out" "$S1"
~~~

Il test negativo usa anche le immagini storiche S0 rev2 e S1 anteriore a rev2. Controlla il rifiuto della stessa immagine come sostituta e di impronte errate prima di accedere al guest o di emettere un piano. Il pianificatore principale confronta dimensioni, UUID, binding di p2 e indice moduli del kernel LCD Lab. Verifica la p1 nelle due direzioni, GPT e i byte esterni a p1. I file `plans/forward/plan.json` e `plans/reverse/plan.json` descrivono immagini con i soli ruoli scambiati. La pianificazione non firma né installa.

Il test guest usa l'adattatore esistente con chiavi effimere, ARM926 e p2 sintetica. Esigere in `rescue-rev2/S1/` i due PASS in `verdict.log`, la coppia attesa in `SHA256SUMS`, gli input registrati e la console. L'esercizio include una firma RSA errata, la preparazione SWUpdate, la compatibilità dei formati Samba, l'installazione e il rollback con confronto finale dell'intero disco. Il percorso `rescue/S1/` resta riservato alla prova r4.

La verifica fisica spetta al titolare del banco. Prima di procedere controllare la p1 e il layout effettivi, i bundle firmati nelle due direzioni e lo spazio reale in p2. Il modello non misura questo spazio. Ripristinare la p1 lascia invariato il kernel in NOR. Per un cambio kernel valgono i controlli [del profilo di avvio e recupero](../kernel/README.md).
