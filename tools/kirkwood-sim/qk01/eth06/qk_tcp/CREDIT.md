# QK-W04 · Credito residuo e primo segmento corto

L'osservazione retrospettiva in [ACK.md](ACK.md) riguarda W02 e W03. La conferma usa altre quattro connessioni, ciascuna in un nuovo avvio ARM926. Non si aggiungono casi alla riserva F5. I rispettivi piani e i precedenti verdetti misti restano immutati.

## Modello condizionale

Assumiamo una risposta lunga, una finestra costante W senza scaling, MSS M di 1.448 B, una coda di dati sufficiente, limiti di aggregazione non vincolanti e una finestra massima osservata pari a W. Le condizioni di riferimento provengono dai sorgenti Linux 6.12.119 del guest.

* In tcp.c, tcp_xmit_size_goal usa tcp_bound_to_half_wnd e arrotonda a MSS interi con un massimo di segmenti. Nelle condizioni ipotizzate il gruppo candidato contiene K = floor(W / (2 M)) segmenti.
* Dopo due gruppi pieni, il prefisso è P = 2 K M. Se il mittente non ha ancora incorporato l'avanzamento dell'ACK rispetto all'origine della risposta, restano R = W − P byte.
* In tcp_output.c, tcp_snd_wnd_test richiede spazio per un MSS se lo SKB è più lungo di un MSS. Se R < M assumiamo che il mittente debba attendere e incorpori l'ACK fino a P. Prevediamo il primo taglio a W + P e spazio visibile residuo zero.
* Se R è maggiore di M ipotizziamo che tcp_mss_split_point ammetta il resto corto, a condizione che quota, regole di Nagle e altri limiti lo consentano. Prevediamo il primo taglio a W e spazio visibile P. Il caso esattamente allineato al MSS è fuori campo.

Il criterio verifica insieme la posizione e lo spazio dopo il segmento sulla NIC virtuale. L'ACK relativo si ricava dalla loro somma meno W. L'istante di ricezione e quello di elaborazione nel mittente restano distinti. Una serie di trame adiacenti non identifica un singolo SKB. Le previsioni dell'avanzamento sempre presente o sempre assente sono confronti secondari.

## Replica

Dalla directory qk01 con D impostata alla directory qk-window-v3, la verifica usa Python e gli allegati. Per history.json occorrono anche i due lotti antecedenti. La prima risposta completa è sempre riportata separatamente e non entra nel punteggio. Il terminale corto di integrità non è una risposta completa.

~~~bash
python3 -B -m eth06.qk_tcp.ack_runs "$(dirname "$D")" | cmp - "$D/history.json"
python3 -B -m eth06.qk_tcp.verify_credit "$D/plan.json" "$D/window.json.gz" | tail -1 | cmp - "$D/summary.json"
python3 -B -m unittest test_eth06_credit test_eth06_ack
~~~

Solo per una nuova esecuzione isolata si usano i prerequisiti di [WINDOW.md](WINDOW.md), una directory privata T vuota e i clock distinti per filtro e guest. Il programma di prova è ricostruito dal sorgente originale verificando il digest esatto.

~~~bash
set -eu
umask 077
python3 -B -c 'from eth06.qk_tcp.verify_credit import runner; import sys; sys.stdout.buffer.write(runner())' > "$T/window_w04.py"
for arm in a b c d; do
    "$PY" -B "$T/window_w04.py" "$D/plan.json" "$arm" "$T/$arm"
done
python3 -B -m eth06.qk_tcp.verify_credit "$D/plan.json" "$T/new.json.gz" --pack "$T"
~~~
