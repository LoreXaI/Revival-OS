# SIM-08 · Quali servizi risentono della concentrazione del lavoro MD?

## Piano prima della simulazione

Metodo 1.1 di main 6e61704, base 6c2b431. Il [motore SIM-07](../sim07/README.md) ripartisce le attività su un core, con dispositivi seriali e DMA separato. La [verifica PHY-01](../transfer96/README.md) lascia aperti sia il costo fisso per READ sia la distribuzione degli ACK. La regressione di latenza di [MEM-04](../mem04/STORAGE.md) esiste anche sul disco SCSI del guest **senza array e senza manutenzione**. Qui si cerca solo un'interazione aggiuntiva. Nessun aggiornamento del profilo attivo.

Criteri fissati prima di produrre il rapporto. Dose deterministica, avvii relativi 0, 250, 500 e 750 ms. Confrontare il completamento di tutte le attività, lo stato a quattro secondi dal primo submit SMB e la CPU totale, includendo il drenaggio. Nelle coppie di ogni fase misurare la coda delle latenze, senza ripescare la fase migliore. Esprimere il miglioramento sulla massima pausa rispetto al riferimento della stessa fase. Riportare conteggi e intervalli, senza interpretare i punti della griglia come repliche.

- **A.** A pari dose, aspettativa di pause inferiori distribuendo il check. Richiedere massimo SMB ridotto almeno del 10%, progresso MD a tempo comune non inferiore del 5%, banda MD a dose intera entro ±5%, nessun peggioramento oltre il 2% sul completamento congiunto. Un controllo ideale distribuisce gli stessi rilasci fra primo e ultimo istante nativo. Il controllo negativo è l'assenza di interferenza in RAM senza costi MD né dispositivi condivisi.
- **B.** Alzare il tetto da 32 a 40 MiB/s con regolazione a credito limitato. Richiedere almeno +10% in banda MD effettiva, pausa SMB entro +2% e nessuna perdita superiore al 2% nella banda a dose SMB completa.
- **C.** Richiedere almeno 2% in meno di tempo congiunto alla fine della stessa dose di lavori. **D.** Richiedere almeno 2% in meno di CPU a dose completa. Ogni esito rimane condizionato ai costi ipotizzati. Un miglioramento valido in tutte le fasi è più robusto di un singolo esito favorevole.
- **Costo fisso.** A parità di volume, prevedere che il numero di READ spieghi la parte aggiuntiva della CPU impostata per richiesta. Verificare anche la latenza con taglie intermedie a offerta costante. Aspettativa di costo maggiore con la taglia piccola e di pause singole più lunghe con la grande. Distinguere le perturbazioni per byte, richiesta, risveglio, lotto e transizione. L'identificabilità di questi termini sul ferro resta aperta.
- **Intermittenza.** Verificare l'interazione MD × rilascio degli ACK a parità di lavoro TCP con quattro bracci, confrontando i medesimi ordinali oltre alle massime pause. Non si presume che la sovrapposizione sia sempre dannosa. Nessuna replica TCP iniettata.
- **Trasferibilità.** Conservare separatamente il contesto RAM e lo scenario di maggior pressione sulla CPU, il percorso con storage, NFS, HTTP interattivo, lettore sequenziale con e senza aggregazione e secondo lettore. Aggregazione attesa favorevole solo ai costi per operazione, con possibile peggioramento della latenza del concorrente. Tutti i parametri sono di sensibilità. Nessuna calibrazione su PHY-01 né scalatura fra guest e Kirkwood.

## Che cosa cambia se cambia soltanto la distribuzione del lavoro?

L'esito dipende dal costo MD. Su 49 MiB SMB da RAM con READ da 1 MiB, distribuendo uniformemente le offerte MD fra gli stessi due estremi nativi, **con il costo alto la pausa massima scende di circa il 25%** e tutti e quattro gli avvii superano A. Con il costo basso scende solo dell'1,85%. Questa prova isola la forma delle emissioni con un controllo ideale che conosce l'ultima emissione futura. Resta da verificare quale costo e quale sovrapposizione valgano sul dispositivo.

