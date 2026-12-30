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

## Confronti ammessi

Usare `continuity.rx84(record, control=16, burst=0, busy_ticks=None)` sul
record integro con origine assoluta e a trasporto già verificato.
Per i registri ASYM precedenti usare `continuity.measure(gaps, first)`
con intervalli e primo blocco in ns, lasciando base assente. Il divisore
del costo della cornice CPU è la dose effettiva. I tick sono a 100 Hz.
La misura per processo e il tempo trascorso rimangono separati.

Per il profilo imposto da otto blocchi specificare `burst=8`. Conservare
insieme e separatamente le 511 riprese e i 3.584 intervalli interni a
256 MiB. L'indice di confine è quello programmato in byte. L'accodamento
può spostare la pausa visibile sul ricevitore. Solo i marcatori del mittente
consentono di misurare l'attesa realmente introdotta.

`probe_cost(off1, obs, off2)` confronta il tempo dell'intera dose con
il più lento dei controlli, usando l'inviluppo fissato nel piano.
`contrast(ref1, trial1, trial2, ref2)` si applica ai due ordini speculari
a parità di percorso, formato, mittente, dose, custodia e condizioni.
Gli intervalli interni sono il riferimento sulle raffiche. Una variazione
positiva indica vantaggio. Il confronto verifica la concordanza e il rumore
dei riferimenti inclusi due tick per la CPU globale. Restano da verificare
risoluzione strumentale, soglie del piano, validità delle acquisizioni,
repliche e servizi. Nessuna decisione automatica di promozione.
