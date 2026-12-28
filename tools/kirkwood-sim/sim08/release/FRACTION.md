# Riporto differito a 100 Hz

Piano dopo 0b471d8. I due regolatori con lo stesso credito hanno dato
esiti CPU incerti. Per isolare la domanda di trasferibilità di ALSA
si prova un accumulatore in settori interi e residuo, aggiornato solo
con tick trascorsi. Una finestra raggiunta può avere superato 256
settori di una richiesta parziale. Richiedere margine per 383 settori
al prossimo controllo se il singolo lavoro non supera 128 settori.
Addebitare solo il delta realmente emesso e preservare la frazione
fino al tetto. Verificare su C con un oracolo in centesimi di settore.

Due terne mixed speculari. In parallelo early nativo, smooth, frazione
e late frazione, smooth, nativo. Stessa strumentazione di barriera.
Prima previsione, meno di 200 attese e 95% utili a 32 MiB/s, entro 5%
del limite. Attesi picco in 100 ms e pausa SMB inferiori al nativo.
Per preferirlo a smooth richiedere nelle due terne minori tick occupati,
scrittore non più lento, pause SMB non maggiori e banda GET almeno 95%.
Non stimare la CPU dal conteggio delle divisioni. Criteri di esclusione
di PLAN.md. Nessun aggiornamento fisico.
