# B2 · Previsione RAM prima del replay

Base `f5d0fb125865539cc2de4867d8305f29dbcf39e2`. Ramo di laboratorio a READ massimo 120 KiB. Valutare software e AF_ALG separatamente.

Prevedo che conservare un solo temporaneo per handle attivo nel worker tolga le due richieste all'allocatore del messaggio nei READ successivi e riduca i fault durante la raccolta, soprattutto a intervalli di due secondi. Restano le copie di andata e ritorno. La pulizia e la memoria trattenuta rendono improbabile un beneficio netto ripetibile.

Verificare prima che i READ abbiano forma e ritmo confrontabili e che si osservino riusi. Un conteggio invariato delle allocazioni del messaggio smentirebbe il meccanismo. Fault di raccolta invariati nelle repliche distanziate a pari domanda smentirebbero la previsione sul ripopolamento. La prova continua serve per il contrasto di cadenza. La previsione di assenza di beneficio netto cade con guadagno CPU o progresso replicato sopra deriva a sonde spente e nessuna regressione su memoria, sicurezza, servizi e concorrenza. I soli fault non bastano. Senza confronto fisico l'esito resta ignoto.
