# SIM-07C · Dove si interrompe la consegna TCP?

Il [confronto PHY-01 sulla 96](phy01.md#quali-componenti-del-simulatore-vanno-rivisti) verifica entrambi i versi e misura gli accumuli sul ricevitore.

**In TX abbiamo riprodotto sia la perdita in una coda condivisa sia una ritrasmissione con l'originale ancora in viaggio. Il primo riempimento del buco distingue le due emissioni solo quando possiamo seguirle dal mittente.** Sul NAS la READ 47 favorisce l'ipotesi di una nuova emissione. Rimane aperto dove sia finito l'originale. Le 526 repliche di B2 appartengono a un altro GET. In RX la coda da 376 B compare anche sul cavo diretto e senza Marvell.

Ricerca del 28 dicembre 2026 su `experimental/kirkwood-sim`, Metodo 1.1 di main 6e61704. Prosegue [l'indagine c18f8df](ritrasmissioni.md), [ETH-06](eth06.md), [F6](eth06-f6.md) e [SIM-07B](sim07.md). C coordina il laboratorio virtuale con verifiche indipendenti di TCP, Samba e contesa. B conserva l'esclusiva sul banco. Nessun accesso al NAS o al router, nessuna modifica alla candidata 96, nessuna nuova qualificazione sul silicio. Le direzioni RX e TX sono viste dal NAS. Nei guest si scambiano i ruoli delle due estremità identiche.

**Risultati decisivi.** Il [confronto dei timer, delle raffiche e dei riscontri](sim07c-meccanismi.md) verifica un meccanismo TLP comune per 376 e 1.448 B, produce i conteggi principali di B2 con due geometrie di perdita e distingue il raggruppamento all'ingresso del Ryzen dalla compressione degli ACK lungo il ritorno. Il primo punto di perdita fisico resta ignoto.

## Come distinguere perdita, ritardo e riordino?

Due ARM926 QEMU VersatilePB, Linux 6.12.119, 256 MiB ciascuno, 8139cp su socketpair isolato. Si riusa QK-TCP. Il ponte registra l'intervallo in byte alla prima emissione e a ogni copia, l'uscita verso il peer e i riscontri di ritorno. Il contenuto si verifica al lettore. TCP in RAM esclude Samba. I 12 blocchi da 64 KiB a 4 MiB/s hanno una pausa aggiuntiva di 100 ms dopo il quarto. MSS 1.448 B. Una connessione per verso e condizione nella [serie G](evidence/sim07c/v1/bridge.json).

| Intervento sul quarto blocco | Primo riempimento al ponte | Repliche nei due versi | Cosa discrimina |
|---|---|---:|---|
| Riferimenti iniziale e finale | Nessun buco | 0 / 0 | Nessuna ripetizione spontanea in questi quattro controlli |
| Scarto interno esplicito | Copia, originale scartato | 1 / 1 | Un MSS, nessun DSACK |
| Sorpasso di una trama | Originale | 0 / 0 | Fuori ordine senza recupero |
| Originale trattenuto per 30 ms | Copia, poi originale | 1 / 1 | Un MSS, DSACK in entrambi |
| ACK cumulativo trattenuto 60 ms | Nessun buco dati | 1 / 1 | 376 B, DSACK e Loss Probe, ACK già entrato nel ponte |
| Due ingressi sulla stessa uscita | Copie dopo nove scarti | 9 / 9 | Niente scarto imposto su singola sequenza |
| Stesso concorrente sfalsato o altra uscita | Nessun buco | 0 / 0 | Separare sovrapposizione e volume |

In G il primo vuoto interno si apre a [202.400, 203.848) per i tre interventi su un MSS. Nell'uscita comune è [212.536, 225.568). Le due aperture sono relative all'inizio dei dati TCP. Nella serie G3 con **otto sorpassi**, in entrambi i versi l'originale chiude il buco, il ponte vede poi la copia prima dell'ACK cumulativo e arriva DSACK. Con due sorpassi nessuna replica. La sequenza conta anche quando i contatori finali sono uguali.

**TSval.** Rispetto al primo segmento che espone il buco, le sei copie di G hanno incremento positivo e i due originali parità. Con la regola strettamente positiva si contano zero falsi positivi e zero omissioni su otto primi riempimenti, tutti leggibili. Se la parità è indeterminata rimangono sei decisioni positive e nessun negativo deciso. Rispetto al massimo già arrivato prima del riempimento due copie vanno in parità. In G3 i quattro originali sono pari. Profondità e durata del sorpasso variano insieme. Il confronto non è un predittore indipendente, né il [test Eifel](https://www.rfc-editor.org/rfc/rfc3522.html) che usa l'eco del timestamp lato mittente. La [specifica RACK-TLP](https://www.rfc-editor.org/rfc/rfc8985.html) spiega perché un'indicazione di perdita o una sonda possano precedere la certezza sul destino dell'originale.

### Quanto dipende dal modello il numero nove?

Il ponte serializza i dati a 100 Mbit/s all'ingresso e all'uscita. Il contendente occupa solo servizio, con 16 trame da 1.538 B sul filo. La capacità in lavoro residuo comprende la trama in servizio. A parità di data virtuale il contendente entra per primo. La CPU del guest non elabora il suo payload. Il ritardo massimo di rilascio del processo host in G è circa 1,08 ms. Un invio al socket non data la presa in carico nel TCP remoto.

In G3 abbiamo previsto correttamente il totale degli scarti, **sbagliando il flusso colpito in 6 delle 16 esposizioni**. A −1 ns il concorrente trova ancora un nanosecondo di servizio arretrato sulla trama precedente. Quando resta spazio per una trama meno un nanosecondo, il modello la rifiuta. A +1 ns lo precede il flusso di prova. Nei due casi perde il concorrente. A zero prevale la priorità al concorrente. Il replay indipendente integra il lavoro residuo fra arrivi, con gli stessi risultati.

| Capacità in trame massime | Scarti totali per esposizione a ±1 ns | Scarti TCP a −1 / 0 / +1 ns, replay a ingressi fissi |
|---:|---:|---:|
| 4 | 13 | 0 / 13 / 0 |
| 8 | 9 | 0 / 9 / 0 |
| 16 | 1 | 0 / 1 / 0 |
| 24 | 0 | 0 / 0 / 0 |

Il punto zero è misurato nel guest solo a capacità 8. Gli altri zeri di fase nella tabella sono controfattuali di coda senza ricalcolo delle decisioni TCP. La precisione al nanosecondo appartiene all'aritmetica simulata. L'uguaglianza con uno dei buchi fisici da nove MSS perde valore identificativo.

### Quanto arriva al lettore?

La [serie G2](evidence/sim07c/v1/delivery.json) aggiunge istanti locali del primo ritorno positivo di recv e della consegna di ciascun blocco. 216 blocchi integri, 18 connessioni, nessun RTO o errore RX rilevato. In G e G3 si conosce la durata RTO finale, manca il conteggio degli scatti. Non sottrarre orologi host e guest.

| Intervallo fra fine 3 e fine 4, ms | Mittente 0 | Mittente 1 |
|---|---:|---:|
| Riferimenti prima / dopo | 19,340 / 19,750 | 10,607 / 20,226 |
| Scarto di un MSS | 11,503 | 21,573 |
| Ritardo lungo | 21,445 | 20,706 |
| Stesso carico su altra uscita | 20,241 | 19,883 |
| Coda comune | 22,388 | 22,444 |

La coda comune supera entrambi i riferimenti in ciascun verso. Lo scarto singolo fallisce il criterio in un verso. Anche l'uscita separata può superare i riferimenti. Il tempo interno al quarto blocco nella coda comune è 7,257 / 7,359 ms. Fra terzo e quinto il vantaggio dei riferimenti non è sistematico. Il massimo, incluso l'avvio, cade sempre fra quarto e quinto per la pausa imposta, 107,540–119,371 ms. Nessuna pausa ≥500 ms. Le esposizioni singole e il tempo del primo ritorno variabile impediscono una stima marginale in ms per replica.

## Quali episodi fisici restano aperti?

- **Turno 85.** Nelle sei finestre TX le compensazioni fra byte driver, intestazioni dopo segmentazione e FCS lasciano 36, 18, 0, 18, 18, 18 B. Le 271 repliche convivono con un bilancio aggregato stretto. Sugli 80 flussi RAM restano invariati i contatori selezionati di errore ai due estremi. Tenere distinto il delta di 12 rx_discard NAS nella seconda finestra. Il conteggio TCP precede la consegna alle code inferiori. Il bilancio riduce la plausibilità di una perdita interna massiva solo per queste finestre.
- **READ 47, turno 94.** Nella [cattura Ryzen prima di GRO](evidence/eth06/physical-94-v1/igb.json) il primo vuoto inizia a 784.816 B del frame SMB, poi a 839.840 e 970.160 B. Sono 9, 9 e 12 MSS. Arrivano 153 segmenti successivi prima del primo riempimento. I 30 segmenti hanno TSval a +3 unità rispetto ai salti, almeno +1, +1, +2 sui massimi precedenti. La sequenza favorisce nuove emissioni. Un originale arrivato solo dopo la cattura o perso prima del punto osservato rimane possibile. Nessuna prova del punto di scarto. Nei 79,239 ms fra consegne, 67,099 precedono il primo dato dopo submit. L'episodio dura 2,681479 ms. Il segmento terminale da 360 B arriva 810 ns prima del primo riempimento. Restano 387,464 µs vincolati dai buchi, 0,49% del tempo fra consegne. Le durate si sovrappongono. La pausa massima è sulla READ 30, 113,429 ms senza SACK.
- **B2, turno 92.** 36.071 − 35.545 = 526, 761.648 B = 526 MSS, 35 fuori ordine. 49 risposte da 1.048.712 B e 20 frame brevi, di cui 17 da 129 B e tre da 208, 248 e 180 B. In B1-r3 10 da 129 più gli stessi tre, 35.538 segmenti. La READ 42 al proxy passa da 9,623 a 237,460 ms. Il frame da 129 fra 41 e 42 è presente soltanto in B1-r3. I due campioni TCP a distanza di 6,922 s comprendono uno scatto RTO. Non collocano il recupero sulla 42. Nessuna misura di R per B2.
- **Ambiguità di B2.** Nel [report](evidence/sim07c/v1/report.json) quattro costruzioni ripartiscono gli stessi 526 MSS e i 35 successivi su 1, 2, 7 o 35 intervalli, escludendo controlli e code corte. L'indice 42 è scelto per l'esempio. Anche una permutazione delle READ conserva i totali. Sono identità contabili, senza dimostrazione di compatibilità con cwnd, SACK, temporizzatori o spazio in volo reale. Il primo originale assente resta ignoto.

## Il residuo sul Ryzen precede le perdite?

R è il minimo incremento rx_packets PC nel gruppo meno i segs_in dei socket di prova, con i riscontri inversi nel bidirezionale. S è la differenza fra segmenti dati ai due TCP. Nei [72 gruppi storici](evidence/ritrasmissioni/v1/report.json) S coincide con le repliche. R non ha timestamp interno. La soglia retrospettiva di 500 separa 19–431 da 858–5.332.

| Serie | Finestre | R alto | Con repliche | Repliche |
|---|---:|---:|---:|---:|
| Native | 4 | 0 | 0 | 0 |
| Single | 1 | 1 | 1 | 6 |
| Multi | 2 | 2 | 2 | 139 |
| Repeat | 16 | 3 | 2 | 30 |
| 83 | 5 | 0 | 0 | 0 |
| 84 | 4 | 0 | 0 | 0 |
| 85 | 6 | 6 | 5 | 271 |
| 94 | 34 | 0 | 0 | 0 |
| Totale | 72 | 12 | 10 | 446 |

Solo Repeat ha entrambi i livelli. Nel primo blocco R vale 883, 858, 2.024 e 431 con 0, 7, 23 e 0 repliche. Nei tre blocchi successivi mancano esposizioni alte. A 32 MiB e 4 MiB/s restano 8/9 contro 0/9, un socket 3/4 contro 0/6 e due socket 5/5 contro 0/3. Epoca, fase, configurazione, sonde e traffico di fondo restano confusi.

**Controlli di sensibilità.** Se ogni segmento mancante fosse entrato nella NIC prima dello scarto, sottrarre S da R lascia almeno 851 nel gruppo alto. S da solo non spiega il segnale. Usando il massimo anziché il minimo degli incrementi disponibili nel gruppo, nessun basso supera 431. La differenza fra bordi osservati raggiunge 51 pacchetti. Rimane il disallineamento rispetto ai socket. Il residuo in byte corretto per la differenza delle intestazioni da 66 B arriva a 506.016 B fra i bassi e parte da 1.031.122 B fra gli alti. Il minimo negativo di −21.103 B segnala i limiti di questa compensazione. TSO e GRO rendono rischioso equiparare SKB, pacchetti di interfaccia e segmenti. [Linux](https://docs.kernel.org/networking/statistics.html#struct-rtnl-link-stats64) consente conteggi RX che precedono lo scarto locale.

## Un segmento pieno indica sempre una perdita?

**No. Nel guest abbiamo spostato la fine delle copie cambiando il buffer del lettore, a scrittura invariata.** È una firma diversa dalla coda di una write. La posizione segue il limite di credito osservato dall'esterno, pari all'ACK cumulativo più la finestra annunciata, espansa con la scala negoziata. Non conosciamo l'istante esatto in cui il TCP mittente applica l'aggiornamento.

In [G4](evidence/sim07c/v1/credit.json) si toglie la pausa del produttore. Si incrociano lettore pronto o fermo per 150 ms dopo il terzo blocco e due buffer impostati prima di listen. Due versi e due passate speculari sullo stesso avvio. Il valore ampio richiesto di 1 MiB è limitato a 360.448 B. Quello da 16 KiB restituisce 32.768 B. Nessuno scarto al ponte, errore RX segnalato o RTO. Con lettore pronto zero repliche. Con lettore fermo si osserva quanto segue.

- Buffer ampio, pausa 3→4 di 153,659–155,692 ms senza repliche né chiusura della finestra. Tre Loss Probe globali per prova. Il contatore di host da solo non identifica una copia.
- Buffer ridotto, pausa di 157,819–159,253 ms. Sei copie a MSS pieno, sei DSACK e zero fuori ordine. Tutte le copie precedono il primo ACK a finestra zero. Il bordo osservato vale 218.328, 219.776 o 221.224 B. La finestra si chiude a 221.224 B in quattro casi su quattro. Sottratto il sonno effettivo, restano 5,506–6,378 ms contro 1,397–1,791 ms col buffer ampio. Cambiano anche la disponibilità dei dati e i riscontri, quindi la differenza non misura il prezzo della sola ritrasmissione.

In [G5](evidence/sim07c/v1/credit5.json) abbiamo fissato prima del riscontro la previsione sul bordo, senza prevedere la frequenza. Stesso lettore fermo, due passate per verso in una nuova coppia di guest. Il quarto blocco inizia a 196.608 B e termina a 262.144 B.

| SO_RCVBUF richiesto | Effettivo | Fine della prima copia | Primo ACK a finestra zero | Copie totali |
|---|---:|---:|---:|---:|
| 12 KiB | 24 KiB | +11 MSS | +13 MSS | 7 |
| 16 KiB | 32 KiB | +16 MSS | +17 MSS | 4 |
| 24 KiB | 48 KiB | +25 MSS | +25 MSS | 4 |

In tutti e quattro i confronti a tre livelli la prima copia si sposta con il buffer. **15/15 copie terminano sul bordo dell'ultimo ACK uscito dal ponte prima della riemissione, 0/15 sul confine della scrittura.** Tutte da 1.448 B, prima della chiusura e seguite da DSACK. I casi della stessa coppia di avvii sono dipendenti. La scala di ricezione resta zero nei 12 casi G5. In G4 passa da zero a due fra buffer ridotto e ampio. Nei due lotti il bordo è già visibile prima dell'originale in 21/21 casi, controllo retrospettivo. Per predire la *posizione condizionata* serve già il credito osservato. Rimane da prevedere *se* partirà la replica.

### La firma del credito spiega la READ 47?

Ho riaperto la [cattura fisica del 94](evidence/sim07c/v1/windows.json) sul Ryzen. Le opzioni di handshake danno scala 10 sul PC e 6 sull'altro estremo. Per ogni risposta si prende l'ultimo ACK in uscita prima del primo dato e ogni ACK fino all'ultimo arrivo del frame. Si esprime il bordo destro rispetto all'inizio di quella risposta. In **48 READ su 49** il minimo copre già l'intero frame da 1.048.712 B. Fa eccezione la prima.

Nella 47 i 50 campioni, di cui 13 con SACK, danno bordo minimo 2.649.088 B. Il minimo viene dal PSH+ACK con 113 B di dati a −67,027 ms. Limitandosi ai 49 ACK puri si sale a 2.670.808 B. Rimane un margine minimo di **1.600.376 B oltre la fine della risposta**. Nessuno dei tre buchi coincide con il limite osservato. Cade la spiegazione semplice del credito esaurito sul PC per questi intervalli. Restano ignoti il credito applicato sul NAS, il suo cwnd e la sorte dei singoli ACK.

Nel **B2** gli estremi di snd_wnd sono 64.512 e 1.828.864 B, cwnd 10 e 266 segmenti. In **B1-r3** rispettivamente 64.512 e 1.765.376 B, 10 e 659. I tempi cumulativi rwnd_limited e sndbuf_limited rimangono a zero in entrambi i GET. In B2 zero DSACK e reord_seen, un RTO e 35 fuori ordine. Mancano i campioni interni e il tratto di credito osservabile in G5. L'assenza di deficit aritmetico da sola non distingue i meccanismi.

## Che cosa può fare l'R8000?

Il proprietario indica Netgear Nighthawk X6 R8000 AC3200 con Tomato. Il [Device Tree Linux v6.12](https://github.com/torvalds/linux/blob/v6.12/arch/arm/boot/dts/broadcom/bcm4709-netgear-r8000.dts#L197-L225) identifica BCM4709 e le porte dello switch tramite SRAB. [SmallNetBuilder](https://www.smallnetbuilder.com/wireless/wireless-reviews/netgear-r8000-nighthawk-x6-first-look/) colloca lo switch nel BCM4709A e [DeviWiki](https://deviwiki.com/wiki/Netgear_R8000) riporta BCM4709A0. Preferiamo questa topologia alla proposta BCM53125. Restano da verificare la revisione dell'esemplare, la build Tomato e la continuità del percorso nelle campagne storiche. Nessuna dimensione di buffer, politica di scarto o implementazione PAUSE viene assegnata al Netgear.

- Su porte cablate della stessa VLAN è possibile lo switching hardware. L'appartenenza a un bridge Linux non dimostra che la CPU elabori ogni trama. Un bridge software può unire dispositivi separati, comprese interfacce wireless. Verificare porte fisiche, PVID, tag, bridge e radio effettivi. La [documentazione VLAN FreshTomato](https://wiki.freshtomato.org/doku.php/advanced-vlan) descrive opzioni di un firmware della famiglia.
- Il routing fra reti, l'eventuale NAT verso la WAN, l'accelerazione CTF e la classificazione QoS sono passaggi distinti. Le [interazioni documentate per CTF](https://wiki.freshtomato.org/doku.php/advanced-misc) non provano il passaggio nella CPU del traffico LAN–LAN con CTF disattivato. Un flusso WAN o Wi-Fi verso il Ryzen può condividere l'ultima uscita. Serve evidenza della sua presenza contemporanea. Samba sul router controlla solo i propri socket.

### Quali condizioni producono una coda?

Il [modello a trame](evidence/sim07c/v1/report.json) usa slot da 12.304 ns a 1 Gbit/s, coda di uscita separata dal ring e dal servizio del ricevitore. Sedici raffiche di 46 slot a distanza di 160. L'ultima trama occupa per ipotesi uno slot intero. I risultati si riferiscono agli originali. Una riparazione ideale dopo il drenaggio serve solo a chiudere il bilancio. Nessuna stima dei tempi Linux da questa regola.

| Condizione simulata | R sintetico | Scarti dati sulla porta / al ricevitore |
|---|---:|---:|
| Diretto oppure switch isolato | 0 | 0 / 0 |
| Convergenza, concorrente prioritario | 640 | 512 / 0 |
| Stessa dose, fase +60 slot | 640 | 0 / 0 |
| Altra uscita | 0 | 0 / 0 |
| Secondo ingresso indipendente nel servizio RX comune | 480 | 0 / 480 |
| Uscita a servizio dimezzato, nessun altro ingresso | 0 | 240 / 0 |
| Scarto dopo NIC imposto una volta per raffica | 16 | 0 / 16 |

Nel modello R conta le trame estranee del collegamento osservato più le trame contate dalla NIC e assenti dal TCP di prova. Il secondo ingresso salta la porta e condivide il servizio e la memoria RX, senza entrare nel contatore della prima NIC. Con la stessa dose, la fase può eliminare ogni scarto. Nel caso convergente il primo estraneo raggiunge la NIC allo slot 2, lo scarto sulla porta avviene a 8 e il TCP vede il salto a 50. Nel caso locale il residuo nasce dallo scarto. La griglia capacità × durata × fase produce scarti dati in 16/60 condizioni. L'esempio WAN è solo un ingresso più rado. **R può essere un indizio di traffico comune, una conseguenza o un falso allarme.** La causa che agisce sulla coda è l'eccesso temporaneo di arrivi rispetto al servizio disponibile. Il residuo aggregato non ne misura la fase.

### Dove agisce PAUSE?

Su ogni link full duplex distinguere capacità PHY, annunci locali e remoti, risoluzione e abilitazione del MAC, frame emessi, ricevuti e rispettati. Nella [risoluzione Linux](https://github.com/torvalds/linux/blob/v6.12/include/linux/mii.h) Pause comune abilita entrambe le direzioni. Altrimenti, con Asym_Pause comune, chi annuncia anche Pause può ricevere la sospensione e il partner può richiederla. Invertire i due annunci inverte il verso. Il [controllo 802.3x](https://www.juniper.net/documentation/en_US/day-one-books/HDN.pdf#page=191) riguarda il vicino. La pressione può risalire al link successivo soltanto tramite una nuova decisione.

Il modello sospende le nuove partenze alla soglia di due posti liberi. Dopo l'arrivo nello slot la reazione è immediata. 192 quanti da 512 bit valgono 98,304 µs, ripresa alla prima opportunità dopo otto slot, con eventuale rinnovo. Nessuna trama PAUSE generata nel guest, propagazione, tempo di reazione MAC o ripresa anticipata con parametro zero modellati. La porta sospesa ritarda anche altri dati che devono attraversarla.

- Con servizio RX dimezzato e due code da otto, senza PAUSE si scartano 240 trame al ring. Solo il link verso il PC protetto sposta 176 scarti sulla porta a monte e azzera quelli al ring. Con entrambe le protezioni efficaci gli scarti spariscono. Su 496 originali comuni, 240 arrivano più tardi, fino a 30 slot in più, 369,120 µs. A monte e a valle si contano 64 e 80 comandi sintetici. Il verso asimmetrico corretto dà lo stesso esito. Verso opposto o MAC che ignora i comandi lasciano 240 scarti.
- Con porta da 64 basta la protezione a valle. Con servizio dimezzato della sola uscita basta la protezione a monte. Nel caso di contesa con coda da 96 il massimo ritardo dei dati estranei serviti sale da 23 a 201 slot. Cambia anche il numero di trame ammesse. Non è un confronto a popolazione identica.
- **Verifica storica.** Nei [28 bordi originari di 14 finestre complete](evidence/sim07c/v1/mac.json) del turno 85 fc_sent, good_fc_received e bad_fc_received del NAS valgono sempre zero. Il [driver Marvell](https://github.com/gregkh/linux/blob/v6.12.119/drivers/net/ethernet/marvell/mv643xx_eth.c#L1293-L1320) legge i registri MIB 0x54, 0x58, 0x5c. Nessun supporto positivo all'ipotesi PAUSE sul link NAS in queste finestre. Restano fuori l'altro collegamento, la risoluzione effettiva, la sensibilità dei contatori e gli altri turni.

## Cosa spiega la continuità con READ da 1 MiB?

**1 MiB resta la finalista applicativa.** Su 26 GET da 49 MiB si possono fare 16 confronti con riuso dei controlli, separando supporto, attività MD, scheda e profondità. In tutti e 16 la prima consegna al client arriva prima e cala il massimo intervallo, includendo o escludendo l'avvio. In 13 il GET termina più tardi. B1-r3 senza repliche e B2 con 526 anticipano entrambi A8 in 39 traguardi su 49 e A2 in 49 su 49. Ai sei multipli comuni di 8 MiB ne anticipano rispettivamente zero e sei. Il cambio riguarda anche il buffer del client. Consegne più piccole possono migliorare l'attesa percepita senza prevenire un solo recupero TCP.

Sul P4 il primo header al proxy arriva a 527,091 ms per A8 e 68,316 ms per B2. Le prime consegne al sink avvengono a 624,053 e 83,269 ms. Sul 94 ON il primo dato della risposta raggiunge la sonda pre-GRO a 67,805 ms e il proxy ne vede la testata a 67,853 ms. Mancano i bordi per separare con precisione lettura, cifratura e produzione della risposta. In B04 sotto check il primo MiB arriva a 199,2 contro 1.012,6 ms. Ai multipli di 8 MiB il profilo da 1 MiB è sempre indietro. Le pause di almeno mezzo secondo passano da 6/7 a 0/49. Il [report, sezione progress](evidence/sim07c/v1/report.json) conserva i 49 traguardi e il riscontro separato di osservabilità.

## Quando il costo di recupero si amplifica?

Nelle 72 simulazioni di feedback, perturbazione iniziale a parità di domanda, le code ordinate possono rallentare la consegna senza generare recuperi. Il sorpasso è un'ipotesi del modello. Al 99% di domanda CPU, con costo del recupero nullo, base o quadruplo gli episodi sono 28, 29 e 37. Al 99,9% sono sempre 247. La deriva finale della coda CPU passa però da −15,625 a −5,415 e +25,215 µs per passo. Solo nell'ultimo caso cresce ancora. Se l'impulso e il sorpasso sono esterni, gli episodi rimangono dieci ai tre costi. Una coda intermedia e una ricevente possono generare lo stesso progresso osservabile.

Nel caso CPU al 99,9% con costo quadruplo, smorzare l'offerta riduce le ripetizioni da 247 a 61. A 4 s le due sessioni hanno consegnato 15 MiB di risposte intere in entrambi i casi. Il fondo ottiene circa 9,49 ms CPU in più. Il drenaggio sale da uno a dieci passi e la banda utile complessiva a dose uguale scende da 7,969 a 7,699 MiB/s. Restano validi i [448 confronti precedenti senza guadagno aggregato](evidence/sim07/v2/tcp.json). La [stima del costo RAID B05](sim07.md) con errore medio assoluto di 1,56 punti riguarda il guest e quel profilo di check.

**Per SCHED-01** conservare separati domanda utile, ammissioni, byte preparati e consegnati, lavoro in attesa, tempo di core disponibile, recuperi e avanzamento del fondo. Una replica può essere conseguenza del ritardo, causa di lavoro successivo o entrambe. Il rallentamento del blocco precedente intercettava 16 inizi su 30 con 79 falsi allarmi e 14 omissioni. Per R, picco pre-GRO e periodicità mancano anticipo utile verificato, costo di misura e validazione su una serie indipendente. Nessuna soglia proposta. Candidati da qualificare solo dopo localizzazione sono servizio tempestivo del lettore per RX, distribuzione temporale delle emissioni quando il mittente le concentra, moderazione RX se il ritardo segue la NIC e separazione della contesa se segue l'uscita comune. Valutare sempre IRQ, core, altre applicazioni, pause e banda a dose integrale. Nessuna modifica adottata.

## Qual è il minimo confronto futuro per B?

Piano fermo, da autorizzare separatamente. B, sessione «Aggiorna il NAS», mantiene l'esclusiva. Prevedere un rientro documentato alla topologia e ai servizi iniziali. Mantenere i veti di ETH-06, compreso lo stop per deriva CPU o IRQ, e interrompere in caso di link o profilo inatteso, traffico non controllato, perdita di sonde o integrità incongruente.

1. **Percorso a estremi costanti.** Stessa GE0 e stesso Ryzen, stessa NIC, build, driver, MTU 1500, 1000 full duplex e profilo nativo. A/B/A via R8000, diretto, via R8000. Iniziare TX RAM singolo da 32 MiB a 4 MiB/s con identica fase e senza altro ingresso intenzionale. Separare riferimenti a sonde spente e prove con sonde, annotare cavi e negoziazione a ogni cambio. Zero eventi su tutti i percorsi lascia il confronto inconcludente. Se ricompaiono sul diretto il router non è necessario per quella firma. Solo su A ripetuto restringe il campo al percorso, compresi i cambi di negoziazione.
2. **Riscontro temporale.** Congelare prima la previsione su passo dei gruppi e rilascio degli ACK. Acquisire se accessibili modello PCI, vettori, modalità di moderazione, ring, IRQ e poll del Ryzen. Tracciare a entrambi gli estremi i byte TCP relativi originali e ripetuti, TSval, tempi ACK/SACK/DSACK, timer, dati in volo, cwnd, snd_wnd, ssthresh, notsent, delivery e pacing rate. Distinguere emissione TCP, completamento DMA, MIB MAC, arrivo hardware, pre-GRO, ingresso TCP, lettore. Confrontare intervalli omologhi su ciascun clock e attestare precisione e perdite. Per attribuire un'assenza al transito occorre anche evidenza indipendente di uscita e mancato arrivo sul mezzo. Verificare su ciascun link capacità, annunci, risoluzione PAUSE RX/TX, contatori di frame di controllo, scarti di porta, CRC, ring, backlog e code. Se un contatore manca, resta ignoto.
3. **Solo per sciogliere l'ambiguità residua.** A traffico aggiuntivo noto e dose identica confrontare convergenza simultanea, sfalsata e altra uscita. Separare ulteriormente carico del PC su ingresso indipendente. Un effetto esclusivo della convergenza supporta la coda comune. Se segue il ricevitore anche sul diretto, incrociare i3 su entrambi i percorsi mantenendo GE0. Se segue la commutazione, provare switch indipendente. Per confrontare B2 servirebbe poi lo stesso GET cifrato da 49 MiB con READ da 1 MiB e proxy. Nessuna ripetizione delle validazioni consumate.

## Come riprodurre il risultato?

Codice de814002950d6fb2d95df5756d2e1e12728085b7, directory tools/kirkwood-sim/sim07c. Il [manifesto](evidence/sim07c/v1/manifest.json) identifica moduli, ingressi storici e condizioni. Le [impronte](evidence/sim07c/v1/SHA256SUMS.txt) coprono anche il manifesto. Il replay pubblico è offline. Per il confronto con registri e catture chiuse serve il deposito privato. I PCAP temporanei G11 sono sostituiti dalle proiezioni attestate. Nessuna ripetizione del banco durante la verifica. Per tornare alle simulazioni precedenti usare i rispettivi comandi invariati.

```sh
cd tools/kirkwood-sim
python3 -B -m sim07c --verify
python3 -B -m unittest discover -s sim07c -t .
python3 -B -m sim07 --verify --jobs 4
python3 -B -m sim07b --verify
```

- **Serie funzionali.** [Ponte G e G3](evidence/sim07c/v1/bridge.json), [lettore G2](evidence/sim07c/v1/delivery.json), [credito G4](evidence/sim07c/v1/credit.json) e [G5](evidence/sim07c/v1/credit5.json), [MSS G6](evidence/sim07c/v1/mss.json), [timer G7](evidence/sim07c/v1/timers.json), [pressione G8](evidence/sim07c/v1/pressure.json), [mappe G9](evidence/sim07c/v1/joint.json), [transizione G10](evidence/sim07c/v1/transition.json), [mezza finestra G11](evidence/sim07c/v1/half.json).
- **Archivi.** [Contatori MAC](evidence/sim07c/v1/mac.json), [finestre e ACK](evidence/sim07c/v1/windows.json), [fotografie TCP](evidence/sim07c/v1/census.json), [TSO e descrittori](evidence/sim07c/v1/tso.json), [tempi pre-GRO G12](evidence/sim07c/v1/gro.json).
- **Derivati.** [Rapporto completo incluso G13](evidence/sim07c/v1/report.json) e [criteri per distinguere i meccanismi](sim07c-meccanismi.md).
