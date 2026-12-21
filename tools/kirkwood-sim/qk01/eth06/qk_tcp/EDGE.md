# QK-W03 · Il primo taglio vicino a 22 MSS

La previsione segue QK-W02 e usa quattro nuovi avvii ARM926. A e D ripetono la finestra di 32.768 B. B e C si trovano 128 B sotto e sopra 22 × 1.448 B. Il client SMB usa la stessa sequenza di richieste per ogni avvio. Il proxy termina TCP e il filtro cambia soltanto la finestra sulla tratta emulata. Il tempo del filtro sull'host resta separato dal tempo delle trame lato guest.

Per ciascuna risposta il primo taglio è la fine del primo segmento con meno di 1.448 B di dati che precede la fine della risposta Direct TCP. L'ACK cumulativo relativo più recente visibile si ricava dalla fine del segmento più lo spazio residuo meno la finestra W. La sua osservazione non indica quando il mittente abbia aggiornato la propria finestra. Si verifica il bordo visibile con spazio residuo zero.

## Criterio congelato

La prima READ è separata. Il protocollo richiede almeno otto corrispondenze su nove nelle READ 2–10 per ciascuno dei due controlli e per C. Tutti e tre hanno nove corrispondenze al bordo W + 22 MSS. B discrimina tra il numero di MSS interi contenuti in W e un gruppo di 22 MSS fisso. Il primo taglio di B cade a W con 28.960 B di spazio residuo visibile, nove volte su nove. Nessuna corrispondenza con i due modelli. Il verdetto resta misto.

Nel solo B il **secondo** taglio nelle stesse nove risposte cade a 63.456 B, due volte W, con spazio residuo zero. È una lettura successiva all'esperimento. Non sostituisce il primo taglio. La prossima osservazione utile è la finestra effettivamente elaborata dal mittente al momento dell'invio. Un ulteriore conteggio di segmenti non permette di ricostruirla.

## Verifica senza rete

Da qk01, D indica la directory degli allegati qk-window-v2. La riga finale del verificatore è il riepilogo JSON. Gli altri messaggi riguardano il controllo delle singole sessioni.

~~~bash
python3 -B -m eth06.qk_tcp.verify_edge "$D/plan.json" "$D/window.json.gz" | tail -1 | cmp - "$D/summary.json"
python3 -B -m unittest test_eth06_edge test_eth06_limit
~~~

Per replicare le quattro acquisizioni occorrono gli stessi ingressi locali e le condizioni di isolamento di WINDOW.md. Usare una nuova directory privata T, con percorso assoluto breve. Il generatore ricostruisce la copia del programma di prova con due sole differenze verificate per digest, il piano e le tre finestre ammesse. Non sovrascrivere gli allegati.

~~~bash
set -eu
umask 077
python3 -B -c 'from eth06.qk_tcp.verify_edge import runner; import sys; sys.stdout.buffer.write(runner())' > "$T/window_w03.py"
for arm in a b c d; do
    "$PY" -B "$T/window_w03.py" "$D/plan.json" "$arm" "$T/$arm"
done
python3 -B -m eth06.qk_tcp.verify_edge "$D/plan.json" "$T/new.json.gz" --pack "$T"
~~~
