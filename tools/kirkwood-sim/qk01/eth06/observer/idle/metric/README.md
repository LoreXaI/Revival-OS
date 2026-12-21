# SYS-01 · scadenza del controllo kernel

**Esito locale.** Su entrambi i commit il controllo di età crea due processi quando il file di riferimento è già valido. Allo scadere del minuto il ramo completo ne crea 36, con una differenza di 34. La controprova isola il meccanismo che può produrre lo scarto osservato nel guest. Per attribuirlo a una determinata invocazione servono anche il suo grafo di esecuzione e il momento associato alla scadenza.

## Sorgenti e replica

La lettura di Git è locale sui commit fissati cf205050549800bd6593fad9b82eab1fc34fc8c7 ed e08fad155df79cfed2047ac12942c120c614b9e2. In metric.json compaiono le impronte delle cinque sorgenti per versione e, nell'ordine, di metric_due, counter_value, changed_counter e del blocco da if metric_due kernel-check fino al successivo if metric_due capacity-check escluso. I quattro estratti sono byte identici. Le versioni di revival-storage-events nella p1 corrispondono alle rispettive sorgenti. Gli altri quattro file sono comuni.

Per la matrice essenziale usare Python 3, Git, BusyBox host e una directory di lavoro privata. REPO indica il repository. Per la replica estesa aggiungere strace, debugfs e il runtime ARM926, con QEMU_ARM riferito a qemu-arm e ARM_ROOT alla radice delle librerie e di bin/busybox. P1_CF e P1_E08 indicano le immagini regolari di archivio già identificate da 6a9f0aad e f84e7320 rispettivamente. L'opzione images controlla i cinque contenuti per immagine tramite debugfs in lettura. Non monta nulla né ricalcola l'impronta di tutta la p1. Impostare CORE a un processore consentito.

    python3 -B metric.py "$REPO"
    taskset -c "$CORE" python3 -B metric.py "$REPO" --images "$P1_CF" "$P1_E08" --arm "$QEMU_ARM" "$ARM_ROOT" --trace | cmp - "$D/metric.json"

Il confronto byte per byte richiede binari e piattaforma equivalenti. Lo script crea unicamente file e collegamenti temporanei nella directory corrente. La verifica del proprietario in private_file usa UID e GID dell'esecutore e ata_partition_disk accetta i due file regolari della fixture al posto dei nodi a blocchi. Nessun dispositivo reale. Il ramo prova il percorso ordinario a contatori invariati. Un eventuale avviso sarebbe intercettato dal comando false della shell.

## Impostazioni e tempi

La p1 contiene storage-defaults.tsv con kernel_check_minutes pari a 1 e capacity_check_minutes pari a 5. Il caricatore storage-settings.sh assegna in quest'ordine capacità e kernel dai campi 4 e 5. Nella composizione QK-01 del profilo standby, extras.sh righe 15–17 crea e monta uno stato vuoto a ogni avvio. Il file edits della composizione non sostituisce le impostazioni. Lo script di ingresso e le modifiche della prova non forniscono un override storage-maintenance. Questo documenta la configurazione ricostruita. La console storica non certifica direttamente il valore in memoria a ogni chiamata. I digest della composizione locale usata sono i seguenti.

* init.sh 5718f6bd46b57e02754256654e011ec3de1a02547ee27376c9eb05fbb4479d56
* extras.sh 4939c0e31ccbd030d73bba4b3f3add9e66844b89c7acea05d5cc8826f6c5c8e2
* edits 57b14957e31b90d1ce3085039e9176b8572a20ba7b720d98088fc031296eb1c9

Le prime 27 righe numeriche di matrix riportano minuti, intervallo in secondi, decisione (1 indica scaduto). I casi a due minuti sono diagnostici. Seguono 7 casi da rinnovare per generazione diversa, orologio arretrato, valore non numerico, campo in eccesso, riga incompleta, vuota o assente. Infine le righe step riportano uptime, rinnovo kernel e rinnovo capacità da basi separate inizialmente a 100. Si simulano pubblicazioni riuscite con atomic_line. A 160 e 220 il kernel si rinnova. A 219 la distanza dal controllo precedente è 59. A 400 scatta solo la capacità. Il ramo df vero aggiorna il proprio orologio soltanto con un valore di uso valido. Nessun df o controllo di capacità del valutatore C è esercitato. La decisione reale usa uptime_seconds troncato e campionato prima di ensure_monitor. Intervalli tra avvii di script, exec di processi figli o sostituzioni di file non misurano il punto di lettura dell'uptime.

## Perché 34

Si usa il profilo dei due membri QK con contatori SCSI pari a zero, registri preesistenti, generazione stabile e nessun attributo ext4 errors_count nella sysfs sintetica. Quei dati sono riprodotti su file in una directory temporanea. Le creazioni riportate sono processi figli riusciti dopo il lancio della shell. Lo script unisce le syscall sospese e riprese da strace ed esclude CLONE_THREAD, inclusi i thread interni di qemu-user.

* 2 comuni per ls e awk nella verifica del file kernel-check.
* 2 aggiuntive per le sostituzioni di comando del contatore ext4, anche se assente.
* 15 aggiuntive per ciascun membro. Di queste, 8 riguardano il percorso ata_member, includendo la sostituzione esterna, state, due readlink, printf e grep, partition e rotational. Seguono 1 per diskseq, 2 per iotmo_cnt, 2 per validare il vecchio contatore e 2 per mktemp e mv nella riscrittura atomica.
* 2 aggiuntive per mktemp e mv nell'aggiornamento della data kernel-check.

A 59 s nessuno dei tre record è sostituito. A 60 e 61 s sono sostituiti tutti e tre. La shell ARM eseguita da qemu-user usa i programmi esterni dell'host. Risultano 2 e 18 exec esterni oltre al lancio. La BusyBox host esegue molti applet internamente, con 0 e 2 exec. Entrambe mostrano 2 e 36 creazioni. Al primo passaggio, se compaiono contatori ext4, cambiano i membri o manca la cronologia, il numero può cambiare. Il conteggio non stima tempi, CPU fisica o protezioni rimosse e non è una calibrazione.
