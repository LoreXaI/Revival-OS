# SIM-08 · Domanda di CPU prima di cond_resched

Solo diagnostica, nessuna retroazione. Stesso kernel con S5 e con
S5+7. Due ordini early OFF/ON e late ON/OFF in parallelo, check
originale e SMB cifrato da RAM, nessuno scrittore aggiunto. Per ogni
avvio confrontare il tratto di check sicuramente dentro il GET con
gli intervalli sicuramente esterni, escludendo margini di 250 ms e
gli intervalli ambigui di clock. Separare i due punti cond_resched.
Atteso aumento della frazione di campioni con un altro runnable
durante il GET in entrambi gli avvii. Richiedere anche smbd visibile
al tick. Confrontare stima a tick e a decisione, tempo di cessione,
richieste e cambi di contesto effettivi. Una variazione di banda o
di CPU oltre il 5% fra OFF e ON richiede particolare cautela.
Nessuna pretesa di identificare l'altro runnable con un solo bit.
Definizioni di validità e stop del piano precedente.
