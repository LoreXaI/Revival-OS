# GROW-THRESHOLD-01 · Il credito cambia la distribuzione nativa dei dischi?

**Un singolo file contiguo resta sul primo membro in tutte le sessanta prove modellate.** Con due file indipendenti il selettore può già assegnarne uno a ciascun disco. Le soglie spostano i tempi delle richieste. A parità di volume utile e di regole MD questo può cambiare la distribuzione, soprattutto se arriva un secondo lettore durante un intervallo libero.

## Riproduzione

Dalla radice tools/kirkwood-sim nel ramo sperimentale.

~~~sh
nice -n 19 python3 -B -m growfinal.threshold_md
nice -n 19 python3 -B -m unittest growfinal.test_threshold_md
~~~

[threshold_md.py](threshold_md.py) controlla le impronte di [cost.json](../../../wiki/docs/testing/evidence/raid1-read-04/convergence-v1/cost.json) e [streams.json](../../../wiki/docs/testing/evidence/raid1-read-04/convergence-v1/streams.json). Riprende la funzione [service](../read04/front.py) con selezione native e [il modello delle due aperture](../pipeline01/concurrency.py) con la medesima [Pair](../read04/selector.py) senza soglia HDD o RR. Il modello si limita a due copie leggibili su HDD in rotazione, stessa disponibilità iniziale e precedenza al primo in caso di parità. Nessuna modifica al selettore. Le due aperture hanno mappature distanti 1 GiB. La sequenzialità richiesta è perfetta. Sono esclusi buchi, frammentazione, BIO frazionate, cambi di apertura, veto o perdita di credito e degrado.

L'osservatore registra gli eventi di inserimento di comandi e il passaggio del tempo nella simulazione. Ricostruisce le dimensioni in ordine logico, verifica tempi di servizio e volumi contro il modello e distingue tre intersezioni fra membri, fino alla fine della consegna. Pending considera dall'invio al completamento, coda inclusa. Service inizia quando il disco è disponibile, con primo accesso o salto e preparazione del comando. Useful conta solo il trasferimento dei dati richiesti dai due lettori, tagliando le code inutilizzate. Le durate sono in millisecondi, gli intervalli semiaperti sono uniti su ciascun membro prima del confronto. Le matrici commands e KiB dei casi doppi hanno righe per lettore e colonne per membro. Switches conta i cambi di membro fra richieste dello stesso lettore. Jumps conta discontinuità dell'indirizzo sul singolo membro, senza primo posizionamento. Non localizza fisicamente le testine. I tempi riguardano il calendario sintetico. I soli totali dei membri nel guest non identificano la simultaneità.

## Recupero READ-04B

Senza costo di CPU e bus, fase p64, il controllo dei due file verifica banda, volume per lettore e membro, salti e numero di comandi. I 512 KiB supplementari per file sono un controllo storico separato. Le soglie in valutazione non li richiedono.

| Configurazione su due porte | MiB/s | Salti | Pendenti insieme, ms | Trasferimento utile insieme, ms |
|---|---:|---:|---:|---:|
| G512, avvio simultaneo | 102,357 | 0 | 2.685,10 | 2.640 |
| G512, consegna 320 KiB | 152,501 | 0 | 2.685,10 | 2.640 |
| +512 KiB storage, sincrono | 152,122 | 0 | 2.688,37 | 2.640 |
| +512 KiB, sfasamento 11 ms | 151,641 | 0 | 1.899,67 | 1.825,14 |
| +512 KiB, sfasamento 12 ms | 106,517 | 135 | 2.432,01 | 2.388,46 |
| +512 KiB, sfasamento 13 ms | 151,554 | 0 | 2.626,50 | 2.578,69 |

A 12 ms il primo lettore riceve 18.304 KiB dal primo membro e 252.928 dal secondo. Il secondo lettore riceve tutto dal primo. Il tempo simultaneo supera quello a 11 ms e tuttavia i 135 salti peggiorano la banda.

