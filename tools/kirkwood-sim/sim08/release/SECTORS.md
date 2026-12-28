# Accumulatore in settori · piano dopo le due scadenze

A parità di budget, scalare per due lo stato di gate e usare centesimi
di settore. Il credito residuo è conservato fra tick. Attese da 1 a 10
tick determinate da confronti. Nessun recupero illimitato. Per la stessa
successione di emissioni, velocità e jiffies richiedere uguaglianza di
tutte le decisioni e di due volte lo stato. Controllare le chiamate
al divisore in md_do_sync compilato. La divisione per currspeed del
minimo resta comune, un divisore per sonno evitato potrebbe essere
irrilevante alla risoluzione disponibile.

Due nuovi confronti misti in ordine inverso fra gate ed accumulatore
nelle fasi early e late. Il confronto con smooth usa gli stessi due
controlli storici v2. Chiedere riduzione dei tick occupati per la stessa
dose in entrambi gli ordini senza regressione dello scrittore né del GET
e check entro 5%. Un guadagno del solo codice aritmetico non basta.
Stesse esclusioni di PLAN.md. Mantenere separati i tentativi esclusi.
