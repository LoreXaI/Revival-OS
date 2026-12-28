# PHY-01 · Quali previsioni reggono sul Kirkwood?

**28 dicembre 2026 · 1.91 sperimentale, kernel 96 · Turno RAM chiuso.** La cadenza prevista degli ACK ricompare sul Ryzen in un GET cifrato. A pari flusso TX da RAM, l'i3 restituisce meno segmenti TCP del Ryzen e sul NAS si osservano meno interrupt. Cambiando ordine, il segno della differenza di CPU globale si inverte. Nella prima coppia SMB la READ da 1 MiB riduce la pausa massima dell'83% e la banda del 5,09%. Il confronto inverso è incompleto. Nessuna decisione sul driver o sul limite ordinario di Samba. Per le misure interne vedere il [gruppo diagnostico differito](phy01-sonde.md).

## Che cosa è stato recuperato?

L'[inventario condiviso](evidence/phy01/v1/inventory.json) contiene 60 domande, con origine, stato iniziale, prova discriminante, prerequisiti, priorità e destinazione. Integra i [38 obiettivi ETH-06](evidence/eth06/close-95-v1/obiettivi.csv). Le voci provenienti da campagne diverse possono riferirsi alla stessa misura. P0 identifica i confronti prioritari e le precondizioni, P1 gli approfondimenti condizionati all'esito, P2 i vincoli storici e le estensioni differibili.

Il [registro di fine turno](evidence/phy01/v3/register.json) conserva i 60 identificativi dell’inventario, il risultato delimitato e la misura discriminante. Le prove qui rinviate restano aperte. Le chiavi record identificano gli estratti per versione e nome.

Recuperati il mandato esteso SIM-07C, corrispondente all'impronta privata del piano, le note su controllo, confronto, timer e convergenza e la [scheda per B](sim07c.md#qual-e-il-minimo-confronto-futuro-per-b). Nessuna ulteriore scheda operativa autonoma identificata nei registri disponibili. La [richiesta K6](https://github.com/LoreXaI/Revival-OS/blob/8dccbd9/tools/kirkwood-sim/k6/HANDOFF-A6.md) conserva un discriminante interno al driver. Le validazioni indipendenti già consumate in ETH-06 restano chiuse.

## Su quale banco?

[Identità](evidence/phy01/v1/identity.json) · TS-419P+, ARMv5, Linux 6.12.119, note `ae6beb31`. Candidata `c2d0cab`, p1 `b4a5403a` successiva alla prima installazione `5bec08e6`. Le sette impronte di controllo MD e protezione concordano nelle due immagini. Le identità dei moduli contenuti nell'immagine non attestano da sole l'esecuzione di un percorso. Ethernet H3 con riarmo condizionale, DTB SATA-01B, ext4 modulare. CESA modulare e MV_XOR integrato, ASYNC_TX_DMA disabilitato. Le finestre TCP non qualificano il provider di cifratura.

B ha riservato il banco per le due coppie, con la stessa GE0 Gigabit full duplex e MTU 1500, GE1 senza portante e LAN cablata R8000 Tomato. Accesso al router di sola lettura. Mancano contatori affidabili delle singole porte, revisione interna e risoluzione PAUSE sullo switch. La rotta locale non identifica ogni tratto attraversato né il ruolo della CPU del router. Il diretto GE0–Ryzen interromperebbe la gestione. Rimane pendente insieme alla sequenza R8000–diretto–R8000. Il confronto con l'i3 varia anche NIC, driver, cavo e porta.

## Quanto cambia la ricezione?

[Previsioni congelate](evidence/phy01/v1/prior.json) · [Ryzen poi i3](evidence/phy01/v1/off01.json) · [i3 poi Ryzen](evidence/phy01/v1/off02.json) · [Confronto](evidence/phy01/v1/contrast.json)

32 MiB per finestra da GE0, 512 scritture da 64 KiB, ritmo imposto di 4 MiB/s, 1.448 B di MSS effettivo. Offload nativi, sonde sperimentali spente. Identità e porte dei ricevitori invariate fra le coppie. La seconda controlla l'ordine dopo il contrasto nella prima. Tutte le finestre appartengono allo stesso avvio.