La priorità di misura è il tempo occupato dal lavoro MD nella preparazione delle risposte, assieme all'avanzamento, ai timer e alla durata del trasferimento. La banda media del check da sola non basta a prevedere la continuità. I numeri seguenti sono **simulazioni condizionali**, senza estrapolazioni fra host, ARM926 e dispositivo fisico.

### Confronti per fase

| Carico | Pausa nativa (ms) | Credito 32 (ms) | A ideale | A credito 32 | B credito 40 |
|---|---:|---:|---:|---:|---:|
| RAM, costo basso | 81,091 | 79,668 | 0/4 | 0/4 | 4/4 |
| RAM, costo alto | 124,153–124,229 | 93,398 | 4/4 | 0/4 | 0/4 |
| RAID1 in lettura, alto | 168,871–169,902 | 115,960 | 4/4 | 0/4 | 4/4 |
| RAM con NFS e HTTP, alto | 132,122–132,559 | 97,681 | 4/4 | 0/4 | 1/4 |
| RAM, READ da 8 MiB, alto | 910,574–928,558 | 746,180 | 4/4 | 0/4 | 3/4 |

- Il credito a 32 MiB/s richiede circa 6,997 s contro 6,821 s nativi a costo alto in RAM. La penalità di chiusura del 2,58% supera il limite del 2%. Anche l'attesa proporzionale a 32 fallisce A su tutta la matrice, pur riducendo il massimo SMB del 18,1–20,79% in RAM a costo alto. La fase dell'ultimo rilascio pesa sulla dose breve. Tenere distinto il confronto di velocità del [modello lungo](MODEL.md).
- Con il credito a 40 MiB/s il lavoro congiunto termina prima in 20/20 casi secondo C. Solo **12/20** superano B. Per esempio in RAM a costo elevato il GET passa da 4,562–4,675 a 4,810 s. Un guadagno in C può quindi nascondere una perdita di banda SMB.
- La CPU a lavoro completo è invariata per costruzione nei confronti di sola distribuzione. D non è raggiunto. In RAM a costo elevato il core serve 3,949 s complessivi, dei quali 2,014 s MD, inclusi IRQ e lavoro differito. In assenza di condivisione delle risorse e lavoro MD sul core, ciascuna delle 49 pause della prova negativa coincide con quella senza MD, massimo 78,077 ms.
- Nel misto, passando da nativo a credito 32, il p95 della risposta HTTP scende da 5,081–5,403 a 2,733 ms, quello NFS da 5,440–5,511 a 3,854 ms. Nel confronto con il solo SMB a costo elevato la più lunga preparazione prima della prima trasmissione per READ scende da 113,689–113,747 a 82,922 ms. Il massimo lavoro MD in contesto task completato entro una preparazione passa da 64,496 a 25,020 ms. I massimi sono calcolati separatamente. Sulle singole READ l'attribuzione per fine porzione può spostare ai bordi il costo di una porzione MD.
- **Controllo successivo fuori griglia.** Gli avvii distanti 250 ms condividono la stessa fase del credito a tick di 10 ms. Prima del secondo calcolo si è prevista una riduzione del massimo di almeno il 10% con credito 32, CPU invariata e sensibilità di A al confine della dose. Dopo 35 s di un check da 2.048 MiB si prendono le successive 3.584 offerte, con ritardo al primo rilascio conservato, code di servizio inizialmente vuote e avvii a 137 e 583 ms. In RAM a costo alto e nel misto, riduzione osservata 24,73–26,49%, D nullo, A sempre fallito per la chiusura oltre il +2%. B con credito 40 passa in 3/4. Il cambio di segno su alcuni confronti B limita la trasferibilità. Questa riserva sintetica non valida il modello sul silicio.

### ACK, produzione e contesa