## Un solo flusso da 264 MiB

Sorgente contigua, dischi a 100 MiB/s, 10 ms di primo posizionamento, 50 µs per comando, consumatore a 110 MiB/s. Verifica delle cinque code G512 p64 contro READ-04B. La fase p32 emette un comando in meno per variante. Come in [PEER](PEER.md), p32 e p64 indicano la pagina del primo marcatore idoneo. La coda di consegna rappresenta lavoro già accettato, senza corrispondenza automatica con parametri TCP o NFS.

| Fase p64 | Comandi rd0 / rd1 | Sincrono, MiB/s | 256 KiB pendenti | 384 KiB pendenti |
|---|---:|---:|---:|---:|
| G512 | 627 / 0 | 60,337 | 81,262 | 98,279 |
| M16 | 627 / 0 | 69,238 | 98,279 | 98,279 |
| M8 | 579 / 0 | 68,627 | 98,367 | 98,367 |
| M4 | 555 / 0 | 68,325 | 98,411 | 98,411 |
| M2 | 543 / 0 | 68,175 | 98,433 | 98,433 |
| M1 | 537 / 0 | 68,101 | 98,444 | 98,444 |

Il rinnovo anticipato di E256 riduce la coda richiesta dal calendario per raggiungere circa 98 MiB/s. La riduzione della soglia abbassa ulteriormente il numero di comandi ma in consegna sincrona può costare fino a 1,14 MiB/s rispetto a M16. La parte iniziale a richieste corte si sovrappone già bene al consumatore. Nessun comando al secondo disco, nessun salto, nessun intervallo di dati utili simultanei.

## Due lettori con core e bus condivisi

Stesse condizioni di [PEER](PEER.md), 6 ms/MiB di CPU, 512 MiB/s di bus, avanzamento a passi di 64 KiB. Due letture da 264 MiB iniziate insieme su due porte a 76,5 MiB/s assegnano un file a ciascun membro senza salti. A p64 e 320 KiB in consegna per lettore, G512 arriva a 152,343 MiB/s, M16, M8, M4 e M2 a 152,376, M1 a 152,371. La sovrapposizione di dati utili varia da 1.833,07 a 1.834,72 ms. Con consegna sincrona, rispettivamente 73,750 per G512 e 86,822 per tutte le E256.

* A p64, due porte, 320 KiB, 13 ms di sfasamento, G512, M16 e M1 sovrappongono rispettivamente 1.833,30, 2.440,85 e 2.500,93 ms di dati utili. I risultati restano 151,771, 151,887 e 151,886 MiB/s. Una volta raggiunto il limite di consegna, più lavoro simultaneo non produce automaticamente un vantaggio.
* Su una porta, consegna sincrona e 12 ms di sfasamento, entrambi rimangono sul primo membro, nessun cambio per lettore e zero sovrapposizione utile fra dischi. G512 e M16 hanno 1.123 salti per 31,820 MiB/s a p64, M1 1.063 per 33,032. A 11 ms i file possono restare separati. La banda per M1 sale a 101,534 MiB/s.
* A 60 ms con il secondo utente da 1 MiB, due porte e 320 KiB, M1 a p32 ha sei salti e serve il secondo con quattro comandi sul primo membro e cinque sull'altro. Le due code sono contemporaneamente pendenti per 16,50 ms e trasferiscono insieme dati utili per 3,75 ms. A p64 le nove richieste del secondo rimangono sul secondo membro, nessun salto, 15,76 ms pendenti e 8,07 ms utili.

Per una futura doppia Gigabit, la prima discriminante è la capacità dei servizi di mantenere due flussi indipendenti con lavoro già in consegna. Separare le cronologie di completamento dai totali per disco. I valori ottenuti non attestano due collegamenti saturi sul Feroceon né giustificano una nuova politica RAID1.