| Lotto e destinatario | MiB/s TX | Segmenti dati | Segmenti di ritorno | IRQ GE0 | CPU processo NAS ms/MiB | CPU ricevitore ms/MiB | CPU NAS ai bordi |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 01 Ryzen | 3,9990 | 23.550 | 1.921 | 3.340 | 3,52 | 1,04 | 19,7% |
| 01 i3 | 3,9965 | 23.551 | 725 | 2.150 | 4,29 | 3,70 | 32,4% |
| 02 i3 | 3,9971 | 23.552 | 918 | 2.435 | 3,95 | 4,23 | 21,5% |
| 02 Ryzen | 3,9995 | 23.551 | 2.013 | 3.499 | 3,79 | 1,00 | 25,8% |

TCP_INFO sui due socket concorda sui segmenti di ritorno, senza payload applicativo. Fra 11,7 e 12,3 segmenti dati per segmento inverso sul Ryzen, fra 25,7 e 32,5 sull'i3. I contatori comprendono il controllo TCP. Per identificare i gruppi da 16 e la cadenza intorno a 192 µs serve la cattura pre-GRO. Il riferimento storico deriva da un GET, qui il SYN parte dal NAS. Cambiare soltanto la porta nel filtro SMB produrrebbe un'associazione errata.

**Trasferibilità parziale.** Delle previsioni di 23.552 segmenti con tolleranza uno, tre passano. La prima manca di due segmenti con tutti i byte consegnati. Il modello stima 3.584 IRQ con tolleranza 15%. Passano i due Ryzen. I due i3 sono sotto del 40,0% e 32,1% rispetto al previsto. Per il processo NAS l'errore assoluto medio è 0,259 ms/MiB rispetto a 4 ms/MiB. Il ritmo imposto impedisce una stima della capacità libera.

**Spiegazione da verificare.** Il modello SIM-07 scala le IRQ sui segmenti dati. Nei due ordini, la differenza Ryzen meno i3 vale 1.190 e 1.064 IRQ, contro 1.196 e 1.095 segmenti inversi. Sottraendo i segmenti inversi dalle IRQ nelle quattro finestre C TX storiche si ottiene una mediana di 1.597,5. Sommandola ai ritorni appena osservati, l'errore percentuale assoluto medio sulle IRQ scende da 30,90% a 4,97%, con denominatore osservato. Questo calcolo usa dati della stessa finestra dopo la misura, su intervalli diversi. Non dimostra una IRQ per ACK. Nessun coefficiente aggiornato. Una futura verifica indipendente richiede la previsione del traffico inverso prima della misura.

**Qualità e ritorno.** Ogni lotto ha 83 artefatti verificati. 128 MiB integri, nessuna ritrasmissione, nessun fuori ordine TCP. Due scarti MIB RX sul NAS nel primo Ryzen, zero negli altri tre casi. Mancano prove per attribuirli al flusso. Il residuo R sul Ryzen vale 109 e 88 pacchetti, nella fascia storica bassa. Rimane aperta la [famiglia B2](ritrasmissioni.md). La CPU globale in tabella include la sorveglianza su 8,67–9,37 s. Le finestre del processo sono più strette. La CPU nei tick del trasferimento è rispettivamente 15,75%, 22,60%, 16,35%, 22,00%. Nessun risparmio globale ripetibile. Rientro verificato dopo ogni finestra, zero settori letti o scritti su MD e membri, dischi in standby, servizi invariati, protezioni attive. Nessun cambio di configurazione da annullare.

## Quanto costa la continuità SMB?

[Tempi e contatori](evidence/phy01/v2/smb.json) · [Controverifica ed esclusione](evidence/phy01/v2/closure.json) · [Manifesto del secondo blocco](evidence/phy01/v2/manifest.json) · [Impronte](evidence/phy01/v2/SHA256SUMS.txt)

Sul medesimo avvio 96, servizio isolato S1 Direct120, firma obbligatoria e cifratura SMB 3.1.1 CCM. Per ogni sessione un GET da RAM di 49 MiB, albero nuovo, client Linux su Ryzen attraverso il proxy. Il massimo negoziato e la profondità sono verificati sui log del client. Con 8 MiB si contano sei READ piene e una da 1 MiB. Con 1 MiB sono tutte piene. Profondità uno in ogni caso. Nessuna ritrasmissione del socket NAS, nessun fuori ordine TCP sul PC nelle tre finestre valide.

