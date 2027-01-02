# PIPELINE-01 · Quando il lettore può far avanzare il marcatore?

**Il valore di 60,34 MiB/s dipende da dove si osserva il consumo.** Trattenere ogni passo fino all'uscita sul filo può creare una dipendenza che il produttore reale evita già. Il modello simmetrico raggiunge circa 98,28 MiB/s per apertura con lo stesso lavoro dei dischi se la consegna può precedere l'uscita di 384 KiB. La separazione di due lettori può emergere da MD nativo, ma è sensibile al primo intervallo senza richieste. Queste sono dipendenze simulate. Manca una misura della distanza fra consumo locale e consegna al client.

## Cosa viene riprodotto

Base [READ-04B](../read04/STREAMS04B.md) a ed3ebf46. Dal percorso `tools/kirkwood-sim` con Python 3 e asserzioni attive eseguire

```sh
python3 -B -m unittest pipeline01.test_concurrency
python3 -B -m pipeline01.concurrency | sha256sum
```

Digest del JSON 6fcb2ae1ffacf57715d528030aa596d23edf42fcd72c3aebfab9ae2bb9430b11. I controlli differenziali usano [streams04b](../read04/streams04b.py) immutato. Ritorno al replay precedente senza alcuna operazione sul sistema. Metodo 1.1 di main 0be6f890.

- Due aperture indipendenti di 264 MiB, sequenze distanti 1 GiB o coincidenti. [Pair](../read04/selector.py) comune a due HDD sani da 100 MiB/s, 10 ms iniziali, 10 ms per salto, 50 µs per comando. Applica [grants](../read04/front.py) con passo di osservazione da 64 o 4 KiB, conservando il calendario logico dei marcatori e le stesse richieste. Per gli stessi offset assume riuso integrale delle pagine, senza simulare la contesa sui flag.
- Il produttore vede il dato pronto, lo affida a un singolo core FIFO, poi a un bus condiviso e al trasporto. Il limite **q** è il numero di KiB già affidati e ancora in attesa di consegna che consente di iniziare il passo successivo. Il picco dopo la nuova consegna al produttore può arrivare a q più un passo. Ogni byte paga comunque il trasporto. Con q zero il passo successivo attende l'uscita del precedente. Con `wait_cpu` la preparazione del passo corrente deve essere conclusa anche se resta credito. Il q del replay comprende anche lavoro accettato prima della CPU. Non equivale alla dimensione del socket, agli slot RPC o alla profondità osservata sul filo. Il [modello RPC](chain.py) separa queste dipendenze.
- Richieste disco a parità di tempo dopo i completamenti. A parità di evento vince l'apertura 0. Le coincidenze esatte dipendono da questo ordine. Per ciascun utente sono separati primo MiB, p99 al rango superiore e massimo delle differenze successive. `both` misura fino all'ultima consegna dei due, `common_MiB_s` i soli quanti conclusi dopo il secondo avvio e fino al primo termine. I tempi di attesa CPU per quanto possono sovrapporsi. Non sommarli al tempo di parete.
- La pressione simulata ritira il supplemento al raggiungimento locale di 96 MiB. Una variante drena anche il lavoro in consegna prima di procedere con q zero. Non simula il reclaim o le effettive decisioni VM.

## Quanto dipende dal passo?

Per un trasferimento da 512 KiB iniziato 128 KiB prima del bisogno, l'anticipo aggiuntivo ideale è

```text
max(0, min(512, consumo_KiB_s × tempo_del_grant_s) − 128)
```

Con un grant da 5,05 ms e 76,5 MiB/s servono circa 267,60 KiB. Il primo valore sufficiente sulla griglia a 64 KiB era 320. A passo 4 KiB il passaggio da 264 a 268 porta il totale da 151,503 a 152,498 MiB/s, che resta invariato a 384. A 110 MiB/s per porta si raggiunge il tetto di 384. A passo 4 KiB la singola apertura rende 60,336 con q zero, 97,640 a 380 e 98,279 a 384. Questa formula riguarda un grant contiguo a regime. Non considera il primo accesso, la variabilità, l'inversione delle richieste o il limite CPU.

A pari capacità nominale da 110 MiB/s, senza supplemento storage, una sola corsia condivisa con q zero rende 109,613 contro 120,674 su due corsie. Con q 320 sono 109,742 contro 177,928. Sono tetti del modello privo di costi CPU. Per il confronto con READ-04B si usa invece 76,5 per ciascuna delle due corsie. [ETH-06](../read04/share.py) osservava 152,898 e 151,915 aggregati senza lettura su disco e 3,7818 ms/MiB di CPU dei processi TX. Le finestre globali sovrapposte non sono additive.

## La crisi a 12 ms è reale nel modello?

Con +512 KiB per apertura, q zero, due corsie da 76,5, il primo comando di 128 KiB finisce a 11,300 ms. L'invio successivo è a 12,933988 ms. Fra i due, una sequenza distante trova i due membri liberi e sceglie rd0. Cambiare l'ordine iniziale può quindi cambiare il costo di tutti gli invii seguenti.

