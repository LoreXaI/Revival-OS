# Verificare il margine prima di addestrare

**Per ogni nuova campagna calcolare prima il massimo recuperabile con un selettore ideale.** Separare le famiglie prima di leggere gli esiti e registrare metrica, vincoli e soglia di utilità. Si generano soltanto i controfattuali di sviluppo e validazione. Non aprire la riserva indipendente. Senza bracci comparabili il margine è ignoto e occorre completare la misura.

Dalla directory della politica, con file in formato ML-01 e una destinazione nuova, eseguire

```bash
python3 -B -m unittest discover -s precheck
python3 -B precheck/oracle.py "$DEV" "$OUT/oracle.json" --threshold-pct 1
```

Per ogni scenario si considera la build ammissibile con la minore CPU. Il guadagno percentuale è la CPU risparmiata divisa per la CPU del fisso, scelto solo sul training. Ogni scenario pesa ugualmente. Una variante che serve meno lavoro o viola la latenza non partecipa al minimo. Distinguere il massimo su un singolo scenario dalla media dei massimi. La soglia dell'1% riprende la campagna ML-01. In un nuovo dominio stabilire la soglia prima di vedere i dati e motivarla anche con il costo di osservazione e applicazione.

- `NO_GO` ferma il percorso se la media non supera la soglia in entrambi i gruppi o se il fisso viola vincoli di servizio. In quest'ultimo caso si riapre il problema di ammissibilità.
- `REVIEW_OBSERVABILITY` richiede di verificare la separabilità con soli segnali antecedenti, la robustezza a rumore e costi, e il bilancio del servizio. Un limite teorico positivo non autorizza da solo un fit.

La [ripetizione retrospettiva](ml01.json) su ML-01, senza ricalcolo dei modelli, dà **NO_GO**. Fra le 864 condizioni di training C1 migliora su C2 in 18, con massimo 4,462% e media sull'intero training 0,065635%. In validazione r4 recupera qualcosa in 6 casi su 144. Anche il migliore dei sei vale solo 0,033697%. La media è 0,001325%. Lo strumento non legge modelli, predizioni o dati di test. Non modifica l'esperimento iniziale.
