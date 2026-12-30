# Quale dose può osservare RX84?

Precisazione prima delle esposizioni sul Kirkwood. Il [piano](PLAN.md)
rimane quello congelato. RX84-16 e RX84-13 della campagna ASYM accettano
solo 1, 16 o 256 MiB. Per la verifica OFF/ON/OFF usare quindi **16 MiB**
a condizioni uguali, anziché i 64 suggeriti. La dose contiene 256 blocchi
da 64 KiB e 255 intervalli a regime. Con 963 si condividono 65.535 eventi
fra tick, scheduler, softirq, IRQ, poll e cause. Il confronto non si estende
automaticamente alla dose prestazionale di 256 MiB a sonde spente.

Il controllo di custodia nel ciclo resta attivo ogni 16 blocchi nel
riferimento, ogni 13 nel discriminante. L'origine è CLOCK_MONOTONIC
prima di ARMED. Il primo intervallo comprende anche l'attivazione
del mittente. Tenere separati innesco e regime. Per le raffiche occorre
il programma del produttore. Le statistiche prive di questa separazione
restano descrittive. Il profilo HR senza registrazione usa modo 2, mask 0
e capacità 1, con arresto esplicito entro 30 secondi e header sano.

I risultati [del guest](../../kernel/hr-softirq-01/README.md) usano invece
fixture TCP di loopback, 4 MiB per invio, due invii per cattura valida.
Il MAC e il timer del guest sono differenti. Le registrazioni nel dossier
permettono il replay della logica di decodifica, senza proiezione sui tempi.
