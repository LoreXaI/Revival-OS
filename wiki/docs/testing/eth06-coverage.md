# ETH-06 · Registro di copertura

[Esito applicativo del lotto 95 e registro dei 38 obiettivi](eth06-f6.md#quali-patch-superano-il-confronto-applicativo)

[Piano originale dei quattro profili su 91 R4](eth06-f6.md#quali-confronti-richiedono-ancora-la-91-r4) · Condizioni fissate prima del confronto fisico.

[Riarmo NAPI simultaneo a 100/100](eth06-f6.md#il-riarmo-condizionale-e-stato-esercitato-su-entrambe-le-porte) · F2.5, F2.6 e F6.1. Rifiuto e riarmo omesso confermati su GE0. Su GE1 nessun rifiuto osservato.

[Cache SKB e confronti fra le due porte](eth06-f6.md#cosa-cambia-nella-cache-sul-kirkwood) · Misure su 91 R4 dopo il sigillo di validazione. Restano distinti costo locale, servizio e scelta per la candidata.

[Validazione indipendente del modello IRQ e NAPI](eth06-f6.md#quanto-migliora-la-previsione-di-irq-e-poll) · Quattro prove GE0 su un solo avvio. Rimangono separate la caratterizzazione delle due porte e la selezione delle finaliste.

[Limite READ nei servizi P4 in ARM926](eth06-f6.md#come-cambia-il-limite-read-nei-servizi-p4) · 24 GET e 12 PUT verificati nel guest, più tre rifiuti in sola lettura. Restano aperte le comparative dei servizi ordinari.

[Avvio di 91 R4 e perimetro del turno 94](eth06-f6.md#quale-configurazione-ha-raggiunto-il-banco) · Confermato l’avvio diagnostico. Restano 38 obiettivi e le esclusioni precedenti, compresa SD1.

[Buchi TCP e cinque configurazioni SMB su P4](eth06-f6.md#dove-cadono-i-buchi-tcp-su-p4) · Otto nuovi GET fisici, compresa la terna di osservazione. Restano 38 obiettivi. Ancora aperte la copia lunga sotto SD1, la segnalazione Windows e la selezione sul silicio.

[Consegne SMB, ritrasmissioni e QK-TCP nelle due direzioni](eth06-f6.md#le-pause-smb-richiedono-ritrasmissioni) · Quattro GET fisici P4 e otto GET in guest con doppia cattura. Rimangono aperte l’attribuzione delle ritrasmissioni TX e la copia lunga sotto SD1. Restano 38 obiettivi.

[Confronto appaiato e READ su P4](eth06-f6.md#come-confrontare-i-costi-senza-cambiare-la-sonda) · [Diagnostica 91 e timer Orion](eth06-f6.md#quanto-costa-osservare-la-cache-napi)

**ETH-06 F6** · [Quali modifiche meritano la qualifica?](eth06-f6.md) [Ablazione sui 364 scenari e selezione delle prove](eth06-f6.md#quali-patch-resistono-alla-prova-di-ablazione).

[F6, cache delle teste e frammenti dati](eth06-f6.md#r1-e-riciclo-tx-richiedono-una-scelta-adattiva). Nessuna nuova prova fisica. Restano i 38 obiettivi e i controlli statici.

**Turno 85** · [Confronto F2 e F5 con le previsioni congelate](eth06.md#che-cosa-cambia-per-f6-dopo-eth-t0). GE0, 14 finestre valide su 17. Due confronti OFF/ON/OFF completi a memoria costante. Nessuna ricalibrazione o promozione.

**[Bilancio dei 38 obiettivi dopo 84e](#punto-di-controllo-sui-38-obiettivi).** La [candidata 1.91 r5](https://github.com/LoreXaI/Revival-OS/commit/e7fc907e0dbbcfcca27256e5a6f19b7016e2a3ad) include la correzione funzionale storage. H3 mantiene S1 incrementale e TSO/GSO nativi. La [serie Account](eth06.md#ripresa-dopo-la-qualifica-account) su `cf20505` e la [revisione 14](evidence/eth06/operational-v1/objectives.tsv) conservano i propri riferimenti. La qualifica locale di direct è positiva. Le decisioni di promozione restano sospese.

[Collaudi](index.md) · [Dossier e prove ETH-06](eth06.md) · [Decisioni MEM-03](mem03-close.md) · [Riferimento ufficiale](https://github.com/LoreXaI/Revival-OS/blob/main/wiki/docs/testing/laboratorio.md)

La [verifica dei 38 identificativi](evidence/eth06/resume-v2/coverage.json) conserva i verdetti della revisione 14. Tre obiettivi coperti, un esito negativo documentato, 17 in corso, 12 da iniziare e 5 bloccati. Questi conteggi si riferiscono alla revisione 14. Gli esiti successivi sono riportati nelle singole voci.

La [separazione fra prestazioni e convivenza](eth06.md#prestazioni-samba-e-convivenza-con-https) mantiene i 38 obiettivi. Il primo GET con dashboard del banco si è chiuso con ritrasmissioni. La serie di stress v1 resta sospesa. Il successivo [confronto F3](eth06.md#f3-convivenza-fra-samba-e-telemetria) usa Samba stock e una cadenza diversa. Anche il primo GET del riferimento OFF ha registrato ritrasmissioni. All’arresto v1 il [riepilogo successivo](evidence/eth06/app-standby-v2/coverage.json) conta 3 obiettivi coperti, 1 negativo documentato, 18 in corso, 7 in attesa e 9 bloccati. Il [piano APP-v2](eth06.md#ritrasmissioni-e-qualifica-applicativa-app-v2) separa l’ammissibilità applicativa dal vincolo predittivo.

Le [sei coppie APP-v2](eth06.md#sei-coppie-app-v2-e-risoluzione-della-cpu-del-worker) sono complete. F0.2 resta bloccato per deriva della CPU globale. Il segnale del worker va esaminato separatamente. Le tre varianti restano fuori dalla qualifica fisica.

I [GET cumulativi in ARM926](eth06.md#get-cumulativi-smb-in-arm926) verificano la continuità del worker e del trasporto per stock e direct. Le otto sessioni e i 72 digest completano la prova funzionale in guest. F0.2 e il verdetto APP-v2 restano invariati.

**F2 e F5, turno 85.** La [verifica del rischio di recupero e delle sonde](eth06.md#quale-rischio-comporta-il-passaggio-a-qts) aggiunge un replay della stessa USB e una lettura dei metadati storici. L’[avvio fisico con RAID1](eth06.md#che-cosa-e-stato-verificato-sul-nas-nel-turno-85) conferma la presenza delle interfacce diagnostiche. La [validazione fisica](eth06.md#quanto-e-accurato-il-modello-congelato) copre tre dei quattro casi primari. La perturbazione è descrittiva. Il [rientro in H3/P4](eth06.md#come-si-e-chiuso-il-rientro-a-h3p4) è verificato. Il bilancio 84e conserva i suoi verdetti.

## Punto di controllo sui 38 obiettivi

**Bilancio al 26 dicembre 2026, dopo 84e.** Sulla P4 derivata con kernel H3 abbiamo verificato due servizi contemporanei sulle porte fisiche. Il GET da 4.097 MiB resta interrotto sotto protezione SD1. La spiegazione dell'asimmetria RX/TX richiede ancora misure interne al driver. Possiamo discutere le priorità F6 mantenendo queste tre conclusioni separate.

[Verdetto, evidenza e limite per ciascun ID](evidence/eth06/balance84-v1/obiettivi.csv) · [Fonti e conteggi](evidence/eth06/balance84-v1/manifest.json) · [Impronte](evidence/eth06/balance84-v1/SHA256SUMS.txt)

| Fase | Riferimenti | Esiti negativi | Solo guest per il caso richiesto | Parziali | Con prerequisito bloccante | Totale |
|---|---:|---:|---:|---:|---:|---:|
| F0 · Riferimento Samba | 0 | 1 | 0 | 1 | 0 | 2 |
| F1 · TCP e più flussi | 2 | 0 | 1 | 1 | 0 | 4 |
| F2 · Driver | 0 | 1 | 0 | 3 | 3 | 7 |
| F3 · Servizi e storage | 2 | 0 | 6 | 6 | 2 | 16 |
| F4 · Due porte | 0 | 0 | 0 | 3 | 0 | 3 |
| F5 · Simulatore | 0 | 0 | 0 | 3 | 0 | 3 |
| **Prima di F6** | **4** | **2** | **7** | **17** | **5** | **35** |

Le altre tre voci, F6.1–F6.3, sono riservate alla decisione congiunta. Ogni ID riceve un solo giudizio di sintesi. La classificazione attuale affianca quelle storiche della revisione 14 e dei turni successivi. Non rappresenta una percentuale di completamento.

- **Riferimento** indica una prova riutilizzabile nel profilo documentato. F1.1 e F1.3 coprono il TCP, F3.1 ne riutilizza le misure e F3.11 conserva il controllo S1 stock. Contare quattro riferimenti come quattro repliche indipendenti falserebbe il bilancio.
- **Negativo** conserva l'esito che limita la scelta. In [F0.2](eth06.md#sei-coppie-app-v2-e-risoluzione-della-cpu-del-worker) la deriva della serie è −690 ms contro un margine di 300 ms. Il massimo scarto in valore assoluto nelle coppie resta entro soglia (300 su 346,5 ms). È la deriva globale a escludere il giudizio sistemico. F2.SEG esclude la disattivazione di TSO nel profilo provato. In entrambi i casi il limite rimane valido.
- **Guest** classifica la domanda funzionale provata soltanto in emulazione, anche quando esistono misure di singole componenti sul NAS. **Parziale** indica che è stata risolta solo una parte della domanda. Include risultati fisici positivi quali F4.3 e modelli con validazione limitata.
- **Vincolo** identifica i cinque casi in cui manca il presupposto per la misura decisiva. Per F2.1, F2.3 e F2.4 servono un percorso di avvio e rientro qualificato e una copertura adeguata delle sonde. F3.5 richiede isolamento per SMB in chiaro. F3.10 richiede una manutenzione concordata.

### Quali risultati cambiano le decisioni?

1. **Ricezione.** Con [256 MiB per porta](eth06.md#quanto-aggiunge-la-seconda-porta-sotto-carico) il TX simultaneo raggiunge 152,898 MiB/s contro 112,319 del miglior singolo. RX si ferma a 69,557 contro 71,586. Le finestre hanno la stessa dose per porta e diversa dose totale. Già i singoli RX esauriscono il tempo idle osservato. Nel doppio RX 616 ritrasmissioni e 616 DSACK con RTO zero rendono importante sincronizzare gli ACK con il servizio RX. I totali non identificano i segmenti né distinguono ritardo, riordino e perdita.
2. **Aggregazione.** La [media IPv4](eth06.md#quanto-aggrega-ipv4-in-ricezione) è ricostruibile dagli archivi HW1 e verificata contro i conteggi della scheda virtuale in 20 casi. Su H3, a pari offerta, due socket abbassano sia il rapporto indiretto segmenti/passaggi sia gli IRQ in quattro blocchi su quattro. Il tempo CPU occupato sale in tre. Usare i contatori IP completi ai prossimi bordi RX e separare il lavoro per pacchetto da quello per interrupt. Lo stato GRO nelle vecchie finestre P4 resta ignoto.
3. **Continuità SMB.** Nei [sei GET in ARM926](eth06.md#quanto-si-accorciano-le-pause-dei-get-in-arm926), passando da READ di 8 MiB a 1 MiB e 256 KiB, le pause massime scendono rispettivamente da 1.363–1.409 ms a 367–416 e 55–106 ms. Il picco di READ in volo sale da 2 a 16 e 64. Occorre separare dimensione e profondità prima di attribuire il beneficio. Su H3 [direct](eth06.md#sei-coppie-stock-e-direct-su-h3) riduce il lavoro del worker del 6,83%. Il risultato sulla CPU dell'intero NAS resta aperto.
4. **Copia RAID1.** Il [veto SD1](eth06.md#copia-lunga-dal-raid-fisico-al-client-linux) è riproducibile durante la pubblicazione parziale anche senza `PENDING`. Il tentativo -06 ha oltrepassato 2 GiB e si è fermato per `PENDING`. In -10 la sorgente completa ha superato i controlli, poi il GET si è fermato per `DIAG_FUTURE`. Prima di un nuovo confronto verificare offline la coerenza fra generazione e diagnostica durante tutta la copia, mantenendo i veti per dati vecchi, marcatori e cambi d'identità. Resta necessario un GET completo con digest e rientro.
5. **Servizi in parallelo.** [SMB cifrato GE0 e HTTPS GE1](eth06.md#smb-e-https-procedono-insieme-sulle-due-porte-fisiche) si sovrappongono sul NAS con entrambi i digest validi, su peer fidato e dati in RAM. Rimangono da distinguere il costo rispetto ai singoli servizi, i ruoli inversi e l'isolamento generale. Nel [caso di riconnessione](eth06.md#ritorno-della-portante) in ARM926, con IPv4 cambiato, SMB e NFS possono conservare il vecchio indirizzo. È un problema di disponibilità distinto dal trasferimento su link stabile.
6. **Simulatore.** Nella [riserva F4-R](eth06.md#due-porte-marvell-attive-insieme) il modello per scritture separate prevede gli 11.776 segmenti TX osservati per porta. Il modello a flusso continuo ne prevede 11.587. L'esito riguarda una coppia sullo stesso avvio. Per attribuire un costo a RX, DMA e contesa servono confronti indipendenti. La riserva è consumata e i coefficienti restano invariati.

### Quali domande giustificano ETH-T0?

Il [turno diagnostico](eth06.md#preparazione-del-turno-eth-t0) serve per localizzare il tempo fra arrivo, IRQ, poll, esaurimento budget, refill, completamento e riarmo, associarlo agli ACK e distinguere produzione TX da recupero dei descrittori. La distribuzione degli aggregati GRO e le cause di flush richiedono copertura specifica. Misurare prima la perturbazione con sonda spenta, accesa e nuovamente spenta. Conservare i budget 64/64/64 nel riferimento.

Il [turno 85](eth06.md#che-cosa-e-stato-verificato-sul-nas-nel-turno-85) ha attestato insieme T0, F2.5, SATA-01B, EDMA e `forced_shutdown`. EDMA è rimasta spenta durante le misure Ethernet. Separare traffico in RAM e I/O SATA, correlando le attese EDMA su clock compatibile. Le ritrasmissioni in RAM restano un controllo indispensabile. Per discutere F6 bastano i limiti documentati. Prima di decidere sui parametri del driver manca il riscontro sotto saturazione con le sonde.

[Cronologia fino a 84e](evidence/eth06/mixed84-v1/review-84e.csv) · [Stato per identificativo al turno 84b](evidence/eth06/turn84-v1/review-84.csv) · [Origine 84b](evidence/eth06/turn84-v1/manifest.json) · [Impronte 84b](evidence/eth06/turn84-v1/SHA256SUMS.txt)

## Riesame dei 35 obiettivi prima di F6

**Campagna aperta.** Il [registro originale](https://github.com/LoreXaI/Revival-OS/blob/97c27dbb9f3fa2df0cd83a00f2d97407b17e623c/wiki/docs/testing/eth06-coverage.md) e quello corrente contengono gli stessi 38 identificativi. Il riesame riguarda le 35 voci F0–F5, comprese le prove bloccate, parziali e solo emulabili nel banco attuale. Le tre voci F6 restano da discutere. In [F4](#f4-seconda-porta) sono ora misurati sul NAS i quattro versi simultanei a due livelli di traffico controllato. Il [turno 84](eth06.md#quanto-aggiunge-la-seconda-porta-sotto-carico) aggiunge 16 flussi e riferimenti a domanda libera. Resta aperta la tenuta prolungata.

Il [bilancio per identificativo](evidence/eth06/pre-f6-v1/review.json) conserva l'ordine e gli obiettivi della revisione 14. Descrive la copertura al turno 82. Gli esiti delle singole prove restano distinti dal giudizio di promozione. I [dati di continuità](eth06.md#continuita-dei-trasferimenti-prima-di-f6) comprendono misure sul client Linux e prove funzionali nel guest.

La [copia fisica successiva su RAID1](eth06.md#copia-lunga-dal-raid-fisico-al-client-linux) integra il bilancio congelato. I 3.520 MiB verificati su Linux includono il confine di 2 GiB. Nel tentativo -10, dopo 1.048 MiB, SD1 ha rilevato una diagnostica più recente della pubblicazione comune. Rientro verificato. Il replay riproduce il veto durante un aggiornamento parziale. F3.4 resta parziale.

| Fase | Risultato disponibile | Limite per la decisione |
|---|---|---|
| F0 | Controlli di protezione e spazio P4. Sei coppie APP-v2 storiche | La deriva globale esclude il verdetto prestazionale APP-v2 |
| F1 | GE0 singolo e multistream. SMB e NFS insieme in QEMU | Il ritmo imposto al client non pareggia la domanda effettiva |
| F2 | Replay dei decoder ETH-T0 e F2.5. Controprova TSO negativa | [Misure GE0 a 4 MiB/s](eth06.md#che-cosa-cambia-per-f6-dopo-eth-t0). Costo esclusivo delle sonde ancora aperto |
| F3 | Coppia SMB breve e copia parziale su H3, continuità oltre 4 GiB e DLNA con completamento aMule in ARM926 | Verificati peer in guest. Restano distinti PUT, provider, lettore reale e manutenzione |
| F4 | [Due Marvell su H3](eth06.md#due-porte-marvell-attive-insieme) con traffico TCP verificato, SMB e HTTPS simultanei su H3 e ruoli scambiati in ARM926 | Restano isolamento generale di GE1, tenuta prolungata e scambio dei ruoli sul NAS |
| F5 | Replay TX e RX, confronto degli ordinamenti K5 | RX r2 senza coppie informative. Validazione 85 parziale, nessun adattamento del modello |

Gli esiti «guest» riguardano il software emulato. «Retained» conserva la prova storica entro il suo profilo. La voce «partial» indica copertura parziale. Le voci «blocked» e «deferred» specificano la condizione ancora necessaria. F6.1–F6.3 restano alla discussione con il responsabile.

## Domande da chiudere

| Obiettivo originale | Verdetto attuale | Per decidere |
|---|---|---|
| Variabilità di Samba | Inconclusivo. La pausa cresce anche senza ritrasmissioni. La dashboard da sola non spiega il segno della CPU. | Localizzare il lavoro fuori dal worker e misurare la ripetibilità a profilo identico. |
| Trasporto e costo sul servizio | Parziale. Ritrasmissioni osservate in entrambe le direzioni di GE0, anche a flusso singolo. Le ritrasmissioni storiche SMB e NFS riguardano anche la trasmissione. | Incrociare protocollo, direzione, numero di flussi e impatto sulle pause a pari offerta. |
| Direct, socket e combinazione | Direct riduce la CPU del worker. Il riuso per messaggio ha evidenza supplementare su direct. | Verificare insieme regressioni di servizio e continuità delle protezioni. |
| Protocollo per impiego e protezione | Aperto. TCP fornisce un riferimento di trasporto. | Confrontare lettura, scrittura e concorrenza per classi di protezione e backend equivalenti. |
| Capacità aggiunta da GE1 | Misurata la contemporaneità con entrambi i versi su ciascuna porta del TS-419P+. Sul doppio da 256 MiB sotto domanda libera il NAS raggiunge 152,90 MiB/s TX e 69,56 MiB/s RX. | A pari offerta abbiamo il costo dei processi TCP. Resta da misurare l'effetto sul servizio GE0. |
| Previsione fuori campione | Parziale. La previsione F4-R coincide con i segmenti osservati su entrambe le porte. In una sessione GE0 la previsione per raffiche ha errore inferiore in sei casi su sei. | Misurare errori e graduatorie su sessioni mai usate nella stima dei parametri. |
| Integrazione e consegna | Mantenere H3 nativa. Strumenti, diagnosi e risultati negativi sono riutilizzabili. | Scheda per intervento, regressioni, decisione congiunta e inventario dei limiti per SIM-07. |

A ogni lotto chiuso si aggiorna la riga interessata con esito, fonte e prossimo passo. Un esito chiuso vale per il perimetro indicato. Un risultato negativo o inconclusivo conserva la misura e il criterio per riaprirlo. Alla chiusura ogni domanda deve avere un verdetto motivato, anche quando una misura è indisponibile. Il registro operativo separato conserva identità del banco, ID di sessione, digest e interruzioni.

## Prossime decisioni

**Dopo il turno 84e.** Il [riepilogo delle misure fisiche](eth06.md#misure-tcp-per-porta-e-direzione) completa i quattro versi a ritmo controllato e il confronto con una porta sola. Per F2 resta da correlare la ricezione con IRQ e NAPI su un kernel strumentato. Per F3 la [copia lunga](eth06.md#copia-lunga-dal-raid-fisico-al-client-linux) resta esclusa dal confronto prestazionale. Per F4 restano aperte saturazione prolungata, confronto con i servizi singoli e isolamento generale di GE1. F5 conserva la previsione e il suo esito senza ricalibrare. F6 richiede una decisione congiunta.

**Ripresa su P4 derivata, 26 dicembre 2026.** Il [controllo Linux in ARM926](eth06.md#una-o-due-read-in-volo-cambiano-il-ritmo-delle-consegne) separa le READ simultanee dalle connessioni TCP di F1.3. La [coppia descrittiva su GE0](eth06.md#consegne-smb-su-p4-e-ge0) conferma il ritmo alternato con due READ in volo e consegne più regolari con una sola. Entrambi i GET da 49 MiB superano custodia, rientro e integrità. Dopo la disomogeneità degli stati energetici in 80c, il controllo passivo 80g è riuscito con entrambi i dischi in standby. [Lettore P4 e finestre F2.5](eth06.md#lettore-di-salute-p4-e-finestre-di-cattura) sono verificati offline. La [parità dei descrittori su P4](eth06.md#la-verifica-dei-descrittori-su-p4) è confermata in ascolto senza GET. F0.2 resta sospeso. Si conserva la numerazione delle attività esistenti.

**Riferimento F0 e limiti storici.** La [quiete fisica](eth06.md#quiete-fisica-del-solo-fix-e-costo-delle-chiamate), la [negoziazione senza login](eth06.md#come-verificare-il-rilascio-delle-risorse-di-samba) e la [parità del censimento](eth06.md#parita-fisica-e-get-s1-da-49-mib) precedono la serie APP-v2. La deriva globale conserva il veto per il giudizio sistemico. I dodici GET restano utilizzabili per il disegno della verifica locale del worker.

1. La [custodia rinnovabile collegata ai GET](eth06.md#progresso-smb-e-rinnovo-della-custodia) supera la prova di cinque trasferimenti e lo stop controllato in ARM926. Il collegamento SSH con guardie e campionatore è verificato in ARM926. Sul NAS [Stock-03](eth06.md#s1-stock-su-h3-e-confronto-del-worker) conferma il provider hardware per un GET.
2. [Direct-02](eth06.md#s1-stock-su-h3-e-confronto-del-worker) è escluso per censimento finale interrotto prima del digest. Direct-03 è valido con digest differito. [Pilota stock di cinque GET](eth06.md#cinque-get-consecutivi-su-h3) verificato fino al rientro. [Sei coppie completate](eth06.md#sei-coppie-stock-e-direct-su-h3) con 60 GET integri. Direct risparmia 132,67 ms/GET sul worker. Conservare separati beneficio locale e giudizio sistemico.
3. Il [confronto supplementare 3+3](eth06.md#esito-supplementare-delle-sei-coppie) misura un risparmio medio di 36,33 ms/GET sul worker rispetto a direct. Conservare il veto storage del lotto originale e il carattere descrittivo del supplemento.
4. Per le modifiche [SYS-01](https://github.com/LoreXaI/Revival-OS/blob/f4f1d65c42e7f3d81e6fda787e8acd41bd773411/wiki/docs/testing/sys-01.md) conservare i limiti del [confronto sulla P4 derivata](eth06.md#p4-derivata-e-condizioni-del-confronto). La [variante SATA-02](eth06.md#risveglio-attraverso-uno-stato-ata-incerto) rimane separata.
5. [F3 con Samba stock](eth06.md#f3-convivenza-fra-samba-e-telemetria) ha coperto 20 GET e 8 richieste HTTPS. La latenza migliora nei due ordini. La qualifica della combinazione completa resta aperta.
6. Le [quattro modifiche sperimentali](https://github.com/LoreXaI/Revival-OS/blob/ab2001cca92182ee5bfafc0fa1681532178173c1/wiki/docs/testing/sys-01-finalists.md) sono state assemblate insieme. Aggiornamento e ritorno verificati in QEMU. Su H3 è riuscita l’andata ordinaria. Il [veto storage nel secondo blocco](eth06.md#arresto-sul-secondo-blocco-della-p1-b9f89c0c) ha fermato la qualifica. Restano aperti la verifica prolungata, la risposta fisica della ventola e il rientro su e08.
7. Il [dataset di confronto](eth06.md#le-previsioni-descrivono-le-quattro-finaliste) conserva le 9.216 finestre previsionali e i risultati separati. La [previsione congiunta della p1 sperimentale](eth06.md#previsione-della-p1-b9f89c0c-prima-delle-misure) è congelata in un profilo separato. Una sessione ammessa su sei. La [diagnostica storage verificata offline](eth06.md#diagnostica-del-veto-storage-e-ripresa) conserva il primo blocco. La [rilettura immediata di gate](eth06.md#decisione-sulla-rilettura-immediata-di-gate) può perdere una decisione intermedia di blocco. Resta il veto al primo cambio di inode. Il [lotto SD1](eth06.md#f1111-con-sd1-su-h3) è archiviato incompleto. Nessuna ripartenza di F1111 per il confronto con il modello.

Per correlare i contatori TCP di F1 alle osservazioni del driver, F2 e la parte strumentata di F4 condividono il [turno con SATA-01B](#turno-congiunto-eth-t0-e-sata-01b). F5 distingue calibrazione e validazione, F6 decide le integrazioni Ethernet. Restano successive le attività SATA dedicate, SIM-07, SCHED-01 e librerie di sistema. BAY-01 è indipendente.

La [quiete r5 in QEMU](eth06.md#quiete-dei-servizi-r5-in-qemu) identifica due percorsi del controllo termico e due profili web con conteggi diversi. Prima di ciascun confronto riconfermare il ciclo autonomo e la modalità adattiva osservati sul dispositivo. Il replay di 40 avvii non cambia i verdetti fisici o le previsioni.

La [revisione 14](evidence/eth06/observer-v2/coverage.json) conserva i 38 verdetti e gli 88 riferimenti originari. La [quiete ordinaria](eth06.md#quiete-ordinaria-con-dischi-in-standby) è descrittiva. I [due canali persistenti](eth06.md#due-guardiani-persistenti-in-laboratorio) hanno superato la verifica su dati sintetici. Restano aperti il confronto appaiato e l'attribuzione delle creazioni di task.

La [revisione 12](evidence/eth06/observer-v1/coverage.json) conserva i 38 verdetti della ripresa. La riserva RX R2 si è consumata prima del traffico. La serie ABBA di quiete con dischi in rotazione si è fermata prima della prima finestra senza consumare il confronto. Le [previsioni sugli osservatori](eth06.md#quanto-pesa-la-fase-della-sorveglianza) sono congelate. Resta sospeso il confronto fisico.

La revisione 10 riparte dai 38 obiettivi e 88 riferimenti precedenti, con 12 documenti di ripresa distinti. La verifica passiva si riferisce allo stesso avvio della qualifica Account. I dati precedenti conservano la versione e le condizioni originali.

[SHA256SUMS.txt](evidence/eth06/scope-v5/SHA256SUMS.txt) · [coverage.json](evidence/eth06/scope-v5/coverage.json) · [manifest.json](evidence/eth06/scope-v5/manifest.json)

La revisione 9 copriva 38 obiettivi e 88 riferimenti verificati. Tre sono coperti, uno ha esito negativo documentato, 17 sono in corso, 12 in attesa e cinque bloccati. HTTPS passa da bloccato a in corso per il solo GET statico. La [verifica delle identità](identity.md) ha un percorso separato.

[coverage.json](evidence/eth06/scope-v4/coverage.json) · [manifest.json](evidence/eth06/scope-v4/manifest.json) · [SHA256SUMS.txt](evidence/eth06/scope-v4/SHA256SUMS.txt)

La [revisione 7](evidence/eth06/scope-v3/coverage.json) copre 38 obiettivi e 76 riferimenti verificati. Tre obiettivi sono coperti nel perimetro misurato (F1.1, F1.3, F3.1), uno ha un esito negativo documentato (F2.SEG), 16 sono in corso, 12 in attesa e sei bloccati (F3.2b, F3.3, F3.6, F3.8b, F3.9 e F4.1). F3.1 riutilizza le prove F1. Rispetto alla revisione 4 sono emersi tre impedimenti per il controllo HTTPS, l'isolamento delle letture NFS e lo stato dei dischi. [Provenienza](evidence/eth06/scope-v3/manifest.json) · [Impronte](evidence/eth06/scope-v3/SHA256SUMS.txt)

La verifica passiva successiva alla [revisione 6](evidence/eth06/scope-v2/coverage.json) conferma che la condivisione SMB alla radice del volume forza la stessa identità usata da NFS. I soli permessi dei file non separano i lettori. Nessun accesso di prova al volume. [Provenienza della revisione 6](evidence/eth06/scope-v2/manifest.json) · [Impronte](evidence/eth06/scope-v2/SHA256SUMS.txt)

Storico della revisione 4 · [Stati](evidence/eth06/scope-v1/coverage.json) · [Provenienza](evidence/eth06/scope-v1/manifest.json) · [Impronte](evidence/eth06/scope-v1/SHA256SUMS.txt)

1. **Samba.** Qualificare il costo della sorveglianza. Verificare il trasporto SSH e la propagazione degli arresti con il riferimento shell v3 e il lettore C. Confrontare letture esterne e primitive della shell. Per il prototipo C verificare iniezioni di guasto, copertura, costi e arresti equivalenti in quiete e sotto carico. Allineare lo stato dei dischi e le richieste di salute ai bordi prima di confrontare le sei coppie stock. Mantenere sospesi direct e socket.
2. **Protocolli e storage.** Usare [contenuto identico su oggetti distinti](eth06.md#confronto-tra-protocolli) e attestare cache e ritiro. Riprendere NFS solo con radice di laboratorio isolata, senza modificare le condivisioni di servizio.
3. **Driver e simulatore.** Confrontare il costo della sonda spenta e accesa su una build completa, cambiare fase di campionamento e conservare nuovi dati per la previsione CPU e IRQ. [RX R2 interrotta](eth06.md#arresto-prima-del-primo-trasferimento-rx-r2), nessun dato TCP. Verificare nel guest il momento in cui il mittente recepisce l'ACK.
4. **GE1.** Prima del cavo qualificare il ritorno sicuro della porta reale e il riavvio inatteso. Ogni modifica candidata richiede beneficio e regressioni nel proprio dominio.

## F0 · Riferimento Samba

| ID | Responsabili | Stato e prova | Prossimo riscontro |
|---|---|---|---|
| F0.1 | A3, B1 | [Quiete con dischi attivi e confronto di preparazione](eth06.md#come-verificare-il-rilascio-delle-risorse-di-samba) acquisiti. Controllo dashboard concluso. [Otto GET da RAM](eth06.md#la-dashboard-spiega-la-pausa-fra-quarta-e-quinta-consegna), zero ritrasmissioni e segno misto sul tempo occupato. Conservare la coppia 05 e le derive inverse. La richiesta 5 era pendente alla quarta consegna, la 6 è stata inviata poco dopo. [CPU esterna e sorveglianza](eth06.md#dove-cercare-il-tempo-cpu-fuori-dal-worker) concordano sul GET completo, meno sui primi 4 s. | [Coppia con censimenti](eth06.md#quanto-resta-fuori-dal-worker) acquisita. [Quiete sorvegliata](eth06.md#quiete-con-le-guardie-attive) verificata. Una [conversione costante](eth06.md#le-attese-di-salute-spiegano-la-cpu-esterna) non spiega i GET. Copertura per ciclo incompleta. Controllare kernel, IRQ, softirq, reclaim, fault, writeback, CESA e cambi di contesto senza sommare di nuovo il worker. |
| F0.2 | A, B | Sospeso il confronto prestazionale. [Soglie MEM-03](evidence/mem03-close/v1/protocol-v1.json) invariate. | Sei coppie APP-v2 completate. Deriva globale oltre il limite. Nessuna nuova A/A prevista. Il [protocollo del worker](evidence/eth06/stock-h3-v1/worker-five.json) prevede sei coppie separate. |

## F1 · LAN e TCP

| ID | Responsabili | Stato e prova | Prossimo riscontro |
|---|---|---|---|
| F1.1 | A3, B2 | [24 finestre native](eth06.md#le-ritrasmissioni-seguono-la-fine-della-scrittura) valide e un tentativo escluso. Tre coppie di host nei due versi, 4 e 8 MiB/s e domanda libera. | Preservare i profili dei client, gli scarti e le differenze di topologia. |
| F1.2 | A2, A3, B2 | [Cadenza e taglia delle scritture](eth06.md#controprova-a-domanda-costante) verificate. [QK-TCP](eth06.md#qk-tcp-serve-il-marvell-per-produrre-la-stessa-firma) riproduce firme analoghe con cause diverse. [QK-W02](eth06.md#finestra-tcp-e-taglio-interno-alla-risposta) respinge la regola del taglio sempre uguale alla finestra. | [QK-W03](eth06.md#che-cosa-succede-appena-sotto-e-sopra-22-mss) lascia aperti lo stato della finestra al mittente e i tempi di elaborazione degli ACK. |
| F1.3 | A3, B2 | [Tre gruppi con due flussi](eth06.md#due-flussi-su-ge0) su RAM, con domanda totale di 4 MiB/s. | [Controlli singoli a 2 MiB/s](eth06.md#un-flusso-a-2-mibs) chiusi nei due versi. [32 repliche appaiate](eth06.md#quattro-blocchi-a-uno-e-due-flussi) senza aumento ripetibile con due flussi. Verificare su servizi reali. |
| F1.4 | A3, B1, B2 | Parziale. [Dati storici](eth06.md#che-cosa-spiegano-i-64-byte-di-scarto-nello-storico) disponibili. [Confronto fra IRQ e CPU su GE0](eth06.md#quando-diminuiscono-gli-interrupt-diminuisce-la-cpu) e servizi su porte separate nel guest. | Misurare NFS e SMB isolati e concorrenti a pari domanda. Separare costi per MiB, tempi di servizio e ritrasmissioni per segmento e per byte. |

### Riconnessione automatica

Sottovoce di [F1](#f1-lan-e-tcp) e [F4](#f4-seconda-porta) nella r5. Diagnosi L2 e modifiche di rete L3 secondo il [Metodo Revival 1.1](https://github.com/LoreXaI/Revival-OS/blob/main/wiki/docs/testing/metodo-laboratorio.md). Restano i 38 obiettivi e i relativi verdetti.

| Domanda | Presa in carico |
|---|---|
| Obiettivo e vincolo | Recuperare automaticamente la raggiungibilità dopo il ritorno del cavo sulla porta autorizzata. Salvaguardare stop, configurazione, restrizioni dei servizi e accesso amministrativo. |
| Percorso e riuso | Dopo il reinserimento del cavo il proprietario ha visto tornare i LED, senza riuscire a raggiungere il NAS. Riprodurre la perdita di portante in ARM926 con interfaccia amministrativamente attiva. Seguire proprietario della rete, DHCP o indirizzo statico, route, listener e nuova operazione da un client. |
| Ipotesi concorrenti | Distinguere uscita del supervisore, lease assente o diverso e servizi rimasti sul vecchio IP. In assenza di portante confermata dal kernel rinviare la verifica hardware a F2/F4. |
| Decisione | Il [replay ARM926](eth06.md#ritorno-della-portante) individua l’uscita del gestore DHCP e il ripiego dello statico. La patch recupera SSH. L’indirizzo cambiato lascia SMB e NFS sul vecchio IP. Integrazione sospesa. |

Il [modello Linux](https://docs.kernel.org/networking/operstates.html) distingue abilitazione amministrativa e portante. In QEMU il cambio di portante deve provenire dall’esterno. Il piano comprende avvio senza cavo, distacco breve e prolungato, DHCP assente o variato, link-local, indirizzo statico con controllo dei conflitti, eventi ravvicinati o persi, termine del client, stop e cambio di configurazione. Registrare su clock monotono portante, indirizzo, route, disponibilità e prima operazione utile. Separare le attese del server DHCP.

Nel turno F4, prima di intervenire sulla porta di gestione, B verifica insieme al proprietario le prese, una via di controllo indipendente e il piano di rientro. La console TTL predisposta in sola lettura non permette di impartire comandi. GE0 rimane sul router, GE1 verso i3 senza gateway, DNS o server DHCP. Nessun distacco con aggiornamenti, trasferimenti o misure in corso. Controllare da un client nuove sessioni di amministrazione, HTTPS, Samba, NFS secondo export e discovery, oltre all’indirizzo visualizzato quando il pannello è disponibile. Verificare anche la porta rimasta attiva, route, DNS, accessi, servizi, salute RAID e assenza di residui al rientro.

## F2 · Driver e sonda ETH-T0

L'estensione TX appartiene a F2. L'analisi di RX, NAPI e dei due percorsi simultanei prosegue anche se una singola ipotesi TX resta irrisolta. A1 prepara e verifica la strumentazione, A2 ne riproduce le condizioni, B e B3 qualificano il banco.

| ID | Perimetro | Stato e prova | Prossimo riscontro |
|---|---|---|---|
| F2.SEG | A1, B | [Controprova TSO/GSO](eth06.md#controprova-fisica-su-ge0-verso-ryzen) chiusa. Deriva CPU 18,92% a domanda costante e arresto IRQ a domanda libera. Ripristino verificato. | Nessun nuovo tentativo a soglia modificata. Approfondire la distribuzione degli eventi in F2. |
| F2.1 | Costo della sonda | [Due terne complete](eth06.md#quali-osservazioni-sono-indipendenti) in TX singolo e RX doppio sul silicio. Controlli host, compilazione oggetto ARM e rifiuto NETPOLL verificati. | [Clock sintetico e collegamento](eth06.md#clock-e-collegamento-della-sonda) verificati. [zImage riprodotta](eth06.md#immagine-arm). [Contenitore e mappa RAM verificati offline](evidence/eth06/resume-v2/wrapper.json). Separare i tempi dei controlli e confrontare con H3 esterno. Se altera le graduatorie limitare l'interpretazione. |
| F2.2 | Produzione TX | [Geometria osservata](eth06.md#perche-possono-aumentare-gli-interrupt) a livello di porta. | Il [turno 85](eth06.md#quanto-e-accurato-il-modello-congelato) misura SKB, TSO e descrittori sul singolo. Verificare il doppio. Distinguere lavoro a monte e nel driver. |
| F2.3 | Completamenti e IRQ | La richiesta a fine SKB interviene anche nel rilascio del buffer. Il replay host distingue le cause, incluse quelle simultanee. [54 confronti sintetici](eth06.md#quanto-cambia-se-il-lavoro-avviene-al-completamento) separano invio e recupero. T0 conta 77 ripetizioni del poll in TX singolo. Le cause restano da attribuire. | Distinguere TX, TX_END, RX, link e combinazioni. Misurare recuperi per poll, riarmi, lock, occupazione, stop e ripresa delle code. |
| F2.4 | DMA e memoria | [Costi unitari aperti](eth06.md#dalle-operazioni-ai-costi). | Conteggi map e unmap acquisiti per porta. Separare lunghezze, allineamento, copie, linearizzazioni ed errori. Verificare la pulizia dopo errori solo offline. |
| F2.5 | RX e NAPI | [Media IPv4 su HW1 e nel guest, indicatore softnet su H3](eth06.md#quanto-aggrega-ipv4-in-ricezione). Ritrasmissioni con DSACK lato mittente nelle prove verso GE0 e GE1. Causa aperta. | [F2.5 su GE0](eth06.md#che-cosa-mostra-rx-prima-di-gro) registra 0/3.376 poll a budget. Isolare i contatori IPv4 dal controllo e distinguere distribuzione GRO e cause di flush. Correlare coalescenza, ingresso, ultima lettura MAIN, budget zero, refill, completamento negato, repoll, riarmo, uscita e ACK. |
| F2.6 | Concorrenza | Acquisiti [entrambi i versi sulle due porte](eth06.md#in-quale-verso-compaiono-le-ritrasmissioni) senza ETH-T0. Da misurare la contesa nel driver. | Controllo GE0, poi F4. Separare attesa, tempo CPU e attività autonoma DMA sul core condiviso. |

### Turno congiunto ETH-T0 e SATA-01B

Per i GET da 4–8 GiB usare [intervalli F2.5 delimitati](eth06.md#conseguenze-per-il-banco-linux-e-f25) accanto alla traccia completa di progresso Linux. La proiezione sui 28 profili storici eccede la capienza anche a porta singola.

**Piano per F2 e F4 dopo Samba e SYS-01.** H3 originale resta il riferimento esterno. Si prevede una sola configurazione sperimentale, con ETH-T0 v4 e DTB SATA-01B sullo stesso avvio ordinario per OFF → ON → OFF. Il soccorso e il ritorno a H3 sono passaggi distinti. Il numero di RESET dipenderà dalla procedura di recupero. Nessun dispositivo è stato programmato.

**Prerequisiti dopo la coppia P4.** La root USB e il soccorso ordinario usano entrambi il kernel NOR. La prova passiva della console durante un riavvio ha restituito zero byte. Un avvio temporaneo senza scritture richiede un percorso di controllo indipendente e un ritorno provato alla P4 con ambiente intatto. Il collegamento seriale in sola ricezione non soddisfa questo requisito. Tenere separata la procedura di recupero QNAP. Nessuna autorizzazione alla programmazione deriva da queste verifiche.

La matrice con firmware diagnostico a due porte richiede inoltre isolamento dei servizi e [corrispondenza positiva delle sonde](eth06.md#la-sonda-riconosce-una-porta-isolata). La variante F2.5 v2 con DTB 01B conserva la configurazione di rete H3. Il solo collegamento diretto non copre i sette listener generici. Se manca questo prerequisito, GE1 resta scollegata e si separano gli esiti di GE0 da F4. Distinguere le finestre in RAM dalle misure SATA con I/O e correlare i clock prima di associare gli eventi.

**Estensione F2.5 v2.** Il profilo proposto per lo stesso avvio comprende ora anche le [banche TCP, IRQ e NAPI](eth06.md#f25-dimensionamento-tcp-irq-e-napi). La ricostruzione in memoria lascia 164.924 byte sui sette blocchi. I conteggi e le dimensioni T0 v4 sotto riportati restano il riferimento leggero. L'ELF esteso espone sette parametri 0600. Prima di congelare l'immagine fisica ripetere il controllo sull'esatto contenitore destinato al turno e confermare la coppia di ritorno.

All'interno della fase ON tenere distinti T0 solo e T0 con F2.5 a parità di carico, passo e memoria preparata. Controllare anche OFF con memoria riservata e dopo il rilascio per separare pressione RAM e costo delle scritture. Confrontare CPU per MiB, throughput, pause, contatori di memoria e cache disponibili, errori, ritrasmissioni, scadenze dei servizi e dispersione rispetto ai due OFF. Nessuna inferenza diretta sui miss di cache in assenza di contatori. Scartare dalla calibrazione i tratti perturbati o incompleti.

Impostare prima del carico le capacità per porta in `f25_sizes`. Usare `f25_capture` in modo 2 per intervalli compatibili con la capienza e riservare il modo 1 circolare alla storia precedente a un'anomalia. L'arresto automatico riguarda solo F2.5. Congelare entrambe le raccolte, attendere la conclusione delle callback e trasferire le intestazioni e i flussi binari di `/proc/mv_f25` fuori misura. Controllare ogni porta, chiudere i lettori e liberare con `f25_sizes=0`. Ogni scarto o sovrascrittura esclude la copertura integrale.

La [verifica degli ingressi](evidence/eth06/t0-sata01b-v1/inputs.json) distingue i contenitori conservati dalle stime iniziali. La [ricostruzione combinata](evidence/eth06/t0-sata01b-v1/combined.json) sostituisce la stima per T0 + 01B. Due ricostruzioni e un controllo separato dal codice destinato alla pubblicazione coincidono. Su 941 membri di archivio si riproducono i controlli H3 e T0, il DTB 01B conserva le identità Ethernet e usa MPP15 e MPP16 per SATA. Il controllo H3 + 01B coincide byte per byte con l'archivio. Per entrambi i kernel sono verificati CRC, indirizzi, decompressione e ingombri previsti. Otto alterazioni per versione sono respinte. Le immagini sperimentali T0 sono state scartate dopo il confronto.

| Contenitore con DTB 01B | H3 | ETH-T0 v4 |
|---|---:|---:|
| uImage in byte | 1.665.452 | 1.667.868 |
| Margine nel prefisso di sette blocchi | 169.556 | 167.140 |
| Kernel residente in byte | 5.358.192 | 5.470.160 |

**Costo residuo di T0 v4.** OFF conserva 111.968 byte residenti aggiuntivi, inclusi 95.536 per le due banche, e 2.416 byte compressi aggiuntivi. Restano il controllo dello stato, la separazione del corpo del poll e una diversa disposizione del codice. Il [replay sequenziale su host](evidence/eth06/t0-sata01b-v1/toggle.json) riproduce le stesse uscite di H3 per 1.750 righe IRQ e 2.688 righe del ciclo degli anelli. Dopo lo stop, IRQ e poll su entrambe le interfacce lasciano invariati orologio sintetico, banche e pagine controllate. Lettura e riarmo sono respinti con una callback pendente simulata. Un nuovo avvio della raccolta azzera i conteggi logici e acquisisce su entrambe le porte. Il test esclude stime di cicli CPU e concorrenza reale.

| Fase | Verifica prevista |
|---|---|
| H3 originale | Congelare immagini, servizi, carico, protezioni, impostazioni delle porte, clock e stato del RAID. Misurare i percorsi comuni. L'i3 resta sulla LAN finché B richiede il collegamento a GE1. |
| Soccorso RAM, OFF | Prima del turno confermare la coppia di ritorno, le riserve reali e la procedura presidiata. Verificare avvio, link, integrità su GE0 nei due versi, pinctrl, moduli e binding dei controller. Il soccorso monta sysfs in sola lettura. Lasciare la cattura spenta. |
| Avvio ordinario, OFF iniziale | Verificare accesso ai parametri, identità e ruoli dei dischi, RAID completo e inattivo, termica, servizi e isolamento delle due porte. Confermare quattro porte del PCIe 7042 e due PHY del SoC anche in assenza di periferiche esterne. |
| Stesso avvio, ON e poi OFF finale | Ripetere nelle tre condizioni GE0 sola, GE1 sola e traffico simultaneo nei due versi della matrice F4.2 a pari domanda. Richiedere sovrapposizione misurata, digest, separazione delle rotte e permanenza di entrambi i controller senza nuovi errori. Conservare errori, interrupt e contatori per porta. |
| Rientro H3 originale | Controllare le riletture della coppia originale e le regioni protette. Verificare soccorso, avvio ordinario, servizi, dischi e ripetere il riferimento esterno. |

L'ELF T0 v4 di riferimento espone cinque parametri con permessi 0600. Verificare quelli effettivi prima della prova. Un solo controllore assegna due ifindex distinti a `t0_ifindex` e `t0_peer`. Un passo positivo in `t0_capture` avvia la raccolta, 1 acquisisce ogni poll fino a 256 campioni per porta. Zero congela. Attendere la chiusura delle callback entro il limite della prova. Una lettura occupata non attesta OFF. Salvare entrambe le banche con `t0_port` 0 e 1, `t0_offset` da zero a passi di due, pagina zero anche se vuota. Conservare i campioni persi e verificare il clock prima di un riarmo che cancella i conteggi. Letture e drenaggio restano fuori dai tempi utili.

Confrontare ON con ciascun OFF e misurare la deriva fra OFF sulle metriche esterne comuni. Il confronto con H3 comprende anche DTB, codice residente e differenze fra avvii. Solo un'anomalia che impedisce di decidere giustifica un avvio intermedio H3 + 01B per separare i contributi e, se serve, T0 con DTB originale. La risoluzione dei simboli dei moduli non garantisce il caricamento. La coesistenza con controller enumerati non dimostra I/O simultaneo sui due controller. La qualifica completa eSATA attende periferiche dedicate.

[Procedure e codice](https://github.com/LoreXaI/Revival-OS/tree/experimental/kirkwood-sim/tools/kirkwood-sim/qk01/eth06/turn) · [Manifesto](evidence/eth06/t0-sata01b-v1/manifest.json) · [Impronte](evidence/eth06/t0-sata01b-v1/SHA256SUMS.txt)

## F3 · Protocolli, storage e servizio

**Due segnalazioni di uso prolungato** entrano come [sottocasi F3 e controlli offline](eth06.md#trasferimenti-lunghi-e-riproduzione-concorrente). Restano i 38 obiettivi con i rispettivi verdetti. Per ogni sessione misurare anche pausa massima, minimi mobili a 1 e 5 s, latenza p99 e massima durante la concorrenza e tempo di recupero. Indicare le grandezze mancanti.

- **F3.4** · Una copia SMB cifrata da 4–8 GiB. [Generatore ARM e destinazione Linux](eth06.md#file-allocato-e-destinazione-linux) verificati separatamente sul PC. [Custodia e sorgente](eth06.md#protezioni-e-sorgente-della-copia-lunga) verificate per componenti. Il [caso Windows da 4 GB](eth06-f6.md#come-verificare-gli-arresti-della-copia-windows-da-4-gb) resta un obiettivo applicativo F6. Distinguere le interruzioni da metà trasferimento dai veti SD1 e dalle pause fra READ. Verifica fisica su Linux con primo offset, tempi, file intero e digest. Rientri dei tentativi già documentati.
- **F3.7, F3.8b e F3.9** · Riproduzione durante la finalizzazione aMule. DLNA confermato dal proprietario. Distinguere discovery, trasferimento HTTP e riproduzione. Confrontare consegna, buffer e presentazione per traccia con e senza concorrenza e con riproduzione locale. Restano aperte disponibilità dei servizi e riproduzione sul dispositivo reale.

La [telemetria autenticata](https://github.com/LoreXaI/Revival-OS/blob/f4f1d65c42e7f3d81e6fda787e8acd41bd773411/wiki/docs/testing/sys-01.md#telemetria-cgi-in-arm926) supera 52 richieste HTTPS in ARM926, inclusi guasti e ritorno alla coppia originale. In F3 confrontare CGI originale e C sullo stesso Samba e con HTTPS invariato. Misurare CPU globale e del worker, task NAS, memoria, latenza ed errori dashboard, throughput, pause SMB e ritrasmissioni. Distinguere il browser con periodo nominale di 15 s dallo stress a 1 Hz con connessioni fredde. La promozione richiede la prova di convivenza sul dispositivo.


B1 e B2 qualificano i percorsi disponibili. B3 segue integrità, salute, manutenzione, risposta della dashboard e pulizia. Gli [esperimenti precedenti](performance.md) orientano le prove. Il confronto r5 richiede build, cifrari, carichi, intervalli e backend documentati.

| ID | Percorso | Stato e prova | Prossimo riscontro |
|---|---|---|---|
| F3.1 | TCP sintetico | Riferimenti a uno e due flussi acquisiti in F1. | Riutilizzare le stesse finestre per confrontare i protocolli a pari domanda. |
| F3.2a | HTTP | [GET ARM926 da 32 MiB](eth06.md#protocolli-e-strumentazione) riuscito. Nessun listener in chiaro attestato su H3. | GET e PUT se disponibili, isolando solo dati sintetici. |
| F3.2b | HTTPS | [GET statico da p1](eth06.md#https-statico-da-usb) riuscito con TLS 1.3. [GET ARM926 da 32 MiB](eth06.md#protocolli-e-strumentazione) riuscito. Prestazioni e mTLS aperti. [Due suite TLS 1.3](eth06.md#protocolli-e-completamento-dei-download) su ARM926 e PUT statica respinta. | GET e PUT se disponibili. Registrare TLS e cifrario effettivi, incluso ChaCha20 dove supportato. |
| F3.3 | NFS | Servizio in lettura e scrittura. Mount NFSv3 TCP sotto autofs identificato. [Scrittura, sincronizzazione e lettura in ARM926](eth06.md#concorrenza-fra-servizi-nel-guest). Su H3 resta da isolare la radice esportata. [Alternanza delle porte SMB e NFS](eth06.md#servizi-su-due-interfacce-emulati-in-arm926) in QEMU. | Lettura e scrittura isolate, ritmo controllato e libero, poi concorrenza. |
| F3.4 | SMB cifrato | [GET RAM-01 escluso](eth06.md#guardiano-c-su-h3-e-finestra-sotto-carico). RAM-05 e 12 GET stock APP-v2 integri. [Stock-03](eth06.md#s1-stock-su-h3-e-confronto-del-worker) conferma Marvell senza ripiego. Direct-02 escluso prima della verifica SHA-256. Direct-03 integro con digest dopo il rientro. Sei coppie da cinque GET per sessione verificate. Beneficio locale del worker confermato. [P4 e proxy](eth06.md#consegne-smb-su-p4-e-ge0) separano il ritmo delle consegne dalla media. [Copia RAID1 su H3](eth06.md#copia-lunga-dal-raid-fisico-al-client-linux) interrotta dopo 3.520 MiB verificati in -06 e 1.048 MiB in -10. Rientro verificato. Manca il digest integrale. [Cadenza delle READ](eth06.md#la-cadenza-smb-segue-la-lettura-negoziata) isolata nel guest. | GET e PUT, firma, provider e continuità del socket. Separare diagnosi e prestazione a sonde spente. |
| F3.5 | SMB senza cifratura | [Confronto fra firma e cifratura richieste](eth06.md#firma-e-cifratura-sullo-stesso-oggetto) in guest isolato. Protezione per messaggio da attestare. | Solo dati sintetici e listener separato consentito. Conservare la protezione del servizio ordinario. |
| F3.6 | SFTP | [Sessione isolata da 64 KiB in ARM926](eth06.md#protocolli-e-strumentazione) riuscita. [Precedenti RC25](performance.md) su profili distinti. [Due sessioni da 4 MiB per verso](eth06.md#protocolli-e-completamento-dei-download) nel guest. | Servizio dati assente nel profilo fisico osservato. Qualificare separatamente il percorso LAN. |
| F3.7 | DLNA | Demone assente nel profilo fisico osservato. [MiniDLNA in ARM926](eth06.md#concorrenza-fra-servizi-nel-guest) con decodifica finale sul PC. [Decodifica durante il completamento](eth06.md#si-interrompe-il-video-mentre-continua-laudio) in ARM926 con lettore Linux. | Riprodurre sul lettore reale osservando buffer e presentazione. |
| F3.8a | rTorrent | [Precedenti di recheck e hashing](performance.md). [Due peer in loopback](eth06.md#protocolli-e-completamento-dei-download) in guest con trasferimento da 8 MiB e recheck. | Separare NIC, storage e costo per connessione su H3. |
| F3.8b | aMule | Demone assente nel profilo fisico osservato. [Completamento isolato in ARM926](eth06.md#concorrenza-fra-servizi-nel-guest) con copia o rinomina. [Due motori aMule in guest distinti](eth06.md#protocolli-e-completamento-dei-download) e 12 MiB integri. | Isolare hashing e completamento su storage fisico. |
| F3.9 | Storage | Prime misure TCP e SMB in RAM. I due file da 96 MiB sono rimasti offline. Successivamente il [caso F3.4](eth06.md#copia-lunga-dal-raid-fisico-al-client-linux) ha allocato 4 GiB + 1 MiB su RAID1 in una cartella privata. I GET lunghi -05, -06 e -10 sono esclusi. La vista isolata di D non copre NFS. | Confrontare RAM e RAID1 inattivo con settori MD e membri, distinguendo accettazione, persistenza e drenaggio. |
| F3.10 | Manutenzione | [GET più lento nel guest durante il controllo RAID1](eth06.md#quanto-incide-un-controllo-raid-durante-il-get). Nessuna manutenzione fisica avviata. | Ripetere solo i casi discriminanti durante un check sano programmato o concordato. Niente ricostruzioni forzate. |

Il [confronto dei percorsi Linux](eth06-f6.md#quali-servizi-evitano-il-passaggio-del-file-in-spazio-utente) integra F3.2a–F3.9 e F4.3 con le prove di sendfile e lettura in memoria, il replay delle coppie fra servizi e i controlli [a dose equivalente](eth06-f6.md#quali-confronti-portare-al-banco). Il lotto 88 conserva il bilancio storico e le 38 voci. Nessuna cella progettata vale come qualifica fisica.

### Decisioni separate per Samba

Il [bilancio funzionale MEM-03](mem03-close.md) attesta il lavoro evitato. La decisione sistemica richiede F0 ripetibile. La qualifica locale non dipende da ETH-T0 o GE1. A3 verifica gli esiti di B1 su SMB isolato, NFS a 8 MiB/s e NFS libero, con sei READ da 8 MiB e un residuo da 1 MiB per GET da 49 MiB.

| ID | Intervento | Verdetto attuale | Per ammetterlo |
|---|---|---|---|
| F3.11 | S1 stock | Controllo conservato. | Ripetere all'inizio e alla fine dei blocchi bilanciati. |
| F3.12 | Direct | [CPU worker −6,83%](eth06.md#sei-coppie-stock-e-direct-su-h3) su H3. Throughput +0,13%, CPU globale per MiB +0,88%. | Verificare convivenza e regressioni di servizio prima di promuovere. |
| F3.13 | Riuso socket | [MEM-02 su H3](eth06.md#costo-dei-socket-su-h3) misura 46,16 ms di CPU lorda per 832 coppie di chiamate. | Tenere il costo sintetico separato dal risparmio di Samba. |
| F3.14 | Combinazione | [Riuso sopra direct](eth06.md#riuso-dei-socket-con-direct-su-h3) verificato su 60 GET con analisi supplementare. | Verificare il servizio con la p1 sperimentale completa. |

Per ciascuna variante controllare integrità, più client, fork, annullamento, riconnessione, ripiego software, errori, rilascio delle risorse e andamento degli altri servizi.

## F4 · Seconda porta

**A domanda libera il [doppio TX](eth06.md#quanto-aggiunge-la-seconda-porta-sotto-carico) supera i singoli. Il doppio RX resta fra i due singoli.** Due socket sulla sola GE0 appartengono a F1.3. La [matrice a offerta controllata](eth06.md#in-quale-verso-compaiono-le-ritrasmissioni) verifica consegna e sovrapposizione. La connessione diretta al portatile fidato lascia aperta la separazione da client estranei. La [build diagnostica F2.5](#turno-congiunto-eth-t0-e-sata-01b) mantiene i limiti di isolamento di H3. Verificare anche la visibilità di entrambe le porte nelle sonde prima di accorpare i turni. La [riconnessione](#f1-lan-e-tcp) resta un controllo funzionale separato.

| ID | Responsabili | Stato e prova | Prossimo riscontro |
|---|---|---|---|
| F4.1 | B2, B3 | Originariamente GE1 scollegata, i3 sulla LAN e gestione su GE0. [79h](eth06.md#seconda-porta-e-isolamento-dei-servizi) accerta ora la portante di entrambe le porte. Sette listener su indirizzo generico e isolamento insufficiente su H3. [Prova VETH nel secondo guest](eth06.md#seconda-porta-e-isolamento-dei-servizi) superata con NIC assente. [Due schede PCI emulate](eth06.md#rientro-di-due-schede-pci-nel-guest) superano isolamento UDP, riavvio del guest e restituzione. Il listener aperto mantiene vivo lo spazio di rete. I [selettori del driver](eth06.md#la-sonda-riconosce-una-porta-isolata) divergono fuori da `init_net`. Resta da provare il recupero sul NAS dopo perdita della gestione. [Pilota in entrambi i versi](eth06.md#cosa-si-osserva-sulla-seconda-porta) con portatile collegato e rientro del profilo temporaneo. | Prima di estendere ad altri peer o interrompere GE0 servono isolamento e controllo indipendente. |
| F4.2 | B, B2 | [Due avvii ARM926](eth06.md#due-porte-e-confronto-delle-previsioni) con 6 casi singoli e 24 simultanei ciascuno su 8139cp. [Quattro versi su H3](eth06.md#in-quale-verso-compaiono-le-ritrasmissioni) a 2 e 4 MiB/s per porta. [TX/TX e RX/RX](eth06.md#quanto-aggiunge-la-seconda-porta-sotto-carico) anche a 8 e senza limite imposto. | Restano da isolare gli effetti dell’ordine di partenza e della saturazione. |
| F4.3 | A2, B1, B2 | Limiti di offerta provati nel guest. [Costo TCP a pari offerta su H3](eth06.md#quanto-costa-distribuire-la-stessa-offerta-su-due-porte). A domanda libera aumenta soprattutto la banda TX. [SMB GE0 e HTTPS GE1 simultanei](eth06.md#smb-e-https-procedono-insieme-sulle-due-porte-fisiche) verificati su H3 con peer fidato e file in RAM. [Inversione di SMB e NFS](eth06.md#servizi-su-due-interfacce-emulati-in-arm926) con sovrapposizione verificata nel guest a ritmo controllato. | Su hardware isolato confrontare domanda libera e traffico di servizi, con ruoli scambiati. Misurare eventuali blocchi e tempi di recupero. |

## F5 · Simulatore e previsione

**[Consolidamento dopo 84e](eth06.md#quali-previsioni-puo-verificare-eth-t0)**. Il CSV del turno 84 conserva il bilancio storico. La [composizione diagnostica](evidence/eth06/f5-84-v1/preparation.json) è verificata offline. I prerequisiti fisici di F2 restano aperti.

Per i [transitori F3](eth06.md#trasferimenti-lunghi-e-riproduzione-concorrente) allineare i dati TCP di F1 e gli intervalli ETH-T0 di F2.3 solo con incertezza nota. Conservare i casi sintetici separati dai dati per la previsione. Nessun aggiornamento dei coefficienti da queste osservazioni.

| ID | Responsabili | Stato e prova | Prossimo riscontro |
|---|---|---|---|
| F5.1 | A1, A2 | Riprodotti CPU, servizi e 41 scenari a eventi. [Due porte e geometrie](eth06.md#previsioni-congelate) simulate. [W04](eth06.md#quanto-credito-resta-dopo-due-gruppi-di-segmenti) prevede il primo taglio in quattro nuove connessioni guest. Simulati anche i costi per descrittore in NAPI. | Collegare produzione, ACK, code, memoria, TSO, DMA e NAPI dove le osservazioni sono identificabili. |
| F5.2 | A2, A3, B | [Nuove previsioni GE0](evidence/eth06/f5-84-v1/forecast.json) fissate per quattro casi T0. [Validazione 85](eth06.md#quanto-e-accurato-il-modello-congelato) consumata una volta. Calibrazione e riserva intatte. [Previsioni GE0](eth06.md#riserva-predittiva-ge0) fissate prima dei dati. [Riserva consumata](eth06.md#verifica-della-previsione), stesso avvio, nessuna taratura. | Una sola valutazione per sessione. Misurare dispersione, errore assoluto e relativo, copertura e ordine. La [riserva ETH06-F4-R](eth06.md#due-porte-marvell-attive-insieme) è consumata sullo stesso avvio del pilota. Nessuna seconda selezione. |
| F5.3 | A, A2 | Riesame storico di F1 e 84a. In RX la sola banda aggregata non distingue core condiviso e serializzazione. Nessun nuovo coefficiente adottato. | Confrontare errori e inversioni SIM-05. Portare a SIM-07 le ipotesi discriminanti con provenienza, controlli, vecchi profili e limiti. |

### Osservatori di sistema

Sottovoce di [F5](#f5-simulatore-e-previsione) e [F6](#f6-decisioni-e-consegna). Il [censimento di 15 voci](eth06.md#osservatori-e-garanzie) usa le tracce SYS-01 ed ETH-06 e i produttori effettivi della root P4 derivata. La sola duplicazione eliminabile nel testo LCD non risparmia processi. Confrontare frequenza, costo, garanzia aggiunta e riuso per rete, pannello, storage e processi. Distinguere un segnale che invalida la cache dalla prova che autorizza un’azione. La riconnessione procede indipendentemente dal censimento. Nessuna nuova campagna di riposo o apertura di SCHED-01.

La [misura della P4 derivata e la ripresa](eth06.md#p4-derivata-e-condizioni-del-confronto) chiudono il turno fisico SYS-01 previsto. Il confronto con P3 è descrittivo. Restano separati i verdetti Ethernet e la verifica dei servizi dopo un cambio di indirizzo.

## F6 · Decisioni e consegna

**Decisione congiunta dopo la relazione sui 38 obiettivi.** Prima si completa la raccolta fisica e si distingue per ogni obiettivo ciò che è provato da ciò che richiede ancora il silicio. I [due limiti Samba provati in ARM926](eth06.md#quanto-si-accorciano-le-pause-dei-get-in-arm926) restano alternative sperimentali. Il confronto include il miglior riferimento disponibile, i risultati negativi e i costi per gli altri servizi.

Dopo il riesame A+B e la definizione del perimetro con il responsabile, A consolida accuratezza, QEMU, simulatore e dataset. Gli specialisti ricevono obiettivi ed evidenze per ricercare cause e soluzioni, incluse cronologie netdev, patch ritirate, implementazioni alternative e primitive già disponibili. La selezione in simulazione precede implementazione e regressioni offline delle finaliste. B confronta sul NAS soltanto le finaliste ammesse. Integrazione in candidata, regressioni e allineamento della wiki precedono la decisione di rilascio stabile. Prima del riordino dei rami si conservano fonti, riproducibilità e limiti anche degli esperimenti scartati.


| ID | Responsabili | Stato e prova | Prossimo riscontro |
|---|---|---|---|
| F6.1 | A, A3, B | Verificata applicazione e rimozione delle patch S1 sulla candidata. [Selezione offline](eth06-f6.md) con dieci GET ARM926, S1 separato e modelli. [Lotti interni e primo CBC](eth06-f6.md#quale-lotto-interno-conviene-a-s1-direct) ordinati per la verifica, senza congelamento. Mantenere il profilo nativo. Nessuna promozione da un singolo confronto. | Scheda per modifica con beneficio, rischio, controprova, limiti e procedura inversa. Eventuali modifiche di driver richiedono riscontro fisico separato. |
| F6.2 | A, B | Integrazione subordinata al singolo verdetto. | Commit isolati, build pulita, replay, QEMU, boot, aggiornamento, rollback, manutenzioni e servizi. Per il driver includere regressioni RAID. Verificare gli artefatti finali e ottenere doppia approvazione. |
| F6.3 | A, B, B3 | Rientro dopo la controprova GE0 verificato. | A ogni blocco attestare RAID, filesystem, servizi, connettività, rimozione delle risorse temporanee e ripristino delle impostazioni. Registrare per ogni domanda fonti, revisione, dominio, verdetto e lacune. Trasferire le decisioni consolidate al registro ufficiale con l'integrazione autorizzata. |
