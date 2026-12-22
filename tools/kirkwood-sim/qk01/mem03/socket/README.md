# MEM-03 · costo dei socket per messaggio

Confronto sulla r5 a `8caabe228351774008f58f93c66f67821f08e9f4`. Le patch sono sperimentali e alternative. Per ciascun messaggio il figlio CBC viene chiuso prima di aprire il figlio ECB. Si conservano IV esplicito, ricezione in memoria privata, controlli delle lunghezze e chiusura prima della pubblicazione. Nessun socket sopravvive al messaggio. Con un secondo accept fallito dopo 69 lotti CBC l'esito è scarto. Solo il fallimento prima del primo invio lascia possibile la delega originale.

| Variante | Applicazione sulla base | Raccolta utente in B | accept4 | close |
|---|---|---:|---:|---:|
| A | Originale | 51.380.784 | 846 | 860 |
| D | [Direct](../../mem02/samba/direct/s1-direct.patch) | 859.712 | 846 | 860 |
| S | [Solo socket](socket.patch) | 51.380.784 | 14 | 28 |
| DS | Direct, poi [delta sul profilo direct](both.patch) | 859.712 | 14 | 28 |

I conteggi provengono dal replay host di sei risposte da 8 MiB e una da 1 MiB. In ogni profilo restano 846 invii, 846 ricezioni, 423 IV espliciti e 122.912 B di area di lavoro per messaggio. La variante socket ha un massimo di un figlio aperto, oltre ai due genitori. Il [controllo delle syscall](lifetime.c) confronta con Nettle, verifica il rilascio dei descrittori e forza errori di chiusura dei due figli. Il CSV applicativo del NAS da solo non conta le aperture. Verificare sempre l'identità della libreria caricata dal worker.

## Riproduzione

Su host Linux con GCC, Nettle 3.10 e fixture AF_ALG AES-NI già supportata, impostare HEADERS sul percorso assoluto degli header ARM fissati dalla r5. Passare alla [procedura](verify.sh) la radice Git e una directory di uscita nuova. Aggiungere S0_IMAGE, CC, QEMU e PATCHELF assoluti per ripetere anche i quattro replay ARM926 e i controlli del servizio. Senza S0_IMAGE si esegue il solo test host.

```bash
bash verify.sh "$REPO" "$OUTPUT"
```

## Decisione sperimentale

Prima A/D, poi A/S, infine DS solo dopo verifiche indipendenti. Stesso lavoro, ordine bilanciato e controllo A/A valido per classe. Per separare i contributi calcolare D−A e S−A, quindi DS−D e DS−S a parità di contesto. L'interazione è DS−D−S+A. Se mancano celle comparabili l'interazione resta ignota. Niente somma di percentuali da prove diverse. Distinguere le prove con sonde dai tempi senza sonde, la correttezza dal beneficio netto e i risultati del listener privato dall'adozione sul servizio.

## Quando vale la pena conservare il riuso?

**Tenere la variante per messaggio come candidata alla qualifica. Rinviare quella per sessione.** Nessun beneficio temporale su H3 è ancora dimostrato da questi conteggi. Un piccolo risparmio CPU ripetibile può giustificare la prima variante anche a velocità invariata, se la complessità aggiuntiva resta locale e non peggiorano servizio e risorse.

La libreria filtra le risposte READ singole prima del percorso S1. Conta la dimensione della risposta effettiva, anche per la coda di un file grande. Fino a 130.992 B utili inclusi, i dati più gli 80 B interni non superano 131.072 B e seguono il percorso preesistente. I file piccoli non beneficiano della modifica. Per le risposte ammesse, a parità di percorso, la raccolta CBC comprende un prefisso di 64 B e quella ECB 16 B. I lotti sono da 122.880 B. Le due fasi possono avere conteggi diversi vicino a un confine.

| Dati utili per READ | Lotti CBC + ECB in S1 | Coppie accept4/close evitate |
|---|---:|---:|
| 64 KiB | fuori percorso | 0 |
| 128 KiB | 2 + 2 | 2 |
| 245.617 B | 3 + 2 | 3 |
| 1 MiB | 9 + 9 | 16 |
| 8 MiB | 69 + 69 | 136 |

Nei dodici GET stock APP-v2 da 49 MiB il rapporto fra sette READ e tempo del GET va da 1,44 a 1,64 READ/s, mediana 1,55. Questa media sul trasferimento non descrive gli arrivi a raffica, la concorrenza o il mix tipico dei file. Sulla geometria del replay il risparmio è 832 coppie per GET. Ogni coppia evita l’apertura e la chiusura del descrittore operativo con il relativo lavoro del kernel. Rimangono le operazioni sui dati, le verifiche di lunghezza e l’inizializzazione dei genitori.

