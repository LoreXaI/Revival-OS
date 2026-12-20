# C2 · riarmo IRQ dopo MISSED

Prototipo host, separato da RC-INT-01 e dalla catena di build. Il controllo R0
e il ramo con guardia differiscono nel solo ripristino di INT_MASK in uscita
dal poll. La seconda versione richiede un esito positivo di napi_complete_done.
La guardia limita le scritture anticipate quando il core richiede un nuovo giro.

Dal checkout con gli oggetti Git locali di 389ded37, Linux 6.12.119 stock,
Python 3, patch e cc, usare una directory temporanea scrivibile ed eseguibile.

```sh
python3 -B tools/rc-int-01/ethernet/review/missed.py "$LINUX" --repo "$PWD"
```

La prova ricostruisce R0 in una directory temporanea con apply.py e series.json,
poi usa estratti del driver e del core NAPI e gli ausiliari storici C1/C2.
missed.patch si applica alla copia di R0 dopo C2. Nessun aggiornamento del
manifest o dei sorgenti Linux. Il modello storico impone un riarmo per ogni
tentativo. Sul prototipo il controllo dello stub richiede invece un'accettazione
per scrittura. Il test osserva separatamente maschera, contatori, schedulazione,
integrità del ring e avanzamento. Riproduzione host del 20 dicembre 2026.

| Variante | RX tardivo | Completamenti tentati | Accettati | Riarmi | RX servito |
|---|---:|---:|---:|---:|---:|
| R0 | 0 | 2 | 1 | 2 | 0 |
| R0 | 1 | 2 | 1 | 2 | 1 |
| Guardia | 0 | 2 | 1 | 1 | 0 |
| Guardia | 1 | 2 | 1 | 1 | 1 |

La seconda schedulazione produce MISSED mentre la maschera è già chiusa per
l'IRQ iniziale. Il primo giro rifornisce uno slot e il secondo riapre la maschera.
La causa RX facoltativa arriva fra i giri, senza consegna di un altro IRQ nel
modello. Nessuna inferenza sulla frequenza fisica, sulle pause SMB o sul costo.
Prima di una proposta di adozione verificare anche la consegna IRQ concorrente,
Orion, gli avvii da timer OOM con maschera diversa, NETPOLL, i rinvii del core e
l'arresto. ETH-H e R1 non sono stati esercitati da questa prova mirata.