Ogni settima READ da 1 MiB applica un rinvio di 567 µs e concentra a fine READ i 96 µs di servizio TCP normalmente distribuiti. Il rinvio è la differenza di completamento del [ricevitore virtuale](../transfer96/receiver.py) fra trattenuta iniziale di 960 e 0 µs, a credito di 32 segmenti, ring 128, servizio ACK di 20 µs e 724 frame pieni. Nessun drop. Il treno pieno è una sonda di sensibilità, indipendente dalla segmentazione delle scritture SIM-07. Il replay usa solo il ritardo incrementale e conserva il costo TCP. Mancano il ritorno esplicito degli ACK al mittente e il ricalcolo dinamico della finestra.

Si sottrae all'effetto del rinvio con MD nativo lo stesso effetto senza MD. Sulle READ perturbate direttamente il contributo ulteriore è compreso fra −48 e +205 µs. Sull'intera serie per ordinale è fra −1.012 e +567 µs, sulla durata del GET fra −563 e +506 µs. Sulla massima pausa la differenza è fra −204 e −50 µs. Esiste una dipendenza dalla fase, **nessuna amplificazione sistematica del massimo** per questa perturbazione. Le pause lunghe della tabella si ottengono senza ritrasmissioni. Rimangono aperte le famiglie TCP e le vere cause di accumulo sul ricevitore.

### Quale costo fisso è identificabile?

Offerta di 8 MiB/s a fase 375 ms, stesso check nativo, costo MD alto. Il calendario offre ciascuna READ al tempo del suo primo byte nominale, con una sola richiesta in volo. Tutti i bracci consegnano 32 MiB in quattro secondi. Il massimo include gli intervalli intenzionali del produttore. La prima consegna li evita.

| READ (KiB) | Richieste | Prima consegna base (ms) | Massimo base (ms) | CPU aggiuntiva con 2 ms per READ (ms) |
|---:|---:|---:|---:|---:|
| 256 | 196 | 27,601 | 39,135 | 392 |
| 512 | 98 | 60,544 | 84,437 | 196 |
| 1.024 | 49 | 123,646 | 171,021 | 98 |
| 2.048 | 25 | 246,377 | 347,235 | 50 |
| 4.096 | 13 | 402,022 | 668,104 | 26 |
| 8.192 | 7 | 713,353 | 1.201,788 | 14 |

L'incremento previsto torna esattamente sul core. Il GET da 256 KiB per richiesta si allunga di soli 6,888 ms perché l'offerta limita il trasferimento. Senza il costo aggiunto la CPU SMB differisce al massimo di 169 µs tra le taglie. La simulazione non identifica il costo fisso effettivo di Samba.

Ulteriori sensibilità singole su SMB1 a domanda libera, fase zero. Nel JSON `costs` riporta per ogni termine le differenze di CPU, pausa massima e tempo congiunto, in µs. Un ms per MiB costa 49 ms, 10 µs per lotto TX da 64 KiB costano 7,84 ms, 100 µs per transizione all'ingresso e all'uscita dallo stadio CESA costano 9,8 ms. A 100 µs per risveglio imputato alla prima offerta dopo ciascuna sospensione MD si passa da 0,7 ms nativi a 69,9 ms con credito 32. Il modello non misura quanto costa realmente quel risveglio. A lotto costante il numero di lotti è proporzionale al volume e le due transizioni CESA sono proporzionali al numero di READ. Per separare questi termini servono contatori indipendenti o variazioni dei lotti a richiesta invariata.

### Lettura anticipata e memoria

Una scansione da 128 MiB sullo storage con operazioni da 128 o 256 KiB affianca il GET SMB1 da RAM e un lettore da 24 MiB. Il lettore ripete un MiB ogni 150 ms, a 1 ms CPU per richiesta, con i dati già residenti oppure tutti da rileggere. Sono estremi di sensibilità ricavati dalle condizioni [MEM-04](../mem04/STORAGE.md). Non si emula la politica Linux di espulsione.

