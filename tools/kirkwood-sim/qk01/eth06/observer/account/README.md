# F0 · Contabilizzare la CPU di un canale con wait4

Il singolo `wait4` del supervisore include il canale e la discendenza raccolta a ogni livello. Il conteggio dei figli presenti soltanto ai due estremi perde tutti i processi brevi della prova. Per attribuire un costo al canale serve verificare anche la copertura del lavoro e il suo esito.

Prova funzionale su Linux x86_64, CLK_TCK 100, GCC 15, Python 3.14.4, strace 6.19. Usare una directory scrivibile contenente questi file, con procfs che esponga `/proc/thread-self/children` e tracciamento permesso sui soli figli della prova.

```sh
sha256sum -c SHA256SUMS
python3 -B review.py --verify result.json
python3 -B review.py
```

La verifica del JSON legge la fonte e i dati salvati. L'ultimo comando compila in una cartella temporanea locale e ripete quattro casi senza tracciamento più quattro con tracciamento. I tempi variano. Il controllo si applica ai rapporti di inclusione, agli esiti e ai conteggi. Nessun programma passato dall'esterno viene eseguito dal canale.

## Esperimento

Il supervisore crea un solo canale monothread. Il canale compie due cicli con 2 ms minimi di CPU propria ciascuno, misurati da CLOCK_PROCESS_CPUTIME_ID. Nel caso annidato ogni ciclo crea un figlio che a sua volta genera un nipote. Ciascuno dei due consuma almeno 2 ms di CPU. Il figlio attende il nipote. Il canale osserva la conclusione del figlio con waitid e WNOWAIT, controlla il contatore RUSAGE_CHILDREN e poi raccoglie il figlio con wait4. Il supervisore raccoglie l'intero canale una sola volta.

| Caso | Creati con il canale | Figli diretti raccolti dal canale | CPU totale ammessa in µs |
|---|---:|---:|---:|
| base | 1 | 0 | 4.167 |
| nested | 5 | 2 | 13.036 |
| child-error | 5 | 2 | esclusa, nipote concluso con 17 |
| gap | 5 | 2 | esclusa, codice 0 ma una conferma su due |

Nel caso nested il vettore `pending` riporta zero all'apertura, due presenze sommate sui due controlli intermedi e zero alla chiusura. Ogni controllo intermedio vede un solo figlio terminato, ancora da raccogliere. RUSAGE_CHILDREN rimane invariato prima del wait, poi totalizza 8.583 µs a fronte di 8.582 µs dalla somma dei due wait4 interni. I 4.375 µs propri sono letti prima dell'invio del rapporto e dell'uscita. Il totale esterno comprende anche la coda finale. Per ogni timeval la conversione in microsecondi tronca le frazioni, per cui il controllo tollera due microsecondi per coppia di campi utime e stime. Questo limite riguarda il formato dei campi.

Il conteggio indipendente usa `strace -f -qq -c` filtrato sulle sole creazioni riuscite del processo sintetico e dei discendenti. Si conservano solo i conteggi della replica tracciata. Non si usano intervalli della macchina intera per attribuire processi al canale. L'assenza di figli ai bordi e la CPU dei figli raccolti da sole non identificano quante creazioni sono avvenute.

## Limiti

Questo albero chiuso con attese sincrone mostra come interpretare il costo terminale. Si escludono figli non attesi e separati dall'albero, ruoli concorrenti nello stesso processo e configurazioni prive di procfs compatibile. Le conferme del caso gap sono simulate. Il codice non dimostra l'equivalenza delle guardie, né permette di ricavare una quota per ciclo o per GET. Nessuna inferenza sui tempi ARM. In un confronto futuro vanno tenuti separati i due canali, la CPU del supervisore, il trasporto SSH e la CPU globale. Il valore ammesso per canale è solo il wait4 esterno, senza aggiungere le misure interne.
