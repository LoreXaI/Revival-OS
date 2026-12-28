# SIM-08 · Quanto lavoro segue una ripresa del check?

**Abbreviare il sonno da 500 a 100 ms lasciando il denominatore intero conserva raffiche mediane di 32 MiB.** Alla stessa attesa di 100 ms, il calcolo a tick riduce la mediana a 5,25 MiB. Scendendo a 20 ms aumenta il numero di controlli seguiti subito da un'altra sospensione. È una rianalisi delle 18 finestre S5 di [SIM-08 v1](../README.md), ARM926 virtuale, RAID1 con due membri e 8.191 blocchi logici da 64 KiB. Nessuna nuova prova fisica, previsione indipendente o scelta per la candidata.

## Che cosa conta come ripresa utile?

Nell'[ABI 1](../abi/s5.json) il limite di velocità è la causa 1 (CAP). La coppia 5.7 e 5.8 delimita la sospensione osservata, fino al ritorno del thread. Si contano le emissioni 5.3 successive a 5.8 fino al prossimo ingresso CAP o alla fine 5.11. Una ripresa è positiva se ne segue almeno una. Una raffica comprende tutte queste emissioni, inclusi eventuali intervalli dovuti a checkpoint, contesa o dispositivi. Si misura l'avanzamento nel percorso MD. I tempi delle richieste sui singoli dischi restano separati.

Un gruppo di sospensioni inizia al primo CAP dopo un'emissione e termina al ritorno positivo. La frequenza è il rapporto fra il numero di gruppi e la durata del check, dall'evento 5.1 a 5.11. Nei tassi di gruppo si dividono somme di conteggi per somme delle durate. La dose emessa prima del primo arresto rimane nel bilancio generale e viene esclusa dal lavoro per ripresa. Ogni ritorno ha lo stesso peso nella media.

### Serie principali a READ 1 MiB e limite MD 32 MiB/s

| Calcolo e attesa richiesta | Check | Ritorni | Senza emissione | Ritorni/s | Gruppi/s | KiB/ritorno | KiB/ritorno positivo | Check MiB/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Nativo 500 ms | 4 | 68 | 12 | 1,087 | 0,895 | 28.902 | 35.095 | 32,72 |
| Short 100 ms | 2 | 152 | 122 | 4,948 | 0,977 | 6.465 | 32.755 | 33,33 |
| Fine a tick 500 ms | 2 | 36 | 0 | 1,114 | 1,114 | 28.935 | 28.935 | 31,69 |
| Smooth a tick 100 ms | 2 | 180 | 0 | 5,627 | 5,627 | 5.795 | 5.795 | 32,00 |
| Tight a tick 20 ms | 2 | 728 | 283 | 22,761 | 13,913 | 1.432 | 2.343 | 32,01 |

La media nativa dei ritorni positivi supera la mediana a causa di raffiche fino a 64 MiB. In short, gruppi di 4–7 sospensioni con durate individuali mediane vicine a 110 ms presentano intervalli mediani fra inizi di 997,775 e 1.000,723 ms. La componente a 1 Hz dei completamenti fra 5 e 11 s vale 0,555 e 0,582. In smooth le mediane fra inizi sono 160,028 e 159,949 ms, con componenti 0,012 e 0,013. In tight i singoli sonni durano circa 30 ms di mediana, i gruppi comprendono da uno a tre sonni e le distanze mediane sono 79,722 e 73,510 ms.

I confronti diretti richiedono la stessa fase del GET. Nativi 1–2, short, fine e smooth partono a 5,00 e 5,50 s. Nativi 3–4 e tight partono a 5,25 e 5,75 s. Le statistiche aggregate descrivono le serie, senza inferenza fra ordini diversi. La prova aggiuntiva smooth3 dopo annullamento è distinta in `smooth_restart` (93 ritorni, tutti positivi). I limiti a 24 MiB/s, le READ da 960 KiB e da 2 MiB e questa ripartenza sono inclusi nel solo totale delle 18 finestre e nelle rispettive righe.

## Perché il thread si riaddormenta?

Su **1.558 ritorni**, 431 sono seguiti da un altro CAP senza nuove emissioni. In 331 di questi, durante il sonno appena concluso terminano in totale 3.841 blocchi già emessi. Le 431 rivalutazioni si ripartiscono in tre casi.

| Operandi fra le decisioni 5.6 immediatamente prima e dopo il sonno | Casi |
|---|---:|
| Denominatore invariato, stesso avanzamento | 92 |
| Denominatore invariato, avanzamento cresciuto | 56 |
| Denominatore cresciuto | 283 |