Contando soltanto socket, bind, impostazione chiave, accept4, sendmsg, recv e close nel TX riuscito si passa da 3.440 a 1.776 chiamate. Il totale unisce i conteggi del replay ai tre passi di configurazione di ciascuno dei 14 genitori. Il rapporto fra chiamate non è una stima del tempo CPU. La verifica host conserva il picco di tre descrittori e zero perdite. Con il riuso, durante la pausa osservata i descrittori vivi passano da due a tre. I dodici errori di chiusura iniettati portano tutti allo scarto. Restano da verificare su Marvell le operazioni ripetute, i dati dopo un errore, la cancellazione, la pressione sui descrittori e la chiusura prima della pubblicazione.

**Confronto prospettico fra durate di vita.** Ipotizzando messaggi seriali, stessa sessione e stesso contesto valido, trattenere i soli due genitori farebbe risparmiare al massimo altre otto chiamate per messaggio dopo il primo. Sono 48 chiamate su un GET o 272 su cinque GET nella stessa sessione, oltre alle 8.320 già evitate dal riuso per messaggio nei cinque GET. La configurazione dei genitori potrebbe costare molto per chiamata. Occorre misurarla. Un contesto persistente introduce anche descrittori inattivi per sessione, vincoli sul ciclo delle chiavi e regole per riconnessione, richieste contemporanee, fork, revoca ed errori. Il calcolo non prevede la condivisione dei figli fra messaggi. Non impegnare risorse tra richieste finché non emerga un costo ricorrente dei genitori tale da giustificare questa complessità.

## Prossima finestra fisica MEM-02

Il [piano riproducibile](setup_plan.py) è una proposta offline. B lo colloca nel primo intervallo libero **separato** dalle prove Samba, senza sovrapporre processi o intercalare coppie. Mantenere il profilo stock e il kernel H3. Verificare a parte le identità dei binari NET e [SETUP](../../mem02/samba/setup/README.md), lo stato iniziale e le guardie di salute e IRQ. Fixture sintetica in RAM, nessun accesso ai dati utente o risveglio deliberato. Servono un via dedicato, custodia fino ai campioni finali, uscita dei processi e pulizia verificata. Non usare questa sonda nella serie applicativa.

1. Eseguire i due controlli SETUP ai confini edge e padded. Alla prima anomalia conservare il tentativo e interrompere. Richiedere i provider Marvell, il confronto Nettle e tutte le verifiche di forma e dimensioni.
2. Eseguire sei coppie da 8 MiB e una da 1 MiB, ciascuna con lo stesso offset 56 osservato in MEM-02. Alternare NET e SETUP con ordine invertito nelle coppie pari. Un TX per processo. I due controlli iniziali restano fuori dalle somme. I sette TX riproducono la geometria di un GET, senza aprire Samba.
3. Per ogni coppia confrontare CPU del thread e tempo monotono dell’intero TX. Segnalare le differenze di allineamento e conservare separato il residuo da 1 MiB. L’ordine bilanciato riguarda solo le sei coppie piene. La differenza fra sonde comprende perturbazione e variabilità. Riferire anche i 256 intervalli vuoti per processo senza sottrarli automaticamente.
4. Per il riuso per messaggio esaminare le somme grezze di accept4 e close **ripetute**. Le prime due aperture per READ rimangono necessarie. Per il riuso dei genitori leggere start e finish senza sommare di nuovo i tempi annidati. I tempi osservati sono costi del percorso stock strumentato. Il guadagno netto richiederebbe il confronto con la patch a sonde spente.

Prima di proporre la variante per la candidata servono integrità e ripiego corretti, efficienza del worker distinguibile dal rumore, nessuna regressione apprezzabile su CPU complessiva, memoria, ritrasmissioni, latenze e convivenza. Con guadagno indistinguibile e nessun vantaggio di risorse dimostrato, conservare la patch sperimentale senza promuoverla.

Da QK-01 eseguire i controlli locali con i comandi seguenti. Il riduttore richiede un array JSON ordinato di record con `id` del piano e `result` validato. Richiede anche la verifica esterna del turno e dei manifesti. Non emette permessi o punteggi.

```bash
python3 -B -m mem03.socket.utility
python3 -B -m mem03.socket.setup_plan
python3 -B -m unittest mem03.socket.test_utility mem02.samba.setup.test_setup test_mem02
python3 -B -m mem03.socket.setup_plan --rows "$ROWS"
```