| Posizione | READ MiB | Durata s | MiB/s | Prima consegna ms | Max ms | Intervalli ≥500 ms | CPU worker ms/MiB | CPU globale ms¹ |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A8 | 8 | 3,781 | 12,96 | 618,14 | 629,68 | 6/7 | 35,92 | 4.790 |
| B1 | 1 | 3,984 | 12,30 | 79,96 | 106,93 | 0/49 | 38,37 | 4.890 |
| B2 | 1 | 3,962 | 12,37 | 82,55 | 96,89 | 0/49 | 38,16 | 4.460 |
| A2 | 8 | esclusa | — | — | — | — | — | — |

¹ La CPU globale comprende la custodia in un intervallo più ampio. I crediti minimi sono rispettivamente 8.064, 8.176 e 8.176. Non emerge esaurimento dei crediti. La prima attesa è inclusa nel massimo.

**Confronto descrittivo A8–B1.** Prima consegna anticipata, massimo ridotto dell'83,02% e zero intervalli da almeno mezzo secondo a 1 MiB. La quarta previsione fallisce di poco. Rapporto di banda 0,94910 contro il minimo fissato a 0,95. Durata +202,78 ms e CPU del worker +120 ms per GET. La mediana dei sei tratti pieni riportati a 8 MiB passa da 615,76 a 644,26 ms, con 643,39 ms nella seconda osservazione a 1 MiB. La consegna più frequente spiega il miglioramento della continuità anche quando lo stesso volume richiede più tempo. B2 nella tabella è una posizione del piano, distinta dal caso storico delle 526 ritrasmissioni.

Le pause maggiori cadono sulle READ 6, 42 e 41. Fra inoltro della richiesta dal client e intestazione della risposta osservata dal proxy trascorrono rispettivamente 536,00, 95,39 e 85,47 ms. Il punto di osservazione non separa produzione, cifratura e rete. Nessun picco da 150 o 200 ms nelle due serie da 49, meno del minimo di quattro richiesto per il test di periodicità. Check inattivo. Nessuna conclusione sulla periodicità durante manutenzione.

**Perché manca A2?** Il quarto campione di salute ha trovato il marcatore pending alla seconda verifica, assente in ingresso. Stessa generazione ai due estremi della lettura. Il codice registrato è PENDING, distinto dal precedente DIAG_FUTURE. I 49 MiB erano consegnati con integrità verificata separatamente da B. La copertura richiesta non è completa. Nessun reinserimento o sostituzione. I 180 artefatti del lotto e i risultati di B sono stati ricontrollati. Rientro verificato nelle quattro finestre, contatori RAID e risvegli invariati, listener rimosso e protezioni normali ai bordi finali.

Due tentativi antecedenti, entrambi senza GET, restano nel registro. Il [primo veto](evidence/phy01/v2/admission.json) è compatibile con due impronte precedenti della p1, riprodotte fuori dall'elenco di 17 file. I due bordi ora controllano tutti i 21 file. Nel [secondo](evidence/phy01/v2/reader-veto.json) il lettore di laboratorio incorporava il digest precedente del produttore di salute. Con i file reali della p1 la prova ARM926 ha riprodotto il rifiuto. Il nuovo ELF coincide col vecchio salvo quella stringa. Il controllo di transazione resta attivo. Nessun aggiornamento del firmware.

## Si ripresenta il ritmo di 192 microsecondi?

**Sì, sul singolo GET strumentato.** [Cronologia per READ](evidence/phy01/v3/igb.json) · [Gruppi, ACK e sensibilità](evidence/phy01/v3/clock.json) · [Previsioni](evidence/phy01/v1/prior.json)

Nuovo lotto separato dai confronti di taglia. Tre GET Direct120 da 49 MiB con READ da 1 MiB e QD1 sul medesimo avvio. Solo nel secondo GET il Ryzen osserva il flusso fisico con eBPF prima di GRO e alla trasmissione delle risposte TCP. Sei rilievi della configurazione degli offload identici, GRO attivo. Cattura di 42,895 s, 35.637 eventi RX e 2.619 TX, zero perdite e zero record invalidi. I 35.561 eventi con dati coprono 51.392.693 byte TCP. Nessun buco, sovrapposizione, SACK, DSACK o finestra zero. Il periodo misura gli arrivi al punto di osservazione sul PC. Mancano timestamp sul filo.

