# Il check RAID può provocare pause anche senza perdita TCP?

**Aggiornamento sulla 1.91** · [SCHED-00, check LDMIA-U e domanda dopo la partenza](sched00.md). I risultati storici seguenti conservano i riferimenti originali.

**Sì, nel guest ARM926 quando il limite di velocità entra in funzione.** Il regolatore concentra il lavoro, e il servizio SMB rallenta durante le raffiche. Cambiando insieme la risoluzione del calcolo e la durata dell'attesa, la pausa massima scende del **16,37% e del 21,60%** nei due confronti principali. Si perde fino al 2,13% di banda MD. Il beneficio osservato riguarda la regolarità. Resta da dimostrare un aumento del rendimento complessivo.

**Decisione del 28 dicembre 2026.** Conservare il regolatore della candidata 1.91 composizione 96. La prova riguarda Linux 6.12.119 del laboratorio R4, servizi P4, ARM926 virtuale e RAID1. Prima di considerare una variante sul TS-419P+ serve osservare se la manutenzione raggiunge effettivamente il limite durante le pause. Sul banco non è intervenuta SIM-08.

[Indice dei collaudi](index.md) · [Contesa SIM-07 e B05](sim07.md) · [Qualifica PHY-01](phy01.md) · [Sonde differite](phy01-sonde.md) · [Memoria e servizi](mem04.md) · [Geometrie TCP](mem04b.md)