Il passaggio da 1.024 a 512 operazioni elimina 25,6 ms CPU a 50 µs ipotetici per operazione. Con MD nativo e lettore caldo il p95 della scansione per MiB scende da 208,491 a 133,412 ms, quello del lettore concorrente sale da 4,729 a 5,010 ms. Con credito 32 il p95 del lettore è 2,958 contro 2,949 ms. Senza check e a lettore freddo il peggioramento rimane possibile, da 19,125 a 19,714 ms. Con MD nativo e dati da rileggere, il ritardo massimo di ammissione di lavoro MD sale da 80,503 a 102,679 ms. Il risparmio per operazione è distinto dal lavoro trasferito al concorrente. Nessuna attribuzione delle regressioni storiche MEM-04 al check.

## Riproduzione e limiti

Il piano fino alla sezione «Che cosa cambia» ha impronta SHA-256 `add2f8724d71936cfca9566849358e244760ea11845c1e8b1c5b82b94a972052` prima del separatore vuoto. Da `tools/kirkwood-sim` eseguire senza nuove acquisizioni.

```sh
python3 -B -m unittest sim08.test_workloads
python3 -B -m sim08.workloads | sha256sum
```

Digest del JSON compatto ordinato con newline finale `d854963b3fa318e731461c6309b37fa8b56e788bc77a396c4a6a9c5f5806fd9b`. Il modulo espone `report()` e `run("native", Load(phase_us=250000))` per ricostruire i singoli ordinali. Le coppie in `matrix` e `holdout` sono estremi sulle fasi, `ABCD` conta i successi per criterio contro il riferimento della stessa fase. In `geometry` l'ordine è base e aggiunta di 2 ms, in `storage` è 128 e 256 KiB.

- [Governatore](governor.py) a 100 Hz con scadenze ideali a tick (`wheel=False`), distinto dalla sensibilità alla ruota dei timer in B05. Capacità logica di 64 MiB/s, 224 MiB logici, controllo di 32 MiB/s salvo `budget40`. Il replay in [Engine](../sim07/engine.py) tiene fino a 31 operazioni MD attive, accoda le eccedenti e condivide il core a quanti di 2 ms, SATA e DMA con gli altri utenti. Per ogni 64 KiB logici da entrambi i membri, 977 µs di servizio SATA in pipeline con 250 µs DMA, CPU totale di 70 o 562 µs dopo arrotondamento, inclusi 5 µs IRQ e 1 differito. Il primo costo deriva da SIM-07, il secondo è una sensibilità a circa 9 ms/MiB. Il ritardo di ammissione `lag_us` e le offerte arretrate `backlog` sono sintomi del disaccoppiamento fra modello e replay. Le code del replay non alimentano il rilevatore di contesa MD. In particolare i confronti con storage condiviso non predicono le decisioni del kernel sotto contesa reale.
- Gli [stadi SIM-07](../sim07/model.py) mantengono costi e attese originali. Una sola READ SMB in volo, ultima parziale se necessario. Nel misto NFS offre 512 richieste da 64 KiB a 8 MiB/s e HTTP 80 risposte da 16 KiB ogni 50 ms, con trasporto TX e 500 µs di lavoro applicativo ipotetico, tutti su GE0. Le latenze dei concorrenti includono gli arretrati dalla scadenza nominale. Nessuna esecuzione dei protocolli reali in questo modulo.
- Ogni fase termina al drenaggio completo. `joint_us` e `md_us` decorrono dall'origine del replay, `smb_us` dall'avvio del GET. `md4_kib` e `smb4_kib` sono i completamenti nei quattro secondi dall'avvio SMB. Le pause partono dalla richiesta iniziale e includono la prima consegna. Il p95 è il rango superiore, descrittivo e coincidente con il massimo nel campione SMB8 di sette consegne. CPU totale inclusiva di IRQ, NAPI e differito. Nessuna modifica a scheduler, TCP, firmware, dati o replay precedenti.