Le prime 92 sono tutte short. Le ultime 283 sono tutte tight. In 275 di queste ultime terminano 3.563 blocchi e nelle altre otto resta invariato solo il numeratore. Il costo osservabile fra ritorno 5.8 e successivo ingresso 5.7 sui 431 casi somma 3.855 µs **di tempo trascorso**. Sono esclusi la gestione del timer e il tempo per riottenere il core prima di 5.8. Questa somma non stima la CPU eliminabile. Il bilancio di CPU globale usa i tick di 10 ms del perimetro completo v1, compresi SMB e attività collaterali, quindi non isola i singoli risvegli.

### Quanto pesa il lavoro ancora in volo?

Sia `L` il limite in KiB/s. Nella serie a tick, `N` è il numero di KiB completati dall'origine della mark moltiplicato per 100 e `D` l'età in tick più uno. Nel calcolo nativo o short, `N` è in KiB e `D` vale i secondi interi trascorsi più uno. La velocità vale `N // D + 1`. Il controllo consente il passaggio se `D >= N // L + 1`. Il limite minimo è inferiore al massimo in queste tracce. Il riferimento effettivo non viene sostituito fra le due decisioni anche se vengono registrate rotazioni.

Mantenendo il denominatore effettivo di ripresa e congelando il numeratore a prima del sonno, in **259 dei 283** arresti ripetuti tight il controllo sarebbe passato. In questi 259 casi l'avanzamento dei completamenti cambia il risultato del confronto. In 24 il tempo trascorso era comunque insufficiente. Con il numeratore osservato dopo il sonno mancano rispettivamente 1, 2, 3 o 4 ulteriori tick in 140, 112, 23 e 8 casi. È una soglia aritmetica a numeratore fermo. Ulteriore lavoro completato può spostarla ancora.

Usando come limite superiore del numeratore il lavoro già emesso prima del sonno, la classificazione passa o si riaddormenta coincide con l'esito in tutti i 1.558 casi **dato il tick di ripresa osservato**. Solo due risvegli conservano operazioni pendenti, 3 su 15 e 6 su 31. Per questi due il limite superiore chiederebbe 2 e 3 tick aggiuntivi contro 1 al progresso corrente. Una scadenza sugli emessi può quindi eccedere quella strettamente necessaria. Non si può trasformare la concordanza retrospettiva in una garanzia per un altro dispositivo o una diversa traiettoria delle emissioni.

## Come ricalcolare i risultati?

Dalla directory `tools/kirkwood-sim`, eseguire `python3 -B -m unittest sim08.release.test_resumes`. Il replay legge [guest.json v1](../../../../wiki/docs/testing/evidence/sim08/v1/guest.json) e [resumes.json](../../../../wiki/docs/testing/evidence/sim08/v2/resumes.json) e confronta [returns.json](../../../../wiki/docs/testing/evidence/sim08/v2/returns.json). Per la riduzione privata, `extract(path)` in [resumes.py](resumes.py) accetta la radice SIM-08 come `pathlib.Path`, controlla l'impronta di v1, i digest dei 18 grezzi, i record ABI e la coerenza con il riduttore v1. `report(extracted)` ripete i bilanci e i calcoli sulle sole righe pubbliche. L'ordine di registrazione prevale in caso di timestamp uguali.

- Ogni chiave unisce il nome della sessione v1 e l'indice della riga da zero. Ogni vettore segue `columns` e corrisponde alla stessa posizione di `md.sleeps_ns` in v1. Le età sono in tick dall'origine effettiva della mark, le velocità in KiB/s e i conteggi in blocchi da 64 KiB. `issued` e `done` precedono il sonno. `pending_in`, `completed` e `pending_out` ne delimitano il bilancio. `issued_next` e `completed_next` valgono dal ritorno al CAP successivo o alla fine.
- `last_completion_us` decorre dall'ingresso nel sonno. Decisione, prima e ultima emissione decorrono dal ritorno. Il valore −1 indica evento assente. I tempi con suffisso `_us` sono in microsecondi. Le terne in `traces` danno minimo, mediana e massimo, con lista vuota se mancano eventi. `pending` riporta per ogni uscita ancora attiva il tempo dal 5.1, le profondità a ingresso e uscita e i passi mancanti a numeratore corrente e superiore. `remaining_steps` conta i passi residui nelle sole riprese senza emissione. `completion_f1` riprende la misura v1, ricalcolata sui grezzi nella verifica privata.
