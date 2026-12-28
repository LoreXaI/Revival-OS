# SIM-07 · Regressioni da conservare

**Una buona media può nascondere un ordine sbagliato.** I controlli storici seguenti conservano separatamente l'errore di livello, le inversioni e le parità. Sono verifiche sulle conclusioni pubblicate. Resta aperta la validazione fisica indipendente dei costi integrati.

Dalla directory `tools/kirkwood-sim` eseguire

```sh
python3 -B -m unittest sim07.test_history
python3 -B -m sim07.history
```

`history.report()` restituisce un oggetto serializzabile in JSON. La sezione `sources` vincola i nove estratti a percorsi e SHA-256 nel ramo sperimentale al commit `83771aa2cf2caae6d3882467ec2d6bbd01a4a7a4`. La verifica rifiuta estratti modificati. Nessun accesso a campagne grezze, riserve, registro monouso o rete. Nessuna taratura. I test possono essere rimossi con il modulo senza mutare i risultati storici.

## Come leggere ciascun confronto

- **SIM-05.** Nella [validazione C2](../adapters/k5_ethernet/validation.tsv) su SMB cifrato con NFS libero a 500/0 µs, l'errore percentuale assoluto medio sugli IRQ/s è 1,478% e il verso rispetto a 250/0 risulta invertito in due posizioni fredde su tre. `opposite` esclude le parità. La [scansione simulata](../examples/k5/findings.json) ad alto costo cambia due volte il segno della mediana CPU C2 meno C1 tra fasi adiacenti, 400→402 e 404→406 µs. Non equivale a due cambi di scelta sicura, perché 400 e 406 ammettono astensione.
- **K6.** Dalla sola [tabella SIM-06](../k6/sim06/SIM06.md), valori pubblicati arrotondati, una osservazione per cella. Con NFS a 8 MiB/s e READ da 8 MiB, l'errore assoluto di pausa cresce da 0,20 a 2,50 s rispetto a K4. Con READ da 256 KiB scende da 6,80 a 1,40 s, contro 1,43 s della proporzione semplice. La somma dei tassi SMB e NFS passando da 8 MiB a 256 KiB cambia di +0,33 anziché −0,40 MiB/s con NFS limitato e +1,02 anziché −0,89 con NFS libero. Arrotondamento a due decimali per servizio prima della somma.
- **QK-01.** La [replica guest](../../../wiki/docs/testing/evidence/qk01/v1/comparison.json) conserva gli invarianti. I tempi fisici restano aperti. In [RC8](../../../wiki/docs/testing/evidence/qk01/rc8/errors.json) le mediane per direzione riducono tre errori medi assoluti su quattro rispetto alla mediana comune. Sul recheck durante PUT l'errore cresce da 2,894 a 3,466 MiB/s. Sono riferimenti retrospettivi dello stesso avvio, senza previsione QK per quella sessione. Nel [replay sul core](../../../wiki/docs/testing/evidence/qk01/core-v1/results.json) con allineamento centrale, CESA meno software riduce l'attesa in 383 punti su 453 e la aumenta in 34. Sono differenze simulate su emissioni fisse.
- **ETH-06 turno 94.** La [validazione già consumata](../../../wiki/docs/testing/evidence/eth06/val-94-v1/validation.json) sul medesimo avvio usa GE0 a 4 MiB/s, TX/RX singolo o doppio. Dai quattro conteggi interni T0 si ricalcolano MAE, MAPE e coppie di segno opposto per previsione originale e riferimento. La MAPE passa da 67,13% a 7,04% per IRQ e da 64,34% a 6,57% per poll. Restano due inversioni su sei per ciascun contatore. Le sei coppie condividono finestre.
- **ETH-06 turno 95.** [Confronto trasferito](../../../wiki/docs/testing/evidence/eth06/close-95-v1/score.json) e [decisione](../../../wiki/docs/testing/evidence/eth06/close-95-v1/decision.json) rimangono legati alle impronte delle previsioni originali e trasferite. Solo RX è completo. L'errore medio assoluto di banda, 0,000877 MiB/s con ritmo imposto, coesiste con un'inversione di segno sul costo CPU globale di R1 isolata. I contrasti con previsione zero restano distinti. Per SMB 07 e 08 gli errori assoluti sul massimo intervallo sono 138,67 e 44,76 ms. Mancano i contrasti completi SMB e misto. 05, 06 e 09 diagnostiche, 10–12 mai avviate.

Per confrontare una variante futura separare domini, scadenze di servizio, segno di ogni contrasto e avanzamento dei concorrenti. Una previsione nuova richiede criteri congelati prima di sessioni indipendenti. Nessuna di queste tabelle riapre una campagna o giustifica una politica permanente.