| Misura | Storico 94 | Nuovo 96 | Regola congelata |
| --- | ---: | ---: | --- |
| Gruppi interni | 2.358 | 2.352 | Esclusi primo e ultimo di ogni READ |
| Taglia più frequente | 16 | 16 | 16 segmenti |
| Passo mediano, tutte le taglie | 191,967 µs | 191,971 µs | Descrittivo |
| Passo mediano, gruppi da 16 a MSS pieno | 192,592 µs | 192,471 µs | 190–194 µs |
| ACK cumulativo esattamente allineato | 1.436/1.467 | 1.469/1.501 | Almeno 90% con almeno 30 gruppi |

La separazione fra gruppi è fissata a un intervallo **maggiore** di 12.057 ns. Per il periodo si misurano 1.500 intervalli tra gli inizi dei gruppi pieni da 16 e l'inizio successivo. Per l'ACK si conservano tutti i 1.501 gruppi da 16. Deve cadere un solo ACK nel tratto, dopo l'ultimo segmento, confermando esattamente quell'intervallo contiguo. Quota 97,87%. I 1.501 gruppi appartengono allo stesso socket. Le READ 1 e 12 concentrano 14 dei 32 mancati allineamenti. A soglie di 8, 16 e 32 µs rimangono la moda 16 e il passo 192,471 µs. La quota varia da 97,87 a 98,25%. Un secondo calcolo indipendente ha confermato i valori sui grezzi. Nessuna attribuzione della cadenza al router, alla NIC o al NAS.

| Finestra | MiB/s | Prima consegna ms | Max fra consegne ms | CPU worker ms |
| --- | ---: | ---: | ---: | ---: |
| OFF prima | 12,00 | 81,10 | 111,00 | 1.910 |
| ON | 12,47 | 81,53 | 90,70 | 1.930 |
| OFF dopo | 11,89 | 126,75 | 114,81 | 1.880 |

La durata ON è inferiore di 172 ms alla media dei due controlli, mentre la CPU del worker è superiore di 35 ms. Tre osservazioni bastano per controllare il funzionamento, senza stimare un effetto causale della sonda. Includendo la prima attesa il massimo dell'ultimo OFF sale a 126,75 ms. Durante ON la pausa maggiore alla READ 43 dura 90,70 ms. Dal submit ai primi dati trascorrono 79,34 ms, l'87,48% della pausa. Il tratto fra primo e ultimo dato dura 8,94 ms. È un altro caso di attesa già presente prima dei dati, con zero recuperi osservati. La firma B2 rimane aperta.

## Il check si ferma a 10 MiB/s?

[Riduzione dei 76 campioni r3](evidence/phy01/v1/md.json) · Un solo check sano precedente alla profondità MD 4, due esposizioni per limite. Ogni fase comprende 40 s di assestamento e 65 s di SMB cifrato, NFS diretto offerto fino a 8 MiB/s, DLNA, aperture di directory e telemetria HTTPS. Il client SMB usa iosize 65536, insufficiente per dedurre le READ effettive. Verificati 776 MiB SMB e 5.186 MiB NFS, 80 aperture e 220 risposte HTTPS.

| Limite MiB/s | Prima dei client | In concorrenza | Velocità riportata sotto carico | CPU prima | CPU durante |
| --- | ---: | ---: | ---: | ---: | ---: |
| Nativo | 29,48 | 10,44 | 12,00 | 99,62% | 100,00% |
| 8 | 10,12 | 8,09 | 8,04 | 62,86% | 99,91% |
| 16 | 14,14 | 10,25 | 11,67 | 64,81% | 99,98% |
| 24 | 22,41 | 10,73 | 11,10 | 81,10% | 99,86% |
| 32 | 29,61 | 9,80 | 12,05 | 99,80% | 99,95% |

Mediane per colonna. Nativo ereditato 200.000 KiB/s, minimo 1.000 KiB/s. Sequenza nativo, 32, 16, 24, 8, 16, 24, 32, 8, nativo. Avanzamento in MiB/s dai KiB di mdstat sul tempo fra letture. 26 campioni preliminari, 44 durante il carico, sei esterni. Intervalli effettivi di 15,04–30,44 s prima e 45,86–61,38 s durante. I periodi brevi includono transitori e attività di fondo. Il bilancio dei settori dei due membri al netto del volume chiude entro lo 0,666%. Un tetto universale di 10 MiB/s è smentito. La massima sostenuta e il costo netto sulla 96 restano da qualificare.

