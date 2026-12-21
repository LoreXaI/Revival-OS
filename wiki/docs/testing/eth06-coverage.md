# ETH-06 · Registro di copertura

**38 obiettivi conservati.** La [candidata 1.91 r5](https://github.com/LoreXaI/Revival-OS/commit/e7fc907e0dbbcfcca27256e5a6f19b7016e2a3ad) include la correzione funzionale storage. H3 mantiene S1 incrementale e TSO/GSO nativi. La [serie Account](eth06.md#ripresa-dopo-la-qualifica-account) su `cf20505` e la [revisione 14](evidence/eth06/operational-v1/objectives.tsv) conservano i propri riferimenti. Restano sospese le decisioni prestazionali.

[Collaudi](index.md) · [Dossier e prove ETH-06](eth06.md) · [Decisioni MEM-03](mem03-close.md) · [Riferimento ufficiale](https://github.com/LoreXaI/Revival-OS/blob/main/wiki/docs/testing/laboratorio.md)

La [verifica dei 38 identificativi](evidence/eth06/resume-v2/coverage.json) conserva i verdetti della revisione 14. Tre obiettivi coperti, un esito negativo documentato, 17 in corso, 12 da iniziare e 5 bloccati. Le prove aggiuntive sulla preparazione di Samba riguardano il banco e lasciano sospesi i confronti prestazionali.

La [separazione fra prestazioni e convivenza](eth06.md#prestazioni-samba-e-convivenza-con-https) mantiene i 38 obiettivi. Il primo GET con dashboard del banco si è chiuso con ritrasmissioni. Rimangono sospese la convivenza e la promozione. Anche il primo GET del riferimento OFF ha registrato ritrasmissioni. All’arresto v1 il [riepilogo successivo](evidence/eth06/app-standby-v2/coverage.json) conta 3 obiettivi coperti, 1 negativo documentato, 18 in corso, 7 in attesa e 9 bloccati. Il [piano APP-v2](eth06.md#ritrasmissioni-e-qualifica-applicativa-app-v2) separa l’ammissibilità applicativa dal vincolo predittivo.

Le [sei coppie APP-v2](eth06.md#sei-coppie-app-v2-e-risoluzione-della-cpu-del-worker) sono complete. F0.2 resta bloccato per deriva della CPU globale. Il segnale del worker va esaminato separatamente. Le tre varianti restano fuori dalla qualifica fisica.

I [GET cumulativi in ARM926](eth06.md#get-cumulativi-smb-in-arm926) verificano la continuità del worker e del trasporto per stock e direct. Le otto sessioni e i 72 digest completano la prova funzionale in guest. F0.2 e il verdetto APP-v2 restano invariati.

## Domande da chiudere

| Obiettivo originale | Verdetto attuale | Per decidere |
|---|---|---|
| Variabilità di Samba | Inconclusivo. La pausa cresce anche senza ritrasmissioni. La dashboard da sola non spiega il segno della CPU. | Localizzare il lavoro fuori dal worker e misurare la ripetibilità a profilo identico. |
| Trasporto e costo sul servizio | Parziale. Ritrasmissioni osservate in entrambe le direzioni di GE0, anche a flusso singolo. Le ritrasmissioni storiche SMB e NFS riguardano anche la trasmissione. | Incrociare protocollo, direzione, numero di flussi e impatto sulle pause a pari offerta. |
| Direct, socket e combinazione | Sospesi separatamente. La riduzione delle operazioni è verificata nel rispettivo dominio. | Beneficio netto sul NAS e assenza di regressioni sotto carico concorrente. |
| Protocollo per impiego e protezione | Aperto. TCP fornisce un riferimento di trasporto. | Confrontare lettura, scrittura e concorrenza per classi di protezione e backend equivalenti. |
| Capacità aggiunta da GE1 | Aperto. Manca la prova simultanea. | Confrontare una e due porte a carico totale uguale e misurare l'effetto sul servizio GE0. |
| Previsione fuori campione | Parziale. In una sessione GE0 la previsione per raffiche ha errore inferiore in sei casi su sei. | Misurare errori e graduatorie su sessioni mai usate nella stima dei parametri. |
| Integrazione e consegna | Mantenere H3 nativa. Strumenti, diagnosi e risultati negativi sono riutilizzabili. | Scheda per intervento, regressioni, decisione congiunta e inventario dei limiti per SIM-07. |

A ogni lotto chiuso si aggiorna la riga interessata con esito, fonte e prossimo passo. Un esito chiuso vale per il perimetro indicato. Un risultato negativo o inconclusivo conserva la misura e il criterio per riaprirlo. Alla chiusura ogni domanda deve avere un verdetto motivato, anche quando una misura è indisponibile. Il registro operativo separato conserva identità del banco, ID di sessione, digest e interruzioni.

## Prossime decisioni

**F0 ha la precedenza.** La [quiete H3](eth06.md#quiete-fisica-del-solo-fix-e-costo-delle-chiamate) è descrittiva. La [custodia senza GET](eth06.md#guardiano-c-su-h3-e-finestra-sotto-carico) è riuscita. La prima finestra RAM sotto carico è interrotta. La [negoziazione senza login](eth06.md#come-verificare-il-rilascio-delle-risorse-di-samba) riproduce i due descrittori aggiuntivi. Prima del GET restano da verificare la parità del censimento C con la shell e il margine per i campioni finali. La [variante SATA-02](eth06.md#risveglio-attraverso-uno-stato-ata-incerto) resta separata dalla base fisica.

Durante [SYS-01](https://github.com/LoreXaI/Revival-OS/blob/experimental/sys-01/wiki/docs/testing/sys-01.md) restano attivi diagnosi F0, prove funzionali e di guasto, sviluppo di ETH-T0, isolamento di listener e verifica del rientro di GE1. Sono sospesi i verdetti di velocità, le prove di carico e la calibrazione Ethernet sul fondo corrente. Le previsioni, i controlli e le riserve precedenti conservano i vincoli originari.

Prima di riprendere occorrono un profilo dei servizi verificato, una misura ripetibile del fondo, guardie equivalenti con copertura e chiusura confermate e un nuovo confronto stock appaiato. La soglia di cinque punti CPU è un obiettivo esplorativo, senza credito per controlli saltati. Conservare il verdetto di ogni obiettivo F0–F6 separatamente.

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
| F0.2 | A, B | Sospeso il confronto prestazionale. [Soglie MEM-03](evidence/mem03-close/v1/protocol-v1.json) invariate. | Correggere solo effetti dimostrati del banco. Sei coppie A/A valide prima del confronto fra patch. |

## F1 · LAN e TCP

| ID | Responsabili | Stato e prova | Prossimo riscontro |
|---|---|---|---|
| F1.1 | A3, B2 | [24 finestre native](eth06.md#le-ritrasmissioni-seguono-la-fine-della-scrittura) valide e un tentativo escluso. Tre coppie di host nei due versi, 4 e 8 MiB/s e domanda libera. | Preservare i profili dei client, gli scarti e le differenze di topologia. |
| F1.2 | A2, A3, B2 | [Cadenza e taglia delle scritture](eth06.md#controprova-a-domanda-costante) verificate. [QK-TCP](eth06.md#qk-tcp-serve-il-marvell-per-produrre-la-stessa-firma) riproduce firme analoghe con cause diverse. [QK-W02](eth06.md#finestra-tcp-e-taglio-interno-alla-risposta) respinge la regola del taglio sempre uguale alla finestra. | [QK-W03](eth06.md#che-cosa-succede-appena-sotto-e-sopra-22-mss) lascia aperti lo stato della finestra al mittente e i tempi di elaborazione degli ACK. |
| F1.3 | A3, B2 | [Tre gruppi con due flussi](eth06.md#due-flussi-su-ge0) su RAM, con domanda totale di 4 MiB/s. | [Controlli singoli a 2 MiB/s](eth06.md#un-flusso-a-2-mibs) chiusi nei due versi. [32 repliche appaiate](eth06.md#quattro-blocchi-a-uno-e-due-flussi) senza aumento ripetibile con due flussi. Verificare su servizi reali. |
| F1.4 | A3, B1, B2 | Parziale. [Dati storici](eth06.md#che-cosa-spiegano-i-64-byte-di-scarto-nello-storico) disponibili. | Misurare NFS e SMB isolati e concorrenti a pari domanda. Separare costi per MiB, tempi di servizio e ritrasmissioni per segmento e per byte. |

## F2 · Driver e sonda ETH-T0

L'estensione TX appartiene a F2. L'analisi di RX, NAPI e dei due percorsi simultanei prosegue anche se una singola ipotesi TX resta irrisolta. A1 prepara e verifica la strumentazione, A2 ne riproduce le condizioni, B e B3 qualificano il banco.

| ID | Perimetro | Stato e prova | Prossimo riscontro |
|---|---|---|---|
| F2.SEG | A1, B | [Controprova TSO/GSO](eth06.md#controprova-fisica-su-ge0-verso-ryzen) chiusa. Deriva CPU 18,92% a domanda costante e arresto IRQ a domanda libera. Ripristino verificato. | Nessun nuovo tentativo a soglia modificata. Approfondire la distribuzione degli eventi in F2. |
| F2.1 | Costo della sonda | Sonda v4 applicabile e reversibile su H3. Controlli host, compilazione oggetto ARM e rifiuto NETPOLL verificati. | [Clock sintetico e collegamento](eth06.md#clock-e-collegamento-della-sonda) verificati. [zImage riprodotta](eth06.md#immagine-arm). [Contenitore e mappa RAM verificati offline](evidence/eth06/resume-v2/wrapper.json). Verificare avvio, moduli e rientro. Ripetere i controlli C e Orion sulla build finale. Confrontare H3, sonda spenta e sonda accesa. Se altera le graduatorie limitare l'interpretazione. |
| F2.2 | Produzione TX | [Geometria osservata](eth06.md#perche-possono-aumentare-gli-interrupt) a livello di porta. | Contare ingresso SKB, ramo attraversato, segmenti TSO, descrittori e trame. Distinguere lavoro a monte e nel driver. |
| F2.3 | Completamenti e IRQ | La richiesta a fine SKB interviene anche nel rilascio del buffer. Il replay host distingue le cause, incluse quelle simultanee. [54 confronti sintetici](eth06.md#quanto-cambia-se-il-lavoro-avviene-al-completamento) separano invio e recupero. Sul silicio le cause restano da attribuire. | Distinguere TX, TX_END, RX, link e combinazioni. Misurare recuperi per poll, riarmi, lock, occupazione, stop e ripresa delle code. |
| F2.4 | DMA e memoria | [Costi unitari aperti](eth06.md#dalle-operazioni-ai-costi). | Separare map e unmap per tipo, lunghezza e allineamento, copie, linearizzazioni ed errori. Verificare la pulizia dopo errori solo offline. |
| F2.5 | RX e NAPI | Ritrasmissioni con DSACK lato mittente nelle prove verso GE0. Causa aperta. | Correlare coalescenza, ingresso, ultima lettura MAIN, budget zero, refill, completamento negato, repoll, riarmo, uscita e ACK. |
| F2.6 | Concorrenza | Prova GE0 nei due versi acquisita. Interferenza fra porte da misurare. | Controllo GE0, poi F4. Separare attesa, tempo CPU e attività autonoma DMA sul core condiviso. |

## F3 · Protocolli, storage e servizio

B1 e B2 qualificano i percorsi disponibili. B3 segue integrità, salute, manutenzione, risposta della dashboard e pulizia. Gli [esperimenti precedenti](performance.md) orientano le prove. Il confronto r5 richiede build, cifrari, carichi, intervalli e backend documentati.

| ID | Percorso | Stato e prova | Prossimo riscontro |
|---|---|---|---|
| F3.1 | TCP sintetico | Riferimenti a uno e due flussi acquisiti in F1. | Riutilizzare le stesse finestre per confrontare i protocolli a pari domanda. |
| F3.2a | HTTP | [GET ARM926 da 32 MiB](eth06.md#protocolli-e-strumentazione) riuscito. Nessun listener in chiaro attestato su H3. | GET e PUT se disponibili, isolando solo dati sintetici. |
| F3.2b | HTTPS | [GET statico da p1](eth06.md#https-statico-da-usb) riuscito con TLS 1.3. [GET ARM926 da 32 MiB](eth06.md#protocolli-e-strumentazione) riuscito. Prestazioni e mTLS aperti. | GET e PUT se disponibili. Registrare TLS e cifrario effettivi, incluso ChaCha20 dove supportato. |
| F3.3 | NFS | Servizio in lettura e scrittura. Mount NFSv3 TCP sotto autofs identificato. Piano sintetico pronto offline. Prova sospesa per isolamento incompleto della radice. | Lettura e scrittura isolate, ritmo controllato e libero, poi concorrenza. |
| F3.4 | SMB cifrato | [GET RAM-01 escluso](eth06.md#guardiano-c-su-h3-e-finestra-sotto-carico). | GET e PUT, firma, provider e continuità del socket. Separare diagnosi e prestazione a sonde spente. |
| F3.5 | SMB senza cifratura | Condizionato all'isolamento. | Solo dati sintetici e listener separato consentito. Conservare la protezione del servizio ordinario. |
| F3.6 | SFTP | [Sessione isolata da 64 KiB in ARM926](eth06.md#protocolli-e-strumentazione) riuscita. [Precedenti RC25](performance.md) su profili distinti. | Servizio dati assente nel profilo fisico osservato. Qualificare separatamente il percorso LAN. |
| F3.7 | DLNA | Demone atteso assente nel profilo osservato. | Riproduzione, pause e interazione con copie verificate. |
| F3.8a | rTorrent | [Precedenti di recheck e hashing](performance.md). | Peer locali controllati, distinguere connessioni, trasferimenti, hash e recheck. |
| F3.8b | aMule | Bloccato. Demone assente nel profilo osservato. | Peer locali controllati, misurare hashing, trasferimenti e impatto sugli altri servizi. |
| F3.9 | Storage | Prime misure TCP e SMB in RAM. Due file sintetici da 96 MiB verificati offline. Dischi tornati attivi spontaneamente. Resta il problema di isolamento. Nessuna creazione su RAID1. | Confrontare RAM e RAID1 inattivo con settori MD e membri, distinguendo accettazione, persistenza e drenaggio. |
| F3.10 | Manutenzione | Aperto. | Ripetere solo i casi discriminanti durante un check sano programmato o concordato. Niente ricostruzioni forzate. |

### Decisioni separate per Samba

Il [bilancio funzionale MEM-03](mem03-close.md) attesta il lavoro evitato. Il confronto richiede F0 ripetibile, senza dipendenze da ETH-T0 o GE1. A3 verifica gli esiti di B1 su SMB isolato, NFS a 8 MiB/s e NFS libero, con sei READ da 8 MiB e un residuo da 1 MiB per GET da 49 MiB.

| ID | Intervento | Verdetto attuale | Per ammetterlo |
|---|---|---|---|
| F3.11 | S1 stock | Controllo conservato. | Ripetere all'inizio e alla fine dei blocchi bilanciati. |
| F3.12 | Direct | Sospeso. Copia evitata dimostrata. | Verificare guadagno netto, memoria trattenuta e tempi per richiesta. |
| F3.13 | Riuso socket | Sospeso. Meno aperture AF_ALG nel replay host. | Separare il costo di accept4 del backend dalla connessione TCP e misurare sul NAS. |
| F3.14 | Combinazione | Sospesa. Applicare la variante combinata sopra direct. | Confermare beneficio incrementale rispetto alla migliore modifica singola. |

Per ciascuna variante controllare integrità, più client, fork, annullamento, riconnessione, ripiego software, errori, rilascio delle risorse e andamento degli altri servizi.

## F4 · Seconda porta

| ID | Responsabili | Stato e prova | Prossimo riscontro |
|---|---|---|---|
| F4.1 | B2, B3 | GE1 scollegata, i3 sulla LAN, gestione su GE0. Sette listener su indirizzo generico e isolamento insufficiente su H3. [Prova VETH nel secondo guest](eth06.md#seconda-porta-e-isolamento-dei-servizi) superata con NIC assente. Guasti del controllo verificati sul peer virtuale. Restano aperti gestione reale e riavvio. | Verificare identità fisica, isolamento dei servizi, profilo locale temporaneo i3 e ritorno indipendente da SSH prima del cavo. A fine turno ripristinare LAN, profilo i3, GE1 e listener. |
| F4.2 | B, B2 | In attesa dell'isolamento e dell'operatore. | Quiete, entrambe le porte isolate, TX/TX, RX/RX, TX/RX, RX/TX e ordine di partenza invertito. |
| F4.3 | A2, B1, B2 | Capacità e qualità del servizio aperte. | Offerta uguale per porta, stesso totale e domanda libera. Scambiare ruoli SMB o DLNA e NFS o HTTP, misurare sovrapposizione, starvation e recupero. |

## F5 · Simulatore e previsione

| ID | Responsabili | Stato e prova | Prossimo riscontro |
|---|---|---|---|
| F5.1 | A1, A2 | [Due porte e geometrie](eth06.md#previsioni-congelate) simulate. [W04](eth06.md#quanto-credito-resta-dopo-due-gruppi-di-segmenti) prevede il primo taglio in quattro nuove connessioni guest. Simulati anche i costi per descrittore in NAPI. | Collegare produzione, ACK, code, memoria, TSO, DMA e NAPI dove le osservazioni sono identificabili. |
| F5.2 | A2, A3, B | Calibrazione aperta. [Previsioni GE0](eth06.md#riserva-predittiva-ge0) fissate prima dei dati. [Riserva consumata](eth06.md#verifica-della-previsione), stesso avvio, nessuna taratura. | Una sola valutazione per sessione. Misurare dispersione, errore assoluto e relativo, copertura e ordine. Riserva separata ETH06-F4-R fra porte. Dichiarare la dipendenza se si condivide l'avvio. |
| F5.3 | A, A2 | Nessun nuovo coefficiente adottato. | Confrontare errori e inversioni SIM-05. Portare a SIM-07 le ipotesi discriminanti con provenienza, controlli, vecchi profili e limiti. |

## F6 · Decisioni e consegna

| ID | Responsabili | Stato e prova | Prossimo riscontro |
|---|---|---|---|
| F6.1 | A, A3, B | Verificata applicazione e rimozione delle patch S1 sulla candidata. Mantenere il profilo nativo. Nessuna promozione da un singolo confronto. | Scheda per modifica con beneficio, rischio, controprova, limiti e procedura inversa. Eventuali modifiche di driver richiedono riscontro fisico separato. |
| F6.2 | A, B | Integrazione subordinata al singolo verdetto. | Commit isolati, build pulita, replay, QEMU, boot, aggiornamento, rollback, manutenzioni e servizi. Per il driver includere regressioni RAID. Verificare gli artefatti finali e ottenere doppia approvazione. |
| F6.3 | A, B, B3 | Rientro dopo la controprova GE0 verificato. | A ogni blocco attestare RAID, filesystem, servizi, connettività, rimozione delle risorse temporanee e ripristino delle impostazioni. Registrare per ogni domanda fonti, revisione, dominio, verdetto e lacune. Trasferire le decisioni consolidate al registro ufficiale con l'integrazione autorizzata. |
