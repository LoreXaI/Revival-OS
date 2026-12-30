# SCHED-00 · Prove della politica in uso

Da questa directory in un clone con BusyBox e Python 3.10+ eseguire

```sh
python3 -B policy.py ../.. | cmp - policy.json
python3 -B history/guest.py | cmp - history/guest.json
```

La prima prova esegue in una directory temporanea il programma distribuito
con i sostituti della fixture host. Prima di eseguirlo controlla le impronte
di script e fixture. Il checkout di questo quaderno mantiene quelle di
4734d02. Per un albero aggiornato passare il percorso di una copia della
revisione indicata. Non occorre il NAS. Le impronte p1 in policy-source.json
provengono dal controllo su immagine privata e non si ricavano dai sostituti.

La seconda prova rilegge oggetti Git immutabili, anche dopo l'archiviazione
dei rami. [Limiti e confronto in entrambi gli ordini](history/README.md).
La nuova prova di arrivo tardivo nel guest usa separatamente il laboratorio
[Kirkwood](https://github.com/LoreXaI/Revival-OS/tree/2b32f9b6967db76c309d5821d7f9e137fd2c0692/tools/kirkwood-sim/sched00).