Il primo confronto sulla 96 richiede RAID sano, dischi già in rotazione, stato fresco, controllo della proprietà del check fino alla quiete e ripristino anche alla perdita del canale. L'osservazione di un check ordinario conserva la titolarità dello scheduler. Il vecchio esecutore r3 non copre le protezioni correnti. Separare limite di velocità, profondità MD, profondità dei dischi e politica di contesa. Il confronto con [SIM-07B](sim07.md) richiede fondo, check isolato e progresso dei membri prima della finestra SMB.

### Quali garanzie di annullamento sono già provate?

[Riscontro ARM926](evidence/phy01/v2/guest.json) con [test della candidata](https://github.com/LoreXaI/Revival-OS/blob/c2d0cab/buildroot/full-system/storage-maintenance/test-md-load-qemu.py). Su Linux 6.12.119 VersatilePB, due dischi SCSI virtuali da 256 MiB limitati a 32 MiB/s ciascuno, RAID1 metadata 1.0, ext4. Diciotto copie verificate fra il primo e l'ultimo campione interno. Check concluso, zero discrepanze. Quattro annullamenti del proprio lavoro con checkpoint liberati e ripristino delle quattro combinazioni di mount. Lavoro sostitutivo e richiesta scaduta lasciati terminare senza attribuzione. L'ammissione sintetica overdue non riproduce il calendario o SMART. Il test estrae funzioni correnti del gestore, usa FIFO e osservatore reale, senza riprodurre tutto il journal dello scheduler.

I 32 casi separati su BusyBox ARM con controllo simulato hanno coperto anche perdita della conferma e stato incerto. Manca una custodia a scadenza autonoma della prova fuori calendario con rientro dimostrato anche a canale perso. Per la 96 si può osservare un check ordinario già autorizzato oppure completare tale custodia. Nessun check attivo ai bordi del banco. Non si anticipa il calendario e non si usa l'arresto generale per interrompere un singolo lavoro.

## Le pause tornano ogni otto richieste?

[Ricorrenze storiche](evidence/phy01/v1/period.json) · Sedici serie QD1 da 49 consegne di 1 MiB. Per soglia 150 o 200 ms si sceglie il primo massimo di ogni gruppo contiguo sopra soglia inclusa. Si permutano gruppi intatti con almeno una posizione libera fra gruppi. Per i passi da 4 a 12 si prende la fase con più massimi. Almeno quattro massimi per il test, 19.999 estrazioni e correzione conservativa per tutti i 288 confronti possibili. Per gruppi identici e maggioranza stretta il conteggio combinatorio esatto evita la scarsa precisione delle code simulate.

In B05 a 32 MiB/s, sei terne con picchi 7, 15, 23, 31, 39 e 47. Probabilità esatta corretta 0,00222 a 150 ms e 0,01485 a 200 ms, perdendo la 31. B04 a 200 ms dà 0,08576 per il passo otto. Le altre serie fisiche non raggiungono il minimo di quattro picchi. È un'analisi retrospettiva condizionata alla forma dei gruppi e alla loro scambiabilità. La selezione storica delle campagne e le dipendenze temporali limitano l'interpretazione. Gli intervalli B05 sono anche compresi fra 0,967 e 1,009 s. Per distinguere richieste, volume, tempo e progresso di MD servono due taglie e ritmi diversi allo stesso profilo.

## Cosa cambia per MEM-04?

[Layout della 96](evidence/phy01/v1/layout96.json) · [Previsione condizionata](evidence/phy01/v1/transfer.json) · [Confronto col guest](evidence/phy01/v1/memory.json) · [Lettore funzionale](evidence/phy01/v1/reader.json)

Due alberi di build, due repliche, oggetto di controllo skbuff.o identico agli originali. Delle 771 dipendenze sorgenti si è verificata la copia H3. La sonda iniziale non risolveva tre costanti con ottimizzazione per dimensione. Una copia locale dell'inizializzatore con inlining imposto solo nella sonda permette la lettura delle dimensioni. Il guest abilita IPV6_SIT. Anche su IPv4 cambiano MAX_TCP_HEADER e la classe di testa piccola. L'addebito iniziale di quel ramo passa da 768 a 736 B. A tre teste, ACK fermi e stessa geometria, il primo budget pari sufficiente previsto è 48.546, 47.090 e 46.610 B per MSS 1.448, 1.360 e 1.200. L'allocazione effettiva sul ferro resta da misurare.

Nelle otto coppie guest, isolando la scansione da 128 MiB, le letture passano da 1.024–1.026 a 512–517 con pari settori. CPU di processo inferiore del 4,54–11,17%, tempo inferiore del 4,75–10,91%. Il p95 per MiB peggiora in due coppie, contro quattro sul lavoro composito. Il nuovo lettore ha due build ARM identiche, 12 letture e 23 veti per ambiente e build su host e qemu-arm. Il primo collaudatore tratteneva il descrittore della prova negativa ed è stato corretto. La cache era quella del PC. Restano necessari custodia del file sintetico, A/A, ABBA a parità di cache, concorrente e controllo di pressione sul RAID fisico.

## Cosa resta da decidere?

Rimangono separati il limite ordinario SMB, il caso Windows da 4 GB, Linux da 4.097 MiB e SD1. Nessuna ripetizione delle esclusioni del turno 95. Per SCHED-01 servono variazioni di offerta in entrambi gli ordini e lavoro utile comune con misura del drenaggio. I plateau simulati a 28 e 47 MiB/s non sono soglie operative. I 448 confronti storici non dimostrano un'inversione aggregata. Tasso di ritorno TCP e IRQ sono grandezze da controllare insieme. Il loro anticipo sulla saturazione rimane da dimostrare.

[Manifesto](evidence/phy01/v1/manifest.json) · [Impronte](evidence/phy01/v1/SHA256SUMS.txt) · [Codice e replica](https://github.com/LoreXaI/Revival-OS/tree/40d015145b9cb907d528009f034efbb6637c80ac/tools/kirkwood-sim/phy01)

## Che cosa cambia nel simulatore e nel banco?

[Punteggio dei confronti](evidence/phy01/v3/scorecard.json) · [Manifesto del terzo blocco](evidence/phy01/v3/manifest.json) · [Impronte](evidence/phy01/v3/SHA256SUMS.txt) · [Riduttori e replica](https://github.com/LoreXaI/Revival-OS/tree/35538c08943411bade53bc284276014a43b3b690/tools/kirkwood-sim/phy01)

| Dominio | Riscontro | Decisione |
| --- | --- | --- |
| IRQ e CPU mittente | Errore assoluto percentuale medio IRQ rispetto all'osservato 4,87% Ryzen e 56,94% i3. Errore assoluto del processo 0,346 e 0,172 ms/MiB. | Separare il contributo del traffico inverso. Nessun fit su queste finestre. |
| TCP e periodicità | Tre criteri positivi in un GET. Zero casi massivi. | Firma riprodotta, causa non localizzata. Resta necessaria una nuova cronologia per un episodio B2. |
| SMB | Prima coppia sotto soglia di banda di 0,09 punti percentuali, continuità migliore, CPU worker maggiore. | Mantenere 1 MiB fra le finaliste. Nessun cambio del limite ordinario. |
| Storage, RAID e RAM | Layout della build diverso dal guest. Nessun check fisico attivo. | Verificare su socket e file controllati. Velocità e costo MD correnti ancora ignoti. |
| NFS e saturazione | Mancano servizio concorrente, rampa e drenaggio misurati sul ferro. | Non usare i plateau simulati come soglie SCHED-01. |

**Rientro congiunto.** Dieci finestre ammesse, quattro TCP, tre comparative SMB e tre di osservazione. Due tentativi fermati prima del GET e un GET esposto escluso. Sono 422 MiB utili ammessi. Il turno non ha richiesto interventi sui servizi o su NOR. Nell'ultima terna 153 artefatti verificati, sonda rimossa, processi raccolti, listener ritirati, impostazioni invariate, RAID1 inattivo e dischi in standby. Payload sintetico dell'esclusione ritirato dopo verifica. B ha revocato le tre credenziali temporanee di laboratorio e preservato le chiavi precedenti. Nessuna misura successiva è implicita nel riscontro finale.

**Priorità ancora sulla 96.** Per il check serve una finestra di manutenzione autorizzata o il custode autonomo. Per il lettore MEM-04 serve un file sintetico controllato con residenza iniziale verificabile. Per la convergenza occorrono due sorgenti indipendenti, avvio simultaneo e sfalsato, un'uscita diversa e un riferimento di carico locale del ricevitore. Nei precedenti confronti con più flussi sul medesimo destinatario anche il mittente era comune. Il caso SMB ordinario, la tenuta lunga e la verifica delle scritture dipendono dalla copertura della guardia e dai client. Queste dipendenze restano distinte dal [gruppo delle sonde](phy01-sonde.md).