| Sensibilità | Risultato simulato |
|---|---|
| Secondo avvio fra 11 e 13 ms ogni 25 µs | 135 salti da 11,300 a 12,925 inclusi, zero ai campioni esterni. Controllo sui due bordi e 1 ns prima di ciascuno |
| Passo 4 KiB, avvii a 11 / 12 / 13 ms | 151,639 / 106,516 / 151,552 MiB/s, salti 0 / 135 / 0 |
| A 12 ms, salti di 0 / 2 / 5 / 10 / 20 ms | 146,434 / 136,455 / 123,308 / 106,517 / 83,717 MiB/s |
| A 12 ms, primo costo per entrambi di 0 / 10 / 410 ms | 152,034 / 106,517 / 135,981 MiB/s, salti 0 / 135 / 0. La penalità di 400 ms ipotetica sposta l'intervallo. Non prova parcheggio |
| q 128, consegna immediata al produttore | Restano le sole coincidenze campionate a 11,300 e 12,600 ms, con 5 e 3 salti |
| q 128, preparazione bloccante di 6 ms/MiB | Il primo intervallo riappare fra 11,300 e 12,050 ms escluso il limite superiore. Cinque salti, 149,884 MiB/s a 12 ms |

Nessuna prescrizione di ritardare un lettore. A parità di disco questo risultato cambia già spostando il punto di osservazione.

## Quanto pesa la piattaforma?

Due corsie da 76,5, q 320, valori aggregati in MiB/s. Il bus rappresenta passaggi equivalenti per byte utile, senza identificare la topologia DMA. Il tempo esterno riservato al core ne occupa il primo millisecondo ogni dieci. È un disturbo periodico che rappresenta IRQ o altro lavoro concorrente, senza presupporre la corrispondenza tra tick e durata reale delle IRQ.

| Scenario | GROW512 | +512 per lettore |
|---|---:|---:|
| Solo dischi e trasporto | 152,501 | 152,501 |
| CPU 6 ms/MiB | 152,365 | 152,381 |
| Bus 256 MiB/s, due passaggi, CPU gratuita | 127,579 | 127,594 |
| CPU 6, disturbo 10%, bus 512, due passaggi | 141,818 | 149,404 |
| Come sopra con ritiro storage | 141,818 | 144,147 |
| Solo dischi e trasporto con ritiro storage | 152,501 | 152,501 |
| Con ritiro anche della consegna anticipata | 114,532 | 114,617 |

I due ritiri a +512 leggono entrambi 270.720 KiB per disco. La differenza nasce dalla dipendenza fra avanzamento e consegna. A CPU 6 con disturbo e bus 512 l'occupazione utile del core passa da 85,09 a 89,64%, il p99 per MiB da 14,97 a 13,46 ms. La CPU già spesa non sparisce aumentando la coda.

**Utenti diseguali.** A q 320 senza supplemento, un flusso da 32 MiB a 8 MiB/s insieme a un trasferimento massivo da 264 MiB mantiene 125 ms per MiB. Il massivo rende 88,60 MiB/s a una porta e 76,25 a due per effetto del limite per porta scelto. Un lettore da 1 MiB a 500 ms su due porte impiega 81,84 ms, oppure 54,14 con +512. L'affinità del primo flusso può cambiare anche durante la richiesta breve.

**NFS e Samba cifrato.** Nei [campioni NFS fisici](../read04/rpc/analysis.py) 1 e 4, i 629 e 643 tick NAS coprono intervalli più larghi dei 5,301 e 5,335 s client. Si osservano 15,23 e 18,56 ms globali per MiB, incluse rispettivamente 3,11 e 3,52 di softirq. Il [GET SMB CTR da RAM](https://github.com/LoreXaI/Revival-OS/blob/4734d020ddaf403c74d56a5a42178eb82eaf291a/wiki/docs/testing/evidence/opt-01/v1/smb.json) misura nei record CTR 166 e 164 tick worker per 49 MiB, 33,88 e 33,47 ms/MiB. Digest nel replay, tick SMB trascritti, identità verificabile via Git. Le due serie non isolano la CPU di un servizio congiunto.

Come limite favorevole si usano 6 ms/MiB NFS ipotetici, 33,47 per il worker SMB, massimo 13,27 MiB/s SMB, bus 512 con due e quattro passaggi rispettivi. A q 320 senza supplemento la parte in comune rende 70,45 e 13,27 MiB/s su due porte. A 12 e 60 ms/MiB con bus 256 e disturbo 10% scende a 12,46 per entrambi. La parità deriva dalla FIFO per quanti uguali. Il modello non riproduce né le risposte SMB cifrate da 8 MiB in serie né la priorità dei servizi o la coda CESA.

**Semplificazione proposta.** Conservare MD e GROW512. Prima di introdurre un'altra politica, confrontare nei tracciati disponibili l'istante di consegna del dato al produttore, quello di ritorno del servizio e il successivo invio storage. Se il credito esistente copre già il tempo di servizio, un'altra finestra sposta il costo sulla memoria. Se mancano questi bordi, mantenere il risultato come sensibilità e separare il limite del produttore da quello della rete.