[Addendum SIM-08 v2 · Credito, barriere e domanda di CPU](#come-distribuire-il-check-a-100-hz) · Le nuove misure completano il confronto iniziale conservato qui sotto.

## Cosa sposta il risultato?

La misura è l'intervallo fra due consegne al file client, includendo il tempo fino alla prima. Ogni GET legge gli stessi 49 MiB cifrati da tmpfs, con una richiesta in volo. Il check esplicito legge tutti i 1.048.448 settori logici, 511,9375 MiB su ciascun membro. Per il confronto principale si usano READ da 1 MiB e massimo locale di 32 MiB/s. Il timer nativo usa secondi interi e un'attesa nominale di 500 ms. La variante fine divide per i tick trascorsi più uno, a 100 Hz.

| Calcolo e attesa | Massimo a 5 s, ms | Massimo a 5,5 s, ms | GET nei due avvii, MiB/s | Sospensioni per velocità |
|---|---:|---:|---|---|
| Nativo, 500 ms | 234,11 | 239,44 | 7,190 / 7,258 | 17 / 17 |
| Intero, 100 ms | 250,80 | 230,11 | 7,242 / 7,111 | 76 / 76 |
| Fine, 500 ms | 242,59 | 235,38 | 7,163 / 7,566 | 18 / 18 |
| **Fine, 100 ms** | **195,79** | **187,72** | **7,073 / 7,247** | **89 / 91** |

L'ordine dei quattro kernel è invertito al secondo giro. Gli anticipi sono nominali, la cronologia effettiva comprende preparazione e connessione. Il [piano iniziale](https://github.com/LoreXaI/Revival-OS/blob/52831b5/tools/kirkwood-sim/sim08/PLAN.md) richiede almeno il 15% sul massimo e perdite entro il 5% su entrambe le bande in ciascun giro. Solo la combinazione supera questo criterio esplorativo. Con sonde spente il massimo passa da 232,99 a 177,64 ms. Il kernel storico ricostruito byte per byte dà 237,11 ms con anticipo di 5 s. Questi controlli singoli lasciano incerta la perturbazione delle sonde.

| Nativo → fine a 100 ms | Primo ordine | Ordine inverso |
|---|---:|---:|
| Check fra avvio e drenaggio, s | 15,627 → 15,968 | 15,788 → 16,024 |
| Velocità reale del check nel guest, MiB/s | 32,759 → 32,061 | 32,425 → 31,949 |
| Massimo lavoro completato in 100 ms, MiB | 11,188 → 7,375 | 11,375 → 7,563 |
| Consegne oltre 150 ms su 49 | 20 → 19 | 19 → 17 |
| CPU globale intorno al GET, tick | 733 → 736 | 719 → 721 |
| CPU globale da prima del check al rientro, tick | 1.068 → 1.047 | 1.077 → 1.037 |

La CPU comprende IRQ e softirq una volta. I tick da 10 ms della finestra lunga includono il lavoro concorrente e l'attesa di osservazione dello stato idle. Il tempo congiunto è dominato dal check, che termina più tardi. Il costo di una divisione, del risveglio o della cifratura non è isolato. Con 17 sospensioni native nel primo giro si trascorrono 8,648 s fra ingresso e ritorno dalle attese per velocità. Con 89 sospensioni diventano 9,813 s. I tempi includono l'attesa del core alla ripresa.

**Controlli aggiuntivi.** A 24 MiB/s il massimo scende da 235,30 a 159,36 ms. A 32 MiB/s con READ da 2 MiB scende da 437,06 a 349,47 ms. Un confronto per condizione. In una [seconda serie fissata separatamente](https://github.com/LoreXaI/Revival-OS/blob/0e1af19/tools/kirkwood-sim/sim08/PLAN.md), a 5,25 e 5,75 s, la variante fine a 20 ms dimezza il picco di lavoro a 100 ms ma richiede 358 e 370 sospensioni. Il massimo SMB migliora del 16,5793% e del **14,9832%**. La seconda misura manca la soglia anche se arrotondata sembra raggiungerla. La banda SMB scende del 4,12% e del 3,41%.

## Come si passa dalla media alla cronologia?

[B04 e B05, riduzione storica](evidence/phy01/v1/period.json) · In B05 a 150 ms, raggruppando le consegne lente consecutive e prendendo il primo massimo, si ritrovano 7, 15, 23, 31, 39 e 47. Distanze fra 0,967 e 1,009 s. A 200 ms manca la 31. Le probabilità corrette 0,00222 e 0,01485 restano retrospettive. In B04 la sequenza 10, 18, 26, 34, 42 e 45 vale a **200 ms**. Cambiando soglia cambiano anche i gruppi.

Nei due nuovi GET del kernel originale a 32 MiB/s, anticipi 1 e 5 s, i picchi a 150 ms cadono a 1, 8, 16, 24, 32, 40, 47 e a 7, 14, 24, 31, 39, 47. Intervallo mediano 1,137 e 1,048 s. Il criterio prospettico di almeno quattro picchi con mediana 0,85–1,15 s regge anche a 200 ms e nei quattro nativi S5 da 1 MiB. Il controllo diagnostico a sonde spente manca il criterio a 150 ms con 1,279 s. Nessuna delle tre finestre idle da 1 MiB supera 150 ms. Il passo di otto READ non è una costante.

La previsione di banda residua di SIM-07B a 8, 16 e 32 MiB/s era 92,40%, 83,71% e 69,15%, contro 91,59%, 82,77% e 72,07% nel guest. Un errore medio di 1,56 punti non descrive **quando** il core è impegnato. Il nuovo [modello temporale](evidence/sim08/v1/governor.json) considera finestre da 128 KiB, mark, completamenti e lavoro pendente, ruota dei timer, durata delle attese, limite e contesa I/O. È un modello di sensibilità, senza calibrazione sul silicio.

### Quali osservazioni discriminano la causa?

1. **Decisione del kernel.** Ogni secondo intero il denominatore cresce di uno. A 32 MiB/s questo rende ammissibili altri 32 MiB di lavoro completato in un solo passo. Le sospensioni si ripetono se al ritorno il limite è ancora superato. Il primo arresto dei quattro nativi da 1 MiB avviene a 32.769 KiB/s contro 32.768. I 75.268 calcoli registrati sono stati ricostruiti esattamente dagli operandi ARM32. Minimo 1.000 KiB/s. La profondità Revival 4 riguarda il controllo di contesa sopra il minimo e sotto o al massimo. Il limite di velocità ha un ramo distinto.
2. **Concentrazione.** Sui completamenti da 5 a 11 s dall'avvio MD il modulo medio dei fasori a 1 Hz vale 0,438 e 0,544 nei due nativi, 0,555 e 0,581 riducendo solo l'attesa, 0,260 e 0,115 cambiando solo la risoluzione. Insieme scendono a 0,012 e 0,013. Zero indica fasi che si compensano, uno la stessa fase. Il simulatore senza Samba prevede meno di 0,023 circa con entrambi gli interventi alle capacità sopra il tetto studiate. La fase esatta e le singole latenze rimangono fuori dalla previsione.
3. **Esposizione.** Nel primo nativo, sulle 20 pause oltre 150 ms il lavoro MD procede a 50,58–53,50 MiB/s contro 1,40–7,06 sulle altre. Nel secondo a 49,17–53,41 contro 1,79–7,63. Sono estremi compatibili con quattro letture di uptime, assumendo offset costante fra PC e guest. Con la variante a 100 ms gli intervalli si avvicinano. Le finestre sono selezionate dalla durata stessa della pausa. È il confronto controllato fra kernel a sostenere la componente causale.
4. **Checkpoint.** Il drenaggio oltre un sedicesimo di questo array scatta ogni 32 MiB. Quindici checkpoint per check. Nessuna sovrapposizione possibile col massimo nelle quattro finestre native S5 a 32 MiB/s e 1 MiB, entro i vincoli dei clock. A 24 MiB/s la concentrazione rimane 0,452 mentre la cadenza nominale dei checkpoint diventa 1,33 s. Un contributo locale del checkpoint resta possibile in altre finestre.
5. **Servizio.** Con READ da 2 MiB tutte le 25 consegne superano 150 ms. La soglia perde capacità discriminante. La concentrazione a 1 Hz degli istanti di consegna nei primi sei secondi di GET scende da 0,241 a 0,033. È un controllo descrittivo aggiunto dopo la prova, separato dalla previsione sui completamenti MD.

## Quanto conta la preparazione di una READ?

Nel [trasferimento PHY-01](phy01.md#quali-componenti-del-simulatore-vanno-rivisti) la differenza di durata fra 1 e 8 MiB era +202,785 ms, contro +46,755 ms del modello. Nel nuovo guest idle 7 richieste da massimo 8 MiB durano 4,378 s, 49 da 1 MiB 4,637 s. L'interpolazione dà **6,155 ms apparenti per richiesta aggiuntiva**. Taglia e buffer client cambiano insieme. Il residuo osservato meno previsto è −78 ms a 2 MiB e +70 ms a 1.920 KiB. Su un altro boot è +109 ms a 2 MiB, −57 ms a 1 MiB e −128 ms a 960 KiB. Un tempo fisso per READ lascia errori anche di segno opposto. Nessun fattore universale guest/ferro.

Il [replay dei servizi](evidence/sim08/v1/services.json) distingue costo per byte, richiesta, risveglio, lotto e transizione. Inietta il lavoro MD nel motore SIM-07. Il calendario MD non reagisce al ritardo del servizio in questa simulazione. La perturbazione di 567 µs ogni settima READ, con lavoro TCP costante e rilascio intermittente degli ACK, produce una variazione aggiuntiva associata a MD da −48 a +205 µs sulle READ perturbate. Non emerge un'amplificazione sistematica. Il valore di circa 192 µs misurato prima del GRO del Ryzen resta un'osservazione del ricevitore. Nei 30 GET i delta globali del guest di RetransSegs, TCPLossProbes e TCPTimeouts sono tutti zero. Gli ACK remoti, il backlog e i tempi interni di Samba richiedono altre sonde. Nessuna riattribuzione delle famiglie A–D o B2.

### Quali alternative meritano attenzione?

| Obiettivo | Esito e limite |
|---|---|
| A · Continuità a parità di dose | Riscontro nel guest entro la tolleranza del 5%. Nel modello un'offerta ideale a estremi invariati supera i criteri più severi dei servizi in 16/16 casi a costo MD alto. Il credito limitato a 32 perde sul tempo congiunto, +2,58% contro il massimo ammesso del 2%. |
| B · Più manutenzione a servizio invariato | Credito a 40 MiB/s contro 32 nativi, 12/20 scenari simulati superano i criteri. Solo 1/4 nel misto, 0/4 in RAM a costo MD alto. |
| C · Meno tempo congiunto | A 40 il modello chiude prima in 20/20, talvolta penalizzando SMB. Nel guest a 100 ms il check finisce più tardi. |
| D · Meno CPU | Nessuna dimostrazione. Nel modello di sola redistribuzione il lavoro è costante per costruzione. Nel guest aumentano i ritorni dal sonno. |

Il credito a 32 nel misto riduce il p95 HTTP simulato da 5,081–5,403 a 2,733 ms e quello NFS da 5,440–5,511 a 3,854 ms. Su 1.536 MiB a capacità ipotetica 96, l'attesa proporzionale e il credito riducono il massimo completato in 100 ms da 9.856 KiB a 4.736 e 3.328 KiB. Le sospensioni passano da 65 a 2.072 e 4.799. Il costo reale sul core può cambiare la scelta. Il readahead selettivo di MEM-04 presenta regressioni anche senza MD. Il modello prova la concorrenza del secondo lettore, senza giustificare un cambio di politica. Conservare l'autotuning TCP.

## Quali ipotesi rimangono aperte?

| Ipotesi | Giudizio circoscritto alle prove |
|---|---|
| H1 e H2 · Gradino e sonno | Causa modificabile della concentrazione MD e amplificatore dei massimi nel guest. Le due leve interagiscono. Cambiare soltanto il sonno non basta. |
| H3 · Profondità | Incide sul ramo contesa nel modello. La precedente matrice di versioni resta distinta. Nessun nuovo confronto a parità di kernel con profondità variabile sul ferro. |
| H4 · Mark | Le prime rotazioni non spostano ancora la base iniziale delle dieci mark. I check osservati terminano prima del ricambio effettivo. Il regime oltre 33 s è simulato. |
| H5 · CPU e I/O | La sorgente tmpfs può impegnare il core senza I/O dati sui membri. Il controllo I/O non rappresenta il costo di cifratura. Non è isolata la quota CPU di ogni stadio. |
| H6 · Geometria | Influenza granularità e massimi. L'ordinale otto non spiega il segnale di MD osservabile anche senza richieste SMB nel modello. |
| H7 e H8 · Servizi e guest | Observer, smbd, nfsd e lighttpd presenti. L'inventario iniziale può omettere processi transitori. Nessun avvio completo della 96. Restano possibili effetti di timer, backend SCSI, concorrenza fra VM, clock host e sonde. |
| H9 · Interazione | I massimi dipendono dalla fase e dalla disponibilità del core. Le code ACK intermittenti simulano effetti locali di entrambi i segni. La catena completa resta aperta. |

**Audit di versione.** La zImage riprodotta coincide byte per byte con B04/B05. Il guest usa 0008 per l'accounting e 0009 per la contesa a profondità 4. In [6.12.119](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/md.c#L8799-L8859), [6.18.68](https://github.com/gregkh/linux/blob/v6.18.68/drivers/md/md.c) e [mainline esaminata](https://github.com/torvalds/linux/blob/ec4bfec84a86f7dc056c3d44d7bf27e394e2c2d7/drivers/md/md.c) restano il divisore intero e il sonno da 500 ms. L'evoluzione dei controlli di contesa va valutata separatamente. La verifica di trasferibilità ad altri Linux richiede un caso indipendente con limite attivo e costi dei risvegli. Nessuna proposta upstream prima di tale verifica.

## Qual è la prova minima per A e B?

Lo [storico r3](phy01.md#il-check-si-ferma-a-10-mibs) precede la profondità 4. Con limite 32 passa da 29,61 prima dei client a 9,80 MiB/s durante SMB, NFS, DLNA, directory e HTTPS. Con limite nativo da 29,48 a 10,44. All'8 locale si osservano 8,09 sotto carico. Le medie lunghe non identificano i superamenti brevi. Il [registro delle 60 verifiche](evidence/phy01/v3/register.json) resta separato. Per la 96 manca la custodia autonoma del check dedicato.

**Solo dopo un'autorizzazione fisica distinta**, con B responsabile, array sano, dischi già attivi e rientro garantito anche perdendo il canale. Nessuna modifica persistente. Le prove sono in ordine di priorità.

| Priorità e costo | Configurazione e ipotesi | Misure, risultato previsto e decisione |
|---|---|---|
| 1 · Un check ordinario già previsto, senza aggiornamento | 96, stesso client e percorso. Confrontare prima dei client, GET da RAM a 1 MiB e ritorno senza client. Conservare limiti effettivi. | Misurare progresso dei membri, CPU, finestre di almeno 40 s a regime ove disponibili e tempi client. Se l'offerta resta lontana dal tetto e non emerge concentrazione, declassare la pista. Un sondaggio lento non può escludere singoli arresti. |
| 2 · Una sequenza breve nel turno diagnostico di A | S5, contrasto OFF/ON/OFF. Se il limite nativo non è attivo, soltanto con custodia dedicata e limiti autorizzati confrontare 8 e 16 MiB/s a parità di domanda. Usare un tratto già a regime. | Prevedere più superamenti al limite più basso se la capacità libera supera 8. Acquisizioni di 8–12 s con almeno quattro cicli, nessuna perdita. Distinguere causa 1 e 3, velocità ricalcolata, completamenti, pause, lavoro residuo. Se manca la causa 1 durante le pause, non sperimentare un sonno diverso per quella condizione. |
| 3 · Solo se rimane un'associazione | S5 con S7 selettivo su MD e smbd. Sfasare il GET di mezzo secondo e, se necessario, raddoppiare la READ. | Se il massimo segue la ripresa MD, confrontare wakeup, ripresa sul core, completamenti e consegne. Se segue solo i byte, rivalutare il servizio. Fermarsi a perdita eventi, pressione della sonda o deriva del carico. |

**Consegna ad A.** S5 ABI 1, record da 64 B, timestamp monotono e ordinale. Servono inizio e fine, dimensione dell'array, lavoro emesso e completato, valori della decisione 5.6 e coppie 5.7/5.8 per motivo. Nel guest 60.000 record più intestazione impegnano circa 3,66 MiB. Dimensionare la durata sul tasso reale anche con EDMA. Esportare da RAM fuori finestra. Per distinguere attesa dei dispositivi, sospensione e attesa del core occorrono i completamenti fisici e i risvegli. I prototipi di regolazione rimangono separati.

**Rientro per B.** Veto immediato per stato incerto, protezione storage, anomalia di temperatura, degrado, mismatch, perdita di custodia o costo eccessivo. Interrompere il carico, spegnere le sonde, ripristinare e rileggere i limiti ereditati o locali originali. Rispettare la titolarità della manutenzione ordinaria. Verificare avanzamento o quiete, servizi e rilascio delle risorse. Non avviare altre operazioni finché il rientro non è confermato.

**SCHED-01.** Riutilizzare campioni già raccolti di avanzamento, limite, coda e latenza concorrente. Separare una fase breve dal sovraccarico persistente usando più finestre e osservando il drenaggio. A progresso sotto il limite cercare prima il collo di bottiglia CPU o I/O. Con superamenti ripetuti considerare una distribuzione più uniforme, con credito limitato, precedenza alle protezioni, avanzamento minimo e ritorno al comportamento nativo se il dato è vecchio o il carico peggiora. Nessuna nuova sonda periodica nella candidata.

## Come riprodurre e controllare?

Metodo Revival 1.1 di main 6e61704. Base simulatore 6c2b431, verifica dei modelli su PHY-01 conservata separatamente. La 96 non costituisce un nuovo campione indipendente per una futura calibrazione. Ramo experimental/kirkwood-sim, codice 6b503b3. Dalla directory tools/kirkwood-sim eseguire i comandi seguenti.

```sh
python3 -B -m sim08
python3 -B -m unittest sim08.test_evidence sim08.test_governor sim08.test_workloads
```

[Manifesto](evidence/sim08/v1/manifest.json) · [Impronte](evidence/sim08/v1/SHA256SUMS.txt) · [Tempi e bilanci](evidence/sim08/v1/guest.json) · [Punteggi](evidence/sim08/v1/score.json) · [Regolatore](evidence/sim08/v1/governor.json) · [Servizi](evidence/sim08/v1/services.json) · [Dodici geometrie](evidence/sim08/v1/matrix.json)

I 18 avvii del servizio hanno consegnato 1.470 MiB in 1.318 READ, 22 GET durante il check e 8 senza. Diciotto finestre S5 integre, 665.529 eventi. Il replay pubblico usa tempi relativi, estratti delle decisioni, intervalli di sovrapposizione e conteggi. L'[istruzione di riproduzione integrale](https://github.com/LoreXaI/Revival-OS/blob/6b503b3/tools/kirkwood-sim/sim08/README.md) richiede i dati privati per ricontare tutti gli eventi. Una seconda riduzione indipendente ha confermato il primo confronto con due soli ancoraggi temporali. Due tentativi preliminari si sono fermati all'inventario processi prima del GET.

La matrice funzionale separata sulla variante fine a 100 ms comprende 12 avvii senza NIC, 272 comandi, 36 verifiche del contenuto, 12 controlli filesystem, 11 riassemblaggi in sola lettura e 8 check senza discrepanze. Dieci annullamenti con rientro in idle e ripartenza nei guest, quattro nativi, quattro a 20 ms e due a 100 ms. La controprova a 100 ms è successiva alla matrice. Il relativo GET da 190,94 ms di pausa massima resta fuori dalle coppie prefissate. Restano da verificare guasti e passaggi fra operazioni. Recovery, resync, repair e reshape restano fuori dalle modifiche sperimentali al calcolo e al sonno.

## Come distribuire il check a 100 Hz?

**SIM-08 v2, laboratorio del 28 dicembre 2026.** Il riporto frazionario rende più regolare il check. Nel guest le pause massime SMB scendono in entrambe le terne. Il costo CPU e la durata dello scrittore impediscono di preferire stabilmente una variante. **Conservare il regolatore nativo sulla 96.** Resta prioritaria la verifica del limite effettivamente attivo nella finestra fisica. Nulla di questa estensione è installato.

### Quali risvegli liberano lavoro?

La rianalisi delle 18 catture di v1 conta i ritorni dal sonno per velocità seguiti da almeno un'emissione prima del prossimo arresto o della fine. A 32 MiB/s con READ da 1 MiB i ritorni senza emissione sono 12/68 con il nativo, **122/152 con il solo passaggio a 100 ms**, 0/36 a tick con 500 ms, 0/180 a tick con 100 ms e 283/728 a tick con 20 ms. Nel secondo caso 92 controlli ritrovano gli stessi operandi e 30 trovano più completamenti nello stesso secondo. La mediana delle raffiche positive resta 32 MiB, contro 5,25 MiB a tick con 100 ms. A 20 ms i completamenti pendenti ribaltano 259 dei 283 esiti che avrebbero consentito una ripartenza a numeratore fermo.

Con il tick di ritorno già noto, i settori emessi prima del sonno classificano correttamente tutti i 1.558 esiti v1. È una ricostruzione condizionata. I 431 rientri immediati nel sonno totalizzano 3,855 ms trascorsi fra le due sonde, esclusi il timer e la precedente attesa del core. La CPU risparmiabile rimane ignota.

Nel modello a capacità logica di 96 MiB/s e limite 32, l'attesa proporzionale sul completato porta a 384 ritorni senza emissione su 591. Anticipando la scadenza in base al lavoro già inviato si passa a 0/207 con identica velocità di 32,031 MiB/s. La scadenza sul completato senza limite temporale nel vecchio modello può rinviare oltre 39 s dall'avvio uno stop richiesto a 10,2 s dopo un cambio del limite. I prototipi nuovi rivalutano dopo al massimo dieci tick richiesti e verificano l'interruzione. Il risveglio diretto dello stop esplicito non copre ogni possibile errore di un membro.

### Quali meccanismi sono riutilizzabili?

Le configurazioni di R4 e H3/96 hanno tick periodico da 10 ms, HIGH_RES_TIMERS e TICK_ONESHOT disattivati, senza CGROUPS, BLK_CGROUP e BLK_DEV_THROTTLING. Il guest usa SP804, la piattaforma 96 dispone del timer Orion. Sorgente del clock attiva e TCLK fisici non sono stati rilevati. Una lettura fine del clock non garantisce un risveglio altrettanto fine.

- Il punto del controllo è il produttore MD dopo una finestra e prima della prossima chiamata a sync_request. [RAID1](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid1.c#L2859-L3078) acquisisce la barriera prima di inviare ai membri. Attribuire i BIO a un gruppo richiederebbe una build diversa e potrebbe trattenere risorse già impegnate. In 108 scenari simulati, nei quattro confronti centrali a 96/32 il massimo di scrittura è 0,041–0,365 ms con ammissione anticipata e 5,272–7,526 ms con attesa a valle. Membri lenti, profondità e lotti cambiano l'esito. Nessuna prova diretta di blkcg.
- [bcache](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/bcache/util.c#L194-L221) e [bcachefs](https://github.com/gregkh/linux/blob/v6.12.119/fs/bcachefs/util.c#L491-L525) conservano una scadenza incrementale. Il ritardo recuperabile è 2 s, l'anticipo massimo rispettivamente 2,5 s e 1 s. Nel modello a 96/32 dopo un fermo di due secondi, il recupero lungo consente 98.176 KiB fra due sospensioni, con picco di 9.856 KiB completati in 100 ms. Il recupero limitato a 20 ms abbassa il picco a 3.840 KiB ma scende da 31,97 a 28,47 MiB/s.
- [RTEMS](https://docs.rtems.org/doxygen/main/group__RegulatorAPI.html) separa il numero dei buffer dal tetto per attivazione. La variante deadline limita il recupero a 8 tick, il debito obiettivo a 10 e l'emissione a 32 finestre da 128 KiB per ripresa. Su un dispositivo virtuale da 30 MiB/s sotto il tetto da 32 causa comunque 127 sospensioni contro zero con il semplice credito limitato. Un tetto per ripresa può quindi imporre lavoro superfluo.
- La [proposta RAID5 del 10 luglio](https://lists.openwall.net/linux-kernel/2026/07/10/1333) riporta circa 30 volte meno chiamate al dispatch durante la ricostruzione. La [discussione successiva](https://lists.openwall.net/linux-kernel/2026/07/30/2380) solleva il problema del punto in cui limitare la sincronizzazione. Una finestra MD di 128 KiB qui contiene due richieste RAID1 piene. La riduzione delle chiamate non fornisce una stima del throughput RAID1.

### Quanto costa la regolarità sul guest?

Tre kernel con le stesse sonde di barriera. Ogni riga copre 511,9375 MiB logici verificati su entrambi i membri. Durante il check prima si completano 128 scritture da 4 KiB con fsync, poi parte il GET cifrato di 49 MiB da tmpfs. Le scritture si concludono prima del GET in tutte le 16 sessioni miste. Non è stato misurato un carico triplo simultaneo. Due sequenze in parallelo sul PC, ordine opposto e anticipo nominale 5,25 e 5,75 s. CPU in tick occupati globali da prima del check al ripristino, inclusi i servizi. Picco sui completamenti in 100 ms mobili. Pausa fra consegne al client, prima inclusa.

| Serie e variante | Check MiB/s | Ritorni vuoti / totali | Massimo emesso per ripresa MiB | Picco MiB | CPU tick | Scrittore s | GET MiB/s | Pausa ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Prima, originale | 32,696 | 2/16 | 64 | 11,375 | 1.272 | 3,70 | 7,866 | 218,26 |
| Prima, tick 100 ms | 32,020 | 0/84 | 10,625 | 7,5625 | 1.296 | 3,80 | 7,362 | 200,66 |
| Prima, riporto | 32,094 | 0/118 | 7 | 6,375 | 1.333 | 3,94 | 7,066 | 176,45 |
| Inversa, riporto | 32,091 | 0/123 | 8 | 5,875 | 1.276 | 3,74 | 7,551 | 156,86 |
| Inversa, tick 100 ms | 32,003 | 0/82 | 10,125 | 7,375 | 1.300 | 3,72 | 7,174 | 193,84 |
| Inversa, originale | 33,286 | 1/15 | 64 | 11 | 1.315 | 3,89 | 7,232 | 240,79 |

Il prototipo carry riprende il [riporto ALSA](https://github.com/gregkh/linux/blob/v6.12.119/sound/usb/endpoint.c#L189-L210) e l'[aggiornamento differito di xt_limit](https://github.com/gregkh/linux/blob/v6.12.119/net/netfilter/xt_limit.c#L60-L91). Accumula 655 o 656 settori per tick a 32 MiB/s, 16.384 in 25 tick senza saturazione. Addebita il lavoro logico ammesso, preserva il resto fino al tetto e lascia spazio a un superamento di finestra da richiesta parziale. Nessuna dipendenza aggiuntiva. La funzione C ha superato 50.000 transizioni contro un oracolo separato, inclusi cambi di limite e passaggio per lo zero. La prova applicativa usa il limite fisso. Il massimo SMB scende del 12,07% e del 19,08% rispetto ai 100 ms. I tick variano di +2,85% e −1,85%. In entrambe le coppie lo scrittore termina più tardi.

Le altre prove distinguono tre compromessi.

1. Nel confronto con i 100 ms il credito limitato gate riduce il massimo SMB del 7,64–12,39% in quattro coppie. Nelle due miste il massimo di attraversamento della barriera inizialmente alzata passa da 28,337 a 21,807 ms e da 24,243 a 15,911 ms. I casi passano da 22 a 26 e da 20 a 22. Il ciclo delle scritture, compresi shell e sincronizzazione, passa da 3,70 a 3,82 s e da 3,80 a 3,86 s. L'attraversamento non misura il tempo di fsync. La durata massima della barriera stessa scende da 70,44 a 63,22 ms e da 68,40 a 51,74 ms.
2. Deadline rispetta 4 MiB al massimo fra sospensioni in due prove miste e registra 127 riprese utili ciascuna. Lo scrittore impiega 3,81 e 4,20 s. I controlli a 100 ms sono condivisi con gate. I picchi di completamento in 100 ms superano 4 MiB perché una finestra temporale può comprendere più riprese.
3. Il credito di gate riscritto in centesimi di settore produce traiettorie identiche in 48 simulazioni e due cambi di limite. Il disassemblato ARM di md_do_sync perde un punto di chiamata a `__aeabi_uidiv`. In due confronti dedicati la CPU globale aumenta del 2,05% e 0,46%. La banda SMB cambia di −5,79% e +2,60%. Il risparmio aritmetico non si traduce in una vittoria di servizio.

Venti avvii di servizio, 1.126.048 eventi senza perdite, 83.935 ricalcoli della velocità e 50.629 aggiornamenti espliciti del regolatore controllati. Nessun incremento di RetransSegs, TCPLossProbes o TCPTimeouts nelle finestre del GET. In tutte le miste 128 attraversamenti nel bucket zero sono temporalmente compatibili con le 128 scritture. L'identità del file non è nel record. Il primo tentativo RAM tardivo con gate è escluso perché al campione finale il check era già finito. Coppia ripetuta separatamente, possibile selezione contro i GET lenti. I numeri di sospensioni del modello non sono previsioni calibrate sul guest.

### Vale la pena aggiungere il controllo lento di DRBD?

**Per ora resta nel modello.** Dal [regolatore DRBD](https://github.com/gregkh/linux/blob/v6.12.119/drivers/block/drbd/drbd_worker.c#L495-L583) si riprende la correzione di obiettivo meno lavoro in volo meno correzioni pianificate. Lo stato locale usa completamenti logici dopo entrambi i membri. Il controllo nominale ogni 100 ms distribuisce il credito a tick. La protezione del socket remoto e la misura storica di c_min_rate restano fuori. Non rallentare completamenti necessari per sbloccare l'I/O applicativo.

Negli 80 scenari, con 31 posti e due membri da 96 MiB/s, la variante a obiettivo fisso e quattro correzioni passa da 19,342 a 31,658 MiB/s distribuendo il lavoro anziché rilasciarlo tutto ogni 100 ms. Le attivazioni ideali salgono da 67 a 405. A parità di distribuzione la sola regolazione temporale raggiunge 31,995 MiB/s. Durante il fermo di un membro, cinque campioni senza progresso conservano 3.968 settori logici pendenti, zero sul primo membro e 3.968 sul secondo. Il feedback abbassa il picco di rientro da 4.992 a 3.328 KiB per 100 ms e la banda da 28,808 a 27,449 MiB/s. Omettere il pianificato non peggiora sempre l'oscillazione. Non ci sono elementi sufficienti per spendere timer e memoria della FIFO nel guest.

### Può MD distinguere la contesa CPU senza PSI?

**Un singolo bit di runqueue letto da MD discrimina poco.** La prova diagnostica usa il regolatore originale, senza scrittore aggiunto e senza cambiare la politica. [single_task_running](https://github.com/gregkh/linux/blob/v6.12.119/kernel/sched/core.c#L5375-L5402) è esportata anche per il modulo della 96. La funzione nr_running usata per confronto nel guest incorporato non è esportata per quel modulo. Le due build non forniscono PSI, SCHED_INFO o il run_delay richiesto. PREEMPT_NONE e contabilità a tick limitano l'interpretazione di IRQ e softirq.

Confronto fra intervalli di check sicuramente interni ed esterni al GET. Margine di 250 ms intorno ai bordi e rispetto dell'incertezza di sincronizzazione. Due avvii per ordine OFF/ON e ON/OFF. OFF mantiene S5 e i rami di attivazione, ON aggiunge osservazioni prima delle due cessioni esistenti e al tick dello scheduler.

| Punto di misura | Fuori GET, prima | Nel GET, prima | Fuori GET, inversa | Nel GET, inversa |
|---|---:|---:|---:|---:|
| Altri pronti prima del controllo velocità | 1.836/1.866 | 1.729/1.729 | 1.928/1.953 | 1.670/1.670 |
| Altri pronti fra controlli | 1.831/1.857 | 1.724/1.724 | 1.923/1.942 | 1.665/1.665 |
| Almeno due task pronti al tick | 257/726 | 518/663 | 234/762 | 480/613 |
| Task smbd al tick | 0/726 | 474/663 | 0/762 | 437/613 |

Nel GET, prima del calcolo, need_resched risultava attivo solo 6 e 11 volte. Il thread ha effettivamente cambiato contesto 4 e 7 volte. Il tick campiona anche gli intervalli in cui MD dorme e per questo distingue meglio le due fasi. Il controllo effettuato da MD seleziona per costruzione un istante in cui il thread stesso ha già ottenuto il core. Un softirq pendente non indica il tempo trascorso a eseguirlo. I campioni al tick descrivono il contesto interrotto.

La perturbazione resta incerta. Attivando le sonde la banda SMB passa da 7,31 a 6,81 MiB/s e da 6,56 a 7,32 MiB/s. La CPU globale passa da 1.057 a 1.102 tick e da 1.093 a 1.035. I due ordini differiscono anche per il carico dell'host. La banda supera la soglia di cautela del 5% in entrambi i versi. L'incertezza fra clock, 69,14 e 65,83 ms, supera i 50 ms iniziali usati per cercare un preavviso delle pause. Nessuna attribuzione certa su quel prefisso. Il primo tentativo dei due ordini e il primo tentativo di classificazione sono esclusi perché il check era già finito alla seconda fotografia. Sono conservati nel manifesto.

Per SCHED-01 mantenere separati ammissione iniziale, domanda concorrente e completamento del lavoro già avviato. La guardia quiet_cpu applica normalmente il limite configurabile del 60% su due secondi, includendo iowait e steal nel tempo non idle. L'osservatore workload li separa dalla CPU occupata. Un campione con 40% di lavoro e 20% di iowait può quindi essere respinto. Senza campioni per ruolo e progresso effettivo, nessuna retroazione CPU su MD. Per verificare un preavviso servono eventi di consegna e di pressione sullo stesso clock e un confronto con il solo carico di manutenzione. Osservare contatori IRQ e softirq ai bordi, evitando nuove letture periodiche su disco.

### Chi era pronto insieme al thread di verifica?

In due avvii diagnostici successivi si è classificata la coda una volta ogni 61 passaggi, distinguendo il nome del task e i worker. Tutte le scansioni riportate concordano con il conteggio prima e dopo. Non è una fotografia atomica. I campioni appartengono agli stessi avvii e possono essere correlati fra loro.

| Altri task pronti | Fuori GET | Durante GET |
|---|---:|---:|
| Scansioni utilizzabili | 67 + 64 | 48 + 55 |
| md0_raid1 presente | 131/131 | 101/103 |
| smbd presente | 0/131 | 103/103 |
| Solo md0_raid1 oltre al thread di check | 110/131 | 0/103 |

Il segnale binario rileva quasi sempre il compagno di lavoro di MD. La scansione completa è solo diagnostica. Nei campioni sopra riportati assorbe circa 10,94 ms di tempo trascorso. Nei due avvii ON precedenti, alla rivalutazione della velocità, **almeno tre task pronti** separano il 18,1% e il 7,2% fuori GET dal 98,8% e 97,8% dentro il GET. È una lettura retrospettiva. Anche altri servizi o worker possono produrre la terza presenza. Su kernel modulare non si può chiamare direttamente nr_running. Non si introduce un nuovo controllo né si modifica la soglia del 60%.

Un controllo distinto di A in un guest con SCHED_INFO ha trovato altra domanda in 360/376 osservazioni. La sua sonda 5.12 è diversa da quella del regolatore. Il [confronto dei simboli e delle configurazioni](https://github.com/LoreXaI/Revival-OS/blob/d0db8d4/tools/kirkwood-sim/sim08/release/CPU.md) identifica la provenienza. Per A e B il confronto discriminante rimane l'osservazione della velocità attiva e dei risvegli nella stessa finestra di servizio. Una raccolta dei task ad ogni richiesta è troppo invasiva. Non sono autorizzati accessi o cambi al banco.

### Come verificare SIM-08 v2?

Da tools/kirkwood-sim usare `python3 -B -m sim08.release` e `python3 -B -m unittest discover -s sim08/release -t .`. Il [protocollo del laboratorio](https://github.com/LoreXaI/Revival-OS/blob/d0db8d4/tools/kirkwood-sim/sim08/release/README.md) distingue replay, ricostruzione dai grezzi privati e nuovi avvii. Il [confronto upstream](https://github.com/LoreXaI/Revival-OS/blob/d0db8d4/tools/kirkwood-sim/sim08/release/UPSTREAM.md) copre anche Btrfs, blk-throttle, TBF, writeback, kcopyd e attese condizionate. Le matrici funzionali sono separate dalle misure di servizio. Sei immagini per dodici geometrie ciascuna, inclusa RAID1 metadata 1.0, senza NIC. Nei 26 avvii validi del servizio si verificano anche due annullamenti ciascuno. Restano aperti i guasti su disco e il comportamento sul silicio. Per tornare al riferimento basta scartare i prototipi isolati del guest.

- [Manifesto e ingressi](evidence/sim08/v2/manifest.json) · [Impronte](evidence/sim08/v2/SHA256SUMS.txt) · [Ritorni individuali v1](evidence/sim08/v2/resumes.json) · [Bilancio dei risvegli](evidence/sim08/v2/returns.json)
- [Sessioni ARM926](evidence/sim08/v2/sessions.json) · [Confronti](evidence/sim08/v2/scores.json) · [Campioni CPU](evidence/sim08/v2/cpu.json) · [Pressione per fase](evidence/sim08/v2/pressure.json)
- [Modello delle barriere](evidence/sim08/v2/barrier.json) · [Pacing](evidence/sim08/v2/pacing.json) · [Scadenze](evidence/sim08/v2/deadline.json) · [Settori](evidence/sim08/v2/sectors.json) · [Riporto](evidence/sim08/v2/carry.json) · [Due scale DRBD](evidence/sim08/v2/drbd.json)
- Matrici [gate](evidence/sim08/v2/matrix.json) · [deadline](evidence/sim08/v2/matrix-deadline.json) · [sectors](evidence/sim08/v2/matrix-sectors.json) · [carry](evidence/sim08/v2/matrix-carry.json) · [pressione](evidence/sim08/v2/matrix-pressure.json) · [classi](evidence/sim08/v2/matrix-classes.json)
