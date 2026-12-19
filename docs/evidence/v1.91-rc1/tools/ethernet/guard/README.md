# Guardia del banco Ethernet

La prova locale usa Python 3.10 o successivo e una shell POSIX. Se disponibile, verifica anche BusyBox sh. Dalla radice del progetto si esegue con

```sh
python3 -B docs/evidence/v1.91-rc1/tools/ethernet/guard/test_guard.py
```

La libreria non configura destinazioni. Il runner privato fornisce i controlli di ammissione, il processo di trasporto, il salvataggio dei dati e l'arresto dei figli. Le prove qui incluse avviano solo figli locali. Il lettore di `/proc/interrupts` richiede la configurazione Kirkwood a CPU singola e una riga univoca per il vettore di eth0.

## Criteri di arresto

| Osservatore | Periodo | Silenzio massimo | Avvio | Condizione di disponibilità |
| --- | ---: | ---: | ---: | --- |
| IRQ | 1 s | 3 s | 8 s | Due risposte valide con intervallo positivo |
| Salute | 4 s | 9 s | 10 s | Una risposta valida |

Le due sessioni procedono separatamente. La scadenza decorre dall'ultima risposta valida o dall'avvio. Un errore imposta la cancellazione condivisa, anche in fase di avvio. Il monitor lascia concludere una richiesta pendente alla chiusura entro la scadenza ordinaria.

Il tasso usa solo due letture successive del vettore nella sessione IRQ. Il confronto esatto è `100 * irq_delta > 5500 * elapsed_cs`. A 5.500 IRQ/s esatti la soglia è rispettata. Sono anomalie anche un arretramento del vettore, una regressione rispetto all'uptime iniziale e, fra campioni successivi, un intervallo nullo o negativo. La prima lettura del monitor si confronta con il riferimento iniziale per le regressioni, senza stimare un tasso sull'intera preparazione del banco.

Su entrambi i canali, una variazione di `unhandled` rispetto al riferimento interrompe la prova in qualsiasi direzione. La regola include il passaggio da zero a uno, una diminuzione e l'azzeramento. Un valore già presente al riferimento resta visibile. La nuova verifica di `last_unhandled_ms` interrompe anche se il valore di `unhandled` è uguale e il timestamp è cambiato. Due gruppi distinti possono ad esempio iniziare entrambi da 1. La diminuzione del solo `count` si annota senza arrestare la prova, perché il core IRQ riapre periodicamente la propria finestra.

## Lettura dei dati

- `sample` identifica la richiesta nella sessione. `host_send_s` e `host_reply_s` delimitano la lettura sul clock monotono del client. `client_s` conserva la compatibilità con il ricevitore precedente e, in assenza di risposta, registra quando è stata rilevata l'anomalia. Per attribuire un intervallo intero a una finestra di carico, includerlo solo se l'invio del primo campione e la ricezione del secondo vi ricadono. Per la media pesata usare la somma dei delta divisa per la somma delle durate NAS.
- `nas_uptime_cs` è l'uptime in centesimi di secondo. `irq` è il totale del vettore, assente nel canale salute. Uptime, vettore e stato spurious sono letture successive. Le durate del NAS e gli orari host hanno riferimenti distinti.
- `count`, `unhandled` e `last_unhandled_ms` sono valori del core IRQ. `unhandled_state`, `count_decreased` e `last_changed` descrivono il confronto. Il timestamp è modulare. Un valore di 1 indica lo stato osservato della sequenza aggregata. Da questi dati non si ricava il numero di ritorni IRQ_NONE della singola azione Ethernet. Eventi che lasciano identici entrambi i valori controllati fra due letture possono sfuggire.
- `failure` indica il primo motivo della riga. `reasons` conserva i motivi simultanei di un campione. Una precondizione esplicita, per esempio `remote-storage`, include il codice di uscita. `ssh-eof` indica una chiusura senza risposta, `ssh-error` identifica il codice 255 del trasporto. Una scadenza, un frame malformato e il superamento del limite IRQ hanno motivi distinti. Una fase di controllo remota può comprendere più verifiche.

## Portata della verifica

Il replay ridotto della quiete B usa solo uptime, totale del vettore e valore di `unhandled`. I campi mancanti restano costanti nel test. Il primo intervallo passa da 5.362 a 164 e avrebbe fermato questa guardia. Il successivo passaggio da 164 a 331 viene testato a parte. I dati della vecchia guardia su r4 e A conservano tassi e orari di ricezione, insufficienti per ricostruire letture grezze, istanti di invio o la precondizione che ha preceduto l'EOF.

La lettura aggiuntiva di spurious sulla sessione IRQ ha un costo ancora da misurare sul banco. Prima di confrontare le prestazioni, ripetere il riferimento con la stessa strumentazione. Le prove locali non qualificano il comportamento temporale del NAS.
